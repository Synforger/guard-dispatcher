"""The words a call hands a file of code, put into the code: the reading of a script that writes where its
arguments say (area-guard.py's script_argument_orders). Pure: it reads no file.

The guard reads a script as the code written into the command, and a word handed to it is no path
that code names. A script given what the agent may not write (the guard's settings, a session's
transcript, the folder of transcripts) is read again with its arguments in place: a shell script's
`$1`..`$9`, `$@`, `$*`, `${1:-x}`, a loop over them and a `shift` (`shell_variants`), a Python file's
`sys.argv` (`python_written`, `python_runs`, `python_writes_where_unknown`; code_writes.python reads
the code). The code of an interpreter the guard has no reading of (`writes_where_told`) writes the
words when it uses its arguments and spells a call that writes.

A shell script is also read with its own place and the words it was handed written out
(`with_own_place`), so that what it runs by them (`python3 "$(dirname "$0")/x.py"`, `python3 "$1/x.py"`)
is read as the same call typed. Where that reading is sure to say all the script as it stands does, it is
the only one, but for what judges what is sent: it reads the script as it stands as well (call_reading.every_form).
Where its git runs, that reading has the folder the script takes from its own path written out where it is one value
(`with_own_folder_told`, call_reading.sent_forms). For what it sends, every word that takes its path is written out
where that says all it sends (call_reading.sending_forms).
"""

from __future__ import annotations

import dataclasses
import functools
import os
import re
import shlex
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

import code_options
import code_writes
import destination_words
import opened_loops
from calls import shell_assignments
from calls.languages import SHELL, language_of
from calls.shell_assignments import HeldValues
from calls.source import Source
from path_forms import base_name
from programs import registry
from shell_commands import ASSIGNMENT, Word, _tokens, program_of

#: A positional parameter of a shell script: `$1` `${1}` `${1:-x}` `${1=x}` `$@` `${@}` `$*` `${@:2}`.
POSITIONAL = re.compile(
    r"\$(?:(?P<digit>[1-9])|\{(?P<braced>[1-9])(?::?(?P<operator>[-=])(?P<default>[^}]*))?\}"
    r"|(?P<all>[@*])|\{(?P<every>[@*])(?::(?P<from>\d+))?\})")
#: A `$` kept from the shell that reads the text: an odd number of `\\` stands before it.
ESCAPED_DOLLAR = re.compile(r"(?<!\\)(?:\\\\)*\\\$")
#: `"$@"`: each word is a word of its own, whatever it holds.
QUOTED_EACH = re.compile(r'"\$(?:@|\{@\})"')
#: A word that needs no quoting wherever it stands in a command line.
PLAIN_WORD = re.compile(r"[\w@%+=:,./~-]+")
#: `shift` or `shift 2` standing at the head of a line, alone or ahead of a `;`.
SHIFT_LEADS = re.compile(r"[ \t]*shift(?:[ \t]+(\d+))?[ \t]*(?:;|$)")
#: A line of a script that only sets names, `local a=$1 b="$2"`, `c=$3; d=x`, `set -e`, and that cannot fail: a shell
#: drops the rest of a line, a `shift` in it too, where a name may not be set or an expansion is none (`${x!}`, `$[1/0]`).
#: A name all in capitals is none of these: a shell's own, which may be set to nothing or not at all, are spelled so.
_HELD = r"""\$(?:\w+|[@*#?]|\{\w+(?::?[-+][^}"'`\\$(){\n]*)?\})"""
_VALUE = rf"""(?:"(?:{_HELD}|[^"`\\$\n])*"|'[^'\n]*'|{_HELD}|[^\s"'`\\();&|<>#$])*"""
_NAME = r"(?!(?:[A-Z0-9_]+|argv|status)\b)[A-Za-z_]\w*"
_SETS = rf"(?:(?:local|declare|typeset|export)(?:[ \t]+{_NAME}(?:={_VALUE})?)+|{_NAME}={_VALUE}(?:[ \t]+{_NAME}={_VALUE})*" \
        r"|set[ \t]+-[a-z]+(?:[ \t]+pipefail)?)"
ONLY_SETS = re.compile(rf"[ \t]*(?:{_SETS}(?:[ \t]*;[ \t]*{_SETS})*[ \t]*;?[ \t]*)?(?:(?:^|(?<=[ \t;]))#.*)?")
#: Such settings with a `shift` behind them, at the end of the line or ahead of a `;`. Where all ahead of it is such
#: settings, the shift surely runs, and once.
SHIFT_BEHIND = re.compile(rf"(?P<sets>[ \t]*{_SETS}(?:[ \t]*;[ \t]*{_SETS})*)[ \t]*;[ \t]*shift(?:[ \t]+(?P<by>\d+))?[ \t]*(?:;[ \t]*|$)")
#: A word the shell may make none or several of, or the mark such a word is given (function_calls._bodies).
NOT_ONE_WORD = re.compile(r"[$`*?\[{]|__word_\d+__")
#: The words of a script, taken in any way: by place, by number, all of them, or by a loop that names no list.
TAKES_WORDS = re.compile(r"\$(?:[1-9#@*]|\{[@*#!1-9])|\b(?:for|select)\s+\w+\s*(?:;|\n)\s*do\b")
#: All of them as a command of their own, with what may stand before one (`timeout 55 "$@"`).
RUNS_WORDS = re.compile(r"""(?:\A|[;&|({\n]|\b(?:then|do|else)\b)[ \t]*"""
                        r"""(?:(?:command|exec|nice|nohup|setsid|time|timeout)(?:[ \t]+(?:-[\w=-]+|\d+[smhd]?))*[ \t]+)*"""
                        r""""\$(?:@|\{@\})"(?=[ \t;&|)}\n]|\Z)""")
