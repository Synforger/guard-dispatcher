"""Whether a command line runs the body of a heredoc it feeds to a program that does not run it itself
(`cat <<E | grep -v x | bash`), and as what code. area-guard.py (read_heredocs) asks it, and reads such a body once
more as the code of a shell. Nothing here touches a file.

A body runs where
- what it is fed to prints into a command that runs its input (a shell, `at`, `ssh` with no command of its own),
  however many commands, groups and functions stand between, or is handed to one as a word (`eval`);
- it is kept in a variable, and the same line runs a word it does not spell out (`eval "$v"`, `$cmd`);
- it is written to a file that a later command of the line runs (`make`, `crontab x`, `ssh h < x`, a git hook).
  The programs that run a file are the `[[code_file]]` rows with `runs_written` in the program table.
"""

from __future__ import annotations

import functools
import json
import os
import re
from collections.abc import Callable, Sequence

import code_options
import line_flow
import line_shape
import makefile_recipes
from calls import fed_code, languages, once_for_the_line, program_runs
from programs import registry
from shell_commands import program_of, whole_words

#: The word that stands where the heredoc of this number opened.
MARK = "__GUARD_HEREDOC_{}__"
MARKED = re.compile(r"__GUARD_HEREDOC_(\d+)__")
#: The names a program reads its own standard input by.
STDIN_FILES = frozenset({"/dev/stdin", "/dev/fd/0", "-"})
#: The programs that keep their standard input in a variable.
KEEPERS = frozenset({"read", "mapfile", "readarray"})
#: A word that is named variables and nothing else, a named variable inside a word, and a word that is the arguments
#: of the function or the script it stands in (`"$@"`, `$1`): those are spelled where it is called.
VARIABLES_ALONE = re.compile(r"(?:\$\{[A-Za-z_][^}]*\}|\$[A-Za-z_]\w*)+")
VARIABLE = re.compile(r"\$\{?[A-Za-z_]")
ARGUMENTS = re.compile(r"\$[@*0-9]|\$\{[@*0-9]+\}")
#: A string in quotes, in a file of settings that hands its strings to a shell.
QUOTED_STRING = re.compile(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'")

Runner = Callable[[list[str]], str]


def shells() -> frozenset[str]:
    return registry.names_with("code", shell_option="-c")


def lone_variables(program: Sequence[str]) -> bool:
    """Whether a command is variables and options alone: what it runs is not spelled out."""
    words = [word for word in program if not (word.startswith("-") and len(word) > 1)]
    return bool(words) and all(VARIABLES_ALONE.fullmatch(word) for word in words)


def input_runner(words: list[str], stdin_runner: Runner, depth: int = 0) -> str:
    """How the body is read where a command runs its standard input as commands ("flow", or "crontab" for the
    lines of a crontab), or "" where it does not. `stdin_runner` tells the programs that do though they are not
    named a shell. Asked once for the same words while a line is judged: each parse of a script holds them again."""
    spelled = whole_words(words)
    if spelled is None:
        return _input_runner(words, stdin_runner, depth)
    return once_for_the_line(("input_runner", stdin_runner, depth, spelled),
                             lambda: _input_runner(words, stdin_runner, depth))


def _input_runner(words: list[str], stdin_runner: Runner, depth: int) -> str:
    """input_runner, worked out."""
    program = program_of(list(words))[0]
    if not program:
        return ""
    name, args = os.path.basename(program[0]), program[1:]
    if name in registry.names_with("runs_rest", container=True):
        return ""
    if lone_variables(program):
        return "flow"
    # asked ahead of the shell: `xargs sh -c` runs what it is fed, though the shell is handed a `-c` string
    if found := stdin_runner(words):
        return "crontab" if found == "crontab" else "flow"
    if name in shells():
        return "flow" if _shell_runs_input(name, program, stdin_runner, depth) else ""
    if name == "ssh":
        valued = registry.words_of("ssh", "sends", "options_with_value")
        at = 0
        while at < len(args) and args[at].startswith("-"):
            at += 2 if args[at] in valued else 1
        remote = " ".join(args[at + 1:])
        return "flow" if not remote or _line_runs_input(remote, stdin_runner, depth + 1) else ""
    if name in makefile_recipes.programs():
        return "recipes" if STDIN_FILES.intersection(makefile_recipes.named_files(program)) else ""
    if name == "tmux" and args[:1] and args[0] in ("source", "source-file"):
        return "strings" if STDIN_FILES.intersection(args[1:]) else ""
    if name == "parallel":
        return "flow" if all(word.startswith("-") for word in args) else ""
    return ""


def _shell_runs_input(name: str, program: list[str], stdin_runner: Runner, depth: int) -> bool:
    if found := program_runs.run_of(list(program), "", None):
        return found[1] in STDIN_FILES
    return any(_line_runs_input(code, stdin_runner, depth + 1) for code in code_options.first_code(name, program[1:]))


def _line_runs_input(code: str, stdin_runner: Runner, depth: int) -> bool:
    """Whether a command line handed to a shell runs what that shell is fed."""
    if depth > line_shape.NESTED:
        return True
    try:
        line = line_shape.read(code)
    except ValueError:
        return True
    return any(node.name in ("eval", *KEEPERS) or input_runner(node.words, stdin_runner, depth)
               for node in line_shape.every_node(line) if not isinstance(node, line_shape.Group))


def runs_unspelled(nodes: Sequence[line_shape.Node], stdin_runner: Runner, depth: int = 0) -> bool:
    """Whether a word the line does not spell out stands where a command does: as the command itself, in the text
    `eval`, `trap` or a shell's `-c` is handed, or in what is fed to a command that runs its input."""
    for node in nodes:
        program = node.program
        if isinstance(node, line_shape.Group) or not program:
            continue
        name, args = node.name, program[1:]
        if lone_variables(program):
            return True
        texts = []
        if name == "eval":
            texts = [" ".join(args)]
        elif name == "trap":
            texts = [word for word in args if word != "--"][:1]
        elif name in shells():
            texts = code_options.first_code(name, args)
        if any(_text_runs_unspelled(text, stdin_runner, depth + 1) for text in texts):
            return True
        inside = [word for word, _ in node.inside]
        if name in (*shells(), "source", ".") and any(word.startswith("<(") and VARIABLE.search(word) for word in inside):
            return True
        if input_runner(node.words, stdin_runner):
            fed = [target for operator, target in node.redirects if operator == "<<<"]
            at = node.pipeline.index(node)
            fed += node.pipeline[at - 1].words[1:] if at else []
            if any(VARIABLE.search(word) for word in fed):
                return True
    return False


def _text_runs_unspelled(text: str, stdin_runner: Runner, depth: int) -> bool:
    if depth > line_shape.NESTED:
        return True
    try:
        line = line_shape.read(text)
    except ValueError:
        return bool(VARIABLE.search(text))
    return runs_unspelled(list(line_shape.every_node(line)), stdin_runner, depth)


def runs_its_arguments(node: line_shape.Node, fed: Sequence[line_shape.Node]) -> bool:
    """Whether a command of a function that runs the function's arguments (`"$@"`) runs a shell: the call that is fed
    (one of `fed`) hands it one."""
    program = node.program
    if not program or not ARGUMENTS.fullmatch(program[0]):
        return False
    while node.parent is not None:
        node = node.parent
        if isinstance(node, line_shape.Group) and node.function:
            return any(os.path.basename(word) in shells()
                       for call in fed if call.name == node.function for word in call.words[1:])
    return False


def runs_handed(node: line_shape.Node, word: str) -> bool:
    """Whether a command runs what a substitution in its `word` prints."""
    program = node.program
    if not program or program[0] == word:
        return True
    name = node.name
    if name in ("eval", "source", "."):
        return True
    return name in shells() and (code_options.stands(name, program[1:]) or word.startswith("<("))


@functools.lru_cache(maxsize=None)
def files_run(node: line_shape.Node, stdin_runner: Runner) -> tuple[tuple[str, str], ...]:
    """(the file, how its text is read) for each file a command runs without the line naming it as a script:
    what its row of the program table names, and what is redirected or `cat` into a command that runs its input."""
    found: list[tuple[str, str]] = []
    program = node.program
    if not program:
        return ()
    name, args = node.name, program[1:]
    if how := input_runner(node.words, stdin_runner):
        found += [(target, how) for operator, target in node.redirects if operator == "<"]
        at = node.pipeline.index(node)
        if at and node.pipeline[at - 1].name == "cat":
            found += [(word, how) for word in node.pipeline[at - 1].program[1:] if not word.startswith("-")]
    for row in registry.entries(name, "code_file"):
        if row.get("runs_written"):
            found += [(file, row.get("read_as_text", "flow")) for file in _row_files(row, args)]
    return tuple(found)


def _row_files(row: dict, args: list[str]) -> list[str]:
    operands, named, folder = [], [], ""
    at = 0
    while at < len(args):
        word, at = args[at], at + 1
        if word in row.get("file_options", ()):
            named += args[at:at + 1]
            at += 1
        elif word in row.get("folder_options", ()):
            folder, at = (args[at] if at < len(args) else ""), at + 1
        elif word in row.get("options_with_value", ()):
            at += 1
        elif not word.startswith("-"):
            operands.append(word)
    if wanted := row.get("subcommands"):
        if not operands or operands[0] not in wanted:
            return []
        operands = operands[1:]
    files = named or (operands if row.get("operand") == "all" else list(row.get("default_files", ())))
    files += [hooks + "/*" for hooks in row.get("default_folders", ())]
    return [os.path.join(folder, file) for file in files]


def _same_file(written: str, run: str) -> bool:
    written, run = os.path.normpath(written), os.path.normpath(run)
    if run.endswith(os.sep + "*"):
        folder = os.path.dirname(written)
        return folder == run[:-2] or folder.endswith(os.sep + run[:-2])
    return written == run


def _in_function(node: line_shape.Node) -> bool:
    """Whether a command stands in the body of a function: it runs when the function is called."""
    while node.parent is not None:
        node = node.parent
        if isinstance(node, line_shape.Group) and node.function:
            return True
    return False


def _written_and_run(flow: line_flow.Flow, start: line_shape.Node, nodes: Sequence[line_shape.Node],
                     stdin_runner: Runner) -> str:
    """How the body is read where a file it is written to is run later on the line, or ""."""
    if not flow.files:
        return ""
    written_files = list(flow.files)
    # A script `cat` or `tee` writes is read as the file a shell is handed (calls.line_writes); what passed through
    # another program is not.
    filtered = any(node.name not in ("cat", "tee") for node in flow.receivers)
    renamers = registry.names_with("writes", copies_content=True) | registry.names_with("moves")
    for node in nodes:
        if isinstance(node, line_shape.Group) or (node.order <= start.order and not _in_function(node)):
            continue
        run = list(files_run(node, stdin_runner))
        program = node.program
        if filtered and program and (node.name in (*shells(), "source", ".") or "/" in program[0]):
            script = program_runs.run_of(list(program), "", None) if node.name in shells() else None
            run.append((script[1] if script else program[1] if node.name in ("source", ".") and program[1:]
                        else program[0], "flow"))
        for file, how in run:
            if any(_same_file(written, file) for written in written_files):
                return how
        if node.name in renamers:
            operands = [word for word in program[1:] if not word.startswith("-")]
            if len(operands) > 1 and any(_same_file(written, each) for written in written_files
                                         for each in operands[:-1]):
                written_files.append(operands[-1])
    return ""


@functools.lru_cache(maxsize=1)
def _shape(line: str) -> line_shape.Group:
    """line_shape.read of a marked line, kept for the reading that follows: how_run and code_takers are handed the
    same one after the other, and neither changes what was read (a Flow only adds what it works out from it)."""
    return line_shape.read(line)


def how_run(line: str, stdin_runner: Runner) -> dict[int, str]:
    """For each mark of `line` whose body the line runs, how the body is read ("flow", "crontab", "recipes",
    "scripts", "strings"). `line` is the command line with a mark where each heredoc opened and no bodies. A line
    the shell could not split gives none."""
    try:
        whole = _shape(line)
    except ValueError:
        return {}
    nodes = list(line_shape.every_node(whole))
    found: dict[int, str] = {}
    unspelled = None
    for start in nodes:
        for word in [*start.words, *(target for _, target in start.redirects)]:
            if not (mark := MARKED.fullmatch(word)):
                continue
            flow = line_flow.Flow(whole, start)
            # What `ssh` is fed directly is read as lines of the other machine by the readers of a command handed
            # on; only what reaches it through another command is added here.
            how = next((how for node in flow.receivers if not (node is start and node.name == "ssh")
                        if (how := input_runner([w for w in node.words if not MARKED.fullmatch(w)], stdin_runner))), "")
            if not how and (any(runs_handed(node, held) for node, held in flow.handed)
                            or any(runs_its_arguments(node, flow.receivers) for node in flow.receivers)):
                how = "flow"
            if not how and (flow.kept or any(node.name in KEEPERS for node in flow.receivers)):
                unspelled = runs_unspelled(nodes, stdin_runner) if unspelled is None else unspelled
                how = "flow" if unspelled else ""
            if how := how or _written_and_run(flow, start, nodes, stdin_runner):
                found[int(mark.group(1))] = how
    return found


#: What a name may be quoted by and stays the same name (`c\at`, `'cat'`), a line joined to the next included.
QUOTING = re.compile(r"""\\\n|[\\'"]""")


def code_takers(line: str) -> dict[int, str]:
    """For each mark of `line` (as how_run takes it) whose body a `cat` or a `tee` passes on to an interpreter that
    takes its code from standard input (`cat <<E | python3`): that interpreter. A shell is how_run's to tell."""
    bare = QUOTING.sub("", line)
    if "cat" not in bare and "tee" not in bare and "$'" not in line:
        return {}
    try:
        whole = _shape(line)
    except ValueError:
        return {}
    found: dict[int, str] = {}
    for start in line_shape.every_node(whole):
        marks = [int(mark.group(1)) for word in start.words if (mark := MARKED.fullmatch(word))]
        if not marks or start.name not in ("cat", "tee"):
            continue
        for node in line_flow.Flow(whole, start).receivers:
            if node is not start and languages.language_of(node.name) not in (None, "shell") \
                    and fed_code.takes_code_from_input(node.words, False):
                found |= dict.fromkeys(marks, node.name)
    return found


def runs_other_language(body: str) -> bool:
    """Whether a body's `#!` line names the interpreter of another language: it is no code of a shell."""
    if not body.startswith("#!"):
        return False
    words = body[2:].split("\n", 1)[0].split()
    if words and os.path.basename(words[0]) == "env":
        words = [word for word in words[1:] if not word.startswith("-")]
    return bool(words) and languages.language_of(words[0]) not in (None, "shell")


def code_of(how: str, body: str) -> str:
    """The command lines of a body that is read as `how` says."""
    if how == "recipes":
        return makefile_recipes.recipe_script(body)
    if how == "scripts":
        try:
            scripts = json.loads(body)["scripts"]
            return "\n".join(str(each) for each in scripts.values())
        except (ValueError, KeyError, TypeError, AttributeError):
            how = "strings"
    if how == "strings":
        strings = [double.replace('\\"', '"') or single for double, single in QUOTED_STRING.findall(body)]
        return "\n".join([body, *strings])
    return body
