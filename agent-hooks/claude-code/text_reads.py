"""What the guard read of the text of a file a Python call imports, kept on disk so that the next call takes it from there.

Some readings of a code depend on its text alone (the modules it imports, what it walks, what it writes, what it
reaches, the stretches that can name a file). Each is wrapped by `kept`. For a text a call imports (`remember`), the
reading is looked up under the text's sha256 in a folder of the version of the reading, and is made and saved
where it is not there (`fill`). A text no call imports (the code of the command line itself) is read as before, and
nothing of it is kept.

The version is a hash of every file the readings run on (the hook's code and tables, the shared modules), the
Python that runs them and the home folder (some readings write it out), so a changed reading never meets what an
older one kept: the folders of other versions are removed when a new one is written. A kept reading that cannot be
read back, or is not what its reader gives, is made again: keeping fails towards reading, never towards passing.

Called by the readers that carry `kept` (python_imports, code_walks, code_writes.python, area-guard) and by
python_imports, which asks `remember` and `fill` for each file a call imports.
"""

from __future__ import annotations

import functools
import json
import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

#: Which files of the guard the readings run on, by their ending.
VERSIONED_ENDINGS = (".py", ".toml")
#: How many characters of the version's hash name its folder.
VERSION_NAME_LENGTH = 16


def _same(value: Any) -> Any:
    return value


class _Reader:
    """One reading that is kept, with the options it is made again for when a text is filled."""

    def __init__(self, name: str, variants: tuple[dict[str, Any], ...]) -> None:
        self.name = name
        self.variants = variants

    def keys(self) -> list[str]:
        return [key_of(self.name, variant) for variant in self.variants]


class _Entry:
    """What is kept of one text: its readings by key, as JSON values."""

    def __init__(self, values: dict[str, Any]) -> None:
        self.values = values
        self.changed = False        # whether a reading was added since the entry was read or saved


#: Every reading that is kept, in the order it was declared.
_readers: list[tuple[Callable[..., Any], _Reader]] = []
#: The sha256 of each text a call imports, by the text.
_digests: dict[str, str] = {}
#: The entries read or made in this process, by sha256.
_entries: dict[str, _Entry] = {}
#: Whether the folders of other versions were removed in this process.
_pruned = False


def key_of(name: str, options: dict[str, Any]) -> str:
    """The key of a reading asked with `options`."""
    return name + json.dumps(options, sort_keys=True)


def kept(name: str, *, variants: tuple[dict[str, Any], ...] = ({},), encode: Callable[[Any], Any] = _same,
         decode: Callable[[Any], Any] = _same) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """A decorator for a reading of a code's text alone: for a text a call imports, the reading is taken from what was
    kept, else made and kept. `encode` turns what the reading gives into JSON, `decode` turns it back; a value `encode`
    cannot turn into JSON is not kept (the reading is made each time). `variants` are the options `fill` asks it with."""

    def decorate(function: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(function)
        def inner(code: str, **options: Any) -> Any:
            digest = _digests.get(code)
            if digest is None:
                return function(code, **options)
            entry = _entry(digest)
            key = key_of(name, options)
            if key in entry.values:
                try:
                    return decode(entry.values[key])
                except (TypeError, ValueError, KeyError, IndexError):
                    pass
            result = function(code, **options)
            try:
                entry.values[key] = json.loads(json.dumps(encode(result)))
                entry.changed = True
            except (TypeError, ValueError):
                pass
            return result

        _readers.append((inner, _Reader(name, variants)))
        return inner

    return decorate


def remember(text: str) -> bool:
    """Take `text` as one a call imports, so that its kept readings are used from now on. Whether they are all kept
    already (what `fill` makes), that is whether the text costs no more than reading them back."""
    if text not in _digests:
        import hashlib

        _digests[text] = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    entry = _entry(_digests[text])
    return all(key in entry.values for _, reader in _readers for key in reader.keys())


def fill(text: str) -> None:
    """Make every kept reading of `text` (a text `remember` was told) and save them. A reading that fails is left to
    the reader of the call, which meets the same failure where it asks."""
    for function, reader in _readers:
        for variant in reader.variants:
            try:
                function(text, **variant)
            except Exception:   # noqa: BLE001 -- only made ahead: the call that needs it asks again and fails as it does
                continue
    _save(_digests[text])


def _entry(digest: str) -> _Entry:
    """What is kept under `digest`: an entry that is not there, or cannot be read, is an empty one."""
    found = _entries.get(digest)
    if found is not None:
        return found
    try:
        values = json.loads(_file(digest).read_text(encoding="utf-8"))["readings"]
        if not isinstance(values, dict):
            raise ValueError("readings are not a table")
    except (OSError, ValueError, KeyError, TypeError):
        values = {}
    found = _entries[digest] = _Entry(values)
    return found


def _save(digest: str) -> None:
    """Keep the entry of `digest` for the next call. A place that cannot be written leaves the reading made each time."""
    entry = _entry(digest)
    if not entry.changed:
        return
    place = _file(digest)
    try:
        _prune()
        place.parent.mkdir(parents=True, exist_ok=True)
        temporary = place.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps({"readings": entry.values}), encoding="utf-8")
        os.replace(temporary, place)
        entry.changed = False
    except OSError:
        return


def _file(digest: str) -> Path:
    return _folder() / f"{digest}.json"


def _folder() -> Path:
    return _root() / version()[:VERSION_NAME_LENGTH]


def _root() -> Path:
    """The folder of every version's kept readings. guard_places is loaded here, where it is used: a reader that only
    imports a module carrying `kept` (code_walks, read without the shared folder on its path) needs none of it."""
    import guard_places

    return guard_places.text_reads_folder()


def _prune() -> None:
    """Remove the folders of the other versions, once in a process, before the first entry of this one is written."""
    global _pruned
    if _pruned:
        return
    _pruned = True
    import shutil

    own, root = _folder(), _root()
    if not root.is_dir():
        return
    for old in root.iterdir():
        if old != own and old.is_dir() and len(old.name) == VERSION_NAME_LENGTH:
            shutil.rmtree(old, ignore_errors=True)


@functools.cache
def version() -> str:
    """The hash of what the kept readings were made on: the files of the guard they run on, the Python, the home."""
    import hashlib

    digest = hashlib.sha256()
    digest.update(f"{sys.version}\0{Path.home()}\0".encode())
    for folder in _guard_folders():
        for path in _versioned_files(folder):
            digest.update(str(path.relative_to(folder)).encode() + b"\0")
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _guard_folders() -> tuple[Path, Path]:
    """The hook's folder and the shared one, where the readings and their tables are."""
    import guard_places

    return Path(__file__).resolve().parent, Path(guard_places.__file__).resolve().parent


def _versioned_files(folder: Path) -> Iterable[Path]:
    for where, names, files in os.walk(folder):
        names[:] = sorted(name for name in names if name != "__pycache__" and not name.startswith("."))
        for name in sorted(files):
            if name.endswith(VERSIONED_ENDINGS):
                yield Path(where, name)
