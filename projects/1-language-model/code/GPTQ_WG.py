# eval_winogrande_gptq.py
import argparse
import gc
import math
import torch
from tqdm import tqdm
from datasets import load_dataset
from transformers import AutoTokenizer, AutoModelForCausalLM, GPTQConfig


def load_model(model_id, mode, gptq_bits=4):
    tokenizer = AutoTokenizer.from_pretrained(model_id, use_fast=True)
    tokenizer.pad_token = tokenizer.eos_token

    if mode == "fp16":
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            dtype=torch.float16,
            device_map="auto",
        )

    elif mode == "gptq_prequant":
        from gptqmodel import GPTQModel
        model = GPTQModel.from_quantized(
            model_id,
            device_map="auto",
        )

    elif mode == "gptq_online":
        from transformers import GPTQConfig
        calib_ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="train")
        calib_texts = [t for t in calib_ds["text"] if len(t.strip()) > 20][:128]
        gptq_config = GPTQConfig(
            bits=gptq_bits,
            dataset=calib_texts,
            tokenizer=tokenizer,
            desc_act=False,
        )
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            quantization_config=gptq_config,
            device_map="auto",
            dtype=torch.float16,
        )

    else:
        raise ValueError(
            "Unsupported mode: {}. Choose fp16 | gptq_prequant | gptq_online".format(mode)
        )

    model.eval()
    return tokenizer, model


@torch.no_grad()
def score_choice(model, tokenizer, sentence_with_blank, choice):
    text = sentence_with_blank.replace("_", choice)
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids.to(next(model.parameters()).device)
    outputs = model(input_ids, labels=input_ids)
    mean_nll = outputs.loss.item()
    return -mean_nll * (input_ids.size(1) - 1)


@torch.no_grad()
def eval_winogrande(model, tokenizer, limit=None):
    ds = load_dataset(
        "allenai/winogrande", "winogrande_xl",
        split="validation", trust_remote_code=True
    )
    if limit is not None:
        ds = ds.select(range(min(limit, len(ds))))

    correct = 0
    for ex in tqdm(ds, desc="WinoGrande"):
        sentence = ex["sentence"]
        s1 = score_choice(model, tokenizer, sentence, ex["option1"])
        s2 = score_choice(model, tokenizer, sentence, ex["option2"])
        pred = "1" if s1 > s2 else "2"
        correct += int(pred == ex["answer"])

    return correct / len(ds)


@torch.no_grad()
def eval_wikitext_ppl(model, tokenizer, max_length=2048, stride=512):
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="test")
    text = "\n\n".join(ds["text"])
    enc = tokenizer(text, return_tensors="pt")
    input_ids = enc.input_ids
    seq_len = input_ids.size(1)
    device = next(model.parameters()).device

    nll_sum, n_tokens, prev_end = 0.0, 0, 0
    for begin in tqdm(range(0, seq_len, stride), desc="WikiText PPL"):
        end = min(begin + max_length, seq_len)
        trg_len = end - prev_end
        chunk = input_ids[:, begin:end].to(device)
        labels = chunk.clone()
        labels[:, :-trg_len] = -100
        outputs = model(chunk, labels=labels)
        n_valid = (labels != -100).sum().item() - labels.size(0)
        nll_sum += outputs.loss.item() * n_valid
        n_tokens += n_valid
        prev_end = end
        if end == seq_len:
            break

    return math.exp(nll_sum / n_tokens)


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate WinoGrande score for GPTQ models"
    )
    parser.add_argument("--model_id", type=str, required=True,
                        help="HuggingFace model ID, e.g. TheBloke/Llama-2-7B-GPTQ")
    parser.add_argument("--mode", type=str,
                        choices=["fp16", "gptq_prequant", "gptq_online"],
                        required=True,
                        help="fp16 | gptq_prequant | gptq_online")
    parser.add_argument("--gptq_bits", type=int, default=4, choices=[2, 3, 4, 8],
                        help="Bit-width for online GPTQ quantization (default: 4)")
    parser.add_argument("--wino_limit", type=int, default=None,
                        help="Limit number of WinoGrande examples (default: all)")
    parser.add_argument("--skip_ppl", action="store_true",
                        help="Skip WikiText perplexity evaluation")
    args = parser.parse_args()

    print("\nLoading model: {}  mode={}".format(args.model_id, args.mode))
    tokenizer, model = load_model(args.model_id, args.mode, args.gptq_bits)

    results = {"model_id": args.model_id, "mode": args.mode}

    if not args.skip_ppl:
        ppl = eval_wikitext_ppl(model, tokenizer)
        results["wikitext2_ppl"] = round(ppl, 4)
        print("WikiText-2 PPL : {:.4f}".format(ppl))

    acc = eval_winogrande(model, tokenizer, limit=args.wino_limit)
    results["winogrande_acc"] = round(acc, 4)
    print("\nWinoGrande Acc : {:.4f}  ({:.2f}%)".format(acc, acc * 100))

    print("\n===== RESULTS =====")
    for k, v in results.items():
        print("  {}: {}".format(k, v))

    del model, tokenizer
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
