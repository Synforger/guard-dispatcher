"""The steps of a Bash command line, built from mvdan/sh's syntax tree of it (judgement only: no file,
no process).

shfmt_tree.py runs `shfmt --to-json` and hands the tree here; scripts/_internal/tree_parallel.py compares
the steps with those of area-guard.py's own reader. No hook calls this yet: the guard still reads lines
with its own reader until the two have run side by side.

A step is what area-guard.py's `Step` holds -- (words, redirections, here-string, the operator that ends
it) -- plus what the tree knows and that reader does not: how deep it stands, whether it stands inside a
substitution, and the heredocs that feed it. The steps come in the order that reader gives them after
`in_run_order`: the commands inside a substitution stand ahead of the command whose word holds it,
between a `(` step and a `)` step, so that a reader that tracks the folder sees them as a subshell.
Shell keywords, a compound command's header and the name of a function are no steps: the tree has them
as nodes.

Positions in the tree are byte offsets into the UTF-8 of the line, so the line is held as bytes.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from shell_commands import Word

#: The redirections that duplicate a descriptor (`2>&1`, `<&3`) and name no file: area-guard.py's
#: reader leaves them out of a step's redirections.
DUPLICATES = frozenset({">&", "<&"})
HEREDOC_OPERATORS = frozenset({"<<", "<<-"})
HERE_STRING = "<<<"
#: The node types that open a command line of its own inside a word.
SUBSTITUTIONS = frozenset({"CmdSubst", "ProcSubst"})
#: The fields of a compound command that hold its statements: read as statements, not as words.
STATEMENT_FIELDS = frozenset({"Stmts", "Cond", "Then", "Do", "Body", "Stmt"})
#: The node types of a simple command: each is one step.
SIMPLE_COMMANDS = frozenset({"CallExpr", "DeclClause", "LetClause", "TestClause"})
#: Characters that make an unquoted literal a pattern the shell expands into file names.
GLOB = re.compile(r"[*?]|\[[^\]]+\]|\{[^{}]*(?:,|\.\.)[^{}]*\}")
#: The escapes of a `$'...'` string (bash's ANSI-C quoting) that stand for one character.
ANSI_C = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
          "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}
ANSI_C_NUMBER = re.compile(r"\\(?:([0-7]{1,3})|x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|c(.))")
#: The characters a backslash escapes inside double quotes and an unquoted heredoc body.
DOUBLE_ESCAPES = frozenset('$`"\\')
#: The bytes that end an operator of a `[[ ... ]]` test in the line.
TEST_OPERATOR_ENDS = frozenset(b" \t\n")


class TreeHeredoc(NamedTuple):
    """A heredoc of a step: its body as written, whether its delimiter is quoted (the shell fills
    nothing in), and, when it feeds a lone `cat` inside a substitution, the words of the command that
    holds the substitution (`eval "$(cat <<EOF`): the one that runs what `cat` writes."""

    body: str
    quoted: bool
    holder: tuple[str, ...] | None


class TreeStep(NamedTuple):
    """A simple command of the line, shaped as area-guard.py's Step, with what the tree adds."""

    words: list[Word]
    redirects: list[tuple[str, str]]
    here: str | None
    ended_by: str
    depth: int
    in_substitution: bool
    heredocs: list[TreeHeredoc]


