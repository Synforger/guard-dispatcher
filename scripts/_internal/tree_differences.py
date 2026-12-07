"""What differs between the guard's own reading of a Bash command line and the tree reader's, and the
kinds of each difference (judgement only: no file; shfmt runs only through the reader handed in).

Called by tree_parallel.py, which runs the two readers side by side over the commands of the
conversation records. Two entries of the guard are compared, the two the tree reader is to replace:

- the steps (area-guard.py's `in_run_order`, `split_heredocs` and `read_steps`, the path the
  judgements of where a command writes take), each reduced to a unit: its words from the program on
  (`program_words`), its redirections, its here-string and whether it pipes into the next step; and the
  heredocs, as (program fed, body)
- the simple commands (`shell_commands.simple_commands`, the path the judgement of sends takes), each
  reduced to its words from the program on, their two marks, and whether it stands in a substitution

A difference of the steps is sorted into kinds: each kind is a rewrite of the guard's units that
explains part of it, applied in order until the two agree; what is left is named by what it shows, and
`unexplained` when nothing names it. A kind is a fixed name: no text of the command is in it.
"""

from __future__ import annotations

import collections
import os
import re
from collections.abc import Callable
from types import ModuleType

from shell_commands import Word
from shell_tree import ShellTree, TreeStep
from shfmt_tree import TreeRefusal

#: A step reduced to what the judgements read: the words from the program on, the redirections, the
#: here-string, and whether its output is piped into the next step.
Unit = tuple[tuple[str, ...], tuple[tuple[str, str], ...], str | None, bool]
#: A simple command reduced to its words from the program on, which of them the shell fills in, which
#: of them are file patterns, and whether it stands inside a substitution.
CommandUnit = tuple[tuple[str, ...], tuple[bool, ...], tuple[bool, ...], bool]
#: A reader of one command line into its tree (shfmt_tree.read_tree).
TreeReader = Callable[[str], ShellTree | TreeRefusal]

PIPES = frozenset({"|", "|&"})
SUBSTITUTION = re.compile(r"\$\(|`|[<>]\(")
FUNCTION_DEFINITION = re.compile(r"(?:^|[;&|\s(])(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\s*\)")
FUNCTION_KEYWORD = re.compile(r"\bfunction\s+([A-Za-z_][\w-]*)")
ESCAPED_OPERATOR = re.compile(r"\\[();]")
ARITHMETIC_WORD = re.compile(r"[\w$+\-*/=<>! ]+")
QUOTES_AND_SPACES = re.compile(r"[\"'\s\\]")
DOUBLE_QUOTE_ESCAPES = ("\\$", '\\"', "\\`")


def step_units(guard: ModuleType, steps: list) -> list[Unit]:
    """The steps (area-guard.py's Step, or the tree's in the same first four fields) that run something
    or redirect, each reduced to a Unit."""
    out: list[Unit] = []
    for words, redirects, here, ended_by, *_ in steps:
        rest = guard.program_words(list(words))[0]
        if rest or redirects or here is not None:
            out.append((tuple(map(str, rest)), tuple(map(tuple, redirects)), here, ended_by in PIPES))
    return out


def tree_fed(guard: ModuleType, steps: list[TreeStep]) -> list[tuple[str, str]]:
    """The heredocs of the tree's steps as (program fed, body), by the guard's own rules of who runs a
    body (`stdin_runner`, `fed_program`); a lone `cat` in a substitution feeds the word that holds the
    substitution when that word runs code in this shell, or is a shell with `-c`."""
    out: list[tuple[str, str]] = []
    in_this_shell = guard.registry.names_with_any(("code", "code_file"), in_this_shell=True)
    for step in steps:
        for heredoc in step.heredocs:
            runner = guard.stdin_runner(step.words)
            program = "sh" if runner else guard.fed_program(step.words, "")
            if heredoc.holder:
                holder = guard.program_of(list(heredoc.holder))[0]
                name = os.path.basename(holder[0]) if holder else ""
                if name in in_this_shell or (guard.SHELL_CODE.fullmatch(name) and "-c" in holder[1:]):
                    program, runner = "sh", "cat"
            body = guard.CRON_TIME.sub("", heredoc.body) if runner == "crontab" else heredoc.body
            out.append((os.path.basename(program), body))
    return out


