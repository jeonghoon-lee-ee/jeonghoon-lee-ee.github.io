# Telling rain from a hand on a car door

Internship at Hyundai Motor, Namyang R&D Center, September 2025 to February 2026. C, Python, Simulink.

Some car doors unlock when you touch the handle, and to a sensor, running water can look like a hand. The handle I worked on had two sensors, judged by three limits that had been set by trial and error.

I wrote a Python tool that plots both sensors live, recorded bare hands, gloves and water, and ran clustering on the data. One straight line could do the job of all three limits. I then moved the algorithm from Simulink into C firmware.

## How it decides

The handle has a capacitive sensor and an inductive one. Water and a hand look alike to the first, but not to the second. The new logic boosts the inductive reading, subtracts the capacitive one, and compares the result with a single limit.

![Readings from both sensors, with one line between touches and water](figures/touch-or-water.png)

Each point is one reading, with the capacitive sensor across and the inductive sensor up. Above the dashed line counts as a touch.

![The live view of both sensors](figures/live-view.png)

The live view shows both sensors over time, with the touch decision at the bottom. On the right, the blue line is the limit. The red dashed lines are a small margin that keeps the decision from flickering.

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

The two pictures and the test results above are Figures 11 to 13 of the paper (Copyright 2026 KSAE). The firmware, the Python tool and the recordings belong to Hyundai Motor and aren't in the paper, so they aren't here.
