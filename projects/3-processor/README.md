# A RISC-V processor with a cache

Computer architecture course, KAIST, March to June 2026. Verilog, ModelSim.

I built a RISC-V processor in Verilog, first as a simple version and then pipelined. Every trip to main memory took eight cycles, so I added a small cache. It had the right data ready 87% of the time, and a sorting program ran in less than half the cycles.

## Design

- Five-stage pipeline for the RV32I instruction set. Results are passed straight to the next instructions that need them.
- Branch prediction with 64 entries and 2-bit counters. A wrong guess costs two cycles.
- Cache with 8 lines of 16 bytes. Each address can go in only one line, and every store also goes to main memory.

![What each pipeline stage does, and the bits passed between stages](figures/pipeline-stages.png)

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

## Verilog

| Version | Instruction test | Loop | Sort |
|---|---|---|---|
| [1. One cycle for each instruction](verilog/1-single-cycle) | 27 | 73 | 9,408 |
| [2. Several cycles for each instruction](verilog/2-multi-cycle) | 111 | 310 | 41,478 |
| [3. Pipeline](verilog/3-pipeline) | 33 | 99 | 13,428 |
| [4. Pipeline with the cache](verilog/4-pipeline-with-cache) | 50 | 222 | 27,587 |

The numbers are clock cycles. Versions 1 to 3 use a memory that answers at once. Version 4 uses the slow one, where every trip takes eight cycles. Version 1 needs the fewest cycles, but each of them has to be long enough for a whole instruction.

In each folder, `RISCV_TOP.v` is the processor and `riscv_control.v` [decodes the instructions](figures/control-signals.png). Version 2 steps through [five states](figures/multi-cycle-states.png). The course set the processor's inputs and outputs, and provided the memory models, the register file and the test programs. Those files aren't here, and neither is the version without the cache, which I only used for comparison.

## Lab reports

| Report | What it covers |
|---|---|
| [Lab 1](reports/lab-1-alu.pdf) | Warm-up: a 16-bit [arithmetic unit](warm-up/alu.v) with 16 operations |
| [Lab 2](reports/lab-2-vending-machine.pdf) | Warm-up: a [vending machine](warm-up/vending_machine.v) that moves between three states |
| [Lab 3](reports/lab-3-single-cycle.pdf) | Version 1, one cycle for each instruction |
| [Lab 4](reports/lab-4-multi-cycle.pdf) | Version 2, several cycles for each instruction |
| [Lab 5](reports/lab-5-pipeline.pdf) | Version 3, with forwarding and branch prediction |
| [Lab 6](reports/lab-6-cache.pdf) | Version 4, with hit rates and waveforms |

The course provided the outline of the vending machine: its inputs and outputs, its prices and most of its variables. I wrote the three states and the outputs.