def command_units(shell_commands: ModuleType, line: str) -> list[CommandUnit]:
    """shell_commands.simple_commands of `line`, as units."""
    return [(tuple(map(str, command.words)), tuple(map(shell_commands.expands, command.words)),
             tuple(map(shell_commands.globs, command.words)), command.in_substitution)
            for command in shell_commands.simple_commands(line)]


def tree_command_units(shell_commands: ModuleType, read: TreeReader, line: str, depth: int = 0, *,
                       in_substitution: bool = False) -> list[CommandUnit]:
    """The same units, read from the tree: each step's words through `program_of`, and the command lines
    a program hands on read from their own tree, as simple_commands reads them. Raises ValueError when
    a line has no tree."""
    if depth > shell_commands.NESTED:
        return []
    reading = read(line)
    if isinstance(reading, TreeRefusal):
        raise ValueError(reading.reason.value)
    out: list[CommandUnit] = []
    for step in reading.steps():
        if step.words or step.redirects:
            out += _program_units(shell_commands, read, list(step.words), depth,
                                  in_substitution or step.in_substitution)
    return out


def difference_kinds(current: list[Unit], tree: list[Unit], command: str) -> list[str]:
    """The kinds that explain how the guard's units `current` differ from the tree's units `tree` of
    `command`: the rewrites that, applied in order, take one to the other, then what the residue shows;
    `unexplained` when no kind names the residue."""
    found: list[str] = []
    for name, rewrite in REWRITES:
        if name == "substitution_text":
            tree = _substitution_text(tree)
        changed = rewrite(current, tree, command)
        if changed != current:
            found.append(name)
            current = changed
        if current == tree:
            return found
    if collections.Counter(current) == collections.Counter(tree):
        return [*found, "order"]
    return [*found, *(_residue_kinds(current, tree, command) or ["unexplained"])]


def _program_units(shell_commands: ModuleType, read: TreeReader, words: list[Word], depth: int,
                   in_substitution: bool) -> list[CommandUnit]:
    program, lines, nested = shell_commands.program_of(words)
    out: list[CommandUnit] = []
    for code in lines:
        out += tree_command_units(shell_commands, read, code, depth + 1, in_substitution=in_substitution)
    for inner in nested if depth < shell_commands.NESTED else []:
        # A word program_of cut out of another has lost its quoting: its marks come from its characters.
        marked = [Word(str(w), expands=shell_commands.expands(w), globs=shell_commands.globs(w)) for w in inner]
        out += _program_units(shell_commands, read, marked, depth + 1, in_substitution)
    if program:
        out.append((tuple(map(str, program)), tuple(map(shell_commands.expands, program)),
                    tuple(map(shell_commands.globs, program)), in_substitution))
    return out


def _heredoc_end_word(current: list[Unit], tree: list[Unit], command: str) -> list[Unit]:
    """The closing line of a heredoc read as the last word of the command on the line that opens it."""
    delimiters = {target for _, redirects, _, _ in current for operator, target in redirects if operator == "<<"}
    out: list[Unit] = []
    for words, redirects, here, piped in current:
        while words and words[-1] in delimiters:
            words = words[:-1]
        if words or redirects or here is not None:
            out.append((words, redirects, here, piped))
    return out


