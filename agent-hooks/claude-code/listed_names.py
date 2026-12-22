"""Whether a command line only lists names: `ls` without -R, its names piped to a program that takes no file.

area-guard.py asks it (`record_areas`) of a call that names conversation records: `ls -l <folder>/*.jsonl` writes
out the names of the records and opens none, as the README says of a listing (`Glob`, `ls`). The line is judged
from its text and its split steps, with nothing read from a disk.

A line is a listing of names when every command in it is an `ls` without -R, a `cd` to one folder, or, after a pipe
that carries names, a program that passes on, counts or cuts the lines it is handed and is given no file of its own
(`awk '{print $5}'`, `sort`, `head -3`, `tail -1`, `wc -l`, `cut -d/ -f9`). Anything else (`xargs`, `while read`,
`cat $(ls …)`, a redirection, a program given a file, an `awk` that can run or open something) is not one.
"""

from __future__ import annotations

import re

#: What ends a command and goes on to the next, or ends the line: no group, loop, background job or other pipe.
GOES_ON = frozenset({"&&", "||", ";", ""})
#: What takes the text into the line or puts it into a file or a command: after the `/dev/null` redirections are
#: taken out. `$5` in an `awk` program is no substitution; `$(` is.
TAKES_OUT = ("<", ">", "$(", "`", "${", "<<")
#: The options with a value of their own, and those that make the program read or write a file, per program that
#: only passes on, counts or cuts the lines it is piped.
SINKS: dict[str, tuple[frozenset[str], tuple[str, ...]]] = {
    "head": (frozenset({"-n", "-c", "--lines", "--bytes"}), ()),
    "tail": (frozenset({"-n", "-c", "--lines", "--bytes"}), ()),
    "wc": (frozenset(), ("--files0-from",)),
    "cut": (frozenset({"-d", "-f", "-c", "-b", "--delimiter", "--fields", "--characters", "--bytes"}), ()),
    "sort": (frozenset({"-k", "-t", "-S", "-T", "--key", "--field-separator", "--buffer-size",
                        "--temporary-directory"}),
             ("-o", "--output", "--files0-from", "--compress-program", "--random-source")),
}
AWKS = frozenset({"awk", "gawk", "mawk", "nawk"})
AWK_VALUED = frozenset({"-F", "-v"})
#: What an `awk` program holds to run a command, open a file or write to one (`ARGV` and `ARGC` set the files it
#: reads: any word of them tips it over, even a read).
AWK_REACHES_OUT = re.compile(r"system|getline|close\s*\(|ENVIRON|ARGV|ARGC|@(?:include|load)|[>|]")


def only_lists_names(text: str, steps: list[tuple]) -> bool:
    """Whether the line (`text`, its `/dev/null` redirections taken out, and its `steps` as split_steps gives
    them) only lists names, and lists some."""
    if any(mark in text for mark in TAKES_OUT):
        return False
    listed = fed = False                    # an `ls` stands in it; the command before it pipes names to this one
    for words, _, _, ended_by in steps:
        if ended_by not in GOES_ON | {"|"}:
            return False
        if not words:
            if ended_by == "|":
                return False
            continue
        name = words[0]
        if "/" in name:         # a script by a path (`./ls`, `/tmp/x/sort`) is no `ls`; nor is `/bin/ls` told from it
            return False
        if name == "ls" and _lists(words[1:]):
            listed = produces = True
        elif name == "cd" and not fed and len(words) == 2 and not words[1].startswith("-"):
            produces = False
        elif fed and _passes(name, words[1:]):
            produces = True
        else:
            return False
        if ended_by == "|" and not produces:
            return False
        fed = ended_by == "|"
    return listed and not fed


def _lists(args: list[str]) -> bool:
    """Whether `ls` with these arguments lists names only: it goes into no folder it lists (-R)."""
    for word in args:
        if word == "--":
            break
        if word.startswith("--"):
            if len(word) > 2 and "--recursive".startswith(word.split("=", 1)[0]):
                return False
        elif word.startswith("-") and "R" in word[1:]:
            return False
    return True


def _passes(name: str, args: list[str]) -> bool:
    """Whether the program, piped names, only passes on, counts or cuts them: it takes no file, writes none and
    reads none."""
    if name in AWKS:
        return _awk_passes(args)
    if name not in SINKS:
        return False
    valued, forbidden = SINKS[name]
    return not any(_gives(word, option) for word in args for option in forbidden) and not _operands(args, valued)


def _operands(args: list[str], valued: frozenset[str]) -> list[str]:
    """The words that are no option and no option's value (`--` ends the options)."""
    found, skip = [], False
    for at, word in enumerate(args):
        if skip:
            skip = False
        elif word == "--":
            return found + args[at + 1:]
        elif not word.startswith("-") or word == "-":
            found.append(word)
        elif word in valued:
            skip = True
    return found


def _gives(word: str, option: str) -> bool:
    """Whether a word gives an option: a long one, spelled out or cut short, or a letter in a bundle."""
    if option.startswith("--"):
        head = word.split("=", 1)[0]
        return len(head) > 2 and head.startswith("--") and option.startswith(head)
    return word.startswith("-") and not word.startswith("--") and option[1] in word[1:]


def _awk_passes(args: list[str]) -> bool:
    """Whether an `awk` is given one program of its own that reaches out to nothing, and no file: its options are
    only `-F` and `-v`."""
    program: list[str] = []
    skip = False
    for at, word in enumerate(args):
        if skip:
            skip = False
        elif word == "--":
            program += args[at + 1:]
            break
        elif word in AWK_VALUED:
            skip = True
        elif word.startswith("-") and word != "-":
            if word[:2] not in AWK_VALUED:
                return False
        else:
            program.append(word)
    return len(program) == 1 and not AWK_REACHES_OUT.search(program[0])
