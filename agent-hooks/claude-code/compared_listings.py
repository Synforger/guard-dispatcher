"""The process substitutions of a command line whose `cd` the walk reader may follow: listings that are
only compared.

`diff <(cd A && find . | sort) <(cd B && find . | sort)` lists under A and under B, not under the folder
the command stands in. area-guard.py (recursive_reads) asks `followed` for the line it steps through, and
there each such `<(` is written `$(`, the subshell it already follows. Everything else is left as written,
so it is read as before: a listed name that something may open afterwards (`xargs`, `while read`) is opened
from the folder of the line, which the older reading walks."""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Iterator

from shell_commands import ASSIGNMENT, _backticks, _closing, _double
from shell_lines import with_line_breaks

#: The programs that only compare what two listings write out.
COMPARING = frozenset({"cmp", "comm", "diff"})
#: `cd <folder> && find ...`, the one shape of a substitution that is followed: the folder is spelled
#: (no substitution, no pattern, no option of `cd`), and `find` runs only where the `cd` succeeded.
AFTER_CD = re.compile(r"""\s*cd[ \t]+(?P<folder>"[^"`\\(]*"|'[^']*'|[^-\s;&|()<>`'"\\*?\[{}][^\s;&|()<>`'"\\*?\[{}]*)"""
                      r"""[ \t]*&&[ \t]*(?P<listing>find(?:\s.*)?)""", re.DOTALL)
#: An escaped character, a quoted string that holds nothing the shell fills in: no operator in them.
QUOTED = re.compile(r"""\\.|'[^']*'|"[^"\\$`]*\"""", re.DOTALL)
ANSI_C = re.compile(r"""\$'(?:\\.|[^'\\])*'""", re.DOTALL)
#: What `find` does beside writing out names.
FIND_ACTS = frozenset({"-delete", "-exec", "-execdir", "-fls", "-fprint", "-fprint0", "-fprintf", "-ok", "-okdir"})
#: Words that begin a command which gathers others, whose output may be taken where the line does not
#: show it beside the comparison.
GATHERING = frozenset({"{", "}", "case", "do", "done", "elif", "else", "esac", "exec", "fi", "for", "function",
                       "if", "then", "until", "while"})
#: What a substitution is written as while the commands around it are read.
MARK = "__listing__"


def followed(line: str, *, nowhere: re.Pattern[str], passes_names: Callable[[list[str]], bool]) -> str:
    """`line` (its heredoc bodies taken out) with `<(` written `$(` where every `<(` of it is a listing
    after a `cd` and only compared; `line` as it is when there is none, when one of them is anything
    else, or when it cannot be followed. `nowhere` matches a redirection that puts nothing anywhere, and `passes_names`
    tells whether a command a listing is piped into only passes the names on."""
    held = with_line_breaks(line)
    try:
        found = list(_substitutions(held))
        # One that is followed and one that is not: what the second reads may have been judged only by
        # where the first was taken to walk.
        if not found or not all(_lists_after_cd(held[start + 2:end], nowhere, passes_names) for start, end in found):
            return line
        marked = held
        for start, end in reversed(found):
            marked = f"{marked[:start]} {MARK} {marked[end + 1:]}"
        if not _only_compared(nowhere.sub(" ", marked), len(found), passes_names):
            return line
    except ValueError:
        return line
    for start, _ in reversed(found):
        held = f"{held[:start]} $({held[start + 2:]}"
    return held


def _substitutions(line: str) -> Iterator[tuple[int, int]]:
    """(where it opens, where its `)` stands) for each `<( ... )` the shell reads as code outside any
    other substitution and quote."""
    at = 0
    while at < len(line):
        if line[at] == "\\":
            at += 2
        elif ansi := ANSI_C.match(line, at):
            at = ansi.end()
        elif line[at] == "'":
            at = line.index("'", at + 1) + 1
        elif line[at] == '"':
            at = _double(line, at + 1, [])[2]
        elif line[at] == "`":
            at = _backticks(line, at, [])[1]
        elif line.startswith(("$(", ">("), at):
            at = _closing(line, at + 2) + 1
        elif line.startswith("<(", at) and line[at - 1:at] != "<":
            end = _closing(line, at + 2)
            yield at, end
            at = end + 1
        else:
            at += 1


def _lists_after_cd(body: str, nowhere: re.Pattern[str], passes_names: Callable[[list[str]], bool]) -> bool:
    """Whether a substitution's body is `cd <folder> && find ...`, piped at most into commands that pass
    the names on, and nothing of it reaches above that folder."""
    body = nowhere.sub(" ", body)
    found = AFTER_CD.fullmatch(body)
    if not found or ".." in body:
        return False
    bare = QUOTED.sub(" ", found["listing"])
    if any(mark in bare for mark in (";", "&", "(", ")", "<", ">", "`", "\n", "$(", "||")):
        return False
    listing, *sinks = bare.split("|")
    return FIND_ACTS.isdisjoint(listing.split()) and all(passes_names(sink.split()) for sink in sinks)


def _only_compared(marked: str, count: int, passes_names: Callable[[list[str]], bool]) -> bool:
    """Whether each of the `count` marks of a line is a word of a command that only compares, outside
    every subshell, whose output goes nowhere a name in it could be opened."""
    commands = list(_commands(marked))
    if sum(words.count(MARK) for words, _, _, _ in commands) != count \
            or any(words[:1] and words[0] in GATHERING for words, _, _, _ in commands):
        return False
    for at, (words, redirected, depth, ended_by) in enumerate(commands):
        if MARK not in words:
            continue
        program = next((word for word in words if not ASSIGNMENT.fullmatch(word)), "")
        # What `comm` writes out are the names themselves; `diff` and `cmp` write their own lines.
        if depth or program not in COMPARING or (program == "comm" and redirected):
            return False
        while ended_by in ("|", "|&"):
            at += 1
            if at == len(commands):
                return False
            words, redirected, _, ended_by = commands[at]
            if redirected or not passes_names(words):
                return False
    return True


def _commands(line: str) -> Iterator[tuple[list[str], bool, int, str]]:
    """(the words, whether it is redirected, how many subshells it stands in, the operator that ends it)
    for each simple command of a line. Raises ValueError on an unclosed quote."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    words: list[str] = []
    redirected = target = False
    depth = 0
    for token in lexer:
        if token and set(token) <= set("();<>|&") and ("<" in token or ">" in token):
            redirected = target = True
        elif token and set(token) <= set("();|&"):
            for operator in re.findall(r"\|\||&&|\|&|;;|[();|&]", token):
                yield words, redirected, depth, operator
                words, redirected = [], False
                depth += {"(": 1, ")": -1}.get(operator, 0)
        elif target:
            target = False
        else:
            words.append(token)
    yield words, redirected, depth, ""
