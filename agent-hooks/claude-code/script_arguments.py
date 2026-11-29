"""A script read with the words a command hands it in place: for the files it writes where its
arguments say (area-guard.py's script_argument_orders) and for the folders it sends from
(area-guard.py's send_places, `for_sends`). Pure: it reads no file.

The guard reads a script as the code written into the command, and a word handed to it is no path
that code names. A script given what the agent may not write (the guard's settings, a session's
transcript, the folder of transcripts) is read again with its arguments in place: a shell script's
`$1`..`$9`, `$@`, `$*`, `${1:-x}`, a loop over them and a `shift` (`shell_variants`), a Python file's
`sys.argv` (code_writes.python). The code of an interpreter the guard has no reading of
(`writes_where_told`) writes the words when it uses its arguments and spells a call that writes.
"""

from __future__ import annotations

import re
import shlex

#: A positional parameter of a shell script: `$1` `${1}` `${1:-x}` `${1=x}` `$@` `${@}` `$*` `${@:2}`.
POSITIONAL = re.compile(
    r"\$(?:(?P<digit>[1-9])|\{(?P<braced>[1-9])(?::?(?P<operator>[-=])(?P<default>[^}]*))?\}"
    r"|(?P<all>[@*])|\{(?P<every>[@*])(?::(?P<from>\d+))?\})")
#: `"$@"`: each word is a word of its own, whatever it holds.
QUOTED_EACH = re.compile(r'"\$(?:@|\{@\})"')
#: A word that needs no quoting wherever it stands in a command line.
PLAIN_WORD = re.compile(r"[\w@%+=:,./~-]+")
#: `shift` or `shift 2` standing alone on a line.
SHIFT_LINE = re.compile(r"\s*shift(?:\s+(\d+))?\s*;?\s*")
#: `for f in <list>; do` and `for f; do` (a loop over the arguments themselves).
FOR_LOOP = re.compile(r"\bfor\s+(?P<variable>\w+)(?:\s+in\s+(?P<list>[^;\n]*?))?\s*(?:;|\n)\s*do\b")
#: What takes a shell script's words where they cannot be read from the text.
UNREADABLE = re.compile(r"\bgetopts?\b|\bset\s+--|\$\{!|\beval\b")
#: Words that open and close a block of shell: a `shift` inside one runs a number of times the text does not say.
BLOCK_OPENS = re.compile(r"\b(?:do|then|case)\b|\{|\(\)")
BLOCK_CLOSES = re.compile(r"\b(?:done|fi|esac)\b|\}")
#: `$#`, how many words there are.
COUNT = re.compile(r"\$#|\$\{#\}")
#: An `if` on one line whose condition is a test: `if [ … ]; then`, `if [[ … ]]; then`, `if test …; then`.
IF_TEST = re.compile(r"\s*if\s+(?:\[\[\s+(.*?)\s+\]\]|\[\s+(.*?)\s+\]|test\s+(.*?))\s*;\s*then\s*")
#: What keeps the body of such an `if` from being read as the commands it runs one after another.
NOT_STRAIGHT = re.compile(r"\b(?:if|then|elif|else|fi|do|done|case|esac)\b|\(\)")
#: A word the shell has yet to write out: a variable, a substitution, a pattern or a brace list.
UNWRITTEN = re.compile(r"[$`*?\[]|\{[^{}]*(?:,|\.\.)[^{}]*\}")
#: A function's definition: the `$1` of its body is its own.
DEFINES_FUNCTION = re.compile(r"(?m)(?:^|[;&|{(]|\b(?:then|do|else)\b)[ \t]*"
                              r"(?:function[ \t]+[\w:.-]+|[A-Za-z_][\w:.-]*[ \t]*\([ \t]*\))")
#: A `set` where a command starts, and the words it is given.
SET_COMMAND = re.compile(r"(?m)(?:^|[;&|{(]|\b(?:then|do|else)\b)[ \t]*set\b([^\n;&|)]*)")
#: The start of a heredoc, and whether its delimiter is quoted (its body is then expanded by no one here).
HEREDOC = re.compile(r"<<-?[ \t]*(?P<quote>['\"\\]?)(?P<word>[\w.-]+)['\"]?")

