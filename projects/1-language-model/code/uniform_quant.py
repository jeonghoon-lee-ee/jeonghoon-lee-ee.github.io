# pip install -U torch transformers datasets pandas accelerate sentencepiece

import os
import gc
import math
import argparse
import random
from dataclasses import dataclass

import pandas as pd
import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer


# ----------------------------
# Reproducibility
# ----------------------------
def set_seed(seed: int = 42):
    random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# ----------------------------
# Quantization core
# ----------------------------
@dataclass
class QuantConfig:
    bits: int
    symmetric: bool = True
    per_channel: bool = True
    channel_dim: int = 0
    eps: float = 1e-8


def uniform_affine_quantize(
    x: torch.Tensor,
    cfg: QuantConfig,
):
    """
    Generic uniform affine quantizer:
        q = clamp(round(x / s) + z, qmin, qmax)
        x_hat = (q - z) * s

    For weights we use the symmetric signed special case:
        z = 0
        qmin = -2^(b-1), qmax = 2^(b-1)-1
        s = max(abs(x)) / qmax
    """
    assert cfg.bits in (4, 8), "Only 4-bit and 8-bit are used here."

    if cfg.per_channel and x.ndim >= 2:
        reduce_dims = tuple(d for d in range(x.ndim) if d != cfg.channel_dim)
    else:
        reduce_dims = None

    if cfg.symmetric:
        qmin = -(2 ** (cfg.bits - 1))
        qmax = (2 ** (cfg.bits - 1)) - 1

        if reduce_dims is None:
            max_abs = x.abs().max()
        else:
            max_abs = x.abs().amax(dim=reduce_dims, keepdim=True)

        scale = (max_abs / max(qmax, 1)).clamp(min=cfg.eps)
        zero_point = torch.zeros_like(scale)
    else:
        qmin = 0
        qmax = (2 ** cfg.bits) - 1

        if reduce_dims is None:
            x_min = x.min()
            x_max = x.max()
        else:
            x_min = x.amin(dim=reduce_dims, keepdim=True)
            x_max = x.amax(dim=reduce_dims, keepdim=True)

        scale = ((x_max - x_min) / max(qmax - qmin, 1)).clamp(min=cfg.eps)
        zero_point = torch.round(qmin - x_min / scale).clamp(qmin, qmax)

    q = torch.clamp(torch.round(x / scale) + zero_point, qmin, qmax)
    x_hat = (q - zero_point) * scale
    return x_hat.to(x.dtype), q, scale, zero_point


def quantize_linear_weights_inplace(model: nn.Module, bits: int):
    """
    Quantize only Linear weights, leave bias/LayerNorm/embeddings untouched.
    Uses per-output-channel symmetric quantization (channel_dim=0).
    """
    cfg = QuantConfig(bits=bits, symmetric=True, per_channel=True, channel_dim=0)

    quantized_layers = []
    with torch.no_grad():
        for name, module in model.named_modules():
            if isinstance(module, nn.Linear):
                w = module.weight.data.float()
                w_q, _, _, _ = uniform_affine_quantize(w, cfg)
                module.weight.data.copy_(w_q.to(module.weight.dtype))
                quantized_layers.append(name)

    return quantized_layers


# ----------------------------
# Model loading
# ----------------------------
def get_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")


def load_model_and_tokenizer(model_id: str, hf_token: str | None = None):
    device = get_device()

    if device.type == "cpu":
        raise RuntimeError(
            "This script expects a GPU. "
            "For a true FP16 baseline on Llama-3.2-1B, run on CUDA."
        )

    dtype = torch.float16 if device.type in ("cuda", "mps") else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(
        model_id,
        token=hf_token,
        use_fast=True,
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        token=hf_token,
        torch_dtype=dtype,
        low_cpu_mem_usage=True,
    )
    model.to(device)
    model.eval()

    return model, tokenizer, device


# ----------------------------
# WikiText perplexity
# ----------------------------
@torch.no_grad()
def evaluate_wikitext_perplexity(
    model,
    tokenizer,
    device,
    split="test",
    max_length=1024,
    stride=512,
    limit_texts=None,
):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split=split)
    texts = [t for t in ds["text"] if t.strip()]
    if limit_texts is not None:
        texts = texts[:limit_texts]

    text = "\n\n".join(texts)
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids[0]

    nlls = []
    prev_end = 0
    seq_len = input_ids.size(0)

    for begin in range(0, seq_len, stride):
        end = min(begin + max_length, seq_len)
        trg_len = end - prev_end

        input_chunk = input_ids[begin:end].unsqueeze(0).to(device)
        target_chunk = input_chunk.clone()
        target_chunk[:, :-trg_len] = -100

        outputs = model(input_chunk, labels=target_chunk)
        neg_log_likelihood = outputs.loss * trg_len
        nlls.append(neg_log_likelihood)

        prev_end = end
        if end == seq_len:
            break

    ppl = torch.exp(torch.stack(nlls).sum() / prev_end).item()
    return ppl


