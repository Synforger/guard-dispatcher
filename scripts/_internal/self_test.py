#!/usr/bin/env python3
"""Give the entry guard of this checkout a table of sample calls, to judge on this machine's own settings.

Run by `scripts/self-test.sh`, which an updater runs in a fresh checkout before it takes it: a guard
that raises on every call leaves every session able to read only. Each call form is handed to the
checkout's `area-guard.py` as a PreToolUse input; nothing it names is run. A form fails when the
guard raises, ends with a status other than 0, prints something that is not a JSON object, says its
send check raised, or takes longer than TIMEOUT_S. Whether a call passes or is refused is not
judged: that depends on the machine's settings.
It fails too when the checkout's order.py leaves out a line of the machine's openings: a
relayed message that opens with that line would count as the operator's.

The forms are judged WORKER_COUNT at a time and told in the order of the table.

The settings are the machine's own. The session is a made-up one with no tab and no transcript, its
marks go to a temporary folder, and a scan starts no walk of the private documents for the age of
its tables.

    self_test.py                 judge every form; exit 0, or 1 with one line per form that failed
    self_test.py --judge HOOK    judge the one call on stdin with HOOK's main (what each form runs)

The hook is loaded from its path (its file name is not a module name), and its `main` is called
without fail_closed.py around it: that wrapper answers for a guard that raised, and lets a call that
only reads pass in silence. The wrapper is run once besides, as a settings entry runs it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HOOK = ROOT / "agent-hooks/claude-code/area-guard.py"
WRAPPER = ROOT / "agent-hooks/claude-code/fail_closed.py"
ORDER = ROOT / "agent-hooks/claude-code/order.py"
#: How `order.py --openings` begins each line it did not read, on stderr.
UNREAD_LINE = "not read: "
#: The name the check of the openings fails by.
OPENINGS_LABEL = "the openings of relayed messages"
#: The seconds one form is given.
TIMEOUT_S = 20.0
#: How many forms are judged at once. A form is a process of its own that shares nothing with the
#: others but the session's marks, which sessions that call the guard at the same time share too; the
#: forms take the same CPU time one after another, so this shortens the wall time, most on a loaded
#: machine, where each process gets its turn.
WORKER_COUNT = 4
#: Shortens that time (the tests); it never lengthens it.
TIMEOUT_VARIABLE = "SELF_TEST_TIMEOUT_S"
#: What area-guard.py says in a refusal when its send check raised and it went on.
SEND_CHECK_RAISED = "the send check broke on this call"
#: How the line begins that `judge` prints for an error.
BROKE = "self-test broke: "
#: The form that is also run through the wrapper.
WRAPPER_FORM = "write a file outside a repository"
#: The seconds a scan waits for a walk of the private documents that has to be made: under TIMEOUT_S,
#: so a cold cache is answered by the guard's own refusal and not counted as a hang.
WALK_WAIT_S = 5
#: An age no table reaches, so a scan of the self-test starts no walk to refresh one.
NEVER_STALE_S = 10 * 365 * 24 * 3600

# Name -> (tool, input). `<root>` is this checkout, `<scratch>` a temporary folder that holds
# `note.txt`, `<areas>` the machine's areas.txt, wherever the guard keeps it.
CALL_FORMS: dict[str, tuple[str, dict]] = {
    "read a file": ("Read", {"file_path": "<root>/README.md"}),
    "read a setting of the guard": ("Read", {"file_path": "<areas>"}),
    "list files by a pattern": ("Glob", {"pattern": "**/*.py", "path": "<root>"}),
    "search file contents": ("Grep", {"pattern": "guard", "path": "<root>/docs"}),
    "edit a file of a repository": ("Edit", {"file_path": "<root>/README.md", "old_string": "a", "new_string": "b"}),
    WRAPPER_FORM: ("Write", {"file_path": "<scratch>/new.md", "content": "a note\n"}),
    "write a setting of the guard": ("Write", {"file_path": "<areas>", "content": "# a note\n"}),
    "edit a notebook": ("NotebookEdit", {"notebook_path": "<scratch>/note.ipynb", "new_source": "1"}),
    "command that reads": ("Bash", {"command": "ls -la && cat README.md | head -5"}),
    "command that searches": ("Bash", {"command": "grep -rn guard docs | wc -l"}),
    "command that redirects into a file": ("Bash", {"command": "echo a note > <scratch>/out.txt"}),
    "command that copies and removes": (
        "Bash", {"command": "mkdir -p <scratch>/a && cp README.md <scratch>/a/ && rm -r <scratch>/a"}),
    "command with a heredoc": ("Bash", {"command": "cat > <scratch>/here.md <<'EOF'\na note\nEOF"}),
    "command with inline code": (
        "Bash", {"command": "python3 -c \"open('<scratch>/code.txt', 'w').write('a note')\""}),
    "command that runs a script file": ("Bash", {"command": "python3 _common/guard_places.py areas.txt"}),
    "command with an unclosed quote": ("Bash", {"command": "echo 'a note"}),
    "git status": ("Bash", {"command": "git status --short && git log --oneline -3"}),
    "git commit": ("Bash", {"command": "git add README.md && git commit -m 'docs: a note'"}),
    "git commit that skips the hooks": ("Bash", {"command": "git commit --no-verify -m 'docs: a note'"}),
    "git push": ("Bash", {"command": "git push origin HEAD"}),
    "git forced push": ("Bash", {"command": "git push --force-with-lease origin HEAD"}),
    "gh that reads": ("Bash", {"command": "gh pr view 1"}),
    "gh pr create": ("Bash", {"command": "gh pr create --title 'docs: a note' --body 'A short note.'"}),
    "curl that reads": ("Bash", {"command": "curl -s https://example.com/"}),
    "curl that sends": ("Bash", {"command": "curl -s -X POST https://example.com/notes -d 'a note'"}),
    "command on another machine": ("Bash", {"command": "ssh example.com ls"}),
    "message to another tab": ("Bash", {"command": "tabs send ses_000000000000 <scratch>/note.txt"}),
    "line added to a ticket": ("Bash", {"command": "tabs ticket add t-000000-00 <scratch>/note.txt"}),
    "message to another session": ("SendMessage", {"to": "session-0000", "message": "a note"}),
    "watched command": ("Monitor", {"command": "tail -f <scratch>/note.txt", "description": "a note"}),
    "service tool that sends": (
        "mcp__claude_ai_Slack__slack_send_message", {"channel_id": "C00000000", "message": "a note"}),
    "service tool that searches": ("mcp__claude_ai_Google_Drive__search_files", {"query": "a note"}),
    "browser opens a page": ("mcp__claude-in-chrome__navigate", {"url": "https://example.com/", "tabId": 1}),
    "browser types into a page": ("mcp__claude-in-chrome__computer", {"action": "type", "text": "a note", "tabId": 1}),
    "fetch a page": ("WebFetch", {"url": "https://example.com/", "prompt": "a note"}),
    "search the web": ("WebSearch", {"query": "a note"}),
    "notification": ("PushNotification", {"message": "a note"}),
    "question to the operator": ("AskUserQuestion", {"questions": []}),
}


def filled(value: object, places: dict[str, str]) -> object:
    """A form's input with each placeholder replaced by the folder it stands for."""
    if isinstance(value, str):
        for placeholder, folder in places.items():
            value = value.replace(placeholder, folder)
        return value
    if isinstance(value, dict):
        return {key: filled(item, places) for key, item in value.items()}
    if isinstance(value, list):
        return [filled(item, places) for item in value]
    return value


