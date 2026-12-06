"""Which language of code a program runs: the program table's entry for a kind of code, and the kind a
program's name stands for. Asked by calls.program_runs (which file a program runs), calls.texts (what a
shell is fed) and the readers of area-guard.py and outgoing.py that tell an interpreter from a shell.
"""

from __future__ import annotations

import functools
import os
import re

from programs import registry

SHELL = re.compile(r"(?:ba|z|da|k|c|tc|fi|mk|ok|yash|ash|pdk)?sh")
PYTHON = re.compile(r"python(?:\d+(?:\.\d+)*t?)?")


@functools.cache
def kind_row(kind: str) -> dict:
    """The program table's entry for a kind of code (`python`, `node`, `shell`, ...): the options of its
    interpreter before the file, those that hand it code another way, and the name the readers know it by."""
    return dict(registry.find("code_file", kind=kind))


def language_of(program: str) -> str | None:
    """The kind of code a program runs (a `kind` of the program table's `code_file`), from its name or path, or None."""
    name = os.path.basename(program)
    if PYTHON.fullmatch(name):
        return "python"
    if SHELL.fullmatch(name):
        return "shell"
    if name in ("node", "deno", "bun"):
        return "node"
    return name if name in ("ruby", "perl", "php", "osascript") else None
