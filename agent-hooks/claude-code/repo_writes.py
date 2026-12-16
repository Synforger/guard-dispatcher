"""Which calls of a program write the words they are handed into the repository they run in (a commit's message, a note, a tag, a stash's message).

Used by `area-guard.py` (`git_puts_text`), which writes the repository's folder as a place the call writes, so that the words
the call is handed are held to the word list of the area the repository lies in, as the text of a file written there is. The
`writes` rows of the program table with `puts_text = true` say which subcommands do, and by what words: `write_verbs` (the
first word that is no option is one of them), `write_words` (one of them stands anywhere in the call), `read_words` (one of
them stands: the call only lists) and `words_needed` (a call with no word at all only lists). A row with none of these
writes whatever its words are (`commit`). Nothing here reads a file or runs a command.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from programs import registry  # noqa: E402


def is_given(word: str, wanted: frozenset[str]) -> bool:
    """Whether a word of a call is one of the options or words wanted: as it stands, or a long option with a value (`--message=x`)."""
    return word in wanted or word.partition("=")[0] in wanted


def first_word(rest: Sequence[str], options_with_value: frozenset[str]) -> str:
    """The first word of a call that is no option and no option's value (`add` of `git notes --ref x add`), or ''."""
    skipping = False
    for word in rest:
        if skipping:
            skipping = False
        elif word in options_with_value:
            skipping = True
        elif not word.startswith("-"):
            return word
    return ""


def puts_text(program: str, subcommand: str, rest: Sequence[str]) -> bool:
    """Whether a call of `program` with this subcommand and the words after it writes the words it is handed into its repository."""
    def listed(key: str) -> frozenset[str]:
        return registry.words_of(program, "writes", key, subcommand=subcommand, puts_text=True)

    if program not in registry.names_with("writes", subcommand=subcommand, puts_text=True):
        return False
    if write_verbs := listed("write_verbs"):
        return first_word(rest, listed("options_with_value")) in write_verbs
    if write_words := listed("write_words"):
        return any(is_given(word, write_words) for word in rest)
    if any(is_given(word, listed("read_words")) for word in rest):
        return False
    lists_when_bare = program in registry.names_with("writes", subcommand=subcommand, puts_text=True, words_needed=True)
    return bool(rest) or not lists_when_bare
