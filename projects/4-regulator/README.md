# A voltage regulator, from schematic to test bench

Chip design course, KAIST, team of two, September to December 2026. Cadence Virtuoso, Calibre, KiCad.

With a partner, I designed a voltage regulator and a temperature sensor in a 0.18 µm process, from schematic to finished layout, and a circuit board for testing them.

Once the layout was in the simulation, the regulator took more than twice as long to follow a step in its reference voltage: 4.3 µs instead of 1.9 µs. The cause was the wiring. The metal feeding the big output transistor had about as much resistance as the transistor itself, and its gate had picked up 0.84 pF of extra capacitance.

On the bench, a chip with the same circuit read 40 to 50 mV low on the oscilloscope. That is about the scope's own error, so I checked with a multimeter. It read 1.500 V, within 1.3 mV of the simulation.

![The bench, with the multimeter reading 1.500 V](figures/bench-1500mV.jpg)

## Voltage regulator

| | Simulation | Bench |
|---|---|---|
| Output with a 1.8 V supply | 1.5013 V | 1.500 V |
| Lowest supply that still gives 1.5 V | about 1.56 V | about 1.6 V, in steps of 0.2 V |
| Change in output for each volt of supply | 0.51 mV | 1.25 mV, from a single 1 mV step on the meter |

![Output voltage against supply voltage](figures/output-vs-supply.png)

With a 5 mA load, 78.5% of the input power reached the load. At 0.2 mA it was 41.6%, because the regulator's own current takes a bigger share.

![Efficiency against load current](figures/efficiency-vs-load.png)

Before the layout, we sized the amplifier's transistors so that the feedback loop stays stable. In simulation it had 55 dB of gain and 61° of phase margin.

| Loop gain and phase | Output against supply | Response to a step in the reference |
|---|---|---|
| ![Loop gain](figures/simulation-loop-gain.png) | ![Supply sweep](figures/simulation-supply-sweep.png) | ![Reference step](figures/simulation-reference-step.png) |

## Layout

| Regulator | Whole chip |
|---|---|
| ![The regulator's layout, blurred](figures/layout-regulator.png) | ![The whole chip](figures/layout-whole-chip.png) |

The ten large blocks are the regulator's output transistor, and the amplifier that controls it is on their left. On the chip, the regulator sits in the top left corner and the sensor in the top right. The course provided the ring of contact pads.

A layout adds resistance and capacitance that the schematic doesn't have, so we simulated both circuits again with them. The sensor slowed down too, from about 19 ns to 21 ns for each cycle.

| Regulator, after a step in its reference | Temperature sensor |
|---|---|
| ![The output takes 1.9 µs before layout and 4.3 µs after](figures/step-before-and-after-layout.png) | ![The sensor's output before and after layout](figures/sensor-before-and-after-layout.png) |

In the plots, "presim" is before the layout and "postsim" is after.

## Temperature sensor

The sensor is a ring oscillator that slows down as it warms up. Between 30 and 80 °C it lost 0.138 MHz per degree, against 0.136 in simulation. The [simulated curve](figures/simulation-sensor-vs-temperature.png) covers -40 to 125 °C.

![Frequency from 30 to 80 °C](figures/sensor-30-to-80C.png)

Between -20 and 20 °C the slope came out about 1.6 times steeper than simulated. I measured the surface of the board while it warmed up after cold spray, so the chip inside was probably colder than the reading.

Noise on the supply moves the frequency too. With a 100 kHz ripple on it, the edges of the output spread over 7.2 ns. A 100 µF capacitor cut that to 0.6 ns.

| Ripple on the supply | The same ripple, with a capacitor |
|---|---|
| ![Edges spread over 7.2 ns](figures/supply-ripple.jpg) | ![Edges within 0.6 ns](figures/supply-ripple-with-capacitor.jpg) |

## Test board

My partner and I also designed a board for testing the chip, in KiCad. Each of the four supplies comes in on its own connector, with three 1 µF capacitors. That keeps the oscillator's noise away from the regulator, and lets the current of each part be measured on its own. A potentiometer acts as the load.

![The finished board, drawn by KiCad](figures/board.png)

The [routing](figures/board-routing.png) and the [schematic](figures/board-schematic.png) are here too, and the schematic is also in [KiCad files](board).

## Files

| File | What was measured |
|---|---|
| [regulator-output-vs-supply.csv](measurements/regulator-output-vs-supply.csv) | Output from 0 to 2.4 V of supply, on a multimeter |
| [regulator-output-vs-load.csv](measurements/regulator-output-vs-load.csv) | Output from 0.2 to 5 mA of load, on an oscilloscope that reads in 10 mV steps |
| [regulator-efficiency.csv](measurements/regulator-efficiency.csv) | Voltage and current in and out. The oscilloscope reads about 30 mV low here |
| [sensor-frequency-vs-temperature.csv](measurements/sensor-frequency-vs-temperature.csv) | Frequency from -20 to 80 °C, in two runs |
| [sensor-frequency-vs-supply.csv](measurements/sensor-frequency-vs-supply.csv) | Frequency from 1.5 to 2.2 V of supply |

The other plots and photos are in `figures/`. The chip's own design files aren't here, because they were drawn with the chip maker's design kit.

## Lab reports

My partner and I wrote the reports together, and I wrote the prelabs on my own. They are in English and Korean.

| Lab | Files | What it covers |
|---|---|---|
| 1 | [Report](reports/lab-01-inverter.pdf) | Sizing an inverter for balance and speed |
| 2 | [Report](reports/lab-02-ring-oscillator.pdf), [prelab](reports/prelabs/prelab-02.pdf) | Building the ring oscillator and simulating it from -40 to 125 °C |
| 3 | [Report](reports/lab-03-inverter-layout.pdf), [prelab](reports/prelabs/prelab-03.pdf) | Drawing an inverter's layout and checking it |
| 4 | [Report](reports/lab-04-amplifier.pdf), [prelab](reports/prelabs/prelab-04.pdf) | Designing an amplifier with 38.9 dB of gain |
| 5 | [Report](reports/lab-05-regulator-design.pdf), [prelab](reports/prelabs/prelab-05.pdf) | Designing the regulator and simulating it |
| 6 | [Report](reports/lab-06-layout.pdf), [prelab](reports/prelabs/prelab-06.pdf) | Drawing the layout of the regulator and the sensor |
| 7 | [Report](reports/lab-07-layout-simulation.pdf), [prelab](reports/prelabs/prelab-07.pdf) | Simulating both again with the layout included |
| 8 | [Report](reports/lab-08-whole-chip.pdf), [prelab](reports/prelabs/prelab-08.pdf) | Putting the whole chip together and exporting it |
| 9 | [Report](reports/lab-09-board-schematic.pdf), [prelab](reports/prelabs/prelab-09.pdf) | Drawing the test board's schematic |
| 10 | [Report](reports/lab-10-board-layout.pdf), [prelab](reports/prelabs/prelab-10.pdf) | Laying out the test board |
| 11 | [Report](reports/lab-11-sensor-measurement.pdf), [prelab](reports/prelabs/prelab-11.pdf) | Measuring the temperature sensor |
| 12 | [Report](reports/lab-12-regulator-measurement.pdf), [prelab](reports/prelabs/prelab-12.pdf) | Measuring the regulator |

In Labs 3 and 6 to 8, I blurred the layout and covered the lists of design rules, because the chip maker's design kit isn't public.

Some headers in Labs 5 to 8 say January 2026. That date came with the course's template. We did the work from September to December 2026.