#: `for f in <list>; do` and `for f; do` (a loop over the arguments themselves).
FOR_LOOP = re.compile(r"\bfor\s+(?P<variable>\w+)(?:\s+in\s+(?P<list>[^;\n]*?))?\s*(?:;|\n)\s*do\b")
#: What takes a shell script's words where they cannot be read from the text.
UNREADABLE = re.compile(r"\bgetopts?\b|\bset\s+--|\$\{!|\beval\b")
#: Words that open and close a block of shell: a `shift` inside one runs a number of times the text does not say.
BLOCK_OPENS = re.compile(r"\b(?:do|then|case)\b|\{|\(\)")
BLOCK_CLOSES = re.compile(r"\b(?:done|fi|esac)\b|\}")


#: A shell script's own path (`$0`, `${BASH_SOURCE[0]}`) and its folder (`${0%/*}`).
OWN_PATH = re.compile(r"\$(?:0(?!\d)|BASH_SOURCE\b|\{(?:0|BASH_SOURCE(?:\[0\])?)(?P<folder>%/\*)?\})")
#: An assignment word.
ASSIGNS = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
#: The folder taken from the script's own path (`$(dirname "$0")`, `${0%/*}`, with plain names or `..` after it), as
#: one word that runs nothing else.
_OWN_FOLDER = (r'''"?(?:\$\(\s*dirname\s+(?:--\s+)?"?\$(?:0|\{0\}|BASH_SOURCE|\{BASH_SOURCE(?:\[0\])?\})"?\s*\)'''
               r'''|\$\{(?:0|BASH_SOURCE(?:\[0\])?)%/\*\})(?:/[\w.-]+)*"?''')
OWN_FOLDER = re.compile(_OWN_FOLDER)
#: An assignment that keeps that folder, or a plain path under it, as `cd` found it, which stays right wherever the
#: script moves.
CAPTURES_FOLDER = re.compile(r'''[A-Za-z_]\w*="?\$\(\s*cd\s+(?:-P\s+)?(?:--\s+)?''' + _OWN_FOLDER
                             + r'''(?:\s*>\s*/dev/null(?:\s+2>&1)?)?\s*(?:&&|;)\s*pwd(?:\s+-P)?\s*\)(?:/[\w.-]+)*"?''')
#: A line that is a comment alone.
COMMENT_LINE = re.compile(r"^[ \t]*#.*", re.MULTILINE)
#: The builtins that move the shell that runs them.
FOLDER_BUILTINS = frozenset({"cd", "pushd", "popd"})
#: The commands that run text of elsewhere in this shell, where it may move.
RUNS_HERE = frozenset({"source", ".", "eval"})
#: The words that may stand before a command's name.
BEFORE_PROGRAM = frozenset({"!", "builtin", "command", "do", "elif", "else", "if", "then", "time", "until", "while", "{"})
#: The words that open a block.
OPENS_BLOCK = frozenset({"case", "for", "function", "if", "select", "until", "while", "{"})
#: What stands before a command that may then not run, or runs beside what moves.
MAY_SKIP = frozenset({"&&", "||", "|", "|&"})
#: A folder written as one word, quoted or not, that nothing is left to fill in.
_WRITTEN = r'''(?:"(?P<quoted>[^"$`]*)"|(?P<bare>[^\s"'$`();&|<>]+))'''
#: `$(dirname <written>)`.
DIRNAME = re.compile(r"\$\(\s*dirname\s+(?:--\s+)?" + _WRITTEN + r"\s*\)")
#: `$(cd <written> && pwd)`: the folder itself.
ENTERED = re.compile(r"\$\(\s*cd\s+(?:-P\s+)?(?:--\s+)?" + _WRITTEN
                     + r"(?:\s*>\s*/dev/null(?:\s+2>&1)?)?\s*(?:&&|;)\s*pwd(?:\s+-P)?\s*\)")
#: A line that sets one variable and does nothing else: its name and the value, quoted or not.
SETS = re.compile(r'''\s*(?:(?:export|readonly|local)\s+)?(?P<name>[A-Za-z_]\w*)=''' + _WRITTEN + r"\s*;?\s*")
#: A command that gives the variable `{name}` a value without `{name}=`: a loop over it, `read` and the other
#: builtins that take names (up to a redirection, whose word is none of them), `printf -v`, `+=`.
SET_ANOTHER_WAY = (r"\b(?:for|select)\s+{name}(?!\w)"
                   r"|\b(?:read|mapfile|readarray|getopts|unset)\b[^\n;&|<>]*(?<![\w$./{{-]){name}(?![\w./-])"
                   r"|\s-v\s+{name}(?!\w)|(?<![\w$]){name}\+=")
#: What moves a script's words on, or takes them where the text does not say.
MOVES_WORDS = re.compile(r"\bshift\b")
#: A line that names awk, whose `$0` and `$1` are awk's own.
AWK = re.compile(r"\bawk\b")
#: A function a script defines: its `$1` is the function's own.
DEFINES_FUNCTION = re.compile(r"\(\s*\)\s*[{(]|\bfunction\s+\w")
#: The names whose own definition would make git run elsewhere than the folder taken from the script's path.
TAKES_FOLDER = frozenset({"cd", "dirname", "git", "pushd", "pwd"})
#: What else may: a new `$0`, an alias, a move a trap makes or what it runs of elsewhere, a function handed to another
#: shell, by the builtin or as the variable that carries it.
TAKES_OVER = re.compile(r"BASH_ARGV0|BASH_FUNC_|\balias\s+(?:-\S+\s+)*[^\s=;&|]+=|\btrap\b[^\n]*(?:\b(?:cd|pushd|popd|source|eval)\b|[\s;&|('\"]\.[ \t])"
                        r"|\bexport\s+-\w*f|\b(?:declare|typeset)\s+-\w*(?:fx|xf)")
