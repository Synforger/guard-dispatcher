"""A command line with each command or process substitution kept in its word, for the readers that split
a line with shlex (outgoing.shell_words, area-guard.py's line_tokens, children/rules.py).

shlex ends a word at the `(` of `$(…)` and at its `)`: in `git -C $(pwd) push` and `X=$(pwd)/x git push`
the words after the `)` were read as a command of their own, and the call they belong to was not seen. A
line of that kind is handed over twice: first as written, not a character of it changed, so that whatever
that reading stops is still stopped (`env $(cat .env) git push` is seen by it alone), and after it, in a
subshell, with each such substitution quoted. What a substitution runs is read from the first."""

from __future__ import annotations

import re
import shlex

from shell_commands import _backticks, _closing, _double

#: What ends a word, or a part of one, for shlex: a substitution holding none of these stays whole as it is.
SPLITS = re.compile(r"[\s;&|()<>]")
#: The command goes on past this place: what stands next, blanks aside, ends no command.
GOES_ON = re.compile(r"[ \t]*[^ \t;&|)]")
#: An assignment of what `mktemp` makes, as the copy spells its value.
MADE = re.compile(r"""(?<![\w$])[A-Za-z_]\w*=(?:"\$\(\s*mktemp\b[^"]*\)"|'(?:\$\(|`)\s*mktemp\b[^']*'"""
                  r"""|\$\(\s*mktemp\b[^()]*\)|`\s*mktemp\b[^`]*`)""")


def with_substitutions_held(line: str) -> str:
    """`line`, comments out and line breaks written as `;` (shell_lines.with_line_breaks), or, where a
    command goes on past an unquoted substitution, `line ; ( line with each such substitution quoted )`.
    As it is where its quotes and brackets cannot be followed.

    The copy sets no name from `mktemp`: it has the value the line as written gave, and a second `mktemp` to a
    name that holds one is read as a folder not told."""
    try:
        held = _held(line)
    except ValueError:
        return line
    return line if held is None else f"{line} ; ( {MADE.sub(':', held)} )"


def _held(line: str) -> str | None:
    """`line` with each unquoted substitution that shlex would split quoted into its word, or None when no
    command goes on past one of them."""
    out: list[str] = []
    done = at = 0
    goes_on = False
    while at < len(line):
        start = at
        if line[at] == "\\":
            at += 2
        elif line[at] == '"':
            at = _double(line, at + 1, [])[2]
        elif line[at] == "'" or line.startswith("$'", at):
            at = _single_quoted(line, at)
        elif line.startswith(("$(", "<(", ">("), at):
            at = _closing(line, at + 2) + 1
        elif line.startswith("${", at):
            at = _closing(line, at + 2, opening="{", closing="}") + 1
        elif line[at] == "`":
            at = _backticks(line, at, [])[1]
        else:
            at += 1
        span = line[start:at]
        if span[:1] in ("$", "<", ">", "`") and span[1:2] != "'" and SPLITS.search(span[1:]):
            out += [line[done:start], shlex.quote(span)]
            done = at
            goes_on = goes_on or GOES_ON.match(line, at) is not None
    return "".join([*out, line[done:]]) if goes_on else None


def _single_quoted(line: str, at: int) -> int:
    """Where the `'…'` or `$'…'` that opens at `at` ends; a backslash escapes in the second alone."""
    escapes = line[at] == "$"
    end = at + (2 if escapes else 1)
    while end < len(line) and line[end] != "'":
        end += 2 if escapes and line[end] == "\\" else 1
    if end >= len(line):
        raise ValueError("No closing quotation")
    return end + 1
