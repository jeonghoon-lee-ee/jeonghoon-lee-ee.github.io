# -*- coding: utf-8 -*-
"""
activation_variance_viz.py

Produces 4 figures for Llama-3.2-1B showing how activations vary
across tokens and transformer layers:

  Fig 1 - Heatmap  : per-layer x per-token activation std  (token x layer)
  Fig 2 - Heatmap  : per-layer x per-channel activation std (channel x layer)
  Fig 3 - Line plot: outlier ratio (|act| > threshold) per layer, 3 prompts
  Fig 4 - Violin   : full distribution shape at layers 0, 4, 8, 12, 15

Usage:
    python activation_variance_viz.py \
        --model_id meta-llama/Llama-3.2-1B \
        --hf_token <your_token>
"""

import argparse
import torch
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from matplotlib.colors import LogNorm
from transformers import AutoTokenizer, AutoModelForCausalLM


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
PROMPTS = [
    "The capital of France is Paris, which is known for the Eiffel Tower.",
    "In 1969, Neil Armstrong became the first human to walk on the Moon.",
    "Quantum mechanics describes the behavior of particles at atomic scales.",
]

SAVEFIG_DPI = 180


# ---------------------------------------------------------------------------
# Hook utilities
# ---------------------------------------------------------------------------
class ActivationStore:
    def __init__(self):
        self.data = {}

    def hook_fn(self, name):
        def _hook(module, input, output):
            self.data.setdefault(name, []).append(output.detach().cpu().float())
        return _hook

    def clear(self):
        self.data.clear()


def register_hooks(model, store, target_module):
    handles = []
    for layer_idx, layer in enumerate(model.model.layers):
        if target_module == "mlp":
            mod = layer.mlp.down_proj
        else:
            mod = layer.self_attn.o_proj
        name = "layer_{}".format(layer_idx)
        handles.append(mod.register_forward_hook(store.hook_fn(name)))
    return handles


# ---------------------------------------------------------------------------
# Forward pass
# ---------------------------------------------------------------------------
@torch.no_grad()
def collect_activations(model, tokenizer, prompts, target_module, device):
    store = ActivationStore()
    handles = register_hooks(model, store, target_module)

    for prompt in prompts:
        enc = tokenizer(prompt, return_tensors="pt")
        model(enc.input_ids.to(device))

    for h in handles:
        h.remove()

    n_layers = len(model.model.layers)
    activations = {}
    for layer_idx in range(n_layers):
        key = "layer_{}".format(layer_idx)
        tensors = store.data.get(key, [])
        if tensors:
            combined = torch.cat([t.squeeze(0) for t in tensors], dim=0)
            activations[layer_idx] = combined.numpy()

    return activations


# ---------------------------------------------------------------------------
# Figure 1 - Token x Layer std heatmap
# ---------------------------------------------------------------------------
def fig_token_layer_heatmap(activations, prompts, tokenizer, savepath, target_module):
    n_layers = len(activations)
    n_tokens = activations[0].shape[0]

    matrix = np.zeros((n_tokens, n_layers))
    for layer_idx in range(n_layers):
        matrix[:, layer_idx] = activations[layer_idx].std(axis=1)

    fig, ax = plt.subplots(figsize=(14, max(4, n_tokens * 0.18)))
    im = ax.imshow(matrix, aspect="auto", cmap="viridis", interpolation="nearest")
    plt.colorbar(im, ax=ax, label="Activation std (over hidden dim)")

    all_tokens = []
    for prompt in prompts:
        ids = tokenizer(prompt, return_tensors="pt").input_ids[0]
        all_tokens.extend([tokenizer.decode([t]) for t in ids])

    if n_tokens <= 80:
        ax.set_yticks(range(n_tokens))
        ax.set_yticklabels(all_tokens, fontsize=6)
    else:
        ax.set_ylabel("Token index (all prompts concatenated)")

    ax.set_xticks(range(n_layers))
    ax.set_xticklabels(["L{}".format(i) for i in range(n_layers)], fontsize=7, rotation=45)
    ax.set_xlabel("Layer")
    ax.set_title(
        "Fig 1 - Activation std per token x layer  [{}]".format(target_module),
        fontsize=11, fontweight="bold"
    )

    offset = 0
    for prompt in prompts[:-1]:
        offset += len(tokenizer(prompt, return_tensors="pt").input_ids[0])
        ax.axhline(offset - 0.5, color="white", linewidth=1.2, linestyle="--", alpha=0.7)

    plt.tight_layout()
    plt.savefig(savepath, dpi=SAVEFIG_DPI, bbox_inches="tight")
    plt.close(fig)
    print("  Saved -> {}".format(savepath))


