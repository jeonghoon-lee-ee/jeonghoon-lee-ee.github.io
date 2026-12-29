# A voltage regulator, from schematic to test bench

Chip design course, KAIST, team of two, September to December 2026. Cadence Virtuoso, Calibre, KiCad.

With a partner, I designed a voltage regulator and a temperature sensor in a 0.18 µm process, from schematic to finished layout, and a circuit board for testing them.

Once the layout was in the simulation, the regulator took more than twice as long to start: 4.3 µs instead of 1.9 µs. The cause was the wiring. The metal feeding the big output transistor had about as much resistance as the transistor itself, and its gate had picked up 0.84 pF of extra capacitance.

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

## Temperature sensor

The sensor is a ring oscillator that slows down as it warms up. Between 30 and 80 °C it lost 0.138 MHz per degree, against 0.136 in simulation.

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

They are in English and Korean.

| Report | What it covers |
|---|---|
| [Lab 5](reports/lab-05-regulator-design.pdf) | Designing the regulator and simulating it |
| [Lab 9](reports/lab-09-board-schematic.pdf) | Drawing the test board's schematic |
| [Lab 10](reports/lab-10-board-layout.pdf) | Laying out the test board |
| [Lab 11](reports/lab-11-sensor-measurement.pdf) | Measuring the temperature sensor |
| [Lab 12](reports/lab-12-regulator-measurement.pdf) | Measuring the regulator |
