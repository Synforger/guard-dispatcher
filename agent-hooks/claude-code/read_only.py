"""Whether a tool call only reads: what still passes while the entry guard cannot judge a call.

fail_closed.py asks it. Pure: it reads no file and imports no other part of the guard, so it answers
when those are broken or gone, and install.sh copies it outside the clone as it is.

The last line is the mark of a complete file (fail_closed.COMPLETE_MARK): what comes before it is
all there. Keep it last.

It knows a short list and nothing else. A call, a word or a piece of shell syntax it does not know
makes the answer no: a read refused here is asked again once the guard is mended, a write passed
here is never judged.
"""

from __future__ import annotations

from typing import NamedTuple

from programs import registry

#: The tools that only read.
READ_TOOLS = frozenset({"Read", "Glob", "Grep", "LS", "NotebookRead"})
#: The commands that only read: a program by its bare name, with None for any arguments, or with the
#: subcommands that read.
READ_COMMANDS: dict[str, frozenset[str] | None] = {
    "cat": None, "cd": None, "date": None, "echo": None, "grep": None, "head": None, "ls": None, "pwd": None,
    "rg": None, "tail": None, "wc": None,
    "git": frozenset({"branch --show-current", "diff", "log", "rev-parse", "show", "status"}),
}
#: `date` also sets the clock from a bare word: only these arguments read it.
DATE_OPTIONS = frozenset({"-u", "-R", "--utc"})
DATE_PREFIXES = ("+", "-I", "--iso-8601", "--rfc-")
SHORTEST_CUT_OPTION = 4
SEPARATORS = ";\n|&"
BLANKS = " \t"
#: What a comment may not hold: a shell that did not read it as a comment would run what follows.
UNSAFE_IN_COMMENT = (";", "&", "|", "<", ">", "`", "$(")
GLOB_CHARACTERS = "*?["


class Word(NamedTuple):
    """One word of a command line as the shell takes it. `open` says the shell may make other words
    of it as it runs (a variable, a glob)."""

    text: str
    open: bool


def reads_only(tool: object, args: object) -> bool:
    """Whether this call can change nothing: a reading tool, or a shell command whose every simple
    command is one of READ_COMMANDS."""
    if not isinstance(tool, str):
        return False
    if tool in READ_TOOLS:
        return True
    if tool != "Bash" or not isinstance(args, dict) or not isinstance(command := args.get("command"), str):
        return False
    found = simple_commands(command)
    return found is not None and all(_command_reads(words) for words in found)


def simple_commands(command: str) -> list[list[Word]] | None:
    """The words of each simple command of a line, or None when the line holds anything this reader
    does not follow: a substitution, a subshell, a brace, an input redirect or a heredoc, an output
    redirect to anything but /dev/null or another stream, a quote left open."""
    if "\0" in command:
        return None
    reader = _Reader(command)
    return reader.commands if reader.read() else None


