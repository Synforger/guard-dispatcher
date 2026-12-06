"""The words of a curl command read as curl reads its options: outgoing.py asks it before it reads
what each option sends.

A short option may be joined to its value (`-d@f`) or bundled with others (`-sSd @f`), and a long
option may take the next word as its value whatever that word looks like (`--data '-x'`). Each
option is put in a word of its own with its value as the next word, so the reader that follows
takes a value only after an option that has one. An option curl has and this does not know is
read as unknown, and so refused, rather than guessed.

The tables are from `curl --help all` (curl 8.7.1): an option whose help names an argument
(`<...>` or `[...]`) takes a value.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path

import path_checks
from programs import registry


def _options(key: str) -> frozenset[str]:
    """What the program table says of curl's options (`sends` of curl.toml), from `curl --help all`
    (curl 8.7.1): an option whose help names an argument (`<...>` or `[...]`) takes a value. `short_options_with_value`
    take the rest of the word or the next word, `short_flags` take none, `long_options_with_value` take a value
    after `=` or the next word."""
    return registry.letters_of("curl", "sends", key) if key.startswith("short") else registry.words_of("curl", "sends", key)


@functools.cache
def valued() -> frozenset[str]:
    """Every option that takes a value, as it is written alone (`-d`, `--data`)."""
    return frozenset({f"-{letter}" for letter in _options("short_options_with_value")}
                     | {f"--{name}" for name in _options("long_options_with_value")})


def curl_words(words: list[str]) -> tuple[list[str], str | None]:
    """The words of a curl command with each option a word of its own and its value the next one
    (`-sSd @f` -> `-s -S -d @f`, `--data -x` kept as it is); and why the words cannot be read, when
    an option is none this knows."""
    out, odd, at = words[:1], None, 1
    while at < len(words):
        word = words[at]
        at += 1
        if word == "--":
            out.extend(words[at - 1:])
            break
        if word.startswith("--"):
            name, has_value, _ = word.partition("=")
            out.append(word)
            long = name[2:]
            if long in _options("long_options_with_value"):
                if not has_value and at < len(words):
                    out.append(words[at])
                    at += 1
            elif long not in _options("long_flags") and not (long.startswith("no-") and long[3:] in _options("long_flags")):
                odd = odd or f"a curl option it does not know ({name})"
            continue
        if not word.startswith("-") or word == "-":
            out.append(word)
            continue
        for place, letter in enumerate(word[1:], start=1):
            out.append(f"-{letter}")
            if letter in _options("short_options_with_value"):
                rest = word[place + 1:]
                if rest:
                    out.append(rest)
                elif at < len(words):
                    out.append(words[at])
                    at += 1
                break
            if letter not in _options("short_flags"):
                odd = odd or f"a curl option it does not know ({word})"
                break
    return out, odd


def default_config(words: list[str]) -> Path | None:
    """The config curl reads by itself before the command's own options, or None: with no `-q`
    (`--disable`) as the first option, curl reads `.curlrc` from $CURL_HOME, $XDG_CONFIG_HOME or
    the home folder, and it sends what that file says (`data = "@file"`) though no word of the
    command shows it."""
    first = words[1] if len(words) > 1 else ""
    if first == "--disable" or (first.startswith("-q") and not first.startswith("--")):
        return None
    folders = [os.environ.get("CURL_HOME"), os.environ.get("XDG_CONFIG_HOME"), os.path.expanduser("~")]
    return next((Path(f) / ".curlrc" for f in folders
                 if f and path_checks.is_file(Path(f) / ".curlrc", untold=True)), None)
