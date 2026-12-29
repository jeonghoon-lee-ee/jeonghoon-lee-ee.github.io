# pip install transformers datasets torch

import os
import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_ID = "meta-llama/Llama-3.2-1B"
HF_TOKEN = os.environ.get("HF_TOKEN", None)
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
WINOGRANDE_LIMIT = None   # set None for full validation


def load_model():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, token=HF_TOKEN, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        token=HF_TOKEN,
        torch_dtype=torch.float32,
        low_cpu_mem_usage=True,
    ).to(DEVICE)
    model.eval()
    return model, tokenizer


def apply_uniform_w6(model: nn.Module):
    with torch.no_grad():
        for name, module in model.named_modules():
            if not isinstance(module, nn.Linear):
                continue
            if "embed" in name or "lm_head" in name:
                continue

            w = module.weight.data.float()
            bits = 6
            qmin = -(2 ** (bits - 1))
            qmax = (2 ** (bits - 1)) - 1

            max_abs = w.abs().amax(dim=tuple(range(1, w.ndim)), keepdim=True)
            scale = (max_abs / max(qmax, 1)).clamp(min=1e-8)
            q = torch.clamp(torch.round(w / scale), qmin, qmax)
            w_q = q * scale
            module.weight.data.copy_(w_q.to(module.weight.dtype))
    return model


@torch.no_grad()
def evaluate_perplexity(model, tokenizer, max_length=1024, stride=512):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="test")
    texts = [t for t in ds["text"] if t.strip()]
    text = "\n\n".join(texts)

    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids[0]
    seq_len = input_ids.size(0)

    nlls = []
    prev_end = 0
    for begin in range(0, seq_len, stride):
        end = min(begin + max_length, seq_len)
        trg_len = end - prev_end

        chunk = input_ids[begin:end].unsqueeze(0).to(DEVICE)
        target = chunk.clone()
        target[:, :-trg_len] = -100

        outputs = model(chunk, labels=target)
        nlls.append(outputs.loss * trg_len)
        prev_end = end
        if end == seq_len:
            break

    ppl = torch.exp(torch.stack(nlls).sum() / prev_end).item()
    return ppl


@torch.no_grad()
def score_continuation(model, tokenizer, prefix: str, suffix: str) -> float:
    prefix_ids = tokenizer(prefix, add_special_tokens=False, return_tensors="pt").input_ids.to(DEVICE)
    full_ids = tokenizer(prefix + suffix, add_special_tokens=False, return_tensors="pt").input_ids.to(DEVICE)

    labels = full_ids.clone()
    labels[:, :prefix_ids.shape[1]] = -100

    outputs = model(full_ids, labels=labels)
    scored_tokens = (labels != -100).sum().item()
    return -outputs.loss.item() * scored_tokens


@torch.no_grad()
def evaluate_winogrande(model, tokenizer, limit=None):
    ds = load_dataset("winogrande", "winogrande_xl", split="validation")
    if limit is not None:
        ds = ds.select(range(min(limit, len(ds))))

    correct = total = skipped = 0
    for ex in ds:
        if "_" not in ex["sentence"]:
            skipped += 1
            continue

        left, right = ex["sentence"].split("_", maxsplit=1)
        s1 = score_continuation(model, tokenizer, left + ex["option1"], right)
        s2 = score_continuation(model, tokenizer, left + ex["option2"], right)

        pred = "1" if s1 > s2 else "2"
        correct += int(pred == ex["answer"])
        total += 1

    return {
        "accuracy": correct / total if total > 0 else float("nan"),
        "correct": correct,
        "total": total,
        "skipped": skipped,
    }


def main():
    print(f"Loading {MODEL_ID} ...")
    model, tokenizer = load_model()

    print("\n[FP32] Evaluating...")
    ppl_fp32 = evaluate_perplexity(model, tokenizer)
    wino_fp32 = evaluate_winogrande(model, tokenizer, limit=WINOGRANDE_LIMIT)
    print(f"  PPL: {ppl_fp32:.2f}")
    print(f"  WinoGrande: {wino_fp32['accuracy']:.4f} ({wino_fp32['correct']}/{wino_fp32['total']})")

    print("\n[Uniform W6] Applying quantization...")
    model = apply_uniform_w6(model)

    print("\n[Uniform W6] Evaluating...")
    ppl_w6 = evaluate_perplexity(model, tokenizer)
    wino_w6 = evaluate_winogrande(model, tokenizer, limit=WINOGRANDE_LIMIT)
    print(f"  PPL: {ppl_w6:.2f}")
    print(f"  WinoGrande: {wino_w6['accuracy']:.4f} ({wino_w6['correct']}/{wino_w6['total']})")

    print("\n-- Summary --")
    print(f"{'Variant':<15} {'PPL':>10} {'WinoGrande':>12}")
    print("-" * 40)
    print(f"{'FP32':<15} {ppl_fp32:>10.2f} {wino_fp32['accuracy']:>12.4f}")
    print(f"{'Uniform W6':<15} {ppl_w6:>10.2f} {wino_w6['accuracy']:>12.4f}")
    print("-" * 40)
    print(f"{'Delta':<15} {ppl_w6 - ppl_fp32:>+10.2f} {wino_w6['accuracy'] - wino_fp32['accuracy']:>+12.4f}")


if __name__ == "__main__":
    main()
