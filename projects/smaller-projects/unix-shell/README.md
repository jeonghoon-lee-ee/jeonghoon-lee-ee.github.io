# Unix shell

Programming course, KAIST, spring 2023. Written in C.

It starts programs, moves between folders and sets environment variables. `<` reads a program's input from a file, and `>` sends its output to one. Ctrl+C stops the program that's running but not the shell. Pressing Ctrl+\ twice within five seconds quits.

```
% echo hello world
hello world
% cd /tmp
% echo saved > note.txt
% cat < note.txt
saved
```

| File | What it does |
|---|---|
| [execution.c](execution.c) | Carries out `cd`, `setenv`, `unsetenv` and `exit`, and starts any other program in a new process |
| [execution.h](execution.h) | Its header |
| [ish.c](ish.c) | Reads commands from the keyboard. I added the signals and the start-up file, `~/.ishrc` |

The course provided the outline of `ish.c` and the code that splits a line into words and checks it. Those other files aren't here, so this won't compile on its own. The shell doesn't support pipes.
