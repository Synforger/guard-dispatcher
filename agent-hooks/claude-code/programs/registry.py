"""The program table: what each program does with its arguments, read from the TOML files beside this one.

One file per program (`tar.toml`), one per call of a language (`python/os.walk.toml`). A file says
which of the seventeen kinds of work the program does and how its arguments are used (see
`_template.toml`); no code is written for a program. The readers of the guard (area-guard.py,
outgoing.py, credentials.py, ...) ask this module instead of keeping a list of names of their own.

The table is read once per process (`load`). A row with no file is `None`: the callers decide what an
unknown program means.
"""

from __future__ import annotations

import functools
import json
import os
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

FOLDER = Path(__file__).resolve().parent

#: The kinds of work a program does, with the key every kind of entry may carry. A file that names any
#: other table is refused, so a new kind is a decision here and in `_template.toml`, not a typo.
KINDS = ("runs_rest", "code", "code_file", "stdin_code", "no_exec", "writes", "removes", "moves", "links",
         "unpacks_into", "archive", "reads", "walks", "sends", "changes_credential", "skips_hooks", "carries_text")
#: The fields of a file that are not a kind.
FIELDS = ("names", "call", "values")


class ProgramRow(NamedTuple):
    """What one program (or one call of a language) does: its names, and per kind the entries."""

    names: tuple[str, ...]
    language: str                                         # "" for a program of the shell
    entries: Mapping[str, tuple[Mapping[str, Any], ...]]  # kind -> entries, each a table of keys
    values: tuple[str, ...]                               # arguments read as values, not as paths


def _entries(kind: str, raw: Any) -> tuple[Mapping[str, Any], ...]:
    """The entries of one kind as written: a table, a list of tables, or bare words (kept as `words`)."""
    if isinstance(raw, dict):
        return (raw,)
    if isinstance(raw, list) and all(isinstance(item, dict) for item in raw):
        return tuple(raw)
    if isinstance(raw, (str, list)):
        return ({"words": raw if isinstance(raw, list) else [raw]},)
    raise ValueError(f"{kind}: expected a table, a list of tables or words, got {raw!r}")


def _row(path: Path, language: str) -> ProgramRow:
    """One file as a row; refuses a table that is not a kind, and a file with no name."""
    try:
        import tomllib      # loaded here: a hook that finds the saved table fresh never parses a file
    except ImportError as error:
        raise RuntimeError("the program table is read with tomllib, which Python 3.11 brings") from error
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    unknown = sorted(set(raw) - set(KINDS) - set(FIELDS))
    if unknown:
        raise ValueError(f"{path.name}: not a kind: {', '.join(unknown)}")
    if ("call" in raw) == ("names" in raw):
        raise ValueError(f"{path.name}: write `names` (a program) or `call` (a call of a language), one of them")
    names = tuple(raw["names"]) if "names" in raw else (raw["call"],)
    return ProgramRow(names, language,
                      {kind: _entries(kind, raw[kind]) for kind in KINDS if kind in raw},
                      tuple(raw.get("values", ())))


def _files() -> list[tuple[str, str, os.stat_result]]:
    """The files of the table as (language, path, its stat): the programs of the shell first, then each
    language's calls, each folder in the order of its names."""
    found: list[tuple[str, str, os.stat_result]] = []
    folders: list[tuple[str, str]] = []
    with os.scandir(FOLDER) as listing:
        for entry in listing:
            if entry.name.startswith(("_", ".")):
                continue
            if entry.is_dir():
                folders.append((entry.name, entry.path))
            elif entry.name.endswith(".toml"):
                found.append(("", entry.path, entry.stat()))
    found.sort(key=lambda item: item[1])
    for language, folder in sorted(folders):
        with os.scandir(folder) as listing:
            found.extend(sorted(((language, entry.path, entry.stat()) for entry in listing if entry.name.endswith(".toml")),
                                key=lambda item: item[1]))
    return found


def _saved_path() -> Path:
    return FOLDER / "__pycache__" / f"table-{sys.implementation.cache_tag}.json"


