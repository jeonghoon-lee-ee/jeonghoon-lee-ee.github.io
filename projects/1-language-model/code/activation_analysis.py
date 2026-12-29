# activation_distribution_analysis.py
import os
import gc
import argparse
import numpy as np
import matplotlib.pyplot as plt
import torch
import torch.nn as nn
from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer


# ----------------------------
# Hook registration
# ----------------------------
class ActivationCollector:
    """
    Attaches forward hooks to every nn.Linear in the model.
    On each forward pass, the OUTPUT tensor of each Linear
    (i.e. the post-matmul activation) is accumulated into a list
    of flattened float32 numpy arrays.
    """

    def __init__(self):
        self.hooks = []
        self.data: dict[str, list[np.ndarray]] = {}

    def register(self, model: nn.Module, layer_filter: str | None = None):
        for name, module in model.named_modules():
            if not isinstance(module, nn.Linear):
                continue
            if layer_filter is not None and layer_filter not in name:
                continue

            # capture `name` by default arg trick
            def make_hook(n):
                def hook(module, input, output):
                    arr = output.detach().float().cpu().numpy().flatten()
                    self.data.setdefault(n, []).append(arr)
                return hook

            h = module.register_forward_hook(make_hook(name))
            self.hooks.append(h)

    def remove_all(self):
        for h in self.hooks:
            h.remove()
        self.hooks.clear()

    def merge(self) -> dict[str, np.ndarray]:
        """Concatenate all batches collected per layer into one array."""
        return {name: np.concatenate(arrays) for name, arrays in self.data.items()}


# ----------------------------
# Calibration forward passes
# ----------------------------
def run_calibration(
    model,
    tokenizer,
    device,
    num_samples: int = 64,
    seq_len: int = 256,
):
    """
    Feed short chunks from WikiText-2 through the model to collect
    representative activation statistics.
    """
    ds = load_dataset("wikitext", "wikitext-2-raw-v1", split="train")
    texts = [t for t in ds["text"] if len(t.strip()) > 80]
    texts = texts[:num_samples]

    model.eval()
    with torch.no_grad():
        for text in texts:
            enc = tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=seq_len,
            )
            input_ids = enc.input_ids.to(device)
            model(input_ids)


