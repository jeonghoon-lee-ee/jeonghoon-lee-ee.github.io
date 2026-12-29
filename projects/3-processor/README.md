# A RISC-V processor with a cache

Computer architecture course, KAIST, March to June 2026. Verilog, ModelSim.

I built a RISC-V processor in Verilog, first as a simple version and then pipelined. Every trip to main memory took eight cycles, so I added a small cache. It had the right data ready 87% of the time, and a sorting program ran in less than half the cycles.

## Design

- Five-stage pipeline for the RV32I instruction set. Results are passed straight to the next instructions that need them.
- Branch prediction with 64 entries and 2-bit counters. A wrong guess costs two cycles.
- Cache with 8 lines of 16 bytes. Each address can go in only one line, and every store also goes to main memory.

![How the cache splits an address and finds a word](figures/cache-structure.png)

![The states of the cache controller](figures/cache-states.png)

## Results

| Program | Checks passed | Cycles without the cache | Cycles with the cache | Cache hits |
|---|---|---|---|---|
| Instruction test | 26 of 26 | 57 | 50 | 1 of 2 |
| Loop | 17 of 17 | 467 | 222 | 31 of 34 |
| Sort | 40 of 40 | 66,388 | 27,587 | 4,946 of 5,713 |

Without the cache, a store takes 16 cycles. The processor has to read a 16-byte block, change one word in it and write it back.

[results/cache-results.csv](results/cache-results.csv) splits the hits and misses into reads and writes.

## Waveforms

I debugged it by reading waveforms. One bug was a cache controller that skipped a flag. Another was a pipeline register with its bits in the wrong place.

| Case | What the controller does |
|---|---|
| [Read hit](figures/waveform-read-hit.png) | Answers from the cache in the same cycle |
| [Read miss](figures/waveform-read-miss.png) | Reads the line from memory, then updates the cache |
| [Write hit](figures/waveform-write-hit.png) | Updates the cache and writes the line to memory |
| [Write miss](figures/waveform-write-miss.png) | Reads the line from memory, updates it, then writes it back |

The Verilog isn't here, because later classes get the same assignment.
