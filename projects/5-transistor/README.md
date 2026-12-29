# Why a short transistor won't switch off

Chip fabrication course, KAIST, September to December 2026. Silvaco TCAD.

I simulated a 28 nm-class transistor and changed one thing, the length of its gate. At 50 nm it switched off cleanly. At 22 nm it leaked about a billion times more.

The insulator under the gate was the cause. At 5 nm it was too thick for a gate that short, so the gate lost control of the current beneath it. Before trusting that answer, I checked the simulation itself: the currents balanced and every warning had an explanation.

My [slides](slides.pdf) go through the whole project. I left out the textbook drawings on slide 3.

## Results

| Gate length | Leakage when off | Current when on | Threshold voltage | Subthreshold swing |
|---|---|---|---|---|
| 50 nm | 1.1 × 10⁻¹⁴ A/µm | 618 µA/µm | 0.805 V | 124 mV |
| 28 nm | 1.6 × 10⁻⁸ A/µm | 953 µA/µm | 0.122 V | 169 mV |
| 22 nm | 1.0 × 10⁻⁵ A/µm | 1,190 µA/µm | -0.557 V | 314 mV |

The drain is at 1 V. "Off" means 0 V on the gate, and "on" means 2.5 V. The threshold is the gate voltage where the current reaches 10⁻⁷ A/µm. Subthreshold swing is the gate voltage it takes to change the current tenfold, so lower is better.

The same numbers are in [results/gate-length-results.csv](results/gate-length-results.csv).

## Current against gate voltage

The vertical axis is the power of ten of the current, in A/µm. The 50 nm transistor drops to almost nothing at 0 V. The 22 nm one still leaks at -2 V. The jagged part of the first curve is the limit of the simulation's precision.

| 50 nm | 28 nm | 22 nm |
|---|---|---|
| ![50 nm](figures/current-50nm.png) | ![28 nm](figures/current-28nm.png) | ![22 nm](figures/current-22nm.png) |

## Where the arsenic ends up

Arsenic makes the source and drain conduct. The process is the same in all three pictures, so a shorter gate only brings the two sides closer together. At 22 nm they almost touch under the gate.

| 50 nm | 28 nm | 22 nm |
|---|---|---|
| ![50 nm](figures/arsenic-50nm.png) | ![28 nm](figures/arsenic-28nm.png) | ![22 nm](figures/arsenic-22nm.png) |

## Cross-sections

| 50 nm | 28 nm | 22 nm |
|---|---|---|
| ![50 nm](figures/cross-section-50nm.png) | ![28 nm](figures/cross-section-28nm.png) | ![22 nm](figures/cross-section-22nm.png) |

## Simulation input

[nmos_28nm.in](nmos_28nm.in) builds the transistor step by step, then sweeps the gate voltage. Setting `Lgate` to 0.050 or 0.022 gives the other two transistors.

The course provided the grid, the starting wafer, the voltage sweep and a recipe for the process. I wrote the steps from the first gate oxide to the metal contacts.
