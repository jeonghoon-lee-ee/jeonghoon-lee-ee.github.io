# pip install transformers datasets torch accelerate

import os
import gc
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer


# ---------------------------------------------
# Config
# ---------------------------------------------
MODEL_ID = "meta-llama/Llama-3.2-1B"
HF_TOKEN = os.environ.get("HF_TOKEN", None)

BIT_CANDIDATES = [4, 8]
HUTCHINSON_STEPS = 50
NUM_CALIB_BATCHES = 4
CALIB_SEQ_LEN = 256
TARGET_AVG_BITS = 6.0
WINOGRANDE_LIMIT = None  # set to an int (e.g. 500) for a quick smoke test

SEED = 42
random.seed(SEED)
torch.manual_seed(SEED)


# ---------------------------------------------
# 1. Load model
# ---------------------------------------------
def load_model(model_id, hf_token=None):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(model_id, token=hf_token, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        model_id, token=hf_token,
        torch_dtype=torch.float32,
        low_cpu_mem_usage=True,
    ).to(device)
    model.eval()
    return model, tokenizer, device


# ---------------------------------------------
# 2. Build calibration batches from WikiText-2
# ---------------------------------------------
def get_calibration_batches(tokenizer, device, n_batches=4, seq_len=256):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="train")
    texts = [t for t in ds["text"] if len(t.strip()) > 50][:n_batches * 4]
    batches = []
    for i in range(n_batches):
        chunk = " ".join(texts[i * 4:(i + 1) * 4])
        enc = tokenizer(chunk, return_tensors="pt", max_length=seq_len,
                        truncation=True, padding="max_length")
        batches.append({k: v.to(device) for k, v in enc.items()})
    return batches


# ---------------------------------------------
# 3. Hutchinson Hessian Trace Estimator
#
#    Tr(H_W) ~ (1/m) * sum z^T (H_W z)
#    where z ~ Rademacher(+/-1)
#    H_W z = d(grad * z)/dW  (double backprop trick)
# ---------------------------------------------
def hutchinson_trace(
    model: nn.Module,
    param: nn.Parameter,
    calib_batches: List[dict],
    n_steps: int = 50,
) -> float:
    trace_estimates = []

    for step in range(n_steps):
        z = torch.randint_like(param.data, low=0, high=2).float() * 2 - 1
        batch = random.choice(calib_batches)

        model.zero_grad()
        outputs = model(**batch, labels=batch["input_ids"])
        loss = outputs.loss

        grad = torch.autograd.grad(
            loss, param,
            create_graph=True,
            retain_graph=True,
        )[0]

        grad_z = (grad * z.detach()).sum()
        hz = torch.autograd.grad(grad_z, param, retain_graph=False)[0]

        trace_est = (z.detach() * hz.detach()).sum().item()
        trace_estimates.append(trace_est)

        del grad, hz, grad_z
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    return float(torch.tensor(trace_estimates).mean().item())


# ---------------------------------------------
# 4. Compute Hessian trace per Linear layer
# ---------------------------------------------
def compute_hessian_traces(
    model: nn.Module,
    calib_batches: List[dict],
    n_steps: int = 50,
) -> Dict[str, float]:
    traces = {}

    for name, module in model.named_modules():
        if not isinstance(module, nn.Linear):
            continue
        if "embed" in name or "lm_head" in name:
            continue

        param = module.weight
        if not param.requires_grad:
            continue

        print(f"  Computing Hessian trace for: {name} ({param.numel()} params)...")
        raw_trace = hutchinson_trace(model, param, calib_batches, n_steps)
        avg_trace = raw_trace / max(param.numel(), 1)
        traces[name] = avg_trace
        model.zero_grad()

    return traces


# ---------------------------------------------
# 5. Quantization perturbation per bit-width
#    norm(Q(W) - W)^2
# ---------------------------------------------
def quantization_perturbation(weight: torch.Tensor, bits: int) -> float:
    qmin = -(2 ** (bits - 1))
    qmax = (2 ** (bits - 1)) - 1
    max_abs = weight.abs().amax(dim=tuple(range(1, weight.ndim)), keepdim=True)
    scale = (max_abs / max(qmax, 1)).clamp(min=1e-8)
    q = torch.clamp(torch.round(weight / scale), qmin, qmax)
    w_hat = q * scale
    return (weight - w_hat).pow(2).sum().item() / weight.numel()