#: The builtins that declare: a name an expansion spells for one of them may be any variable's.
DECLARING = frozenset({"declare", "export", "local", "readonly", "typeset"})
#: What may move a script or a command of it: a builtin that does, one that runs text which may, or a program told
#: to change folder. A script called by a relative name that spells none of them stands in one folder all through.
MAY_MOVE = re.compile(r"(?<![\w-])(?:cd|pushd|popd|chdir|source|eval)(?![\w-])"
                      r"|(?<!\S)(?:-[A-Za-z]*C|--chdir|--directory|-execdir|-okdir)"
                      r"|(?:^|[;&|({])[ \t]*\.[ \t]", re.MULTILINE)
#: `PATH` named to be set (`PATH=`, `export PATH`, `read PATH`), not read (`$PATH`): `dirname` may then be another
#: program, and `$(dirname "$0")` another folder.
SETS_PATH = re.compile(r"(?<![\w${])PATH\b")
#: A `git -C`, which moves git alone: what it is handed is read where the script stands.
GIT_FOLDER = re.compile(r"(?<![\w-])git[ \t]+-C(?![\w-])")
#: Where a command begins, for the builtins below: the start of a line, after what joins or opens, or after a word
#: that stands before a command, and any options of that word, assignment words and redirects.
_AT_COMMAND = (r"(?:^|[;&|({)!`]|(?<![\w-])(?:then|do|else|elif|if|while|until|builtin|command|time))"
               r"[ \t]*(?:(?:-[\w-]*|[A-Za-z_]\w*\+?=\S*|\d*[<>]+&?[ \t]*\S+)[ \t]+)*")
#: A builtin that runs text of elsewhere in this shell, or names another program for a word: after it `dirname`,
#: `cd` or the script's own path may be something else. BASH_CMDS and BASH_ALIASES name a program as `hash` does.
REMAPS = re.compile(_AT_COMMAND + r"(?:eval|hash|enable)(?=[ \t]|$)|BASH_(?:CMDS|ALIASES)", re.MULTILINE)
#: Those builtins, and the ones that read a file, as a word of any place: a trap, `mapfile -C` and a name kept for later
#: run one that stands where no command begins.
ANYWHERE = re.compile(r"(?<![\w./-])(?:source|eval|hash|enable)(?![\w./-])|(?:^|[\s;&|({'\"])\.[ \t]", re.MULTILINE)
SOURCES = re.compile(_AT_COMMAND + r"(?:source|\.)(?=[ \t])", re.MULTILINE)
#: What in a sourced file may change where the script that sources it pushes from.
MOVES_SENDER = re.compile(r"(?<![\w-])(?:cd|pushd|popd|git)(?![\w-])|GIT_\w*=")
#: Variables the shell gives a value by itself.
SHELL_KEPT = frozenset({"OLDPWD", "OPTARG", "PWD", "REPLY"})


def with_own_place(code: str, file: Path, words: Sequence[str], *, named: bool) -> tuple[str, bool]:
    """(the shell script read from `file` with its own path, the folder taken from it and, where the text says which
    is which, the words it was handed written out; whether that reading says all the script as it stands does). A
    positional parameter no word was handed for stays as written: an empty one could turn `"$2"/*` into `/*`. An
    `awk` line keeps its own `$0` and `$1`.

    It is not sure to say all where a word it was handed may have been written in (the script as it stands is read
    with them in more ways, `shell_variants`), where the call does not run the file by its name (`named` false:
    `source` and a script fed on standard input have another `$0`), and where it writes its own path anywhere it may
    be read from another folder than the one it was started in (`_stays_put`)."""
    lines = code.splitlines(keepends=True)
    handed = list(words)
    if MOVES_WORDS.search(code) or UNREADABLE.search(code) or DEFINES_FUNCTION.search(code):
        handed = []
    own = str(file)
    for number, line in enumerate(lines):
        if AWK.search(line):
            continue
        if PLAIN_WORD.fullmatch(own):
            line = OWN_PATH.sub(lambda found: os.path.dirname(own) if found["folder"] else own, line)
        lines[number] = _given(line, handed)
    written, set_again = _set_from_own_place(code, _folders_worked_out("".join(lines)))
    sure = not (words and POSITIONAL.search(code)) \
        and (named or not OWN_PATH.search(code)) \
        and _stays_put(code) \
        and not set_again
    return written, sure


@functools.lru_cache(maxsize=32)        # a script run by many commands is asked of each time
def with_run_names(text: str, code: str) -> str:
    """`text` (the script `code`, its own place written out) with the name of each file it runs written out where the
    script settles the variables in it (`F=t; python3 "$F/x.py"`), as a typed line's are (destination_words.with_here).
    A run file is the program where it is a path, else the first operand of a shell, an interpreter or `source`."""
    if "$" not in text and "`" not in text:
        return text
    places: list[tuple[int, int]] = []
    try:
        tokens = _tokens(text, places=places)
    except ValueError:
        return text
    written: list[tuple[int, int, str]] = []
    values: dict[tuple[str, bool], str] = {}    # a name many commands run is settled once
    words: list[Word] = []
    spots: dict[int, tuple[int, int]] = {}      # id of a word -> where the text holds it
    redirected = False
    for token, spot in [*zip(tokens, places), (("break",), None)]:
        if token[0] == "word" and not redirected:
            words.append(token[1])
            spots[id(token[1])] = spot
        redirected = token[0] == "redirect"
        if token[0] not in ("control", "break") or not words:
            continue
        program = program_of(words)[0]
        if program:
            name = base_name(program[0])
            runs = language_of(name) is not None or name in ("source", ".")
            file = next((word for word in program[1:] if not word.startswith("-")), None) if runs else program[0]
            if file is not None and id(file) in spots and ("$" in file or "`" in file):
                if (key := (str(file), file.expands)) not in values:
                    values[key] = destination_words.with_here(file, code)
                value = values[key]
                if value != file and "$" not in value and "`" not in value:
                    written.append((*spots[id(file)], shlex.quote(value)))
        words, spots = [], {}
    for start, end, value in reversed(written):
        text = text[:start] + value + text[end:]
    return text


