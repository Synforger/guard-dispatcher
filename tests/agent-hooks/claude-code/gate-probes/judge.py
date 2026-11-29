"""Judges a file of command forms by the entry guard's hook, in one process: called by
tests/agent-hooks/claude-code/gate-probes.bats.

    judge.py <area-guard.py> <forms file> <work folder> [--literal]

A line of the forms file is `hold <command>` or `pass <command>`; `#` and empty lines are comments.
In a command `\\n` is a newline (with --literal it stays the two characters) and `@REAL@` is HOME.
Each command goes to the hook's main() as the PreToolUse event of a Bash call; nothing is run.
`hold` means any refusal of the hook, `pass` means it says nothing. Prints each form judged
otherwise than its line says, then a count; exits 1 when there is such a form."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

EXPECTATIONS = ("hold", "pass")
HOME_MARK = "@REAL@"
SESSION = "gate-probes"


def load_hook(path: Path) -> ModuleType:
    """The hook as a module; its file name has a `-`, so it is loaded from its path."""
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("area_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def refusal(hook: ModuleType, command: str, cwd: str) -> str | None:
    """Why the hook refuses this Bash call, or None when it lets the call run."""
    event = {"session_id": SESSION, "tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd,
             "hook_event_name": "PreToolUse", "transcript_path": None}
    said = io.StringIO()
    stdin, argv = sys.stdin, sys.argv
    sys.stdin, sys.argv = io.StringIO(json.dumps(event)), [hook.__file__]
    try:
        with contextlib.redirect_stdout(said):
            status = hook.main()
    finally:
        sys.stdin, sys.argv = stdin, argv
    if status != 0:
        raise RuntimeError(f"the hook ended with {status}")
    if not said.getvalue():
        return None
    answer = json.loads(said.getvalue())["hookSpecificOutput"]
    if answer["permissionDecision"] != "deny":
        raise RuntimeError(f"the hook answered {answer['permissionDecision']}")
    return answer["permissionDecisionReason"]


def forms(path: Path, literal: bool) -> list[tuple[int, str, str]]:
    """The (line number, expectation, command) of each form in the file."""
    found = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        expected, _, command = line.partition(" ")
        if expected not in EXPECTATIONS or not command:
            raise ValueError(f"{path.name}:{number}: not `hold <command>` or `pass <command>`")
        command = command if literal else command.replace("\\n", "\n")
        found.append((number, expected, command.replace(HOME_MARK, str(Path.home()))))
    return found


def main(argv: list[str]) -> int:
    literal = argv[3:] == ["--literal"]
    if len(argv) != 3 + literal:
        sys.stderr.write(__doc__ or "")
        return 2
    hook, path, cwd = load_hook(Path(argv[0])), Path(argv[1]), argv[2]
    judged = forms(path, literal)
    differing = 0
    for number, expected, command in judged:
        why = refusal(hook, command, cwd)
        got = "pass" if why is None else "hold"
        if got != expected:
            differing += 1
            print(f"{path.name}:{number}: {got}, expected {expected}: {command!r}" + (f"\n    {why}" if why else ""))
    print(f"{len(judged)} forms, {differing} judged otherwise")
    return 1 if differing or not judged else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