def weighted_avg_bits(bit_assignment: Dict[str, int], model: nn.Module) -> float:
    total_bits = 0
    total_params = 0
    for name, module in model.named_modules():
        if isinstance(module, nn.Linear) and name in bit_assignment:
            n = module.weight.numel()
            total_bits += bit_assignment[name] * n
            total_params += n
    return total_bits / max(total_params, 1)


# ---------------------------------------------
# 6. Pareto Frontier Bit Assignment (HAWQ-V2)
#    Omega_i(b) = Tr(H_i) * norm(Q_b(W_i) - W_i)^2
# ---------------------------------------------
def pareto_bit_assignment(
    model: nn.Module,
    traces: Dict[str, float],
    bit_candidates: List[int] = [4, 8],
    target_avg_bits: float = 6.0,
) -> Dict[str, int]:
    layer_names = sorted(traces.keys())

    omega = {}
    param_counts = {}
    for name in layer_names:
        for name2, module in model.named_modules():
            if name2 == name and isinstance(module, nn.Linear):
                w = module.weight.data.float()
                param_counts[name] = w.numel()
                omega[name] = {}
                for b in bit_candidates:
                    pert = quantization_perturbation(w, b)
                    omega[name][b] = traces[name] * pert
                break

    total_params = sum(param_counts.values())
    current_bits = {name: min(bit_candidates) for name in layer_names}
    sorted_bits = sorted(bit_candidates)

    def current_avg_bits():
        weighted = sum(current_bits[n] * param_counts[n] for n in layer_names)
        return weighted / total_params

    def omega_reduction(name, from_bits, to_bits):
        return omega[name][from_bits] - omega[name][to_bits]

    while current_avg_bits() < target_avg_bits:
        best_name = None
        best_gain_per_bit = -float("inf")

        for name in layer_names:
            cur_b = current_bits[name]
            cur_idx = sorted_bits.index(cur_b)
            if cur_idx >= len(sorted_bits) - 1:
                continue

            next_b = sorted_bits[cur_idx + 1]
            gain = omega_reduction(name, cur_b, next_b)
            bit_cost = (next_b - cur_b) * param_counts[name] / total_params
            gain_per_bit = gain / max(bit_cost, 1e-12)

            if gain_per_bit > best_gain_per_bit:
                best_gain_per_bit = gain_per_bit
                best_name = name

        if best_name is None:
            break

        cur_b = current_bits[best_name]
        next_b = sorted_bits[sorted_bits.index(cur_b) + 1]
        current_bits[best_name] = next_b



    return current_bits


# ---------------------------------------------
# 7. Apply mixed-precision quantization
# ---------------------------------------------
def apply_mixed_precision_quantization(
    model: nn.Module,
    bit_assignment: Dict[str, int],
) -> nn.Module:
    with torch.no_grad():
        for name, module in model.named_modules():
            if not isinstance(module, nn.Linear):
                continue
            if name not in bit_assignment:
                continue

            bits = bit_assignment[name]
            w = module.weight.data.float()
            qmin = -(2 ** (bits - 1))
            qmax = (2 ** (bits - 1)) - 1
            max_abs = w.abs().amax(dim=tuple(range(1, w.ndim)), keepdim=True)
            scale = (max_abs / max(qmax, 1)).clamp(min=1e-8)
            q = torch.clamp(torch.round(w / scale), qmin, qmax)
            w_hat = q * scale
            module.weight.data.copy_(w_hat.to(module.weight.dtype))

    return model


# ---------------------------------------------
# 8. Evaluate: WikiText-2 perplexity
# ---------------------------------------------
@torch.no_grad()
def evaluate_perplexity(model, tokenizer, device, max_length=1024, stride=512):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="test")
    texts = [t for t in ds["text"] if t.strip()]
    text = "\n\n".join(texts)
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids[0]
    seq_len = input_ids.size(0)
    nlls, prev_end = [], 0

    for begin in range(0, seq_len, stride):
        end = min(begin + max_length, seq_len)
        trg_len = end - prev_end
        chunk = input_ids[begin:end].unsqueeze(0).to(device)
        target = chunk.clone()
        target[:, :-trg_len] = -100
        outputs = model(chunk, labels=target)
        nlls.append(outputs.loss * trg_len)
        prev_end = end
        if end == seq_len:
            break

    return torch.exp(torch.stack(nlls).sum() / prev_end).item()