def _function_names(current: list[Unit], tree: list[Unit], command: str) -> list[Unit]:
    """The name of a function definition (`g() {`, `function g {`) read as a command of its own."""
    names = set(FUNCTION_DEFINITION.findall(command)) | set(FUNCTION_KEYWORD.findall(command))
    extra = collections.Counter(current) - collections.Counter(tree)
    out: list[Unit] = []
    for unit in current:
        if len(unit[0]) == 1 and unit[0][0] in names and not unit[1] and extra[unit] > 0:
            extra[unit] -= 1
            continue
        out.append(unit)
    return out


def _read_twice(current: list[Unit], tree: list[Unit], command: str) -> list[Unit]:
    """A command inside a substitution read twice: once written ahead of what holds it, once where the
    guard's lexer split the substitution open."""
    room = collections.Counter(tree)
    out: list[Unit] = []
    for unit in current:
        if room[unit] > 0:
            room[unit] -= 1
            out.append(unit)
        elif unit not in tree:
            out.append(unit)
    return out


def _canonical_word(word: str) -> str:
    """A word that holds a substitution, its quotes and spacing taken out: the same text however a
    reader cut the quotes inside the substitution."""
    return QUOTES_AND_SPACES.sub("", word) if SUBSTITUTION.search(word) or "${" in word else word


def _substitution_text(units: list[Unit], tree: list[Unit] | None = None, command: str = "") -> list[Unit]:
    return [(tuple(map(_canonical_word, words)), tuple((o, _canonical_word(t)) for o, t in redirects),
             here if here is None else _canonical_word(here), piped) for words, redirects, here, piped in units]


#: The rewrites, in the order they are applied: (kind, rewrite of the guard's units given the tree's
#: units and the command).
REWRITES: list[tuple[str, Callable[[list[Unit], list[Unit], str], list[Unit]]]] = [
    ("heredoc_end_word", _heredoc_end_word),
    ("function_name_as_command", _function_names),
    ("substitution_read_twice", _read_twice),
    ("substitution_text", _substitution_text),
]


def _residue_kinds(current: list[Unit], tree: list[Unit], command: str) -> list[str]:
    """The kinds the units left over on either side show."""
    only_current = list((collections.Counter(current) - collections.Counter(tree)).elements())
    only_tree = list((collections.Counter(tree) - collections.Counter(current)).elements())
    current_words = [w for unit in only_current for w in unit[0]]
    tree_words = [w for unit in only_tree for w in unit[0]]
    found: list[str] = []
    if any(w in ("$", "<(", ">(") or w.endswith("$") or w.startswith(("<(", ">(")) for w in current_words):
        found.append("substitution_splits_holder")
    if "$'" in command and any("\\" in w for w in current_words):
        found.append("ansi_c_string")
    for current_unit in only_current:
        for tree_unit in only_tree:
            extra = [w for w in tree_unit[0] if w not in current_unit[0]]
            if len(tree_unit[0]) == len(current_unit[0]) + 1 and len(extra) == 1 and extra[0].isdigit():
                found.append("digit_word_as_descriptor")
    if ESCAPED_OPERATOR.search(command) and any(w in ("(", ")", ";") for w in tree_words):
        found.append("escaped_operator_splits")
    if any(e in w for w in current_words for e in DOUBLE_QUOTE_ESCAPES) and \
            not any(e in w for w in tree_words for e in DOUBLE_QUOTE_ESCAPES):
        found.append("double_quote_escape")
    if any(len(c[0]) > len(t[0]) and c[0][:1] == t[0][:1] and any(SUBSTITUTION.search(w) for w in t[0])
           for c in only_current for t in only_tree):
        found.append("quote_in_substitution_splits_word")
    if "((" in command and any(ARITHMETIC_WORD.fullmatch(w) for unit in only_current for w in unit[0][:1]):
        found.append("arithmetic_as_command")
    if "[[" in command and ("[[" in current_words or "]]" in current_words):
        found.append("test_clause_splits")
    if only_current and [u[:3] for u in only_current] == [u[:3] for u in only_tree]:
        found.append("pipe_mark")
    return found