class ShellTree:
    """One command line and shfmt's syntax tree of it (its File node, read in the bash dialect)."""

    def __init__(self, tree: dict[str, Any], source: bytes) -> None:
        self.tree = tree
        self.source = source
        self._steps: list[TreeStep] = []

    def steps(self) -> list[TreeStep]:
        """Every step of the line, in run order; the last one is ended by nothing. Raises ValueError on
        a node this reader has no reading for."""
        self._steps = []
        self._statements(self.tree.get("Stmts") or [], depth=0, in_substitution=False)
        if self._steps:
            self._steps[-1] = self._steps[-1]._replace(ended_by="")
        return self._steps

    # --- statements -----------------------------------------------------------------------------

    def _statements(self, statements: list[dict], *, depth: int, in_substitution: bool,
                    holder: tuple[str, ...] | None = None) -> None:
        for statement in statements:
            self._statement(statement, "&" if statement.get("Background") else ";", depth=depth,
                            in_substitution=in_substitution, holder=holder)

    def _statement(self, statement: dict, ended_by: str, *, depth: int, in_substitution: bool,
                   holder: tuple[str, ...] | None = None) -> None:
        command = statement.get("Cmd")
        redirects = statement.get("Redirs") or []
        kind = command.get("Type") if command else None
        if kind is None or kind in SIMPLE_COMMANDS:
            self._simple(command, redirects, ended_by, depth=depth, in_substitution=in_substitution, holder=holder)
            return
        if kind == "BinaryCmd":
            # `a | b && c`: each side is a statement; the right one ends as the whole does.
            self._statement(command["X"], command["Op"], depth=depth, in_substitution=in_substitution, holder=holder)
            self._statement(command["Y"], ended_by, depth=depth, in_substitution=in_substitution, holder=holder)
            return
        self._compound(command, depth=depth, in_substitution=in_substitution)
        if redirects:
            # A compound command's redirections stand after its body, as a step of their own.
            self._substitutions_of(redirects, depth=depth, in_substitution=in_substitution)
            out, here, heredocs = self._redirections(redirects, [], holder)
            self._steps.append(TreeStep([], out, here, ended_by, depth, in_substitution, heredocs))
        else:
            # What ends a compound command (`done |`, `fi &&`) ends an empty step after its body, where
            # area-guard.py's reader has the closing keyword: a reader of pipes sees it there.
            self._steps.append(TreeStep([], [], None, ended_by, depth, in_substitution, []))

    def _compound(self, command: dict, *, depth: int, in_substitution: bool) -> None:
        kind = command["Type"]
        inner = {"depth": depth, "in_substitution": in_substitution}
        if kind == "Subshell":
            self._group(command.get("Stmts") or [], depth=depth + 1, in_substitution=in_substitution)
        elif kind == "Block":
            self._statements(command.get("Stmts") or [], **inner)
        elif kind == "IfClause":
            clause = command
            while clause:
                self._statements(clause.get("Cond") or [], **inner)
                self._statements(clause.get("Then") or [], **inner)
                clause = clause.get("Else")
        elif kind == "WhileClause":
            self._statements(command.get("Cond") or [], **inner)
            self._statements(command.get("Do") or [], **inner)
        elif kind == "ForClause":
            self._substitutions_of(command.get("Loop"), **inner)
            self._statements(command.get("Do") or [], **inner)
        elif kind == "CaseClause":
            self._substitutions_of(command.get("Word"), **inner)
            for item in command.get("Items") or []:
                self._substitutions_of(item.get("Patterns"), **inner)
                self._statements(item.get("Stmts") or [], **inner)
        elif kind == "FuncDecl":
            # The body is read as if it ran: what a function would do is judged where it is defined.
            self._statement(command["Body"], ";", **inner)
        elif kind in ("CoprocClause", "TimeClause"):
            if command.get("Stmt"):
                self._statement(command["Stmt"], ";", **inner)
        elif kind == "ArithmCmd":
            self._substitutions_of(command.get("X"), **inner)
        else:
            raise ValueError(f"no reading for a {kind} node")

    def _group(self, statements: list[dict], *, depth: int, in_substitution: bool,
               holder: tuple[str, ...] | None = None) -> None:
        self._steps.append(TreeStep([], [], None, "(", depth, in_substitution, []))
        self._statements(statements, depth=depth, in_substitution=in_substitution, holder=holder)
        self._steps.append(TreeStep([], [], None, ")", depth, in_substitution, []))

    def _substitutions_of(self, node: Any, *, depth: int, in_substitution: bool,
                          holder: tuple[str, ...] | None = None) -> None:
        """Each command line inside a substitution under `node`, as a group ahead of what holds it."""
        if isinstance(node, list):
            for item in node:
                self._substitutions_of(item, depth=depth, in_substitution=in_substitution, holder=holder)
        elif isinstance(node, dict):
            if node.get("Type") in SUBSTITUTIONS:
                self._group(node.get("Stmts") or [], depth=depth + 1, in_substitution=True, holder=holder)
                return
            for key, value in node.items():
                if key not in STATEMENT_FIELDS:
                    self._substitutions_of(value, depth=depth, in_substitution=in_substitution, holder=holder)

    # --- simple commands ------------------------------------------------------------------------

    def _simple(self, command: dict | None, redirects: list[dict], ended_by: str, *, depth: int,
                in_substitution: bool, holder: tuple[str, ...] | None) -> None:
        words = self._command_words(command) if command else []
        self._substitutions_of([command, redirects] if command else redirects, depth=depth,
                               in_substitution=in_substitution, holder=tuple(words))
        out, here, heredocs = self._redirections(redirects, words, holder)
        self._steps.append(TreeStep(words, out, here, ended_by, depth, in_substitution, heredocs))

    def _command_words(self, command: dict) -> list[Word]:
        kind = command["Type"]
        if kind == "CallExpr":
            return [*(self._assignment(a) for a in command.get("Assigns") or []),
                    *(self._word(w) for w in command.get("Args") or [])]
        if kind == "DeclClause":
            return [Word(command["Variant"]["Value"]), *(self._assignment(a) for a in command.get("Args") or [])]
        if kind == "LetClause":
            return [Word("let"), *(Word(self._text(x), expands=True) for x in command.get("Exprs") or [])]
        # TestClause: `[[ ... ]]` as the words between its brackets, each operand and operator a word.
        return [Word("[["), *self._test_words(command["X"]), Word("]]")]

    def _test_words(self, node: dict) -> list[Word]:
        kind = node.get("Type")
        if kind == "BinaryTest":
            return [*self._test_words(node["X"]), self._operator(node), *self._test_words(node["Y"])]
        if kind == "UnaryTest":
            return [self._operator(node), *self._test_words(node["X"])]
        if kind == "ParenTest":
            return [Word("("), *self._test_words(node["X"]), Word(")")]
        return [self._word(node)]

    def _operator(self, node: dict) -> Word:
        """The operator of a test as written: the tree gives its position, not its text."""
        start = end = node["OpPos"]["Offset"]
        while end < len(self.source) and self.source[end] not in TEST_OPERATOR_ENDS:
            end += 1
        return Word(self.source[start:end].decode("utf-8", "replace"))

    def _redirections(self, redirects: list[dict], words: list[Word], holder: tuple[str, ...] | None
                      ) -> tuple[list[tuple[str, str]], str | None, list[TreeHeredoc]]:
        """(the redirections that name a file or a heredoc, the here-string, the heredocs)."""
        out: list[tuple[str, str]] = []
        here: str | None = None
        heredocs: list[TreeHeredoc] = []
        for redirect in redirects:
            operator = redirect["Op"]
            target = self._word(redirect["Word"]) if redirect.get("Word") else Word("")
            if operator == HERE_STRING:
                here = str(target)
            elif operator in HEREDOC_OPERATORS:
                out.append(("<<", str(target)))
                heredocs.append(self._heredoc(redirect, words, holder))
            elif operator not in DUPLICATES:
                out.append((operator, str(target)))
        return out, here, heredocs

    def _heredoc(self, redirect: dict, words: list[Word], holder: tuple[str, ...] | None) -> TreeHeredoc:
        body = redirect.get("Hdoc")
        # The body runs up to the line that closes it (ClosePos); the node's own end is past that line.
        closes = (redirect.get("ClosePos") or {}).get("Offset")
        if not body:
            text = ""
        elif not closes:
            text = self._text(body)
        else:
            text = self.source[body["Pos"]["Offset"]:closes].decode("utf-8", "replace")
        delimiter = redirect["Word"]
        quoted = any(part["Type"] in ("SglQuoted", "DblQuoted") for part in delimiter.get("Parts") or []) or \
            "\\" in self._text(delimiter)
        lone_cat = len(words) == 1 and words[0].rsplit("/", 1)[-1] == "cat"
        return TreeHeredoc(text, quoted, holder if lone_cat else None)

    # --- words ----------------------------------------------------------------------------------

    def _text(self, node: dict) -> str:
        return self.source[node["Pos"]["Offset"]:node["End"]["Offset"]].decode("utf-8", "replace")

    def _assignment(self, assign: dict) -> Word:
        """An assignment as one word (`A=1`, `F=(a b)`, `a[0]+=x`), or the bare name or option of a
        declaring command (`export A`, `local -a`)."""
        value = assign.get("Value")
        if assign.get("Naked"):
            return self._word(value) if value and not assign.get("Name") else Word(assign["Name"]["Value"])
        if assign.get("Array"):
            return Word(self._text(assign), expands=True)
        if not value:
            return Word(self._text(assign))
        head = self.source[assign["Pos"]["Offset"]:value["Pos"]["Offset"]].decode("utf-8", "replace")
        word = self._word(value)
        return Word(head + word, expands=word.expands, globs=word.globs)

    def _word(self, word: dict) -> Word:
        """A Word node as the program gets it: quotes and the backslashes the shell takes out removed,
        what the shell fills in left as it is written."""
        text: list[str] = []
        expands = globs = False
        for part in word.get("Parts") or []:
            kind = part["Type"]
            if kind == "Lit":
                literal = part.get("Value", "")
                globs |= bool(GLOB.search(literal))
                text.append(_unescaped(literal))
            elif kind == "SglQuoted":
                value = part.get("Value", "")
                text.append(_ansi_c(value) if part.get("Dollar") else value)
            elif kind == "DblQuoted":
                inner, filled = self._double_quoted(part)
                text.append(inner)
                expands |= filled
            elif kind == "ExtGlob":
                text.append(self._text(part))
                globs = True
            else:   # ParamExp, CmdSubst, ArithmExp, ProcSubst: filled in as the command runs
                text.append(self._text(part))
                expands = True
        return Word("".join(text), expands=expands, globs=globs)

    def _double_quoted(self, quoted: dict) -> tuple[str, bool]:
        """(the text inside double quotes as the program gets it, whether the shell fills part of it in)."""
        text: list[str] = []
        filled = False
        for part in quoted.get("Parts") or []:
            if part["Type"] == "Lit":
                text.append(_unescaped(part.get("Value", ""), DOUBLE_ESCAPES))
            else:
                text.append(self._text(part))
                filled = True
        return "".join(text), filled