# ---------------------------------------------
# 9. Evaluate: WinoGrande accuracy
#
#    For each example with blank "_":
#      score1 = log p(right_part | left_part + option1)
#      score2 = log p(right_part | left_part + option2)
#      predict whichever option scores higher
# ---------------------------------------------
@torch.no_grad()
def score_continuation(model, tokenizer, device, prefix: str, suffix: str) -> float:
    """Returns log p(suffix | prefix) -- only suffix tokens are scored."""
    prefix_ids = tokenizer(
        prefix, add_special_tokens=False, return_tensors="pt"
    ).input_ids.to(device)

    full_ids = tokenizer(
        prefix + suffix, add_special_tokens=False, return_tensors="pt"
    ).input_ids.to(device)

    labels = full_ids.clone()
    labels[:, :prefix_ids.shape[1]] = -100

    outputs = model(full_ids, labels=labels)
    scored_tokens = (labels != -100).sum().item()
    return -outputs.loss.item() * scored_tokens


@torch.no_grad()
def evaluate_winogrande(
    model,
    tokenizer,
    device,
    split: str = "validation",
    limit: int = None,
) -> dict:
    ds = load_dataset("winogrande", "winogrande_xl", split=split, trust_remote_code=True)
    if limit is not None:
        ds = ds.select(range(min(limit, len(ds))))

    correct = 0
    total = 0
    skipped = 0

    for ex in ds:
        sentence = ex["sentence"]
        option1 = ex["option1"]
        option2 = ex["option2"]
        answer = ex["answer"]  # "1" or "2"

        if "_" not in sentence:
            skipped += 1
            continue

        left, right = sentence.split("_", maxsplit=1)

        score1 = score_continuation(model, tokenizer, device,
                                    prefix=left + option1, suffix=right)
        score2 = score_continuation(model, tokenizer, device,
                                    prefix=left + option2, suffix=right)

        pred = "1" if score1 > score2 else "2"
        correct += int(pred == answer)
        total += 1

    acc = correct / total if total > 0 else float("nan")
    return {"accuracy": acc, "correct": correct, "total": total, "skipped": skipped}