def with_own_folder_told(code: str, file: Path, *, absolute: bool, bash: bool,
                         stands: Callable[[str], bool], leads: Callable[[str], bool] | None = None) -> str:
    """The shell script with the folder it takes from its own path written out where that decides where git runs:
    the word of `cd` or `pushd`, the word after `git -C`, and the value a variable keeps. What judges a send reads
    this in place of the script as it stands, so a folder is written only where it is one value, and every other
    word stays as written.

    One value means: `stands` takes the folder (it is there to be gone to); `${BASH_SOURCE[0]}` only where `bash`
    runs the script; a `cd` that surely runs, at the top level; a variable nothing else of the script may set, read
    by this shell alone. A script called by a relative name (`absolute` false) has one only up to its first move.

    With `leads`, the script is read for what it sends: every word that takes its path is written out too, where this
    shell fills it in (no `'`, no `\\`) and `leads` takes each path it then spells. That reading says what the script
    sends only when no place is left that takes its path; else the script is given back as it is. Called by a
    relative name it is read so only where nothing in it may move (MAY_MOVE)."""
    own = str(file)
    sends = leads is not None
    # every folder written out is one taken from the script's path: a script that takes none is not read again
    if not (OWN_PATH if sends else OWN_FOLDER).search(code) or not PLAIN_WORD.fullmatch(own) \
            or sends and not absolute and MAY_MOVE.search(code):
        return code
    try:
        places: list[tuple[int, int]] = []
        commands = _top_commands(code, _tokens(code, places=places), places)
    except ValueError:
        return code
    kept = _set_once(code, commands)
    told: list[tuple[int, int, str]] = []

    def with_path(written: str) -> str:
        return _folders_worked_out(OWN_PATH.sub(lambda found: os.path.dirname(own) if found["folder"] else own, written))

    def tell_word(written: str, begin: int, end: int) -> None:
        """Write the script's path into a word this shell fills in, where every path it then spells leads to it."""
        if "'" in written or "\\" in written or "BASH_SOURCE" in written and not bash \
                or "%/*" in written and not absolute:
            return
        worked = with_path(written)
        spelled = re.findall(re.escape(os.path.dirname(own)) + r"(?:/[^\s\"'$`;&|<>()]*)?", worked)
        if all(leads(path) for path in spelled):
            told.append((begin, end, worked))

    def tell(written: str, begin: int, end: int) -> None:
        """Write the folder `written` takes from the script's path over it."""
        # a script called by a bare name has no folder for `${0%/*}` to cut it to
        if "BASH_SOURCE" in written and not bash or "%/*" in written and not absolute:
            return
        try:
            worked = shlex.split(with_path(written))
        except ValueError:
            return
        if len(worked) == 1 and os.path.isabs(worked[0]) and not re.search(r"[$`]", worked[0]) and stands(worked[0]):
            told.append((begin, end, _spelled(worked[0])))

    def kept_here(name: str, written: str, at_: int, end: int) -> bool:
        """Whether every read of `name` takes the value this word gives it."""
        # read where another folder is stood in, a folder kept from a relative name is another
        if not absolute and not CAPTURES_FOLDER.fullmatch(written) \
                and (any(_moves(later.words) for later in commands[at_ + 1:])
                     or MAY_MOVE.search(GIT_FOLDER.sub("git", COMMENT_LINE.sub("", code[end:])))):
            return False
        return not sends or all(read.start() >= end for read in re.finditer(rf"\$(?:\{{[#!]?)?{name}(?!\w)", code)
                                if not _in_comment(code, read.start()))

    in_block = False
    for number, command in enumerate(commands):
        in_block = in_block or command.opens_block
        if in_block and not absolute:
            break
        words = command.words
        program = _program(words)
        at = next((i for i, word in enumerate(words) if word[0] == program), len(words))
        surely = not in_block and not command.conditional
        if os.path.basename(program) == "git":
            if len(words) > at + 2 and words[at + 1][0] == "-C" and OWN_FOLDER.fullmatch(words[at + 2][1]):
                tell(*words[at + 2][1:])
        elif program in ("cd", "pushd"):
            rest = words[at + 1:]
            if surely and not command.redirected and rest and OWN_FOLDER.fullmatch(rest[-1][1]) \
                    and all(word[0] in ("-L", "-P", "--") for word in rest[:-1]):
                tell(*rest[-1][1:])
        elif program in ("", "export", "readonly") and surely:
            for _, written, begin, end in words:
                found = ASSIGNS.match(written)
                if found is None or found[0][:-1] not in kept or not _read_here(code, commands, found[0][:-1]):
                    continue
                if (OWN_FOLDER.fullmatch(written[found.end():]) or CAPTURES_FOLDER.fullmatch(written)) \
                        and kept_here(found[0][:-1], written, number, end):
                    tell(written[found.end():], begin + found.end(), end)
        if sends and program not in ("cd", "pushd"):
            spent = {span for span, _, _ in told}
            for index, (_, written, begin, end) in enumerate(words):
                # what a variable keeps is for kept_here to say, above; `file=@…` after a program sets none
                sets = ASSIGNS.match(written) and (index < at or program in DECLARING)
                if begin not in spent and not sets and OWN_PATH.search(written):
                    tell_word(written, begin, end)
        if not absolute and _moves(words):
            break
    written_out = code
    for begin, end, folder in sorted(told, reverse=True):
        written_out = written_out[:begin] + folder + written_out[end:]
    if sends and OWN_PATH.search(COMMENT_LINE.sub("", written_out)):
        return code
    return written_out