class _Reader:
    """One pass over a command line, character by character."""

    def __init__(self, line: str) -> None:
        self.line = line
        self.at = 0
        self.commands: list[list[Word]] = []
        self.words: list[Word] = []
        self.text: list[str] | None = None
        self.open = False

    def read(self) -> bool:
        while self.at < len(self.line):
            if not self._step(self.line[self.at]):
                return False
        self._end_command()
        return True

    def _step(self, character: str) -> bool:
        if character in BLANKS:
            self._end_word()
            self.at += 1
        elif character == ">" or self.line.startswith("&>", self.at):
            return self._redirect()
        elif character in SEPARATORS:
            self._end_command()
            self.at += 1
        elif character == "#" and self.text is None:
            return self._comment()
        elif character == "\\":
            return self._escape()
        elif character == "'":
            return self._single_quoted()
        elif character == '"':
            return self._double_quoted()
        elif character == "$":
            if self.line[self.at + 1:self.at + 2] in ("(", "{", "[", "'", '"'):
                return False
            self.open = True
            self._add(character)
        elif character in "`(){}<":
            return False
        else:
            self.open = self.open or character in GLOB_CHARACTERS
            self._add(character)
        return True

    def _add(self, piece: str, taken: int = 1) -> None:
        if self.text is None:
            self.text = []
        self.text.append(piece)
        self.at += taken

    def _end_word(self) -> None:
        if self.text is not None:
            self.words.append(Word("".join(self.text), self.open))
        self.text, self.open = None, False

    def _end_command(self) -> None:
        self._end_word()
        if self.words:
            self.commands.append(self.words)
        self.words = []

    def _comment(self) -> bool:
        end = self.line.find("\n", self.at)
        end = len(self.line) if end < 0 else end
        if any(mark in self.line[self.at:end] for mark in UNSAFE_IN_COMMENT):
            return False
        self.at = end
        return True

    def _escape(self) -> bool:
        following = self.line[self.at + 1:self.at + 2]
        if not following:
            return False
        if following == "\n":
            self.at += 2
        else:
            self._add(following, 2)
        return True

    def _single_quoted(self) -> bool:
        end = self.line.find("'", self.at + 1)
        if end < 0:
            return False
        self._add(self.line[self.at + 1:end], end + 1 - self.at)
        return True

    def _double_quoted(self) -> bool:
        self._add("")
        while self.at < len(self.line):
            character, following = self.line[self.at], self.line[self.at + 1:self.at + 2]
            if character == '"':
                self.at += 1
                return True
            if character == "`" or (character == "$" and following in ("(", "{", "[")):
                return False
            if character == "\\" and following and following in '$`"\\\n':
                self._add("" if following == "\n" else following, 2)
                continue
            self.open = self.open or character == "$"
            self._add(character)
        return False

    def _redirect(self) -> bool:
        """`>`, `>>`, `&>` into /dev/null, and `>&1` / `>&2`, alone or after a stream's number."""
        if self.text is not None and "".join(self.text) in ("1", "2"):
            self.text = None
        self._end_word()
        operator = self.line[self.at:self.at + 2] if self.line.startswith(("&>", ">>"), self.at) else ">"
        self.at += len(operator)
        if self.line[self.at:self.at + 1] == "&":
            # zsh reads `>>&2` as an append to a file named 2: only a lone `>&` copies a stream.
            if operator != ">":
                return False
            target, self.at = self.line[self.at + 1:self.at + 2], self.at + 2
            return target in ("1", "2") and self._word_ends()
        while self.line[self.at:self.at + 1] in (" ", "\t"):
            self.at += 1
        if not self.line.startswith("/dev/null", self.at):
            return False
        self.at += len("/dev/null")
        return self._word_ends()

    def _word_ends(self) -> bool:
        return self.at >= len(self.line) or self.line[self.at] in BLANKS + SEPARATORS


def _command_reads(words: list[Word]) -> bool:
    program, rest = words[0], words[1:]
    if program.open or program.text not in READ_COMMANDS:
        return False
    if program.text == "git":
        return _git_reads(rest)
    if program.text == "date":
        return all(not w.open and (w.text in DATE_OPTIONS or w.text.startswith(DATE_PREFIXES)) for w in rest)
    if program.text == "rg":
        return all(not w.open and not w.text.startswith(tuple(registry.words_of("rg", "runs_rest", "option_values_run"))) for w in _before_paths(rest))
    return True


def _git_reads(words: list[Word]) -> bool:
    """`git [-C <folder>] [--no-pager] <a reading subcommand> ...`: no other option of git's own, since
    `-c` and its like name programs for git to run."""
    at = 0
    while at < len(words) and not words[at].open and words[at].text in ("-C", "--no-pager"):
        if words[at].text == "-C":
            if at + 1 >= len(words) or words[at + 1].open:
                return False
            at += 1
        at += 1
    if at >= len(words) or words[at].open:
        return False
    subcommand, rest = words[at].text, words[at + 1:]
    if subcommand == "branch":
        return [w.text for w in rest] == ["--show-current"]
    if subcommand not in READ_COMMANDS["git"]:
        return False
    return all(not w.open and not _writes_or_runs(w.text) for w in _before_paths(rest))


def _before_paths(words: list[Word]) -> list[Word]:
    """The words an option can stand among: those before a `--`."""
    for at, word in enumerate(words):
        if word.text == "--" and not word.open:
            return words[:at]
    return words


def _git_options_refused() -> frozenset[str]:
    """Long options of git's reading subcommands that write a file or run a program, from the program table.
    git takes a long option cut short, so a beginning of these names counts, from `--` and two letters on."""
    return (registry.words_of("git", "writes", "reading_subcommand_options")
            | registry.words_of("git", "runs_rest", "reading_subcommand_options"))


def _writes_or_runs(word: str) -> bool:
    name = word.split("=", 1)[0]
    return len(name) >= SHORTEST_CUT_OPTION and name.startswith("--") and \
        any(option.startswith(name) for option in _git_options_refused())
# fail-closed: complete
