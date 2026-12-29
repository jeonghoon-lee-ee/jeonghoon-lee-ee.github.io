# weight_distribution_analysis.py
import torch
import numpy as np
import matplotlib.pyplot as plt
from transformers import AutoModelForCausalLM, AutoTokenizer
import os

def analyze_weight_distributions(
    model_id: str,
    hf_token: str | None = None,
    # layers to inspect - None means inspect all Linear layers
    layer_filter: str | None = "model.layers.0",
    save_dir: str = "weight_dist_plots",
    percentiles: list[float] = [99.0, 99.9, 99.99, 100.0],
):
    """
    For each selected Linear layer, plot:
      1. Weight value histogram (full distribution)
      2. Percentile coverage table - shows how much of the weight
         range is consumed by outliers vs. the bulk of the distribution.
    """
    os.makedirs(save_dir, exist_ok=True)

    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        token=hf_token,
        torch_dtype=torch.float32,
        low_cpu_mem_usage=True,
    )
    model.eval()

    # --- Collect layers ---
    target_layers = {}
    for name, module in model.named_modules():
        if hasattr(module, "weight") and module.weight is not None:
            if layer_filter is None or layer_filter in name:
                target_layers[name] = module.weight.data.float().cpu()

    print(f"Analyzing {len(target_layers)} layers...\n")

    summary_rows = []

    for name, weights in target_layers.items():
        w = weights.numpy().flatten()
        abs_w = np.abs(w)

        abs_max = abs_w.max()
        abs_min = abs_w.min()

        # --- Percentile thresholds ---
        pct_thresholds = {p: np.percentile(abs_w, p) for p in percentiles}
        
        # What fraction of the range does each percentile cover?
        # This tells you: if you clip to p-th percentile, what % of
        # the max-abs range are you actually using?
        coverage = {p: (v / abs_max) * 100 for p, v in pct_thresholds.items()}

        # Rounding error estimate for each candidate range at 4-bit and 8-bit
        # step_size = range / (2^bits - 1)
        # rounding_error ~ step_size / 2
        range_candidates = {p: pct_thresholds[p] for p in percentiles}
        rounding_8bit = {p: (2 * r / (2**8 - 1)) / 2 for p, r in range_candidates.items()}
        rounding_4bit = {p: (2 * r / (2**4 - 1)) / 2 for p, r in range_candidates.items()}

        print(f"\n{'='*60}")
        print(f"Layer: {name}  |  shape: {weights.shape}")
        print(f"  abs range:  [{abs_min:.6f}, {abs_max:.6f}]")
        print(f"  mean: {w.mean():.6f}  std: {w.std():.6f}\n")
        print(f"  {'Percentile':>12} | {'|w| threshold':>15} | {'Range coverage':>15} | {'Step 8bit':>12} | {'Step 4bit':>12}")
        print(f"  {'-'*75}")
        for p in percentiles:
            print(f"  {p:>11.2f}% | {pct_thresholds[p]:>15.6f} | {coverage[p]:>14.2f}% | {rounding_8bit[p]:>12.6f} | {rounding_4bit[p]:>12.6f}")

        summary_rows.append({
            "layer": name,
            "abs_max": abs_max,
            "std": w.std(),
            "p99_coverage": coverage[99.0],
            "p99.9_coverage": coverage[99.9],
        })

        # --- Plot ---
        fig, axes = plt.subplots(1, 2, figsize=(14, 4))
        fig.suptitle(f"{name}\nshape={weights.shape}", fontsize=10)

        # Full histogram
        ax = axes[0]
        ax.hist(w, bins=300, color="steelblue", alpha=0.8, density=True)
        ax.set_title("Full weight distribution")
        ax.set_xlabel("Weight value")
        ax.set_ylabel("Density")
        ax.axvline(w.mean(), color="red", ls="--", lw=1, label=f"mean={w.mean():.4f}")
        ax.axvline(w.std(), color="orange", ls="--", lw=1, label=f"std={w.std():.4f}")
        ax.legend(fontsize=8)

        # Zoomed histogram showing the bulk + marking outlier percentiles
        ax2 = axes[1]
        p999 = np.percentile(abs_w, 99.9)
        zoomed = w[np.abs(w) <= p999]
        ax2.hist(zoomed, bins=300, color="seagreen", alpha=0.8, density=True)
        ax2.set_title("Distribution clipped to 99.9th percentile (bulk)")
        ax2.set_xlabel("Weight value")
        ax2.set_ylabel("Density")
        for p, color, ls in [(99.0, "red", "--"), (99.9, "orange", ":")]:
            t = np.percentile(abs_w, p)
            ax2.axvline(t, color=color, ls=ls, lw=1, label=f"p{p}={t:.4f}")
            ax2.axvline(-t, color=color, ls=ls, lw=1)
        ax2.legend(fontsize=8)

        plt.tight_layout()
        safe_name = name.replace("/", "_").replace(".", "_")
        fig.savefig(f"{save_dir}/{safe_name}.png", dpi=120, bbox_inches="tight")
        plt.close(fig)

    print(f"\nPlots saved to: {save_dir}/")
    return summary_rows


if __name__ == "__main__":
    rows = analyze_weight_distributions(
        model_id="meta-llama/Llama-3.2-1B",
        layer_filter="model.layers.0",   # change to None for ALL layers
    )
