"""Whether a command only carries the words it is given as text, for the entry guard (`area-guard.py`,
skip_texts): `git commit -m "..."`, `gh pr create --body "..."` and `echo "..."` hold a sentence, and a variable of
the guards' own spelled in it (`GUARD_X=1`) sets nothing. A program this module does not name carries nothing:
what it is handed may run, so its words are read as before.

Pure judgement of a command's words: it reads no file and asks no one.
"""

from __future__ import annotations

import re

import clone_git

#: Programs that print, search or measure the words they are given and run none of them.
PROSE_PROGRAMS = frozenset({"basename", "cat", "cut", "date", "dirname", "echo", "grep", "head", "printf", "tabs",
                            "tail", "tr", "wc"})
#: The subcommands of git that take a message or search for words: the reading ones that run no program they are
#: handed (`grep` and `ls-remote` do, `--open-files-in-pager` and `--upload-pack`), and the ones that write a
#: message into the history.
GIT_PROSE = clone_git.GIT_READS - {"grep", "ls-remote"} | {"commit", "commit-tree", "merge", "notes", "revert",
                                                        "stash", "tag"}
#: The options of git before its subcommand that leave the words after it as they were (`-c` does not: it sets a
#: key that may name a program, `alias.x=!...`), with how many words each takes.
GIT_OPTIONS_BEFORE = {"-C": 2, "--no-pager": 1, "-P": 1}
#: The groups of gh whose words are prose, titles, numbers and names (the others run a program of the operator's:
#: `alias`, `extension`, `config`, `codespace ssh`, or hand their words on to git: `repo clone`, and anything after a
#: `--`).
GH_PROSE = frozenset({"api", "gist", "issue", "label", "pr", "release", "run", "search", "workflow"})


def carries_text(words: list[str]) -> bool:
    """Whether the words of a command, from its program on, are handed to it as text to print, search or keep."""
    if not words or "/" in words[0]:
        return False
    program = words[0]
    if program == "git":
        return _git_subcommand(words) in GIT_PROSE
    if program == "gh":
        return words[1:2] != [] and words[1] in GH_PROSE and "--" not in words
    return program in PROSE_PROGRAMS


def _git_subcommand(words: list[str]) -> str | None:
    """The subcommand of a git command, or None where an option that is not of GIT_OPTIONS_BEFORE stands before it."""
    at = 1
    while at < len(words) and words[at] in GIT_OPTIONS_BEFORE:
        at += GIT_OPTIONS_BEFORE[words[at]]
    return words[at] if at < len(words) and not words[at].startswith("-") else None


#: Where a line may put a sentence that nothing will run: notes, and nowhere.
NOTE_TARGET = re.compile(r".*\.(?:md|txt)|/dev/null")
#: The options of Python that change nothing of what its code does, and `-`, which has it read its code from its input.
PYTHON_PLAIN_OPTIONS = frozenset({"-", "-B", "-E", "-I", "-S", "-q", "-s", "-u"})
#: The option of Python that hands it its code, alone or among other letters (`-uc`).
PYTHON_CODE_OPTION = re.compile(r"-[A-Za-z]*c")


def keeps_nothing(target: str) -> bool:
    """Whether a redirection's target keeps nothing the line can run later."""
    return NOTE_TARGET.fullmatch(target) is not None


def inline_python(words: list[str]) -> list[str] | None:
    """The code a Python command is given on its line (its `-c` strings), empty where it reads its code from its
    input (`python3 -`), or None where the words are not Python's that way: a file or a module it runs, and any
    option that changes what it does."""
    if not words or not re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", words[0]):
        return None
    code: list[str] = []
    rest = iter(words[1:])
    for word in rest:
        if PYTHON_CODE_OPTION.fullmatch(word):
            if (given := next(rest, None)) is None:
                return None
            code.append(given)
        elif word not in PYTHON_PLAIN_OPTIONS:
            return None
    return code