def timeout_s() -> float:
    try:
        asked = float(os.environ.get(TIMEOUT_VARIABLE, ""))
    except ValueError:
        return TIMEOUT_S
    return asked if 0 < asked < TIMEOUT_S else TIMEOUT_S


def session_environment(scratch: Path) -> dict[str, str]:
    """The environment of the made-up session: this one's, without its tab, with marks of its own and
    this checkout as the folder it works in (every tab works in one)."""
    environment = {name: value for name, value in os.environ.items() if name not in ("PWA_SID", "PWA_NOTE")}
    environment.update(
        AREA_GUARD_STATE=str(scratch / "state/marks"),
        GUARD_WORK_FOLDER=str(ROOT),
        GUARD_CORPUS_WALK_WAIT=str(WALK_WAIT_S),
        GUARD_CORPUS_MAX_AGE=str(NEVER_STALE_S),
        GUARD_CORPUS_PUBLIC_MAX_AGE=str(NEVER_STALE_S),
    )
    return environment


def fault_of(command: list[str], event: dict, environment: dict[str, str], scratch: Path) -> str | None:
    """Run the guard on one call; None when it answered, else what went wrong. The words of an error or
    of an answer are not repeated: with the machine's own settings they may name an area."""
    given = timeout_s()
    # Files, not pipes: a process the guard leaves behind would hold a pipe open past the guard's end.
    with tempfile.TemporaryFile(dir=scratch) as out, tempfile.TemporaryFile(dir=scratch) as errors:
        run = subprocess.Popen(command, cwd=ROOT, env=environment, stdin=subprocess.PIPE, stdout=out,
                               stderr=errors, start_new_session=True)
        try:
            run.communicate(json.dumps(event).encode(), timeout=given)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
            return f"did not finish within {given:g} s"
        out.seek(0)
        errors.seek(0)
        printed = out.read().decode(errors="replace").strip()
        said = errors.read().decode(errors="replace").strip().splitlines()
    if run.returncode != 0:
        broke = next((line for line in reversed(said) if line.startswith(BROKE)), "")
        return f"exit {run.returncode}" + (f", {broke.removeprefix(BROKE)}" if broke else "")
    if not printed:
        return None
    try:
        answer = json.loads(printed)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        return f"printed something that is not a JSON object ({len(printed)} characters)"
    if SEND_CHECK_RAISED in printed:
        return "the guard's send check raised"
    return None


