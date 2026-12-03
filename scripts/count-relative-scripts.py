#!/usr/bin/env python3
"""Count the Bash calls of conversation records that run a script by a relative name after a `cd` to a
folder only known when the command runs, and print the commands found.

Run by a reviewer who wants to know how many real commands a refusal of that form would stop (the
guard refuses it; see README, "A relative file name"). It reads the records and prints; it writes
nothing, loads no code of its own and runs no program. The form is matched by words, not by the
guard's reader, and leans to counting too many: judge a command it prints again with
hook-verdicts.py.

Matched: a `cd` or `pushd` whose argument holds `$` or a backtick (also `cd -` and `popd`), and, after
it in the same command, a command that runs a file by a name that is not absolute: `./run.sh`,
`scripts/run.sh`, `bash run.sh`, `python3 tool.py`, `. ./go.sh`, `source env.sh`.

usage: count-relative-scripts.py <folder of records, or one record> [<folder or record> ...]
output: the number of records, of Bash calls, of calls that match, then each command that matches
        (`<count>x <command>`, a command that holds several lines on one line with `\\n`).
"""
import json
import re
import shlex
import sys
from collections import Counter
from pathlib import Path

MAX_SHOWN_CHARS = 400
SEPARATORS = {"&&", "||", ";", ";;", "|", "|&", "&", "(", ")", "{", "}", "!", "then", "do", "else"}
# Words that hand the rest of the line to another command.
WRAPPERS = {"sudo", "env", "time", "nohup", "command", "exec", "eval", "xargs", "nice", "builtin"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "source", "."}
# Interpreters, with the options that give code or a module instead of a file.
INTERPRETERS = {"python": {"-c", "-m"}, "node": {"-e", "-p"}, "ruby": {"-e"}, "perl": {"-e", "-E"}, "php": {"-r"},
                "deno": set(), "bun": set()}
SHELL_CODE_OPTIONS = {"-c"}
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?")
OPERATOR = re.compile(r"(&&|\|\||\|&|;|\||&|\(|\))")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VERSIONED = re.compile(r"^(python|node|ruby|perl|php)[0-9.]*$")


def lines_of(command: str) -> list[str]:
    """The lines of a command that are commands: a heredoc's body is left out, a line ending in a
    backslash is joined to the next."""
    lines: list[str] = []
    pending = ""
    closing = ""
    for line in command.splitlines():
        if closing:
            closing = "" if line.strip() == closing else closing
            continue
        line = pending + line
        pending = ""
        if line.endswith("\\"):
            pending = line[:-1] + " "
            continue
        if found := HEREDOC.search(line):
            closing = found.group(1)
        lines.append(line)
    return lines + ([pending] if pending else [])


def commands_of(line: str) -> list[list[str]]:
    """The commands of one line as lists of words, split at `&&`, `;`, `|` and the like."""
    spaced = OPERATOR.sub(r" \1 ", line)
    try:
        words = shlex.split(spaced)
    except ValueError:
        words = spaced.split()
    commands: list[list[str]] = [[]]
    for word in words:
        if word in SEPARATORS:
            commands.append([])
        else:
            commands[-1].append(word)
    return [command for command in commands if command]


def is_unknown_cd(words: list[str]) -> bool:
    """Whether the words move to a folder only known when the command runs."""
    if words[0] == "popd":
        return True
    if words[0] not in {"cd", "pushd"}:
        return False
    return any("$" in word or "`" in word or word == "-" for word in words[1:])


def is_relative(name: str) -> bool:
    """Whether a file's name is not absolute (`~` and `/` start an absolute one)."""
    return not name.startswith(("/", "~"))


def runs_relative_file(words: list[str]) -> bool:
    """Whether the command runs a file of code by a name that is not absolute."""
    while words and (ASSIGNMENT.match(words[0]) or words[0] in WRAPPERS):
        words = words[1:]
    if not words:
        return False
    program, arguments = words[0], words[1:]
    name = program.rsplit("/", 1)[-1]
    if "/" in program and is_relative(program):
        return True
    code_options: set[str] | None = None
    if name in SHELLS:
        code_options = SHELL_CODE_OPTIONS
    elif VERSIONED.match(name) or name in INTERPRETERS:
        code_options = INTERPRETERS.get(re.sub(r"[0-9.]+$", "", name), set())
    if code_options is None:
        return False
    for argument in arguments:
        if argument in code_options:
            return False
        if not argument.startswith("-"):
            return is_relative(argument)
    return False


def matches(command: str) -> bool:
    """Whether a Bash command runs a script by a relative name after a cd to a folder not told."""
    moved = False
    for line in lines_of(command):
        for words in commands_of(line):
            if moved and runs_relative_file(words):
                return True
            moved = moved or is_unknown_cd(words)
    return False


def bash_commands(record: Path) -> list[tuple[str, str]]:
    """(id, command) of each Bash call of a conversation record; a line that is not a record is left out."""
    calls: list[tuple[str, str]] = []
    for line in record.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            content = json.loads(line).get("message", {}).get("content")
        except (ValueError, AttributeError):
            continue
        for item in content if isinstance(content, list) else []:
            if isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") == "Bash":
                command = (item.get("input") or {}).get("command")
                if isinstance(command, str):
                    calls.append((str(item.get("id", "")), command))
    return calls


def records_of(place: str) -> list[Path]:
    """The records at a place: the file itself when it is one, else every `.jsonl` under the folder."""
    path = Path(place).expanduser()
    return [path] if path.is_file() else sorted(path.rglob("*.jsonl"))


def shown(command: str) -> str:
    """A command on one line, cut at MAX_SHOWN_CHARS."""
    one_line = command.replace("\n", "\\n")
    return one_line if len(one_line) <= MAX_SHOWN_CHARS else one_line[:MAX_SHOWN_CHARS] + "…"


def main(places: list[str]) -> int:
    if not places:
        sys.exit(__doc__)
    records = 0
    calls = 0
    seen: set[str] = set()
    found: Counter[str] = Counter()
    for place in places:
        for record in records_of(place):
            records += 1
            for call_id, command in bash_commands(record):
                # A conversation that was continued repeats the calls of the one before it.
                if call_id and call_id in seen:
                    continue
                seen.add(call_id)
                calls += 1
                if matches(command):
                    found[shown(command)] += 1
    print(f"records: {records}")
    print(f"bash calls: {calls}")
    print(f"matches: {sum(found.values())}")
    for command, count in found.most_common():
        print(f"{count}x {command}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