#: Per interpreter the guard has no reading of: how its code takes its arguments, and the spellings of a
#: call that writes a file or runs a program (which may write any).
_USES_ARGUMENTS = {
    "node": re.compile(r"process\.argv|Deno\.args|Bun\.argv"),
    "ruby": re.compile(r"\bARGV\b|\bARGF\b"),
    "perl": re.compile(r"@ARGV|\$ARGV|\bARGV\b|\bshift\b|<>"),
    "php": re.compile(r"\$argv|\$_SERVER\s*\[\s*['\"]argv"),
    "osascript": re.compile(r"\bon\s+run\b|\bargv\b"),
}
_WRITES = {
    "node": re.compile(r"\b(?:writeFile|appendFile|createWriteStream|rm|rmdir|unlink|rename|copyFile|cp|truncate|"
                       r"mkdir|symlink|link|chmod|open|exec|execFile|spawn|fork|write)(?:Sync)?\b|child_process"),
    "ruby": re.compile(r"File\.(?:write|binwrite|open|new|delete|unlink|rename|truncate|chmod|symlink)|FileUtils|"
                       r"IO\.(?:write|binwrite|popen)|\.write\b|\bsystem\b|\bexec\b|`|%x|Open3|Dir\.(?:rmdir|mkdir)"),
    "perl": re.compile(r"\bopen\b[^;]*['\"]\s*\+?[>|]|\b(?:unlink|rename|rmdir|mkdir|system|exec|syswrite|chmod|"
                       r"symlink|truncate)\b|`|File::(?:Copy|Path|Slurp)|\bcopy\b|\bmove\b"),
    "php": re.compile(r"\b(?:file_put_contents|fopen|fwrite|unlink|rename|copy|rmdir|mkdir|chmod|symlink|exec|"
                      r"system|shell_exec|passthru|proc_open|popen)\b"),
    "osascript": re.compile(r"\bdo\s+shell\s+script\b|\bwrite\b|\bdelete\b|\bmove\b|\bduplicate\b|\bmake\b"),
}


def shell_variants(code: str, words: list[str]) -> tuple[list[str], bool]:
    """(the script written out with the words in place, once for each word a loop over the arguments
    takes, whether the script uses its arguments in a way the text does not say).

    `$1`..`$9` are the n-th word (empty when there is none; `${1:-x}` is `x` then), `$@` and `$*` all of
    them, `${@:n}` those from the n-th. A `shift` on a line of its own at the top of the script moves the
    words on from there. A `shift` inside a block, `getopts`, `set --`, `${!n}` and `eval` take the
    words where the text does not say: the second value is True."""
    filled, shifted_in_a_block = _without_shifts(code, words)
    texts = [filled]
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
            texts.append(re.sub(rf"\$\{{{variable}\}}|\${variable}\b", lambda _: _spelled(item), filled))
    return texts, unreadable


def for_sends(code: str, words: list[str]) -> str | None:
    """The script with the words a command writes for it in place, as the reading of its sends takes
    it, or None where the text does not say what its parameters are: no word, a word the shell has yet
    to write out or one that would need quoting (inside the script's own quotes it would name another
    folder), a function defined, a form of UNREADABLE or a `set` that gives new words, a `shift` the
    words do not decide, or quoting that cannot be followed. What this shell expands nothing in (a
    single-quoted string, a comment, the body of a heredoc with a quoted delimiter) stays as it is. A
    `shift` in the body of an `if` is decided where the condition compares one positional parameter
    with a written text."""
    if not words or any(UNWRITTEN.search(word) or (word and not PLAIN_WORD.fullmatch(word)) for word in words) \
            or UNREADABLE.search(code):
        return None
    aside = _without_literals(code)
    if aside is None or DEFINES_FUNCTION.search(aside[0]) \
            or any(_gives_words(found[1].split()) for found in SET_COMMAND.finditer(aside[0])):
        return None
    filled, undecided = _without_shifts(aside[0], words, sends=True)
    if undecided:
        return None
    return re.sub("\x00(\\d+)\x00", lambda found: aside[1][int(found[1])], filled)


def _gives_words(words: list[str]) -> bool:
    """Whether the words of a `set` hold more than options, so that it gives new positional parameters."""
    takes_name = False
    for word in words:
        if takes_name:
            takes_name = False
        elif word.startswith(("<", ">")):
            break
        elif word in ("-", "--") or not word.startswith(("-", "+")):
            return True
        else:
            takes_name = word.endswith("o")         # `-o pipefail`, `-euo pipefail`
    return False


def uses_arguments(program: str, code: str) -> bool:
    """Whether code of an interpreter the guard has no reading of takes its arguments."""
    pattern = _USES_ARGUMENTS.get(program)
    return pattern is not None and bool(pattern.search(code))


def writes_where_told(program: str, code: str) -> bool:
    """Whether code of an interpreter the guard has no reading of takes its arguments and spells a
    call that writes a file or runs a program: then it may write any word it is handed."""
    pattern = _WRITES.get(program)
    return uses_arguments(program, code) and pattern is not None and bool(pattern.search(code))


def candidates(words: list[str]) -> list[str]:
    """What each word may name: the word, and what follows an `=` in it (`--out=<path>`)."""
    return [part for word in words for part in (word, word.partition("=")[2]) if part]


def _spelled(word: str) -> str:
    return word if PLAIN_WORD.fullmatch(word) else shlex.quote(word)


def _filled(text: str, words: list[str]) -> str:
    """The text with each positional parameter written out from `words`."""
    def fill(match: re.Match[str]) -> str:
        number = match["digit"] or match["braced"]
        if number:
            given = words[int(number) - 1] if int(number) <= len(words) else ""
            if match["operator"] and not given:
                return match["default"]
            return _spelled(given) if given else ""
        start = int(match["from"] or 1) - 1 if match["every"] else 0
        return " ".join(_spelled(word) for word in words[start:])

    return POSITIONAL.sub(fill, QUOTED_EACH.sub(lambda _: " ".join(_spelled(word) for word in words), text))


