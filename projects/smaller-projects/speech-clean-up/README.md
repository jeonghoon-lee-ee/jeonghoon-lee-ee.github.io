# Speech clean-up

Summer 2023, Smart Sound Systems Lab, KAIST. PyTorch.

I trained neural networks that remove noise from speech, changing one thing at a time to see what helped. Both scores compare the cleaned speech with the original recording, and higher is better. PESQ is about how good it sounds, and STOI about how easy it is to understand.

| | PESQ | STOI | Curves |
|---|---|---|---|
| Noisy speech, before cleaning | 1.60 | 0.866 | |
| Wave-U-Net, 10 layers | 1.74 | 0.879 | [plot](wave-u-net-10-layers.png) |
| Wave-U-Net, 12 layers | 1.77 | 0.881 | [plot](wave-u-net-12-layers.png) |
| 12 layers, GELU activation | 1.84 | 0.883 | [plot](wave-u-net-gelu.png) |
| 12 layers, trained on absolute error instead of squared error | 1.90 | 0.88 | [plot](wave-u-net-l1-loss.png) |
| DRC-NET | 2.01 | 0.898 | [plot](drc-net.png) |

These runs used 800 training clips. More data helped more than any of the changes above: with 9,800 clips, the 12-layer Wave-U-Net reached 2.20 and 0.923. The noisy speech in that test set scored 1.59 and 0.885.

![Scores while training on 9,800 clips. The flat lines are the noisy speech.](wave-u-net-9800-clips.png)

I read the scores off the smoothed curves, so they are approximate.

The code isn't here, because I started from an open-source project, [Wave-U-Net for Speech Enhancement](https://github.com/haoxiangsnr/Wave-U-Net-for-Speech-Enhancement).