def remaps(code: str, file: Path, *, sends: bool, sourced: Callable[[Path], str | None]) -> bool:
    """Whether the script may change what `dirname`, `cd` or its own path means. With `sends`, by any builtin that
    may (REMAPS, SOURCES, one of them in any other place, or a command only named as it runs). A push is let by a
    file sourced by a path written out, the script's own folder too, that `sourced` reads, that sets nothing of that
    and that the script spells nowhere else."""
    plain = _spelled_plain(code)
    count = len(SOURCES.findall(plain))
    if REMAPS.search(plain) or count and sends:
        return True
    if sends and (ANYWHERE.search(COMMENT_LINE.sub("", code)) or ANYWHERE.search(plain)):
        return True
    if not count and not sends:
        return False
    try:
        places: list[tuple[int, int]] = []
        tokens = _tokens(code, places=places)
    except ValueError:
        return True
    read = 0
    for command in _top_commands(code, tokens, places):
        program = _program(command.words)
        if sends and program.startswith(("$", "`")) and "/" not in program:
            return True
        if program not in (".", "source"):
            continue
        at = next(i for i, word in enumerate(command.words) if word[0] == program)
        path = _written_path(command.words[at + 1][1], file) if at + 1 < len(command.words) else None
        if path is None or plain.count(path.name) != 1 or not _leaves_sender(sourced(path)):
            return True
        read += 1
    # one inside a substitution is none of the commands above
    return read != count


def _spelled_plain(code: str) -> str:
    """The script without its comment lines, and without the quotes and `\\` that may stand inside a name."""
    return re.sub(r"[\\'\"]", "", COMMENT_LINE.sub("", code))


def _written_path(written: str, file: Path) -> Path | None:
    """The one file a written word names, the script's own path written into it; None where it is not spelled out."""
    if "'" in written and OWN_PATH.search(written):
        return None
    own = str(file)
    try:
        words = shlex.split(_folders_worked_out(OWN_PATH.sub(
            lambda found: os.path.dirname(own) if found["folder"] else own, written)))
    except ValueError:
        return None
    if len(words) != 1 or not os.path.isabs(words[0]) or re.search(r"[$`*?\[{]", words[0]):
        return None
    return Path(words[0])


def _leaves_sender(text: str | None) -> bool:
    """Whether a sourced file that was read sets nothing that changes where a push is sent from."""
    if text is None:
        return False
    plain = _spelled_plain(text)
    return not any(found.search(plain) for found in (REMAPS, SOURCES, MOVES_SENDER, SETS_PATH))


def _in_comment(code: str, at: int) -> bool:
    return any(found.start() <= at < found.end() for found in COMMENT_LINE.finditer(code))


def _read_here(code: str, commands: Sequence[_TopCommand], name: str) -> bool:
    """Whether the shell of the script fills in every read of `name`: each stands in a word of its commands that holds
    no `'` and no `\\`, or in a comment. Another shell, handed the text (`bash -c '…$H'`, a heredoc), has the name
    empty unless it was handed on."""
    reads = [found.start() for found in re.finditer(rf"\$(?:\{{[#!]?)?{name}(?!\w)", code)]
    if not reads:
        return True
    filled = [found.span() for found in COMMENT_LINE.finditer(code)]
    filled += [(begin, end) for command in commands for _, written, begin, end in command.words
               if "'" not in written and "\\" not in written]
    return all(any(begin <= read < end for begin, end in filled) for read in reads)


def _set_once(code: str, commands: Sequence[_TopCommand]) -> frozenset[str]:
    """The variables the script sets in one place and no other way: none where it may set a name it does not spell."""
    steps = list(shell_assignments.steps(code))
    spelled = any(_program(command.words) in DECLARING and any(word.startswith("$") for word, *_ in command.words)
                  for command in commands)
    if spelled or any(step.kind == "opaque" for step in steps):
        return frozenset()
    names = [step.word.partition("=")[0].rstrip("+") for step in steps if step.kind == "set"]
    return frozenset(name for name in names if names.count(name) == 1) - SHELL_KEPT


def handed_calls(held: HeldValues, at: int, before: Sequence[str], call: Sequence[str]) -> list[list[str]]:
    """The calls the command `at` of a line makes of `call`, a program and its words, with what the line spells
    written out: a word that uses a variable as each value it may hold (the script's own path too), and the words
    `xargs` (among `before`, what stands ahead of the program) reads from an `echo` or a `printf`. Code handed by
    an option (`-c`) stays as typed: it is a command line of its own, or a language's."""
    code = {each.at + 1 for each in code_options.code_words(base_name(call[0]), list(call[1:]))}
    out: list[list[str]] = []
    for made in held.xargs_calls(at, before, call) or [list(call)]:
        runs = held.runs_of(made[0]) if made else []
        out += [[*run, *rest] for run in runs for rest in held.variants(made[1:])] \
            or held.variants(made, keep=code)
    return out[:opened_loops.MOST_COMMANDS]