def _read_saved(signature: list[str]) -> tuple[ProgramRow, ...] | None:
    """The table as the last process saved it, when no file has changed since (its size and time are the
    `signature`); None when there is none or it is stale."""
    try:
        saved = json.loads(_saved_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if saved.get("signature") != signature:
        return None
    return tuple(ProgramRow(tuple(names), language, {kind: tuple(items) for kind, items in found.items()}, tuple(values))
                 for names, language, found, values in saved["rows"])


def _save(signature: list[str], rows: tuple[ProgramRow, ...]) -> None:
    """Keep the parsed table beside the files, so the next process reads one file instead of two hundred."""
    path = _saved_path()
    try:
        path.parent.mkdir(exist_ok=True)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps({"signature": signature, "rows": [[list(r.names), r.language, r.entries, list(r.values)]
                                                                           for r in rows]}), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        pass            # a table that cannot be saved is parsed again next time


@functools.cache
def load() -> tuple[ProgramRow, ...]:
    """Every row of the table, the programs of the shell first and then the calls of each language. Read
    from the files once per change of them, from the saved table otherwise."""
    files = _files()
    signature = [f"{language}/{os.path.basename(path)}:{stat.st_mtime_ns}:{stat.st_size}" for language, path, stat in files]
    rows = _read_saved(signature)
    if rows is None:
        rows = tuple(_row(Path(path), language) for language, path, _ in files)
        _save(signature, rows)
    return rows


@functools.cache
def _by_name() -> Mapping[tuple[str, str], ProgramRow]:
    """The rows by (language, name); a name two rows claim is refused."""
    found: dict[tuple[str, str], ProgramRow] = {}
    for row_ in load():
        for name in row_.names:
            if (row_.language, name) in found:
                raise ValueError(f"{row_.language or 'shell'}: {name} is in two files of the program table")
            found[(row_.language, name)] = row_
    return found


def row(name: str, *, language: str = "") -> ProgramRow | None:
    """The row of a program (or of a call of `language`), or None when the table does not know it."""
    return _by_name().get((language, name))


def _matches(entry: Mapping[str, Any], keys: Mapping[str, Any]) -> bool:
    """Whether an entry carries every key asked for, as the value or as one of the listed values. A key
    asked for as None is one the entry does not carry; asked for as a tuple, any of its values will do."""
    for key, wanted in keys.items():
        have = entry.get(key)
        options = wanted if isinstance(wanted, tuple) else (wanted,)
        if not any(have == option or (isinstance(have, list) and option in have) for option in options):
            return False
    return True


def names_with(kind: str, /, *, language: str = "", **keys: Any) -> frozenset[str]:
    """The names of the programs that have an entry of `kind` carrying `keys` (any entry when none)."""
    return _names_with_any((kind,), language, tuple(sorted(keys.items())))


def names_with_any(kinds: Iterable[str], /, *, language: str = "", **keys: Any) -> frozenset[str]:
    """The names of the programs that have an entry of any of `kinds` carrying `keys`."""
    return _names_with_any(tuple(kinds), language, tuple(sorted(keys.items())))


@functools.cache
def _names_with_any(kinds: tuple[str, ...], language: str, keys: tuple[tuple[str, Any], ...]) -> frozenset[str]:
    wanted = dict(keys)
    return frozenset(name for row_ in load() if row_.language == language
                     if any(_matches(entry, wanted) for kind in kinds for entry in row_.entries.get(kind, ()))
                     for name in row_.names)


def calls_with(kinds: Iterable[str], /, *, language: str, **keys: Any) -> frozenset[str]:
    """The functions of `language` (by their dotted names) with an entry of any of `kinds` carrying `keys`."""
    return _calls_with(tuple(kinds), language, tuple(sorted(keys.items())))


@functools.cache
def _calls_with(kinds: tuple[str, ...], language: str, keys: tuple[tuple[str, Any], ...]) -> frozenset[str]:
    return frozenset(name for name in _names_with_any(kinds, language, keys) if not name.startswith("."))


def methods_with(kinds: Iterable[str], /, *, language: str, **keys: Any) -> frozenset[str]:
    """The methods of `language` (a call written `.name` in its file; returned as `name`) with an entry of any of `kinds` carrying `keys`."""
    return _methods_with(tuple(kinds), language, tuple(sorted(keys.items())))


@functools.cache
def _methods_with(kinds: tuple[str, ...], language: str, keys: tuple[tuple[str, Any], ...]) -> frozenset[str]:
    return frozenset(name[1:] for name in _names_with_any(kinds, language, keys) if name.startswith("."))


def runners() -> frozenset[str]:
    """The programs that run the words after their own options as a command (`sudo`, `timeout`, `doas`, `ionice`,
    `nice`, `env`, `nohup`, `time`, `xargs`, ...): those with a `runs_rest` row that has no `form` and no `option`.
    Every reader that looks past such a program asks this one set, so a program is a runner for all of them
    or for none."""
    return names_with("runs_rest", form=None, option=None)


def runner_options_with_value(name: str, /) -> frozenset[str]:
    """The options of a runner that take the next word as their value."""
    return words_of(name, "runs_rest", "options_with_value")


def runner_words_before(name: str, /) -> int:
    """How many words after a runner's options are its own, before the command it runs (`timeout 10 cmd`)."""
    return max((entry.get("words_before", 0) for entry in entries(name, "runs_rest")), default=0)


def chdir_options(name: str, /) -> frozenset[str]:
    """The options that run a program, or what it runs, in another folder (`env -C`, `git -C`, `make -C`):
    those a row of any kind lists under `chdir_options`."""
    return frozenset().union(*(words_of(name, kind, "chdir_options") for kind in KINDS))


def entries(name: str, kind: str, *, language: str = "") -> tuple[Mapping[str, Any], ...]:
    """The entries of `kind` a program has; empty when it has none or is unknown."""
    found = row(name, language=language)
    return found.entries.get(kind, ()) if found else ()


def words_of(name: str, kind: str, key: str, /, *, language: str = "", **keys: Any) -> frozenset[str]:
    """Every word listed under `key` in the entries of `kind` (carrying `keys`) of a program."""
    return _words_of(name, kind, key, language, tuple(sorted(keys.items())))


@functools.cache
def _words_of(name: str, kind: str, key: str, language: str, keys: tuple[tuple[str, Any], ...]) -> frozenset[str]:
    wanted = dict(keys)
    out: set[str] = set()
    for entry in entries(name, kind, language=language):
        if _matches(entry, wanted):
            value = entry.get(key, ())
            out.update([value] if isinstance(value, str) else value)
    return frozenset(out)


def long_forms(name: str, kind: str, args: Iterable[str], /) -> list[str]:
    """`args` of a program with each long option it is given as the start of one of its long options written out in full,
    as getopt_long reads it: a word that is one of the options (`long_options` of the entries of `kind`) stays, else the
    one option it starts, with what follows its `=` kept. A word that starts none, or more than one (`--s` of `ln`:
    `--suffix`, `--symbolic`), stays as written, and so do the words after a `--` and the value of an option that
    takes one. A program with no `long_options` gets its words back."""
    longs = words_of(name, kind, "long_options")
    if not longs:
        return list(args)
    valued = words_of(name, kind, "options_with_value") | words_of(name, kind, "folder_options")
    found: list[str] = []
    value_next = ended = False
    for word in args:
        if value_next or ended or not word.startswith("-"):
            found.append(word)
            value_next = False
            continue
        if word == "--":
            ended = True
            found.append(word)
            continue
        if word.startswith("--"):
            option, equals, value = word.partition("=")
            starts = [each for each in sorted(longs) if each.startswith(option)]
            option = option if option in longs or len(starts) != 1 else starts[0]
            value_next = not equals and option in valued
            found.append(option + equals + value)
            continue
        for at, letter in enumerate(word[1:], 2):
            if f"-{letter}" in valued:
                value_next = at == len(word)
                break
        found.append(word)
    return found


def letters_of(name: str, kind: str, key: str, /, *, language: str = "", **keys: Any) -> frozenset[str]:
    """The letters of the strings listed under `key` (short options written as one string: `"cFi"`)."""
    return frozenset("".join(words_of(name, kind, key, language=language, **keys)))


def value_arguments(name: str, *, language: str = "") -> frozenset[str]:
    """The arguments of a program that are read as values, not as paths (`values` of its file)."""
    found = row(name, language=language)
    return frozenset(found.values) if found else frozenset()


def find(kind: str, /, *, language: str = "", **keys: Any) -> Mapping[str, Any] | None:
    """The first entry of `kind` carrying `keys` in any program's row (the files in order), or None."""
    for row_ in load():
        if row_.language == language:
            for entry in row_.entries.get(kind, ()):
                if _matches(entry, keys):
                    return entry
    return None


@functools.cache
def regex(name: str, kind: str, key: str, /, *, language: str = "") -> re.Pattern[str] | None:
    """The pattern a program's entries of `kind` give under `key` (the first one), compiled, or None."""
    for entry in entries(name, kind, language=language):
        if key in entry:
            return re.compile(entry[key])
    return None
