"""Which file of code a command hands to the program that runs it.

The guard judges code written into a command (`python3 -c`, `bash -c`, a heredoc fed to an
interpreter): the files it writes, the places it reads, where it sends. A file handed to the same
program is that code one step away, so the file a command runs is found the same way for every reader
(`run_of`); otherwise writing the code into a file would be a way round every line the guard keeps:

- an interpreter given a file: `python3 fix.py`, `bash run.sh`, `node x.js`, `ruby`, `perl`, `php`
  (`-f` too), `osascript`, `deno run`, `bun [run]`, after the interpreter's own options;
- a file the shell reads into itself: `source env.sh`, `. env.sh`;
- a file run by its path (`./run.sh`, `scripts/run.sh`, `/abs/run.py`): its `#!` line names the
  program, and a text file with none is run by the shell, as the shell does with it;
- `uv run [options] fix.py`, and `uv run [options] python3 fix.py`;
- a file an interpreter that takes no file reads its code from on standard input: `bash < run.sh`,
  `cat run.sh | bash`, `python3 - < fix.py` (the caller says which files feed the command).

A file a program is told only to check the syntax of is not run (calls.syntax_only): `node --check x.js`.

What is not found: a module run by name (`python3 -m pkg`), a program found on PATH by its bare name,
a file named only as the command runs (`xargs bash`, `find -exec bash {} +`, a variable the line
does not set). Those run unread. A C shell, fish or another shell is read as Bash: close enough to find
the files it names and the commands it runs.
"""

from __future__ import annotations

import os
import re
import shlex

from calls import syntax_only, texts
from calls.languages import kind_row, language_of
from calls.line import Line, current
from programs import registry

#: What stands for standard input where an interpreter takes a file.
STDIN = "-"


def run_of(words: list[str], here: str, line: Line | None) -> tuple[str, str, list[str]] | None:
    """(kind, the file as written, the words after it) the command runs, or None. `line` is the command
    line being judged, which may write the `#!` line of a file it runs."""
    if not words:
        return None
    program, args = words[0], words[1:]
    name = os.path.basename(program)
    if name in ("source", "."):
        return ("shell", args[0], args[1:]) if args else None
    if name == "uv":
        return _uv_run(args, here, line)
    if name in ("deno", "bun") and args[:1] == ["run"]:
        args = args[1:]
    if (kind := language_of(program)) is not None:
        judged = current()
        command, line_folder = (None, here) if judged is None else (judged.command, judged.here)
        if syntax_only.runs_nothing(program, args, command, line_folder, os.environ):
            return None
        return _after_options(kind, args)
    if "/" in program:
        return _by_its_line(program, args, here, line)
    return None


def _after_options(kind: str, args: list[str]) -> tuple[str, str, list[str]] | None:
    """The file an interpreter of `kind` is handed after its own options (STDIN when it reads its
    code from standard input: no file, `-`, a shell's `-s`), or None when the code comes in a word of
    the command (`-c`, `-e`) or by a module's name (`-m`). The words after the file come with it."""
    # The options before the file that take the next word as their value, and the options that hand the code
    # some other way (so no file follows). `--` ends the options: the next word is the file.
    valued, given = (frozenset(kind_row(kind)[key]) for key in ("options_with_value", "code_given_options"))
    at = 0
    on_stdin = False                    # a shell's `-s` was given: every operand is an argument of the code
    while at < len(args):
        word = args[at]
        if on_stdin and word in ("--", STDIN):
            return kind, STDIN, args[at + 1:]
        if word == "--" or (kind == "php" and word == "-f"):
            return (kind, args[at + 1] if at + 1 < len(args) else STDIN, args[at + 2:])
        if word == STDIN:
            return kind, STDIN, args[at + 1:]
        option = word.split("=", 1)[0]
        if word in given or option in given:
            return None
        if kind == "shell" and re.fullmatch(r"[-+][A-Za-z]*c[A-Za-z]*", word):
            return None                 # `-c` among other letters (`-lc`): the code is a word
        if kind == "shell" and re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", word):
            on_stdin = True             # `-s`: the code comes on standard input, and more options may follow
            at += 1
            continue
        if word.startswith("-") or (kind == "shell" and word.startswith("+")):
            at += 2 if option in valued and word == option else 1
            continue
        return (kind, STDIN, args[at:]) if on_stdin else (kind, word, args[at + 1:])
    return kind, STDIN, []


def _uv_run(args: list[str], here: str, line: Line | None) -> tuple[str, str, list[str]] | None:
    """`uv run [options] <file or program> ...`: a `.py` file, or what the program after it runs."""
    if args[:1] != ["run"]:
        return None
    rest = args[1:]
    at = 0
    while at < len(rest) and rest[at].startswith("-"):
        if rest[at] == "--":
            at += 1
            break
        at += 2 if rest[at] in registry.words_of("uv", "runs_rest", "options_with_value") else 1
    rest = rest[at:]
    if not rest:
        return None
    if rest[0].endswith(".py") and language_of(rest[0]) is None:
        return "python", rest[0], rest[1:]
    return run_of(rest, here, line)


def _by_its_line(program: str, arguments: list[str], here: str,
                 line: Line | None) -> tuple[str, str, list[str]] | None:
    """A file run by its path: the program its `#!` line names (through `env`, `env -S`, `uv run`), or
    the shell for a file with no `#!` line (the shell runs such a file itself)."""
    first = texts.head(program, here, line)
    if first is None:
        return None
    if not first.startswith(b"#!"):
        return "shell", program, arguments
    try:
        words = shlex.split(first[2:].decode("utf-8", "replace"))
    except ValueError:
        return None
    while words and os.path.basename(words[0]) == "env":
        words = [w for w in words[1:] if w not in ("-S", "--split-string")]
        while words and (words[0].startswith("-") or "=" in words[0]):
            words = words[2:] if words[0] in registry.words_of("env", "runs_rest", "options_with_value") else words[1:]
    if words[:2] == ["uv", "run"]:
        return "python", program, arguments
    kind = language_of(words[0]) if words else None
    return (kind, program, arguments) if kind is not None else None
