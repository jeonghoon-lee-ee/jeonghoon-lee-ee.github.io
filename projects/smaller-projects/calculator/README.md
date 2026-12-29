# Calculator on an 8-bit microcontroller

Electronics lab course, KAIST, spring 2025. Made with a partner. C on an ATmega128A.

The keypad has four rows and five columns. Pressing a key sets off an interrupt that says which row it's in. The program then tries the columns one at a time to find the key. It checks twice, 20 ms apart, because the contacts bounce when a key is pressed.

| File | What it does |
|---|---|
| [main.c](main.c) | Sets up the keypad, finds the key and collects the calculation until "=" is pressed |
| [stack.c](stack.c) | Holds numbers and operators until their turn, so 7 + 3 × 12 comes out as 43 |

The course provided the rest: the screen code, the code that works out the answer, the header files, and the outline of these two files.

The [lab report](report-korean.pdf) explains how it works. It is in Korean.
