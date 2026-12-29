import argparse
import gc
import math
import torch
from tqdm import tqdm
from datasets import load_dataset
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
)

def load_model(model_id, mode):
    tokenizer = AutoTokenizer.from_pretrained(model_id, use_fast=True)

    common_kwargs = {"device_map": "auto"}

    if mode == "fp16":
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            torch_dtype=torch.float16,
            **common_kwargs
        )
    elif mode == "8bit":
        qconfig = BitsAndBytesConfig(load_in_8bit=True)
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            quantization_config=qconfig,
            torch_dtype="auto",
            **common_kwargs
        )
    elif mode == "4bit":
        qconfig = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            quantization_config=qconfig,
            torch_dtype="auto",
            **common_kwargs
        )
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    model.eval()
    return tokenizer, model

@torch.no_grad()
def eval_wikitext_ppl(model, tokenizer, stride=512):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="test")
    text = "\n\n".join(ds["text"])
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids

    max_length = 2048
    stride = 512
    seq_len = input_ids.size(1)

    nll_sum = 0.0
    n_tokens = 0
    prev_end_loc = 0

    device = next(model.parameters()).device

    for begin_loc in tqdm(range(0, seq_len, stride), desc="WikiText"):
        end_loc = min(begin_loc + max_length, seq_len)
        trg_len = end_loc - prev_end_loc
        input_chunk = input_ids[:, begin_loc:end_loc].to(device)
        target_ids = input_chunk.clone()
        target_ids[:, :-trg_len] = -100

        outputs = model(input_chunk, labels=target_ids)
        neg_log_likelihood = outputs.loss

        num_valid_tokens = (target_ids != -100).sum().item()
        batch_size = target_ids.size(0)
        num_loss_tokens = num_valid_tokens - batch_size

        nll_sum += neg_log_likelihood.item() * num_loss_tokens
        n_tokens += num_loss_tokens
        prev_end_loc = end_loc

        if end_loc == seq_len:
            break

    avg_nll = nll_sum / n_tokens
    ppl = math.exp(avg_nll)
    return ppl

def build_winogrande_prompt(example):
    sent = example["sentence"]
    option1 = example["option1"]
    option2 = example["option2"]
    return sent, option1, option2, example["answer"]

@torch.no_grad()
def score_choice(model, tokenizer, prefix, choice):
    text = prefix.replace("_", choice)
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids.to(next(model.parameters()).device)
    outputs = model(input_ids, labels=input_ids)
    loss = outputs.loss.item()
    return -loss * (input_ids.size(1) - 1)

@torch.no_grad()
def eval_winogrande_acc(model, tokenizer, limit=None):
    ds = load_dataset("allenai/winogrande", "winogrande_xl", split="validation")
    if limit is not None:
        ds = ds.select(range(min(limit, len(ds))))

    correct = 0
    total = 0

    for ex in tqdm(ds, desc="WinoGrande"):
        sent, op1, op2, ans = build_winogrande_prompt(ex)
        s1 = score_choice(model, tokenizer, sent, op1)
        s2 = score_choice(model, tokenizer, sent, op2)
        pred = "1" if s1 > s2 else "2"
        correct += int(pred == ans)
        total += 1

    return correct / total

def cleanup():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_id", type=str, required=True)
    parser.add_argument("--mode", type=str, choices=["fp16", "8bit", "4bit"], required=True)
    parser.add_argument("--wino_limit", type=int, default=None)
    args = parser.parse_args()

    tokenizer, model = load_model(args.model_id, args.mode)

    ppl = eval_wikitext_ppl(model, tokenizer)
    acc = eval_winogrande_acc(model, tokenizer, limit=args.wino_limit)

    print("\n===== RESULTS =====")
    print(f"model_id: {args.model_id}")
    print(f"mode: {args.mode}")
    print(f"wikitext_word_perplexity: {ppl:.4f}")
    print(f"winogrande_accuracy: {acc:.4f}")

    del model
    del tokenizer
    cleanup()

if __name__ == "__main__":
    main()