# ---------------------------------------------------------------------------
# Figure 2 - Channel x Layer std heatmap
# ---------------------------------------------------------------------------
def fig_channel_layer_heatmap(activations, savepath, target_module):
    n_layers = len(activations)
    hidden   = activations[0].shape[1]

    max_channels = 256
    step = max(1, hidden // max_channels)
    channel_ids = np.arange(0, hidden, step)

    matrix = np.zeros((len(channel_ids), n_layers))
    for layer_idx in range(n_layers):
        channel_std = activations[layer_idx].std(axis=0)
        matrix[:, layer_idx] = channel_std[channel_ids]

    fig, ax = plt.subplots(figsize=(14, 7))
    im = ax.imshow(
        matrix, aspect="auto", cmap="inferno",
        norm=LogNorm(vmin=max(matrix.min(), 1e-4), vmax=matrix.max()),
        interpolation="nearest"
    )
    plt.colorbar(im, ax=ax, label="Channel std across tokens (log scale)")

    ax.set_xlabel("Layer")
    ax.set_ylabel("Feature channel (1 per {}, total {})".format(step, hidden))
    ax.set_xticks(range(n_layers))
    ax.set_xticklabels(["L{}".format(i) for i in range(n_layers)], fontsize=7, rotation=45)

    for layer_idx in range(n_layers):
        top3 = np.argsort(matrix[:, layer_idx])[-3:]
        for row in top3:
            ax.plot(layer_idx, row, "w+", markersize=5, markeredgewidth=0.8)

    ax.set_title(
        "Fig 2 - Channel std across tokens x layer  [{}]\n"
        "(white + = top-3 outlier channels per layer)".format(target_module),
        fontsize=11, fontweight="bold"
    )
    plt.tight_layout()
    plt.savefig(savepath, dpi=SAVEFIG_DPI, bbox_inches="tight")
    plt.close(fig)
    print("  Saved -> {}".format(savepath))


# ---------------------------------------------------------------------------
# Figure 3 - Outlier ratio per layer (3 prompts overlaid)
# ---------------------------------------------------------------------------
def fig_outlier_ratio_per_layer(model, tokenizer, prompts, target_module,
                                device, threshold, savepath):
    n_layers = len(model.model.layers)
    colors   = ["#e63946", "#457b9d", "#2a9d8f"]
    markers  = ["o", "s", "^"]

    fig, ax = plt.subplots(figsize=(11, 5))

    for p_idx, prompt in enumerate(prompts):
        store = ActivationStore()
        handles = register_hooks(model, store, target_module)
        enc = tokenizer(prompt, return_tensors="pt")
        with torch.no_grad():
            model(enc.input_ids.to(device))
        for h in handles:
            h.remove()

        ratios = []
        for layer_idx in range(n_layers):
            key = "layer_{}".format(layer_idx)
            act = store.data[key][0].squeeze(0).numpy()
            ratios.append((np.abs(act) > threshold).mean() * 100)

        short_label = prompt[:40] + "..."
        ax.plot(
            range(n_layers), ratios,
            color=colors[p_idx], marker=markers[p_idx],
            markersize=5, linewidth=1.8, label=short_label
        )

    ax.set_xlabel("Layer index", fontsize=10)
    ax.set_ylabel("Outlier ratio (|act| > {})  [%]".format(threshold), fontsize=10)
    ax.set_title(
        "Fig 3 - Fraction of outlier activations per layer  [{}]".format(target_module),
        fontsize=11, fontweight="bold"
    )
    ax.set_xticks(range(n_layers))
    ax.set_xticklabels(["L{}".format(i) for i in range(n_layers)], fontsize=7, rotation=45)
    ax.legend(fontsize=8, loc="upper left", framealpha=0.85)
    ax.yaxis.set_major_formatter(ticker.FormatStrFormatter("%.2f%%"))
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.savefig(savepath, dpi=SAVEFIG_DPI, bbox_inches="tight")
    plt.close(fig)
    print("  Saved -> {}".format(savepath))


# ---------------------------------------------------------------------------
# Figure 4 - Violin plots at selected layers
# ---------------------------------------------------------------------------
def fig_violin_distribution(activations, layers_for_violin, savepath, target_module):
    valid_layers = [l for l in layers_for_violin if l in activations]
    data = [activations[l].flatten() for l in valid_layers]

    max_pts = 200_000
    rng = np.random.default_rng(42)
    data_plot = [
        d[rng.choice(len(d), min(max_pts, len(d)), replace=False)]
        for d in data
    ]

    fig, ax = plt.subplots(figsize=(11, 5))
    parts = ax.violinplot(
        data_plot, positions=range(len(valid_layers)),
        showmedians=True, showextrema=False, widths=0.75
    )

    palette = plt.cm.plasma(np.linspace(0.15, 0.85, len(valid_layers)))
    for body, color in zip(parts["bodies"], palette):
        body.set_facecolor(color)
        body.set_alpha(0.75)
    parts["cmedians"].set_color("white")
    parts["cmedians"].set_linewidth(2)

    for i, d in enumerate(data_plot):
        p1, p99 = np.percentile(d, [1, 99])
        ax.plot([i, i], [p1, p99], color="white", linewidth=1.2, alpha=0.6, zorder=3)

    ax.set_xticks(range(len(valid_layers)))
    ax.set_xticklabels(["Layer {}".format(l) for l in valid_layers], fontsize=9)
    ax.set_xlabel("Layer", fontsize=10)
    ax.set_ylabel("Activation value", fontsize=10)
    ax.set_title(
        "Fig 4 - Activation value distribution at selected layers  [{}]\n"
        "(violin = full dist, white line = 1st-99th pct, white tick = median)".format(target_module),
        fontsize=11, fontweight="bold"
    )
    ax.axhline(0, color="gray", linewidth=0.8, linestyle="--", alpha=0.5)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    plt.tight_layout()
    plt.savefig(savepath, dpi=SAVEFIG_DPI, bbox_inches="tight")
    plt.close(fig)
    print("  Saved -> {}".format(savepath))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model_id", default="meta-llama/Llama-3.2-1B")
    parser.add_argument("--hf_token", default=None)
    parser.add_argument("--target_module", default="mlp",
                        choices=["mlp", "self_attn"])
    parser.add_argument("--outlier_threshold", type=float, default=6.0)
    args = parser.parse_args()

    target_module     = args.target_module
    outlier_threshold = args.outlier_threshold
    layers_for_violin = [0, 4, 8, 12, 15]

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("Device: {}  |  Module: {}".format(device, target_module))

    tokenizer = AutoTokenizer.from_pretrained(
        args.model_id, token=args.hf_token, use_fast=True)
    model = AutoModelForCausalLM.from_pretrained(
        args.model_id, token=args.hf_token,
        torch_dtype=torch.float16, low_cpu_mem_usage=True
    ).to(device).eval()

    n_layers = len(model.model.layers)
    print("Loaded {}  ({} layers)".format(args.model_id, n_layers))

    print("Collecting activations ...")
    activations = collect_activations(
        model, tokenizer, PROMPTS, target_module, device)

    print("Generating figures ...")

    fig_token_layer_heatmap(
        activations, PROMPTS, tokenizer,
        savepath="fig1_token_layer_heatmap_{}.png".format(target_module),
        target_module=target_module)

    fig_channel_layer_heatmap(
        activations,
        savepath="fig2_channel_layer_heatmap_{}.png".format(target_module),
        target_module=target_module)

    fig_outlier_ratio_per_layer(
        model, tokenizer, PROMPTS, target_module, device,
        threshold=outlier_threshold,
        savepath="fig3_outlier_ratio_per_layer_{}.png".format(target_module))

    violin_layers = [l for l in layers_for_violin if l < n_layers]
    fig_violin_distribution(
        activations, violin_layers,
        savepath="fig4_violin_distribution_{}.png".format(target_module),
        target_module=target_module)

    print("\nDone. 4 figures saved.")


if __name__ == "__main__":
    main()