def held_lines(held: HeldValues, before: Sequence[str], call: Sequence[str]) -> list[str]:
    """The command lines a call runs that the line holds in a variable, written out as the shell runs them: where a
    variable stands for the program (`c="git commit -n"; $c`), or hands a shell its `-c` line. `before` is what
    stands ahead of the program. They are read beside the line as typed, never in its place."""
    programs = held.lines_of(call[0])
    hands_a_line = SHELL.fullmatch(base_name(call[0])) \
        and code_options.stands(base_name(call[0]), call[1:]) and any(held.lines_of(word) for word in call[1:])
    if not programs and not hands_a_line:
        return []
    return [" ".join(map(_typed, [*before, *program, *arguments]))
            for program in programs or [[call[0]]]
            for arguments in held.variants(call[1:])][:opened_loops.MOST_COMMANDS]


def _typed(word: str) -> str:
    """A word written back into a command line as one word; a `$` left in it is still filled in as the line runs."""
    assigned = ASSIGNMENT.fullmatch(word)
    name, equals, value = word.partition("=") if assigned else ("", "", word)
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return name + equals + (f'"{escaped}"' if "$" in value else shlex.quote(value))


def shell_variants(source: Source, *, shifts: bool = True) -> tuple[list[str], bool]:
    """(the script written out with the words in place, once for each word a loop over the arguments
    takes, whether the script uses its arguments in a way the text does not say).

    `$1`..`$9` are the n-th word (empty when there is none; `${1:-x}` is `x` then), `$@` and `$*` all of
    them, `${@:n}` those from the n-th. A `shift` on a line of its own at the top of the script moves the
    words on from there. A `shift` inside a block, `getopts`, `set --`, `${!n}` and `eval` take the
    words where the text does not say: the second value is True. Without `shifts` no `shift` takes a word away.

    A `\\$1` is not this shell's: it is handed on, and the script is written out with it kept. The shell
    it is handed to is often given the same words (`bash -c "rm \\$1" _ "$1"`), which no reading follows,
    so the script is also written out with it filled: what is written is not lost, and a send whose
    folder the other shell names stays untold."""
    code, words = source.text, list(source.arguments)
    texts: list[str] = []
    unreadable = False
    for keep_escaped in ([True, False] if ESCAPED_DOLLAR.search(code) else [True]):
        filled, shifted_in_a_block = _without_shifts(code, words, keep_escaped) if shifts \
            else (_filled(code, words, keep_escaped), False)
        texts.append(filled)
        unreadable = shifted_in_a_block or bool(UNREADABLE.search(code))
        for loop in FOR_LOOP.finditer(filled):
            listed = loop.group("list")
            if listed is not None and not _loops_over_words(listed, words):
                continue
            try:
                items = shlex.split(listed) if listed is not None else list(words)
            except ValueError:
                return texts, True
            variable = re.escape(loop.group("variable"))
            for item in items:
                texts.append(re.sub(rf"\$\{{{variable}\}}|\${variable}\b",
                                    lambda found: found[0] if keep_escaped and _escaped(found) else _spelled(item),
                                    filled))
    return texts, unreadable


def shifted_variants(source: Source, taken: int) -> list[str]:
    """The script written out (shell_variants) for a call whose first `taken` words may be gone where the text does not
    say: with each `shift` applied to the words left, and with none applied, since one of them may be what took the
    words away."""
    left = dataclasses.replace(source, arguments=source.arguments[taken:])
    return list(dict.fromkeys([*shell_variants(left)[0], *shell_variants(left, shifts=False)[0]]))


def python_written(source: Source, *, operands: bool = True) -> str:
    """The source of every part of Python code that can name a file it writes, with `sys.argv[n]` written
    out as the word the call hands it (code_writes.python.written_with_arguments)."""
    return code_writes.python.written_with_arguments(source.text, list(source.arguments), operands=operands)


def python_runs(source: Source) -> list[str]:
    """The command lines a Python file runs, with `sys.argv[n]` written out as the word the call hands it."""
    return code_writes.python.commands_run(code_writes.python.with_arguments(source.text, list(source.arguments)))


def python_writes_where_unknown(source: Source) -> bool:
    """Whether a Python file writes somewhere its code alone does not say, once handed the call's words."""
    return code_writes.python.writes_where_unknown(source.text, list(source.arguments))


def uses_arguments(source: Source) -> bool:
    """Whether code of an interpreter the guard has no reading of takes its arguments."""
    pattern = registry.regex(source.program, "code", "uses_arguments")      # how the interpreter's code takes its arguments
    return pattern is not None and bool(pattern.search(source.text))


def writes_where_told(source: Source) -> bool:
    """Whether code of an interpreter the guard has no reading of takes its arguments and spells a
    call that writes a file or runs a program: then it may write any word it is handed."""
    pattern = registry.regex(source.program, "code", "writes_calls")      # the spellings of a call that writes a file or runs a program
    return uses_arguments(source) and pattern is not None and bool(pattern.search(source.text))


def candidates(words: Sequence[str]) -> list[str]:
    """What each word may name: the word, and what follows an `=` in it (`--out=<path>`)."""
    return [part for word in words for part in (word, word.partition("=")[2]) if part]


def _spelled(word: str) -> str:
    """The word as one shell word. An apostrophe is written `'\\''`, not `'"'"'`: the double quote of that spelling
    would end a string the word is put into (`echo "stopped: $1"`), and the line after it would be read wrongly."""
    return word if PLAIN_WORD.fullmatch(word) else "'" + word.replace("'", "'\\''") + "'"


