# eval_activation_quant_llama.py
# Benchmarks activation-only quantization (FP16 weights throughout)
# on WikiText-2 perplexity and WinoGrande accuracy.
#
# Quantization scheme (per paper Section 2.2 & 2.4.1):
#   - Asymmetric uniform quantizer for activations  [paper Eq. 4-7]
#   - Dynamic per-tensor range: s and z recomputed for every input tensor
#   - Weights stay in FP16 (activation-only quantization = W16A8 / W16A4)
#   - Biases unquantized (paper Section 2.3)

import os
import gc
import math
import random
import argparse

import pandas as pd
import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer



# Reproducibility
#
def set_seed(seed: int = 42):
    random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# 
# Uniform affine quantizer (paper Eq. 4-7)
# Asymmetric: qmin=0, qmax=2^b - 1, z not equal to 0
#
def uniform_affine_quantize_asymmetric(
    x: torch.Tensor,
    bits: int,
    eps: float = 1e-8,
) -> torch.Tensor:
    """
    Paper Eq. 4:  x_int = clamp(round(x / s) + z,  0,  2^b - 1)
    Paper Eq. 6:  x_hat = (x_int - z) * s

    Scale and zero-point are computed dynamically from the current tensor
    (dynamic quantization - range estimated per forward call).

    Asymmetric is recommended for activations because they can have
    non-zero means (e.g. gate_proj, mean = -0.063 in layer 0).
    [paper Section 2.4.1]
    """
    qmin = 0
    qmax = (2 ** bits) - 1

    x_min = x.min()
    x_max = x.max()

    # Scale: maps [x_min, x_max] onto [0, 2^b - 1]
    scale = ((x_max - x_min) / (qmax - qmin)).clamp(min=eps)

    # Zero-point: integer that maps real 0 onto the grid
    # Paper Eq. 4 convention: z = round(qmin - x_min / s)
    zero_point = torch.round(qmin - x_min / scale).clamp(qmin, qmax)

    # Quantize --> dequantize (simulation in floating point, paper Sec 2.3)
    x_int  = torch.clamp(torch.round(x / scale) + zero_point, qmin, qmax)
    x_hat  = (x_int - zero_point) * scale

    return x_hat.to(x.dtype)


# 
# QuantizedLinear wrapper
# Inserts a quantizer block on the INPUT activation
# before the matrix multiply (paper Fig. 4b)
# 
class QuantizedLinear(nn.Module):
    """
    Wraps an existing nn.Linear and quantizes the input activation
    x before F.linear(x, weight, bias).

    Weights and biases are untouched - this is pure activation quantization.
    """

    def __init__(self, linear: nn.Linear, bits: int):
        super().__init__()
        self.linear = linear
        self.bits   = bits

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x_q = uniform_affine_quantize_asymmetric(
            x.float(), self.bits
        ).to(x.dtype)
        return self.linear(x_q)


# 
# Model surgery: replace nn.Linear with QuantizedLinear
# 
def replace_linears_with_quantized(model: nn.Module, bits: int) -> int:
    
    to_replace = []
    for parent_module in model.modules():
        for child_name, child_module in list(parent_module.named_children()):
            if isinstance(child_module, nn.Linear):
                to_replace.append((parent_module, child_name, child_module))

    
    for parent_module, child_name, child_module in to_replace:
        setattr(
            parent_module,
            child_name,
            QuantizedLinear(child_module, bits=bits),
        )

    return len(to_replace)