def _without_shifts(code: str, words: list[str], *, sends: bool = False) -> tuple[str, bool]:
    """(the script with each `shift` at its top level applied to what follows it, and whether one sits
    inside a block). The words of each stretch are written out here; the rest of the text is not
    touched. With `sends`, `$#` is written out too, and a `shift` in the body of an `if` the words
    decide (_decided_body) is applied or left out as that says."""
    depth, left, out, inside = 0, list(words), [], False
    decided: dict[int, bool] = {}       # the lines of a decided body, and whether it runs
    lines = code.splitlines()
    for at, line in enumerate(lines):
        if sends and depth == 0:
            decided.update(_decided_body(lines, at, left))
        shift = SHIFT_LINE.fullmatch(line)
        if shift and (depth == 0 or at in decided):
            if decided.get(at, True):
                left = left[int(shift.group(1) or 1):]
            continue
        inside = inside or bool(re.search(r"\bshift\b", line))
        out.append(_filled(COUNT.sub(str(len(left)), line) if sends else line, left))
        depth += len(BLOCK_OPENS.findall(line)) - len(BLOCK_CLOSES.findall(line))
        depth = max(depth, 0)
    return "\n".join(out), inside


def _decided_body(lines: list[str], at: int, words: list[str]) -> dict[int, bool]:
    """The lines of the body of the `if` that opens at line `at`, each with whether the body runs, where
    the words decide it: the condition compares one positional parameter with a written text (`=`,
    `==`, `!=`), and the body is commands one after another up to its `fi`, with no `else`. Else none."""
    found = IF_TEST.fullmatch(lines[at])
    if not found:
        return {}
    try:
        parts = shlex.split(next(group for group in found.groups() if group is not None))
    except ValueError:
        return {}
    if len(parts) != 3 or parts[1] not in ("=", "==", "!="):
        return {}
    sides = [(POSITIONAL.fullmatch(side), side) for side in (parts[0], parts[2])]
    taken = [match for match, _ in sides if match and (match["digit"] or match["braced"]) and not match["default"]]
    written = [side for match, side in sides if not match and not UNWRITTEN.search(side) and "\x00" not in side]
    if len(taken) != 1 or len(written) != 1:
        return {}
    number = int(taken[0]["digit"] or taken[0]["braced"])
    given = words[number - 1] if number <= len(words) else ""
    runs = (given == written[0]) != (parts[1] == "!=")
    for end in range(at + 1, len(lines)):
        if re.fullmatch(r"\s*fi\s*;?\s*", lines[end]):
            return dict.fromkeys(range(at + 1, end), runs)
        if NOT_STRAIGHT.search(lines[end]):
            break
    return {}


def _without_literals(code: str) -> tuple[str, list[str]] | None:
    """(the script with each stretch this shell expands nothing in, comments among them, put aside as
    `\\0<n>\\0`, the stretches), or None where the quoting cannot be followed to the end."""
    stack, spans, waiting = [""], [], []
    at = 0
    while at < len(code):
        char = code[at]
        if char == "\\":
            at += 2
            continue
        if code.startswith("$(", at):
            stack.append("(")
            at += 2
            continue
        if stack[-1] == '"':
            if char == '"':
                stack.pop()
        elif char == '"':
            stack.append('"')
        elif char == "'" or code.startswith("$'", at):
            start = at + (2 if char == "$" else 1)
            closing = re.compile(r"(?:[^'\\]|\\.)*'" if char == "$" else r"[^']*'", re.S).match(code, start)
            if not closing:
                return None
            spans.append((start, closing.end() - 1))
            at = closing.end()
            continue
        elif char == "#" and (at == 0 or code[at - 1] in " \t\n;&|()"):
            end = code.find("\n", at)
            end = len(code) if end < 0 else end
            spans.append((at, end))
            at = end
            continue
        elif char == "(":
            stack.append("(")
        elif char == ")" and stack[-1] == "(":
            stack.pop()
        elif code.startswith("<<<", at):
            at += 3
            continue
        elif char == "<" and (opening := HEREDOC.match(code, at)):
            waiting.append((opening["word"], bool(opening["quote"])))
            at = opening.end()
            continue
        elif char == "\n" and waiting:
            at += 1
            for word, literal in waiting:
                end_line = re.compile(rf"^\t*{re.escape(word)}$", re.M).search(code, at)
                if not end_line:
                    return None
                if literal:
                    spans.append((at, end_line.start()))
                at = end_line.end()
            waiting = []
            continue
        at += 1
    if len(stack) > 1 or waiting:
        return None
    pieces, last = [], 0
    for number, (start, end) in enumerate(spans):
        pieces += [code[last:start], f"\x00{number}\x00"]
        last = end
    return "".join([*pieces, code[last:]]), [code[start:end] for start, end in spans]


def _loops_over_words(listed: str, words: list[str]) -> bool:
    """Whether the list a loop runs over (with the words already written in) holds one of them."""
    try:
        return any(item in words for item in shlex.split(listed))
    except ValueError:
        return True