# ----------------------------
# WinoGrande accuracy
# ----------------------------
@torch.no_grad()
def score_suffix_given_prefix(model, tokenizer, device, prefix: str, suffix: str):
    """
    Score log p(suffix | prefix) for causal LM.
    """
    prefix_ids = tokenizer(prefix, add_special_tokens=False, return_tensors="pt").input_ids.to(device)
    full_ids = tokenizer(prefix + suffix, add_special_tokens=False, return_tensors="pt").input_ids.to(device)

    labels = full_ids.clone()
    prefix_len = prefix_ids.shape[1]
    labels[:, :prefix_len] = -100

    outputs = model(full_ids, labels=labels)
    scored_tokens = (labels != -100).sum().item()
    total_logprob = -outputs.loss.item() * scored_tokens
    return total_logprob


@torch.no_grad()
def evaluate_winogrande_accuracy(
    model,
    tokenizer,
    device,
    split="validation",
    limit_examples=None,
):
    ds = load_dataset("winogrande", "winogrande_xl", split=split)
    if limit_examples is not None:
        ds = ds.select(range(min(limit_examples, len(ds))))

    correct = 0
    total = 0

    for ex in ds:
        sentence = ex["sentence"]
        option1 = ex["option1"]
        option2 = ex["option2"]
        answer = ex["answer"]

        if "_" not in sentence:
            continue

        left, right = sentence.split("_")

        score1 = score_suffix_given_prefix(model, tokenizer, device, left + option1, right)
        score2 = score_suffix_given_prefix(model, tokenizer, device, left + option2, right)

        pred = "1" if score1 > score2 else "2"
        correct += int(pred == answer)
        total += 1

    return correct / total if total > 0 else float("nan")


# ----------------------------
# Benchmark runner
# ----------------------------
def run_variant(
    model_id: str,
    variant_name: str,
    bits: int | None,
    hf_token: str | None,
    wikitext_limit_texts: int | None,
    winogrande_limit_examples: int | None,
):
    model, tokenizer, device = load_model_and_tokenizer(model_id, hf_token)

    if bits is not None:
        quantize_linear_weights_inplace(model, bits=bits)

    wiki_ppl = evaluate_wikitext_perplexity(
        model=model,
        tokenizer=tokenizer,
        device=device,
        split="test",
        max_length=min(1024, getattr(model.config, "max_position_embeddings", 1024)),
        stride=512,
        limit_texts=wikitext_limit_texts,
    )

    wino_acc = evaluate_winogrande_accuracy(
        model=model,
        tokenizer=tokenizer,
        device=device,
        split="validation",
        limit_examples=winogrande_limit_examples,
    )

    result = {
        "model": model_id,
        "variant": variant_name,
        "bits": "FP16" if bits is None else bits,
        "wikitext_ppl": wiki_ppl,
        "winogrande_acc": wino_acc,
    }

    del model
    del tokenizer
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_id", type=str, default="meta-llama/Llama-3.2-1B")
    parser.add_argument("--hf_token", type=str, default=os.environ.get("HF_TOKEN", None))
    parser.add_argument("--wikitext_limit_texts", type=int, default=None,
                        help="Set a small number like 200 for quick smoke test; default=None uses full split.")
    parser.add_argument("--winogrande_limit_examples", type=int, default=None,
                        help="Set a small number like 200 for quick smoke test; default=None uses full validation split.")
    parser.add_argument("--save_csv", type=str, default="llama32_1b_uniform_quant_benchmarks.csv")
    args = parser.parse_args()

    set_seed(42)

    variants = [
        ("FP16", None),
        ("INT8_uniform", 8),
        ("INT4_uniform", 4),
    ]

    results = []
    for name, bits in variants:
        print(f"\nRunning {name}...")
        result = run_variant(
            model_id=args.model_id,
            variant_name=name,
            bits=bits,
            hf_token=args.hf_token,
            wikitext_limit_texts=args.wikitext_limit_texts,
            winogrande_limit_examples=args.winogrande_limit_examples,
        )
        results.append(result)
        print(result)

    df = pd.DataFrame(results)
    df.to_csv(args.save_csv, index=False)

    print("\nFinal results:")
    print(df.to_markdown(index=False))
    print(f"\nSaved CSV to: {args.save_csv}")


if __name__ == "__main__":
    main()