# 
# Device / model loading
#
def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def load_model_and_tokenizer(
    model_id: str,
    hf_token: str | None = None,
):
    device = get_device()
    dtype  = torch.float16 if device.type in ("cuda", "mps") else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(
        model_id, token=hf_token, use_fast=True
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


# 
# WikiText-2 perplexity
# 
@torch.no_grad()
def evaluate_wikitext_perplexity(
    model,
    tokenizer,
    device,
    max_length: int = 1024,
    stride:     int = 512,
):
    ds    = load_dataset("wikitext", "wikitext-2-raw-v1", split="test")
    texts = [t for t in ds["text"] if t.strip()]
    text  = "\n\n".join(texts)

    enc      = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids[0]
    seq_len   = input_ids.size(0)

    nlls      = []
    prev_end  = 0

    for begin in range(0, seq_len, stride):
        end      = min(begin + max_length, seq_len)
        trg_len  = end - prev_end

        chunk    = input_ids[begin:end].unsqueeze(0).to(device)
        labels   = chunk.clone()
        labels[:, :-trg_len] = -100

        outputs  = model(chunk, labels=labels)
        nlls.append(outputs.loss * trg_len)

        prev_end = end
        if end == seq_len:
            break

    ppl = torch.exp(torch.stack(nlls).sum() / prev_end).item()
    return ppl


#
# WinoGrande accuracy
# 
@torch.no_grad()
def score_suffix(model, tokenizer, device, prefix: str, suffix: str) -> float:
    prefix_ids = tokenizer(
        prefix, add_special_tokens=False, return_tensors="pt"
    ).input_ids.to(device)

    full_ids = tokenizer(
        prefix + suffix, add_special_tokens=False, return_tensors="pt"
    ).input_ids.to(device)

    labels = full_ids.clone()
    labels[:, : prefix_ids.shape[1]] = -100

    scored = (labels != -100).sum().item()
    loss   = model(full_ids, labels=labels).loss.item()
    return -loss * scored


@torch.no_grad()
def evaluate_winogrande_accuracy(
    model,
    tokenizer,
    device,
    limit: int | None = None,
):
    ds = load_dataset("winogrande", "winogrande_xl", split="validation")
    if limit is not None:
        ds = ds.select(range(min(limit, len(ds))))

    correct = 0
    total   = 0

    for ex in ds:
        sentence = ex["sentence"]
        if "_" not in sentence:
            continue
        left, right = sentence.split("_")

        s1 = score_suffix(model, tokenizer, device, left + ex["option1"], right)
        s2 = score_suffix(model, tokenizer, device, left + ex["option2"], right)

        pred     = "1" if s1 > s2 else "2"
        correct += int(pred == ex["answer"])
        total   += 1

    return correct / total if total > 0 else float("nan")


#
# Per-variant runner
# 
def run_variant(
    model_id:         str,
    variant_name:     str,
    bits:             int | None,
    hf_token:         str | None,
    winogrande_limit: int | None,
):
    print(f"\n{'='*55}")
    print(f" Running: {variant_name}")
    print(f"{'='*55}")

    model, tokenizer, device = load_model_and_tokenizer(model_id, hf_token)

    if bits is not None:
        n = replace_linears_with_quantized(model, bits=bits)
        print(f" Replaced {n} nn.Linear layers with QuantizedLinear (bits={bits})")
        print(f" Quantization: asymmetric uniform, dynamic per-tensor range")
        print(f" Weights: FP16 (untouched)  |  Activations: INT{bits}")
    else:
        print(f" No quantization - FP16 baseline")

    print("\n[1/2] Evaluating WikiText-2 perplexity...")
    wiki_ppl = evaluate_wikitext_perplexity(
        model, tokenizer, device,
        max_length=min(1024, getattr(model.config, "max_position_embeddings", 1024)),
        stride=512,
    )
    print(f"      WikiText-2 PPL = {wiki_ppl:.4f}")

    print("[2/2] Evaluating WinoGrande accuracy...")
    wino_acc = evaluate_winogrande_accuracy(
        model, tokenizer, device,
        limit=winogrande_limit,
    )
    print(f"      WinoGrande Acc = {wino_acc:.4f}")

    result = {
        "variant":        variant_name,
        "weight_bits":    "FP16",
        "activation_bits": "FP16" if bits is None else f"INT{bits}",
        "wikitext_ppl":   wiki_ppl,
        "winogrande_acc": wino_acc,
    }

    del model, tokenizer
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    return result


#
# Main
# 
def main():
    parser = argparse.ArgumentParser(
        description="Activation-only uniform quantization benchmark for Llama-3.2-1B"
    )
    parser.add_argument("--model_id",         type=str, default="meta-llama/Llama-3.2-1B")
    parser.add_argument("--hf_token",         type=str, default=os.environ.get("HF_TOKEN"))
    parser.add_argument("--winogrande_limit", type=int, default=None,
                        help="Limit WinoGrande examples (e.g. 200 for a quick smoke test)")
    parser.add_argument("--save_csv",         type=str,
                        default="llama32_1b_activation_quant_benchmarks.csv")
    args = parser.parse_args()

    set_seed(42)

    # Variants: (display name, activation bits or None for FP16 baseline)
    variants = [
        ("FP16 (no quant)",         None),
        ("W16A8 (INT8 activations)", 8),
        ("W16A4 (INT4 activations)", 4),
    ]

    results = []
    for name, bits in variants:
        result = run_variant(
            model_id=args.model_id,
            variant_name=name,
            bits=bits,
            hf_token=args.hf_token,
            winogrande_limit=args.winogrande_limit,
        )
        results.append(result)

    df = pd.DataFrame(results)
    df.to_csv(args.save_csv, index=False)

    print("\n" + "="*55)
    print(" FINAL RESULTS")
    print("="*55)
    print(df.to_markdown(index=False))
    print(f"\nSaved to: {args.save_csv}")


if __name__ == "__main__":
    main()