def _escaped(match: re.Match[str]) -> bool:
    """Whether the `$` the match starts at is kept from the shell reading the text: an odd number of `\\` before
    it. It stays for whatever reads it next (`bash -c "cd \\$1"` hands its own shell a `$1`)."""
    before = match.string[:match.start()]
    return (len(before) - len(before.rstrip("\\"))) % 2 == 1


def _filled(text: str, words: list[str], keep_escaped: bool) -> str:
    """The text with each positional parameter written out from `words`; with `keep_escaped`, a `\\$1` stays."""
    def fill(match: re.Match[str]) -> str:
        if keep_escaped and _escaped(match):
            return match[0]
        number = match["digit"] or match["braced"]
        if number:
            given = words[int(number) - 1] if int(number) <= len(words) else ""
            if match["operator"] and not given:
                return match["default"]
            return _spelled(given) if given else ""
        start = int(match["from"] or 1) - 1 if match["every"] else 0
        return " ".join(_spelled(word) for word in words[start:])

    return POSITIONAL.sub(fill, QUOTED_EACH.sub(lambda _: " ".join(_spelled(word) for word in words), text))


def _given(text: str, words: list[str]) -> str:
    """The text with the positional parameters that `words` hold written out, and every other one as it was, one kept
    from this shell (`\\$1`) too."""
    if not words:
        return text

    def fill(match: re.Match[str]) -> str:
        if _escaped(match):
            return match[0]
        number = int(match["digit"] or match["braced"] or 0)
        if not number:
            return _filled(match.group(0), words, keep_escaped=True)
        return _spelled(words[number - 1]) if number <= len(words) and words[number - 1] else match.group(0)

    return POSITIONAL.sub(fill, QUOTED_EACH.sub(lambda _: " ".join(_spelled(word) for word in words), text))


def _folders_worked_out(text: str) -> str:
    """The text with each `$(dirname <path>)` and `$(cd <folder> && pwd)` of a written path replaced by the folder,
    the inner ones first."""
    def written(match: re.Match[str]) -> str:
        return match["quoted"] if match["quoted"] is not None else match["bare"]

    while True:
        worked = DIRNAME.sub(lambda match: _spelled(os.path.dirname(written(match)) or "."), text)
        worked = ENTERED.sub(lambda match: _spelled(written(match)), worked)
        if worked == text:
            return text
        text = worked


def _stays_put(code: str) -> bool:
    """Whether every place the script writes its own path is sure to be read from the folder it was started in. `$0`
    is the name the call gave, so read in another folder a relative one names another file, and what moves may be
    anywhere: a substitution, `env -C`, a shell fed a heredoc, another script handed the path. So the places that are
    sure are named, and any other makes the answer no. Sure are, at the top level and not beside `||`, `&&`, `|` or
    `&` nor redirected: the folder taken from the path and kept as `$(cd <folder> && pwd)` gives it, ahead of the
    first move, and that folder, or a file in it, as what the first move takes (`cd`, `pushd`, `source`)."""
    try:
        places: list[tuple[int, int]] = []
        tokens = _tokens(code, places=places)
    except ValueError:
        return False
    sure: list[tuple[int, int]] = [found.span() for found in COMMENT_LINE.finditer(code)]
    in_block = False
    for command in _top_commands(code, tokens, places):
        in_block = in_block or command.opens_block
        moves = _moves(command.words)
        if not (in_block or command.conditional or command.redirected):
            allowed, words = (OWN_FOLDER, _moves_by(command.words)) if moves else (CAPTURES_FOLDER, command.words)
            sure += [(begin, end) for _, written, begin, end in words if allowed.fullmatch(written)]
        if moves:
            break
    return all(_on_an_awk_line(code, *own.span()) or any(begin <= own.start() < end for begin, end in sure)
               for own in OWN_PATH.finditer(code))


class _TopCommand(NamedTuple):
    words: tuple[tuple[str, str, int, int], ...]    # (as the shell reads it, as written, where it starts and ends)
    opens_block: bool                               # a block begins here, ahead of or with this command
    conditional: bool                               # joined by `&&`, `||`, `|` or `&`, so it may not run here
    redirected: bool


def _top_commands(code: str, tokens: list[tuple], places: list[tuple[int, int]]) -> list[_TopCommand]:
    """The commands of the script's own lines in the order they stand. A command line inside a substitution is not
    one of them: what it moves ends with it."""
    commands: list[_TopCommand] = []
    words: list[tuple[str, str, int, int]] = []
    opens, redirected, before = False, False, ""

    def ended(after: str) -> None:
        nonlocal words, opens, redirected, before
        if words:
            opens = opens or any(str(word) in OPENS_BLOCK for word, *_ in words)
            commands.append(_TopCommand(tuple(words), opens, before in MAY_SKIP or after in ("|", "|&", "&"), redirected))
            opens = False
        words, redirected, before = [], False, after

    for token, (begin, end) in zip(tokens, places):
        if token[0] == "word":
            words.append((str(token[1]), code[begin:end], begin, end))
        elif token[0] == "redirect":
            redirected = True
        elif token[0] == "control":
            ended(token[1])
            opens = opens or token[1] == "("
        elif token[0] == "break":
            ended(";" if words else before)
    ended("")
    return commands


def _program(words: tuple[tuple[str, str, int, int], ...]) -> str:
    """The command's name: its first word past the words that stand before one, and past assignments."""
    return next((word for word, written, *_ in words if word not in BEFORE_PROGRAM and not ASSIGNS.match(written)), "")


def _moves(words: tuple[tuple[str, str, int, int], ...]) -> bool:
    """Whether the command may move the script: `cd`, `pushd` or `popd` anywhere among its words, or a name that runs
    text of elsewhere in this shell (`source`, `eval`) or is only known as it runs (`$CD`)."""
    if any(word in FOLDER_BUILTINS for word, *_ in words):
        return True
    name = _program(words)
    return name in RUNS_HERE or name.startswith(("$", "`")) and "/" not in name


