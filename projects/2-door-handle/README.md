# Telling rain from a hand on a car door

Internship at Hyundai Motor, Namyang R&D Center, September 2025 to February 2026. C, MPLAB X, Jython, Simulink.

Some car doors unlock when you touch the handle, and to a sensor, running water can look like a hand. The handle I worked on had two sensors, judged by three limits that had been set by trial and error. It still got confused, and the parts supplier's logic was a black box.

**So I built a testbed to see inside.** The supplier gave us the sensor module, a custom circuit board (PCB) with a flexible sensing board (FPCB). I connected it to a PC through a circuit debugger and wrote C firmware in MPLAB X to read both sensors.

Getting that far took two of my six months. Libraries clashed, and one sensor chip's driver had to be ported register by register. I drew on what my programming structures course had taught me about computer systems: memory, pointers, and how C code is compiled and linked.

The live plots came after that. A script in Jython, a version of Python that runs on Java, reads the firmware's variables straight from the chip's memory. I moved the touch algorithm over from Simulink, recorded bare hands, gloves and water, and ran clustering on the data. One straight line could do the job of all three limits.

**The algorithm has been approved for mass production from 2028, on cars with [flush door handles](https://www.hyundaimotorgroup.com/ko/tag/flush-door-handle).** These sit level with the body and come out when you need them.

## The testbed

![The parts of the testbed, from the sensor module to the plots on the PC](figures/testbed.svg)

![The handle on the bench, wired to the debugger that sends its readings to the computer](figures/bench.jpg)

The handle on the bench, with the debugger at the top left.

I built it in this order. The first three steps took two of the six months.

1. **Toolchain.** The touch libraries came from an older framework that clashed with the current one, and some packages were missing. I tracked them down until the project would build.
2. **Debugger.** I entered the board's wiring in MPLAB X from the supplier's drawings and connected the debugger, so the PC can watch variables while the chip runs. The firmware marks those variables `volatile`, so their latest values are always in memory.
3. **Sensor driver.** The inductive sensor has its own chip, made by a different company than the microcontroller. I worked through its registers in the datasheet and ported its driver, so that the two can talk over I2C.
4. **Live plots.** MPLAB X runs scripts in Jython. Mine finds each variable's address, reads it from the chip's memory through the debugger, and draws both sensors over time and against each other. My mentor suggested the second view.

![The live view of both sensors](figures/live-view.png)

The live view shows both sensors over time, with the touch decision at the bottom. On the right, the blue line is the limit. The red dashed lines are a small margin that keeps the decision from flickering.

A new FPCB can be tested right away with the same firmware, as long as the chips stay the same. I also wrote a setup guide and a manual for the lab.

## Why it takes two sensors

![Simplified circuits of the capacitive sensor and the inductive sensor](figures/two-sensors.png)

The capacitive sensor (left) reads the extra capacitance, ΔC, that anything conductive adds. Water and a hand look alike to it. The inductive sensor (right) also picks up stray capacitance, C<sub>P</sub>. A hand adds much more of that than water does, because the body connects it to the ground.

![Raw readings from both sensors](figures/four-conditions-raw.png)

These are raw readings of three bare-hand touches, three drips of water, three touches with a ski glove, and a bare hand under dripping water. The capacitive sensor is on top and the inductive one below. The top one confuses water with a hand, and the bottom one confuses water with a glove. Neither can do it alone.

## How it decides

The new logic boosts the inductive reading, subtracts the capacitive one, and compares the result with a single limit.

![Readings from both sensors, with one line between touches and water](figures/touch-or-water.png)

Each point is one reading, with the capacitive sensor across and the inductive sensor up. Above the dashed line counts as a touch.

![The combined signal for a bare hand, a ski glove, water, and a bare hand under water](figures/four-conditions-result.png)

The combined signal over time. Water on its own never reaches the limit, and every kind of touch does.

## Three problems in the signals

**Drift.** Readings creep as the surroundings change, so the firmware tracks a baseline for each sensor and measures touches from there. The inductive reading crept faster than its baseline could follow. I made that baseline follow more quickly.

| Before: the inductive reading (top) creeps up, the capacitive one doesn't | After: the signal goes back to zero after every touch |
|---|---|
| ![Raw readings with drift](figures/drift-before.png) | ![Touch signal after the fix](figures/drift-after.png) |

**Interference.** Turning on the capacitive sensor raised the noise in the inductive one from 1.3 to 2.1 ([plot](figures/interference-off-and-on.png)). I made the two take turns, so one is always off while the other measures.

| Noise (standard deviation) | Both on | Taking turns |
|---|---|---|
| Inductive sensor | 2.0 | 1.0 |
| Capacitive sensor | 4.5 | 1.2 |
| | [plot](figures/interference-before.png) | [plot](figures/interference-after.png) |

**Metal.** A finger pushes the inductive reading up, but metal pulls it down ([plot](figures/finger-and-metal.png)). The baseline followed it down, and when the metal was gone, the signal jumped up and stayed there. The baseline is frozen during a touch, so it never recovered.

![Four touches, then metal. The signals on the left and bottom right jump up and stay there.](figures/metal-lock-up.png)

Now, when the reading drops below its starting value, the firmware uses a value from just before until the metal is gone.

![Signals inside the firmware as metal comes and goes](figures/metal-fixed.png)

From top to bottom: the final signal, the raw reading, its starting value, the value being held, and the reading the firmware uses. The raw reading falls when metal comes near, and the final signal stays at zero.

## Test results

| Condition | Touch | Existing system | New logic |
|---|---|---|---|
| Bare hand | Short | Sometimes missed | Works |
| Ski glove | Long | Sometimes missed | Works |
| Dripping water | None | Sometimes set off | Works |
| Dripping water and a bare hand | Short | Sometimes missed | Works |
| Dripping water and a bare hand | Long | Sometimes missed | Works |
| High-pressure car wash | | Works | Works |

## Paper

**도어 핸들 하이브리드 터치 센서 물·인체 구분 감지 알고리즘 개발**
(Development of Hybrid Touch Sensor Algorithm for Water/Human Body Differentiation in Automotive Door Handle Systems)

KSAE 2026 Autumn Conference, 26AKSAE_E063, pages 1442 to 1449, oral presentation. I am one of 14 authors. It won an [Outstanding Paper Award](https://ksae.org/bbs/?code=notice&mode=view&number=71839).

## Where the figures come from

The map of touches and water, the live view and the test results are Figures 11 to 13 of the paper (Copyright 2026 KSAE). The others are from my final internship presentation, and my mentor at Hyundai Motor approved them for my portfolio. I drew the diagram of the testbed for this page. The firmware, the plotting script and the recordings belong to Hyundai Motor, so they aren't here.
