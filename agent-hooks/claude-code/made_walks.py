"""The walks of a command line into what the line makes itself: a folder it links, copies or moves and then
reads holds what the source holds, and is not there yet when the line is judged. area-guard.py
(recursive_reads) reads what a line makes with `made_by`, adds the links of each command it steps through
(`with_links`) and looks for a walked folder in `places`."""

from __future__ import annotations

import os
from pathlib import Path

import relative_links
from calls import line_writes
from programs import registry


def made_by(line: str, cwd: str) -> dict[str, list[str]]:
    """What `line`, run from `cwd`, makes from another place (calls.line_writes): each real path, and the
    real paths it is made from."""
    return line_writes.of(line, cwd).copies


def with_links(made: dict[str, list[str]], words: list[str], here: str) -> dict[str, list[str]]:
    """`made`, with the links a command makes when it is a symbolic `ln` (its words from the program on) run
    in `here`: wherever it stands in the line (`then ln -s …`), and also with the link's name left out."""
    if not words or os.path.basename(words[0]) != "ln" or not _symbolic(words[1:]):
        return made
    options, operands, folder = iter(words[1:]), [], None
    for word in options:
        if word in ("-t", "--target-directory"):
            folder = next(options, None)
        elif word.startswith("--target-directory="):
            folder = word.partition("=")[2]
        elif not word.startswith("-"):
            operands.append(word)
    if folder is None and len(operands) > 1:
        last = os.path.join(here, os.path.expanduser(operands[-1]))
        if len(operands) == 2 and not os.path.isdir(last):
            links = [(operands[0], last)]
        else:
            links = [(source, os.path.join(last, os.path.basename(source.rstrip("/")))) for source in operands[:-1]]
    else:
        into = os.path.join(here, os.path.expanduser(folder or "."))
        links = [(source, os.path.join(into, os.path.basename(source.rstrip("/")))) for source in operands]
    added = dict(made)
    relative = relative_links.is_relative("ln", words[1:])
    for source, link in links:
        place = os.path.join(os.path.realpath(os.path.dirname(link)), os.path.basename(link.rstrip("/")))
        # A relative source is read from the folder the link stands in; with -r also from where the command stands.
        stood = [os.path.dirname(place), here] if relative else [os.path.dirname(place)]
        targets = [os.path.realpath(os.path.join(folder, os.path.expanduser(source))) for folder in stood]
        added[place] = [*added.get(place, []), *targets]
    return added


def places(folder: Path, made: dict[str, list[str]]) -> list[Path]:
    """`folder`, and the same place under the source of each thing of `made` it lies at or under."""
    return [folder, *(Path(source) / folder.relative_to(target)
                      for target, sources in made.items() if folder.is_relative_to(target)
                      for source in sources)]


def _symbolic(args: list[str]) -> bool:
    letters = registry.letters_of("ln", "writes", "symbolic_letters")
    long_options = registry.words_of("ln", "writes", "symbolic_long")
    return any(word in long_options or (word.startswith("-") and not word.startswith("--") and letters & set(word[1:]))
               for word in args)