def _moves_by(words: tuple[tuple[str, str, int, int], ...]) -> tuple[tuple[str, str, int, int], ...]:
    """The words of a command that moves the script which are read before it does, and are spent on the move: where
    `cd` or `pushd` goes, and the file `source` reads (not what that file is handed, which it may read after a move)."""
    program = _program(words)
    if program in ("cd", "pushd"):
        return words
    if program in (".", "source"):
        return tuple(after for before, after in zip(words, words[1:]) if before[0] == program)
    return ()


def _on_an_awk_line(code: str, begin: int, end: int) -> bool:
    """Whether the text from `begin` to `end` stands on one line, one that writing out leaves alone."""
    if "\n" in code[begin:end]:
        return False
    after = code.find("\n", end)
    return bool(AWK.search(code[code.rfind("\n", 0, begin) + 1:after if after >= 0 else len(code)]))


def _set_from_own_place(code: str, written: str) -> tuple[str, bool]:
    """(`written` (the script `code` with its place and words written out) with the variables set from them written
    out too: `HERE=<folder>` and then `$HERE/x.py`, whether one of them is also given a value some other way). Only a
    variable the script sets once by `NAME=`, on a line of its own, whose value the writing out changed: every other
    one is read as the script spells it. Where a loop, `read` and the like set the name again, a use written out
    may stand for another value, so the script as it stands says more."""
    lines = written.splitlines(keepends=True)
    as_spelled = code.splitlines(keepends=True)
    values: dict[str, str] = {}
    set_again = False
    for number, line in enumerate(lines):
        for name, value in values.items():
            line = re.sub(rf"\$\{{{name}\}}|\${name}(?!\w)", lambda _: value, line)
        lines[number] = line
        found = SETS.fullmatch(line.rstrip("\n"))
        if found is None or (number < len(as_spelled) and lines[number] == as_spelled[number]):
            continue
        name = found["name"]
        once = len(re.findall(rf"(?<![\w$]){name}=", code)) == 1
        set_again = set_again or not once or re.search(SET_ANOTHER_WAY.format(name=name), code) is not None
        if once:
            values[name] = found["quoted"] if found["quoted"] is not None else found["bare"]
    return "".join(lines), set_again


def _shift_runs(ahead: str, count: int, left: list[str]) -> bool:
    """Whether a `shift` ahead of a `;` surely runs: enough words are left, and the text ahead of it ends no line in
    a joining operator, holds no heredoc and leaves no string open."""
    if count > len(left) or "<<" in ahead or re.search(r"(?:\\|&&|\|)\s*\Z", ahead):
        return False
    try:
        shlex.split(ahead)
    except ValueError:
        return False
    return True


def _takes_told_words(found: re.Match[str], left: list[str], rest: str) -> bool:
    """Whether the shift `found` (SHIFT_BEHIND) surely takes away the words the text says, out of those `left`. Each word
    is one for sure; or those taken away are, and `rest`, what runs behind the shift, only runs the others as a command
    (`"$@"`), which is then read as the same words typed. Anywhere else a word that may come to none or to several moves
    the places of those behind it, in this script or in what it hands them to."""
    count = int(found["by"] or 1)
    if count > len(left) or any(map(NOT_ONE_WORD.search, left[:count])):
        return False
    return not any(map(NOT_ONE_WORD.search, left[count:])) or not TAKES_WORDS.search(RUNS_WORDS.sub("", rest)) \
        and all(int(place) <= count for place in re.findall(r"\$\{?(\d)", found["sets"])) and "#" not in found["sets"]


def _without_shifts(code: str, words: list[str], keep_escaped: bool) -> tuple[str, bool]:
    """(the script with each `shift` at its top level applied to what follows it, and whether one sits
    inside a block). The words of each stretch are written out here; the rest of the text is not touched."""
    depth, left, out, inside = 0, list(words), [], False
    opening = True      # only names were set so far
    before = ""
    # a line ends where the shell ends it: splitlines() also cuts at a form feed or a carriage return in a comment
    for line in code.removesuffix("\n").split("\n"):
        shifted, ahead, before = False, before, before + line + "\n"
        sets: list[str] = []        # what the line sets ahead of a shift of its own
        while opening and (found := SHIFT_BEHIND.match(line)) \
                and _takes_told_words(found, left, line[found.end():] + "\n" + code[len(before):]):
            sets.append(_filled(found["sets"], left, keep_escaped))
            left, line = left[int(found["by"] or 1):], line[found.end():]
        if sets and not line.strip():
            out.append(";".join(sets))
            continue
        while depth == 0 and (shift := SHIFT_LEADS.match(line)):
            if line[shift.end():].strip() and not _shift_runs(ahead, int(shift.group(1) or 1), left):
                break
            left = left[int(shift.group(1) or 1):]
            line, shifted = line[shift.end():], True
        opening = opening and ONLY_SETS.fullmatch(line) is not None
        if shifted and not sets and not line.strip():
            continue
        inside = inside or bool(re.search(r"\bshift\b", line))
        out.append("; ".join([*sets, _filled(line, left, keep_escaped)]))
        depth += len(BLOCK_OPENS.findall(line)) - len(BLOCK_CLOSES.findall(line))
        depth = max(depth, 0)
    return "\n".join(out), inside


def _loops_over_words(listed: str, words: list[str]) -> bool:
    """Whether the list a loop runs over (with the words already written in) holds one of them."""
    try:
        return any(item in words for item in shlex.split(listed))
    except ValueError:
        return True
