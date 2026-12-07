"""Read a Bash command line into mvdan/sh's syntax tree by running `shfmt --to-json` (the read side of
the tree reader; shell_tree.py turns the tree into steps).

`read_tree` returns the tree, or a refusal that says why there is none -- shfmt is not installed, it ran
out of time, or it could not read the line -- so that a caller can refuse a call it could not read
(fail closed) and say which of the three stopped it. scripts/_internal/tree_parallel.py calls it; no
hook does yet.

    python3 _common/shfmt_tree.py <command line>

prints one JSON line per step of the line, or one line with the refusal (exit 1). The tests read it.
"""

from __future__ import annotations

import enum
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell_tree import ShellTree, TreeStep  # noqa: E402

#: The dialect the tree is read in: the shell the agent's Bash tool runs is bash.
DIALECT = "bash"
#: How long one reading may take before it counts as no reading. Measured on 800 real commands: median
#: 5.3 ms, the slowest 29 ms on a loaded machine; 0.8 s leaves 27 times that.
TIMEOUT_SECONDS = 0.8


class TreeRefusalReason(enum.Enum):
    """Why a line has no tree: each is a different thing for a caller to say."""

    MISSING = "missing"      # shfmt is not installed
    TIMEOUT = "timeout"      # shfmt did not answer in TIMEOUT_SECONDS
    SYNTAX = "syntax"        # shfmt could not read the line (not bash: a syntax error, a zsh form)


class TreeRefusal(NamedTuple):
    """No tree for a line: the reason, and shfmt's own message when it gave one."""

    reason: TreeRefusalReason
    message: str


def read_tree(line: str) -> ShellTree | TreeRefusal:
    """The syntax tree of `line` in the bash dialect, or why there is none."""
    program = shutil.which("shfmt")
    if program is None:
        return TreeRefusal(TreeRefusalReason.MISSING, "shfmt is not installed")
    source = line.encode("utf-8")
    try:
        done = subprocess.run([program, "--to-json", "-ln", DIALECT], input=source, capture_output=True,
                              timeout=TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return TreeRefusal(TreeRefusalReason.TIMEOUT, f"shfmt took longer than {TIMEOUT_SECONDS} s")
    if done.returncode != 0:
        return TreeRefusal(TreeRefusalReason.SYNTAX, done.stderr.decode("utf-8", "replace").strip())
    return ShellTree(json.loads(done.stdout), source)


def shfmt_version() -> str | None:
    """The version shfmt reports, or None when it is not installed."""
    program = shutil.which("shfmt")
    if program is None:
        return None
    done = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                          check=False)
    return done.stdout.strip() or None


def step_fields(step: TreeStep) -> dict:
    """A step as JSON: its words with their two marks, and the fields of the step."""
    return {"words": list(step.words), "expands": [word.expands for word in step.words],
            "globs": [word.globs for word in step.words], "redirects": [list(pair) for pair in step.redirects],
            "here": step.here, "ended_by": step.ended_by, "depth": step.depth,
            "in_substitution": step.in_substitution,
            "heredocs": [{"body": heredoc.body, "quoted": heredoc.quoted,
                          "holder": list(heredoc.holder) if heredoc.holder is not None else None}
                         for heredoc in step.heredocs]}


if __name__ == "__main__":
    reading = read_tree(sys.argv[1])
    if isinstance(reading, TreeRefusal):
        print(json.dumps({"refused": reading.reason.value, "message": reading.message}, ensure_ascii=False))
        sys.exit(1)
    for tree_step in reading.steps():
        print(json.dumps(step_fields(tree_step), ensure_ascii=False))