def _unescaped(literal: str, escapes: frozenset[str] | None = None) -> str:
    """A literal with the backslashes the shell takes out removed: before any character outside
    quotes, before one of `escapes` inside double quotes; a backslash before a line break joins lines."""
    out: list[str] = []
    at = 0
    while at < len(literal):
        char = literal[at]
        if char == "\\" and at + 1 < len(literal):
            follows = literal[at + 1]
            if follows == "\n":
                pass
            elif escapes is None or follows in escapes:
                out.append(follows)
            else:
                out.append(literal[at:at + 2])
            at += 2
            continue
        out.append(char)
        at += 1
    return "".join(out)


def _ansi_c(body: str) -> str:
    """The text of a `$'...'` string's body, its escapes read as bash reads them."""
    out: list[str] = []
    at = 0
    while at < len(body):
        if body[at] != "\\" or at + 1 >= len(body):
            out.append(body[at])
            at += 1
            continue
        if (number := ANSI_C_NUMBER.match(body, at)) is not None:
            octal, hexadecimal, short, long, control = number.groups()
            if control is not None:
                out.append(chr(ord(control) & 0x1F))
            else:
                out.append(chr(int(octal, 8) if octal else int(hexadecimal or short or long, 16)))
            at = number.end()
            continue
        follows = body[at + 1]
        out.append(ANSI_C.get(follows, "\\" + follows))
        at += 2
    return "".join(out)