# ----------------------------
# Plotting
# ----------------------------
def plot_activation_distributions(
    merged: dict[str, np.ndarray],
    save_dir: str,
    percentiles: list[float],
):
    os.makedirs(save_dir, exist_ok=True)
    summary_rows = []

    for name, acts in merged.items():
        abs_acts = np.abs(acts)
        abs_max  = abs_acts.max()
        abs_min  = abs_acts.min()
        mean_val = acts.mean()
        std_val  = acts.std()

        pct_thresholds = {p: np.percentile(abs_acts, p) for p in percentiles}
        coverage       = {p: (v / abs_max) * 100 if abs_max > 0 else 0.0
                          for p, v in pct_thresholds.items()}
        rounding_8bit  = {p: (2 * r / (2**8 - 1)) / 2 for p, r in pct_thresholds.items()}
        rounding_4bit  = {p: (2 * r / (2**4 - 1)) / 2 for p, r in pct_thresholds.items()}

        # --- Console summary ---
        print(f"\n{'='*65}")
        print(f"Layer (activation output): {name}")
        print(f"  abs range : [{abs_min:.6f}, {abs_max:.6f}]")
        print(f"  mean={mean_val:.6f}  std={std_val:.6f}")
        print(f"\n  {'Percentile':>12} | {'|act| threshold':>16} | "
              f"{'Range coverage':>15} | {'Step 8bit':>11} | {'Step 4bit':>11}")
        print(f"  {'-'*75}")
        for p in percentiles:
            print(f"  {p:>11.2f}% | {pct_thresholds[p]:>16.6f} | "
                  f"{coverage[p]:>14.2f}% | "
                  f"{rounding_8bit[p]:>11.6f} | "
                  f"{rounding_4bit[p]:>11.6f}")

        summary_rows.append({
            "layer":          name,
            "abs_max":        abs_max,
            "std":            std_val,
            "p99_threshold":  pct_thresholds[99.0],
            "p99_coverage":   coverage[99.0],
            "p99.9_coverage": coverage[99.9],
        })

        # --- Plot ---
        fig, axes = plt.subplots(1, 3, figsize=(18, 4))
        fig.suptitle(f"Activation output - {name}", fontsize=10)

        # 1. Full distribution
        ax = axes[0]
        ax.hist(acts, bins=400, color="steelblue", alpha=0.8, density=True)
        ax.set_title("Full activation distribution")
        ax.set_xlabel("Activation value")
        ax.set_ylabel("Density")
        ax.axvline(mean_val, color="red",    ls="--", lw=1, label=f"mean={mean_val:.3f}")
        ax.axvline(std_val,  color="orange", ls="--", lw=1, label=f"std={std_val:.3f}")
        ax.axvline(-std_val, color="orange", ls="--", lw=1)
        ax.legend(fontsize=8)

        # 2. Bulk view (clip to 99.9th percentile of abs value)
        ax2 = axes[1]
        p999 = np.percentile(abs_acts, 99.9)
        zoomed = acts[np.abs(acts) <= p999]
        ax2.hist(zoomed, bins=400, color="seagreen", alpha=0.8, density=True)
        ax2.set_title("Bulk view (clipped at 99.9th pct)")
        ax2.set_xlabel("Activation value")
        ax2.set_ylabel("Density")
        for p, color, ls in [(99.0, "red", "--"), (99.9, "orange", ":")]:
            t = np.percentile(abs_acts, p)
            ax2.axvline( t, color=color, ls=ls, lw=1, label=f"p{p}={t:.4f}")
            ax2.axvline(-t, color=color, ls=ls, lw=1)
        ax2.legend(fontsize=8)

        # 3. Absolute-value CDF - shows how much of the range outliers consume
        ax3 = axes[2]
        sorted_abs = np.sort(abs_acts)
        cdf = np.arange(1, len(sorted_abs) + 1) / len(sorted_abs)
        # subsample for plot speed
        step = max(1, len(sorted_abs) // 4000)
        ax3.plot(sorted_abs[::step], cdf[::step], color="purple", lw=1.5)
        ax3.set_title("|Activation| CDF\n(flat tail = outliers)")
        ax3.set_xlabel("|Activation value|")
        ax3.set_ylabel("Cumulative probability")
        ax3.axhline(0.99,  color="red",    ls="--", lw=1, label="99th pct")
        ax3.axhline(0.999, color="orange", ls=":",  lw=1, label="99.9th pct")
        ax3.legend(fontsize=8)
        ax3.grid(True, alpha=0.3)

        plt.tight_layout()
        safe_name = name.replace("/", "_").replace(".", "_")
        fig.savefig(f"{save_dir}/{safe_name}.png", dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f" --> saved: {save_dir}/{safe_name}.png")

    return summary_rows


# ----------------------------
# Main
# ----------------------------
def analyze_activation_distributions(
    model_id:        str,
    hf_token:        str | None  = None,
    layer_filter:    str | None  = "model.layers.0",
    num_samples:     int         = 64,
    seq_len:         int         = 256,
    save_dir:        str         = "activation_dist_plots",
    percentiles:     list[float] = [99.0, 99.9, 99.99, 100.0],
):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dtype  = torch.float16 if device.type == "cuda" else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(model_id, token=hf_token, use_fast=True)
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

    # --- Attach hooks ---
    collector = ActivationCollector()
    collector.register(model, layer_filter=layer_filter)
    print(f"Registered hooks on {len(collector.hooks)} layers "
          f"(filter='{layer_filter}').")
    print(f"Running {num_samples} calibration samples (seq_len={seq_len})...")

    # --- Forward passes to collect data ---
    run_calibration(model, tokenizer, device, num_samples=num_samples, seq_len=seq_len)

    # --- Detach hooks before plotting (important!) ---
    collector.remove_all()
    merged = collector.merge()

    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    # --- Plot ---
    summary = plot_activation_distributions(merged, save_dir, percentiles)
    print(f"\nDone. {len(summary)} layers plotted --> {save_dir}/")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_id",     type=str, default="meta-llama/Llama-3.2-1B")
    parser.add_argument("--layer_filter", type=str, default="model.layers.0",
                        help="Substring filter for layer names. Pass 'None' for all layers.")
    parser.add_argument("--num_samples",  type=int, default=64,
                        help="Number of WikiText sentences for calibration.")
    parser.add_argument("--seq_len",      type=int, default=256)
    parser.add_argument("--save_dir",     type=str, default="activation_dist_plots")
    parser.add_argument("--hf_token",     type=str, default=None)
    args = parser.parse_args()

    analyze_activation_distributions(
        model_id=args.model_id,
        hf_token=args.hf_token,
        layer_filter=args.layer_filter if args.layer_filter != "None" else None,
        num_samples=args.num_samples,
        seq_len=args.seq_len,
        save_dir=args.save_dir,
    )
