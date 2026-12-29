# How few bits a language model needs

Undergraduate research at EPIC Lab, KAIST, March to June 2026. Python, PyTorch, Hugging Face.

Storing a model's weights in fewer bits saves memory, up to a point. I measured where that point is for Llama 3.2 1B. Six bits cost almost nothing. Four bits broke it.

I then tried HAWQ-V2, a method built for image networks that gives sensitive layers 8 bits and the rest 4. At the same 6-bit average, it did worse than using 6 bits everywhere. GPTQ, which was made for language models, did much better.

## Results

Llama 3.2 1B, weights only. Perplexity is how surprised the model is by real text, here the WikiText-2 test set, so lower is better. WinoGrande is a test with two choices per question, so guessing scores about 0.50.

| Weights | Average bits | Perplexity | WinoGrande |
|---|---|---|---|
| Original | 32 | 9.22 | 0.6069 |
| 8 bits everywhere | 8 | 9.24 | 0.5998 |
| 6 bits everywhere | 6 | 9.47 | 0.5927 |
| Mixed 4 and 8 bits (HAWQ-V2) | 6.06 | 10.59 | 0.5825 |
| 4 bits everywhere | 4 | 29.52 | 0.5485 |

A 7-billion-parameter Llama with GPTQ, scored by perplexity on two sets of text:

| Weights | Bits | WikiText-2 | C4 |
|---|---|---|---|
| Original | 16 | 5.68 | 6.63 |
| GPTQ | 4 | 5.84 | 7.76 |
| GPTQ | 3 | 8.39 | 10.8 |

## Activations are harder to round than weights

Activations are the numbers that flow through the model as it runs. Rounding those to 8 bits, with one scale for each whole tensor, took perplexity from 9.22 to 402.

The plots show why. A few values are far larger than the rest, and almost all of them sit on the first token, in layers 1 and 15. One scale has to stretch to fit them, which leaves very few steps for everything else.

![Spread of the activations for each token and layer. The first token of each sentence stands out in layers 1 and 15.](figures/fig1_token_layer_heatmap_mlp.png)

![Share of very large activations in each layer. It is near zero until the last layer.](figures/fig3_outlier_ratio_per_layer_mlp.png)

## Files

| File | What it does |
|---|---|
| `code/uniform_quant.py` | Rounds every weight to 8 or 4 bits and scores the model |
| `code/uniform_W6.py` | Does the same with 6 bits, leaving the output layer alone |
| `code/HAWQ_v2_weight.py` | Estimates how sensitive each layer is, then gives it 4 or 8 bits |
| `code/GPTQ_WG.py` | Scores a model compressed with GPTQ |
| `code/weight_quant_llama.py` | Scores a model compressed with the bitsandbytes library |
| `code/activation_quant_llama.py` | Rounds the activations and leaves the weights alone |
| `code/weight_analysis.py`, `code/activation_analysis.py`, `code/activ_var_visual.py` | Draw plots of the weights and activations |
| `results/` | Scores saved by `uniform_quant.py` and `activation_quant_llama.py` |

`uniform_quant.py` was my first version. It also rounds the output layer, so its 4-bit score is 32.35, a little worse than the 29.52 above.

The scripts need a GPU and access to the Llama weights on Hugging Face. Put your token in `HF_TOKEN`.

```
pip install torch transformers datasets accelerate pandas tabulate
python code/uniform_W6.py
```

`weight_quant_llama.py` also needs `bitsandbytes`, and `GPTQ_WG.py` needs `gptqmodel` and `optimum`.
