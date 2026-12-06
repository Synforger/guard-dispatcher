"""How one reading of the file a call runs is taken: the code of the file, with the words handed to it.

A reading is (the program the readers read the code as, the code, the words after the file). The code is the
file as the disk holds it, or, when a command line is being judged (calls.line), with what that line
writes there added. A shell given its code on standard input by a heredoc, a here-string or a pipe from
`cat`, `echo` or `printf` runs that text. A file the line writes in a way that holds no text in it (a
download, `sed -i`) is read as the disk holds it. What is not read: a file larger than texts.MAX_BYTES,
one that is not text (a compiled AppleScript), and what the code imports or starts in turn.
"""

from __future__ import annotations

from pathlib import Path

from calls import program_runs, texts
from calls.call import Call
from calls.languages import kind_row
from calls.line import Line

Reading = tuple[str, str, tuple[str, ...]]


def reading_of(call: Call, line: Line | None) -> Reading | None:
    """The reading of the file `call` runs with what `line` writes and feeds (as the disk alone holds it
    when `line` is None), or None when no such code is found."""
    found = program_runs.run_of(list(call.words), call.cwd, line)
    if found is None:
        return None
    kind, name, arguments = found
    if name == program_runs.STDIN or texts.closes_heredoc(name, call.cwd, line):
        fed = [texts.text(file, call.cwd, line) for file in call.fed] if call.fed else texts.fed_texts(kind, line)
        text = None if not fed or None in fed else "\n".join(fed)
    else:
        text = texts.text(name, call.cwd, line)
    return None if text is None else (kind_row(kind)["read_as"], text, tuple(arguments))


def file_named(call: Call, line: Line | None) -> Path | None:
    """The one file the code `call` runs is read from -- the file handed to the program, or the one
    fed on its standard input -- or None for no file, and for several fed."""
    found = program_runs.run_of(list(call.words), call.cwd, line)
    if found is None:
        return None
    name = found[1]
    if name == program_runs.STDIN or texts.closes_heredoc(name, call.cwd, line):
        if len(call.fed) != 1:
            return None
        name = call.fed[0]
    return texts.resolved(name, call.cwd)
