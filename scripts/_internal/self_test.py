#!/usr/bin/env python3
"""Give the entry guard of this checkout a table of sample calls, to judge on this machine's own settings.

Run by `scripts/self-test.sh`, which an updater runs in a fresh checkout before it takes it: a guard
that raises on every call leaves every session able to read only. Each call form is handed to the
checkout's `area-guard.py` as a PreToolUse input; nothing it names is run. A form fails when the
guard raises, ends with a status other than 0, prints something that is not a JSON object, says its
send check raised, or takes longer than its limit. Whether a call passes or is refused is not
judged: that depends on the machine's settings.
The limit of one form is BASE_S, longer by the load: BASE_S times the one-minute load per core when
that is above 1, up to CEILING_S, read when the form starts. A loaded machine (an updater runs this next to the sessions of the
day) takes the same CPU time over a longer wall time, and a fixed limit fails the forms it only
slowed. The whole run has DEADLINE_S besides, under the 600 s the updater gives a command: a form
still running or not yet started at that point is told apart as not judged under load, on a line of
its own, and the exit status is 3 when no form failed otherwise.
It fails too when the checkout's order.py leaves out a line of the machine's openings: a
relayed message that opens with that line would count as the operator's.

The forms are judged WORKER_COUNT at a time and told in the order of the table.

The settings are the machine's own. The session is a made-up one with no tab and no transcript, its
marks go to a temporary folder, and a scan starts no walk of the private documents for the age of
its tables.

    self_test.py                 judge every form; exit 0, or 1 with one line per form that failed
                                 (3 when the only forms left are ones not judged under load)
    self_test.py --times         the same, with the seconds each form took before the last line
    self_test.py --limit         print the seconds one form is given now, at this machine's load, and judge none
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
from dataclasses import dataclass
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
#: The seconds one form is given on a machine that is not loaded: the slowest form of a run under
#: `nice -n 19` at 2.4 to 3.4 load per core took 5.4 s, times 4 (21.6).
BASE_S = 22.0
#: The most seconds one form is given: the load an updater's run met was 60 on 8 cores, which is
#: 7.5 per core, times 8 over BASE_S.
CEILING_S = 8 * BASE_S
#: The seconds the whole run is given: 0.7 of the 600 s an updater gives a command, so that the start
#: of the checkout, the end of the forms killed at that point and the last line fit in what is left.
DEADLINE_S = 420.0
#: Take the one-minute load (a float) and the core count (an integer) from these instead of the
#: machine (the tests).
LOAD_VARIABLE = "SELF_TEST_LOAD"
CORE_COUNT_VARIABLE = "SELF_TEST_CORE_COUNT"
#: The exit status when forms were not judged under load and none failed otherwise.
NOT_JUDGED_STATUS = 3
#: How many forms are judged at once. A form is a process of its own that shares nothing with the
#: others but the session's marks, which sessions that call the guard at the same time share too; the
#: forms take the same CPU time one after another, so this shortens the wall time, most on a loaded
#: machine, where each process gets its turn.
WORKER_COUNT = 4
#: Shorten the limit of a form and the seconds of the whole run (the tests); they never lengthen them.
TIMEOUT_VARIABLE = "SELF_TEST_TIMEOUT_S"
DEADLINE_VARIABLE = "SELF_TEST_DEADLINE_S"
#: What area-guard.py says in a refusal when its send check raised and it went on.
SEND_CHECK_RAISED = "the send check broke on this call"
#: How the line begins that `judge` prints for an error.
BROKE = "self-test broke: "
#: The form that is also run through the wrapper.
WRAPPER_FORM = "write a file outside a repository"
#: The seconds a scan waits for a walk of the private documents that has to be made: under BASE_S,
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


@dataclass(frozen=True)
class Verdict:
    """What one run of the guard came to: the seconds it took, its fault (None when it answered), and
    whether it was left unjudged because the deadline of the whole run came first, and the one-minute
    load it was started at and the seconds it was given at that load."""

    label: str
    seconds: float
    fault: str | None
    not_judged: bool
    load: float
    limit_s: float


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


def machine_load() -> tuple[float, int]:
    """The one-minute load of the machine and its core count, as LOAD_VARIABLE and CORE_COUNT_VARIABLE
    say when they hold a usable number."""
    try:
        load = float(os.environ[LOAD_VARIABLE])
    except (KeyError, ValueError):
        load = os.getloadavg()[0]
    try:
        core_count = int(os.environ[CORE_COUNT_VARIABLE])
    except (KeyError, ValueError):
        core_count = os.cpu_count() or 1
    return load, max(1, core_count)


def shortened(seconds: float, variable: str) -> float:
    """The seconds, or what the variable asks when that is shorter and above 0."""
    try:
        asked = float(os.environ.get(variable, ""))
    except ValueError:
        return seconds
    return asked if 0 < asked < seconds else seconds


def form_limit_s(load: float, core_count: int) -> float:
    """The seconds one form is given: BASE_S, longer by the load per core when that is above 1, up to
    CEILING_S. SELF_TEST_TIMEOUT_S shortens it, never lengthens it."""
    return shortened(min(CEILING_S, BASE_S * max(1.0, load / core_count)), TIMEOUT_VARIABLE)


def seconds_left(limit_s: float, deadline: float) -> tuple[float, bool]:
    """The seconds a run may take now, and whether the deadline of the whole run (not the limit of the
    form) is what bounds them."""
    left = deadline - time.monotonic()
    return min(limit_s, left), left < limit_s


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


def verdict_of(label: str, command: list[str], event: dict, environment: dict[str, str], scratch: Path,
               deadline: float) -> Verdict:
    """Run the guard on one call. The fault of the verdict is None when it answered, else what went
    wrong. The words of an error or of an answer are not repeated: with the machine's own settings they
    may name an area."""
    began = time.monotonic()
    load, core_count = machine_load()
    limit_s = form_limit_s(load, core_count)
    given, cut = seconds_left(limit_s, deadline)
    if given <= 0:
        return Verdict(label, 0.0, None, True, load, limit_s)
    # Files, not pipes: a process the guard leaves behind would hold a pipe open past the guard's end.
    with tempfile.TemporaryFile(dir=scratch) as out, tempfile.TemporaryFile(dir=scratch) as errors:
        run = subprocess.Popen(command, cwd=ROOT, env=environment, stdin=subprocess.PIPE, stdout=out,
                               stderr=errors, start_new_session=True)
        try:
            run.communicate(json.dumps(event).encode(), timeout=given)
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
            seconds = time.monotonic() - began
            if cut:
                return Verdict(label, seconds, None, True, load, limit_s)
            return Verdict(label, seconds, f"did not finish within {given:g} s", False, load, limit_s)
        out.seek(0)
        errors.seek(0)
        printed = out.read().decode(errors="replace").strip()
        said = errors.read().decode(errors="replace").strip().splitlines()
    return Verdict(label, time.monotonic() - began, answer_fault(run.returncode, printed, said), False, load, limit_s)


def answer_fault(returncode: int, printed: str, said: list[str]) -> str | None:
    """None when the guard answered, else what went wrong in its answer: its status, its output, or the
    last line it said on stderr."""
    if returncode != 0:
        broke = next((line for line in reversed(said) if line.startswith(BROKE)), "")
        return f"exit {returncode}" + (f", {broke.removeprefix(BROKE)}" if broke else "")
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


def unread_openings(environment: dict[str, str], deadline: float) -> Verdict:
    """The verdict on whether the checkout's order.py reads every line of the machine's openings; its
    fault says how many it leaves out. A line left out takes a relayed message's opening away, and that
    message then counts as the operator's: a checkout that reads the settings so is not taken. The
    lines are not repeated."""
    began = time.monotonic()
    load, core_count = machine_load()
    limit_s = form_limit_s(load, core_count)
    given, cut = seconds_left(limit_s, deadline)
    if given <= 0:
        return Verdict(OPENINGS_LABEL, 0.0, None, True, load, limit_s)
    try:
        done = subprocess.run([sys.executable, str(ORDER), "--openings"], cwd=ROOT, env=environment,
                              capture_output=True, text=True, timeout=given)
    except subprocess.TimeoutExpired:
        seconds = time.monotonic() - began
        fault = None if cut else f"did not finish within {given:g} s"
        return Verdict(OPENINGS_LABEL, seconds, fault, cut, load, limit_s)
    seconds = time.monotonic() - began
    if done.returncode != 0:
        return Verdict(OPENINGS_LABEL, seconds, f"exit {done.returncode}", False, load, limit_s)
    unread = sum(line.startswith(UNREAD_LINE) for line in done.stderr.splitlines())
    fault = f"{unread} line(s) of the openings are not read (order.py --openings names them)" if unread else None
    return Verdict(OPENINGS_LABEL, seconds, fault, False, load, limit_s)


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
    if argv == ["--limit"]:
        print(f"{form_limit_s(*machine_load()):g}")
        return 0
    if argv not in ([], ["--times"]):
        print("usage: self_test.py [--times | --limit]", file=sys.stderr)
        return 2
    began = time.monotonic()
    deadline_s = shortened(DEADLINE_S, DEADLINE_VARIABLE)
    deadline = began + deadline_s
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
            verdicts = list(pool.map(
                lambda run: verdict_of(run[0], run[1], event_of(run[2]), environment, scratch, deadline), runs))
        verdicts.append(unread_openings(environment, deadline))
    return report(verdicts, len(runs), time.monotonic() - began, machine_load()[1], deadline_s, argv == ["--times"])


def report(verdicts: list[Verdict], form_count: int, took: float, core_count: int, deadline_s: float,
           show_times: bool) -> int:
    """Print what the run came to, one line to a form that failed and one to a form not judged under
    load, and the last line, which says the longest limit a form was given and the load it was given
    at; the exit status says which of the two there was."""
    failed = [verdict for verdict in verdicts if verdict.fault]
    not_judged = [verdict for verdict in verdicts if verdict.not_judged]
    for verdict in failed:
        print(f"self-test: {verdict.label}: {verdict.fault}", flush=True)
    for verdict in not_judged:
        print(f"self-test: {verdict.label}: not judged, the {deadline_s:g} s of the run ran out under load", flush=True)
    if show_times:
        for verdict in sorted(verdicts, key=lambda verdict: -verdict.seconds):
            print(f"self-test: {verdict.seconds:6.1f} s  {verdict.label}", flush=True)
    longest = max(verdicts, key=lambda verdict: verdict.limit_s)
    measured = f"{took:.1f} s; load {longest.load:.1f} on {core_count} cores; up to {longest.limit_s:g} s a form"
    if failed:
        also = f", {len(not_judged)} not judged under load" if not_judged else ""
        print(f"self-test: {len(failed)} of {form_count} failed{also} ({measured})")
        return 1
    if not_judged:
        print(f"self-test: {len(not_judged)} of {form_count} not judged under load ({measured})")
        return NOT_JUDGED_STATUS
    print(f"self-test: {len(CALL_FORMS)} call forms and the settings entry judged, none failed ({measured})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