# ---------------------------------------------
# 10. Main
# ---------------------------------------------
def main():
    print(f"Loading {MODEL_ID}...")
    model, tokenizer, device = load_model(MODEL_ID, HF_TOKEN)

    # -- FP32 baseline --
    print("\n[Baseline FP32] Evaluating perplexity...")
    ppl_fp32 = evaluate_perplexity(model, tokenizer, device)
    print(f"  FP32 WikiText-2 PPL: {ppl_fp32:.2f}")

    print("\n[Baseline FP32] Evaluating WinoGrande...")
    wino_fp32 = evaluate_winogrande(model, tokenizer, device, limit=WINOGRANDE_LIMIT)
    print(f"  FP32 WinoGrande accuracy: {wino_fp32['accuracy']:.4f}  ({wino_fp32['correct']}/{wino_fp32['total']})")

    # -- Calibration batches --
    print("\nBuilding calibration batches...")
    calib_batches = get_calibration_batches(
        tokenizer, device,
        n_batches=NUM_CALIB_BATCHES,
        seq_len=CALIB_SEQ_LEN,
    )

    # -- Hessian traces (HAWQ-V2 Step 1) --
    print("\n[HAWQ-V2] Computing Hessian traces via Hutchinson's method...")
    traces = compute_hessian_traces(model, calib_batches, n_steps=HUTCHINSON_STEPS)

    print("\nTop-5 most sensitive layers (highest average Hessian trace):")
    for name, tr in sorted(traces.items(), key=lambda x: x[1], reverse=True)[:5]:
        print(f"  {name:60s}  trace={tr:.4e}")

    print("\nTop-5 least sensitive layers:")
    for name, tr in sorted(traces.items(), key=lambda x: x[1])[:5]:
        print(f"  {name:60s}  trace={tr:.4e}")

    # -- Pareto bit assignment (HAWQ-V2 Step 2) --
    print(f"\n[HAWQ-V2] Assigning mixed-precision bits (target avg={TARGET_AVG_BITS} bits)...")
    bit_assignment = pareto_bit_assignment(
        model, traces,
        bit_candidates=BIT_CANDIDATES,
        target_avg_bits=TARGET_AVG_BITS,
    )

    n_4bit = sum(1 for b in bit_assignment.values() if b == 4)
    n_8bit = sum(1 for b in bit_assignment.values() if b == 8)
    print(f"  Layers at 4-bit: {n_4bit}")
    print(f"  Layers at 8-bit: {n_8bit}")

    print("\nBit assignment by layer type:")
    for name, bits in sorted(bit_assignment.items()):
        sensitivity_rank = sorted(traces.keys(), key=lambda x: traces[x], reverse=True).index(name) + 1
        print(f"  [{bits}-bit | rank {sensitivity_rank:3d}] {name}")

    # -- Apply HAWQ-V2 quantization (Step 3) --
    print("\n[HAWQ-V2] Applying mixed-precision quantization...")
    actual_avg_bits = weighted_avg_bits(bit_assignment, model)
    print(f"  Actual weighted average bits: {actual_avg_bits:.3f}")
    model = apply_mixed_precision_quantization(model, bit_assignment)

    print("\n[HAWQ-V2] Evaluating perplexity...")
    ppl_hawq = evaluate_perplexity(model, tokenizer, device)
    print(f"  HAWQ-V2 WikiText-2 PPL: {ppl_hawq:.2f}")
    print(f"  PPL degradation vs FP32: +{ppl_hawq - ppl_fp32:.2f}")

    print("\n[HAWQ-V2] Evaluating WinoGrande...")
    wino_hawq = evaluate_winogrande(model, tokenizer, device, limit=WINOGRANDE_LIMIT)
    print(f"  HAWQ-V2 WinoGrande accuracy: {wino_hawq['accuracy']:.4f}  ({wino_hawq['correct']}/{wino_hawq['total']})")

    # -- Uniform 8-bit comparison --
    print("\n[Uniform 8-bit] Reloading and applying uniform 8-bit for comparison...")
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    model_u8, _, _ = load_model(MODEL_ID, HF_TOKEN)
    uniform_8_assignment = {name: 8 for name in bit_assignment}
    model_u8 = apply_mixed_precision_quantization(model_u8, uniform_8_assignment)

    print("\n[Uniform 8-bit] Evaluating perplexity...")
    ppl_u8 = evaluate_perplexity(model_u8, tokenizer, device)
    print(f"  Uniform 8-bit WikiText-2 PPL: {ppl_u8:.2f}")
    print(f"  PPL degradation vs FP32: +{ppl_u8 - ppl_fp32:.2f}")

    print("\n[Uniform 8-bit] Evaluating WinoGrande...")
    wino_u8 = evaluate_winogrande(model_u8, tokenizer, device, limit=WINOGRANDE_LIMIT)
    print(f"  Uniform 8-bit WinoGrande accuracy: {wino_u8['accuracy']:.4f}  ({wino_u8['correct']}/{wino_u8['total']})")

    # -- Final summary --
    print("\n-- Summary --")
    print(f"{'Variant':<30} {'Avg bits':>10} {'WikiText-2 PPL':>15} {'WinoGrande Acc':>16}")
    print("-" * 76)
    print(f"{'FP32 baseline':<30} {'32.0':>10} {ppl_fp32:>15.2f} {wino_fp32['accuracy']:>16.4f}")
    print(f"{'Uniform W8':<30} {'8.0':>10} {ppl_u8:>15.2f} {wino_u8['accuracy']:>16.4f}")
    print(f"{'HAWQ mixed W4/W8':<30} {actual_avg_bits:>10.2f} {ppl_hawq:>15.2f} {wino_hawq['accuracy']:>16.4f}")
    print("-" * 76)
    print(f"{'HAWQ vs Uniform W8':<30} {'':>10} {ppl_u8 - ppl_hawq:>+15.2f} {wino_hawq['accuracy'] - wino_u8['accuracy']:>+16.4f}")

if __name__ == "__main__":
    main()
