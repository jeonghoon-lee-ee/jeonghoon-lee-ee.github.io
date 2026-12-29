# Two calculators

Electronics lab course, KAIST, spring 2025. Made with a partner. The reports are in Korean.

## From logic chips

This one has no program. Six buttons enter two binary numbers of up to three digits, and the chips work out OR or XOR. LEDs show both numbers and the answer.

A button's contacts bounce when it's pressed, and the circuit could count one press as several. Each button goes through a resistor, a capacitor and a Schmitt trigger, which smooth that out.

| Circuit | On the breadboard |
|---|---|
| ![The circuit, drawn by hand](logic-chips/circuit.jpg) | ![The finished calculator](logic-chips/board.jpg) |

The [lab report](logic-chips/report-korean.pdf) shows four calculations that came out right. The [prelab](logic-chips/prelab-korean.pdf) goes through each chip.

## On a microcontroller

This one runs C on an ATmega128A, an 8-bit microcontroller. The keypad has four rows and five columns. Pressing a key sets off an interrupt that says which row it's in. The program then tries the columns one at a time to find the key. It checks twice, 20 ms apart, because the contacts bounce here too.

| File | What it does |
|---|---|
| [main.c](microcontroller/main.c) | Sets up the keypad, finds the key and collects the calculation until "=" is pressed |
| [stack.c](microcontroller/stack.c) | Holds numbers and operators until their turn, so 7 + 3 × 12 comes out as 43 |
| [Lab report](microcontroller/report-korean.pdf) | How it works, step by step |
| [Prelab](microcontroller/prelab-korean.pdf) | Why it needs two stacks, and how the buttons are read |

The course provided the rest: the screen code, the code that works out the answer, the header files, and the outline of these two files.
