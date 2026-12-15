"""Whether a call that makes symbolic links names each source from where the command stands (GNU `ln -r`, `--relative`),
asked of the options the program table's `writes` row names (`relative_letters`, `relative_long`; a long option given as the
start of one, `--rel`, is read as that one: registry.long_forms). Without the option a
symbolic link's source is read from the folder the link stands in. area-guard.py (link_made), made_walks.py
(with_links) and calls/line_writes.py (_copied) read such a source from both places."""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable

from programs import registry


def is_relative(program: str, args: Iterable[str]) -> bool:
    """Whether `args`, up to a `--`, hold an option of `program` that makes its symbolic links relative."""
    letters = registry.letters_of(program, "writes", "relative_letters")
    long_options = registry.words_of(program, "writes", "relative_long")
    return any(word in long_options or (re.fullmatch(r"-[A-Za-z]+", word) is not None and bool(letters & set(word[1:])))
               for word in itertools.takewhile(lambda each: each != "--", registry.long_forms(program, "writes", args)))