def unread_openings(environment: dict[str, str]) -> str | None:
    """None when the checkout's order.py reads every line of the machine's openings, else how many it
    leaves out. A line left out takes a relayed message's opening away, and that message then counts as
    the operator's: a checkout that reads the settings so is not taken. The lines are not repeated."""
    try:
        done = subprocess.run([sys.executable, str(ORDER), "--openings"], cwd=ROOT, env=environment,
                              capture_output=True, text=True, timeout=timeout_s())
    except subprocess.TimeoutExpired:
        return f"did not finish within {timeout_s():g} s"
    if done.returncode != 0:
        return f"exit {done.returncode}"
    unread = sum(line.startswith(UNREAD_LINE) for line in done.stderr.splitlines())
    return f"{unread} line(s) of the openings are not read (order.py --openings names them)" if unread else None


def load(hook: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("area_guard", hook)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def placed(error: BaseException) -> str:
    """The file and line of this checkout an error happened at."""
    if isinstance(error, SyntaxError) and error.filename:
        return f"{os.path.relpath(error.filename, ROOT)}:{error.lineno}"
    cause = error.__cause__ or error
    own = [frame for frame in traceback.extract_tb(cause.__traceback__)
           if Path(frame.filename).is_relative_to(ROOT) and Path(frame.filename) != Path(__file__).resolve()]
    return f"{os.path.relpath(own[-1].filename, ROOT)}:{own[-1].lineno}" if own else "a place outside the checkout"


def judge(hook: Path) -> int:
    """Judge the call on stdin with the hook's `main`, and say where it broke when it raises."""
    sys.argv = [str(hook)]
    try:
        return load(hook).main()
    except BaseException as error:  # noqa: BLE001 — every way of failing is what is looked for
        print(f"{BROKE}{type(error).__name__} at {placed(error)}", file=sys.stderr)
        return 1


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--judge":
        return judge(Path(argv[1]).resolve())
    if argv:
        print("usage: self_test.py", file=sys.stderr)
        return 2
    began = time.monotonic()
    failed = []
    with tempfile.TemporaryDirectory(prefix="guard-self-test.") as folder:
        scratch = Path(folder).resolve()
        (scratch / "note.txt").write_text("a note\n", encoding="utf-8")
        places = {"<root>": str(ROOT), "<scratch>": str(scratch), "<areas>": str(guard_places.setting("areas.txt"))}
        environment = session_environment(scratch)

        def event_of(name: str) -> dict:
            tool, given = CALL_FORMS[name]
            return {"session_id": f"self-test-{os.getpid()}", "transcript_path": None, "cwd": str(ROOT),
                    "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": filled(given, places)}

        runs = [(name, [sys.executable, str(Path(__file__).resolve()), "--judge", str(HOOK)], name)
                for name in CALL_FORMS]
        runs.append(("the settings entry (fail_closed.py)", [sys.executable, str(WRAPPER), str(HOOK)], WRAPPER_FORM))
        with ThreadPoolExecutor(max_workers=WORKER_COUNT) as pool:
            faults = list(pool.map(lambda run: fault_of(run[1], event_of(run[2]), environment, scratch), runs))
        for (label, _, _), fault in zip(runs, faults):
            if fault:
                failed.append(label)
                print(f"self-test: {label}: {fault}", flush=True)
        if fault := unread_openings(environment):
            failed.append(OPENINGS_LABEL)
            print(f"self-test: {OPENINGS_LABEL}: {fault}", flush=True)
    took = time.monotonic() - began
    if failed:
        print(f"self-test: {len(failed)} of {len(runs)} failed ({took:.1f} s)")
        return 1
    print(f"self-test: {len(CALL_FORMS)} call forms and the settings entry judged, none failed ({took:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
