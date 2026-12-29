# Phase-locked loop model

Spring 2025, VLSI Lab, KAIST. MATLAB and Simulink (R2024b).

A phase-locked loop makes a clock that stays in step with a slower reference clock. `PLL.slx` models one as a feedback loop: a phase detector with a charge pump, a loop filter, an oscillator and a divider. I used it to choose the loop filter so that the loop stays stable.

![Bode plot of the loop](open-and-closed-loop.jpg)

Orange is the path from input to output with the loop opened. Blue is the closed loop, with the divider set to 2.

![Bode plot of the closed loop for four dividers](divider-2-to-5.jpg)

The closed loop with the divider at 5, 4, 3 and 2, from top to bottom on the left. A bigger divider makes the loop slower and its peak higher.

I changed the model a little after making these plots, so they won't match its saved values exactly.
