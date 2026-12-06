"""What an `rclone` command line takes from a remote: the remotes it reads, and the file or path each read names.

Called by outgoing.py, which hands the words of an rclone command and gets back one reading call
for each remote: its remote, and the argument that names what it reads, `id` for a command that
takes a Drive file's id (`copyid`, `backend copyid`) and `path` for one that takes a path
(`cat remote:folder/file`). A command that lists a remote names no file and has no argument.
A direction toward a remote (a copy from this machine) is a write and not read here.
"""

from __future__ import annotations

import re

from programs import registry

#: `rclone backend <command>`: the table lists the ones that read a Drive (the rest change settings or list nothing).
BACKEND = "backend"


def _takes_id() -> frozenset[str]:
    """The subcommands that take a Drive file's id after the remote, as `rclone copyid remote: ID dest`."""
    return registry.words_of("rclone", "reads", "subcommands", takes_id=True)


def _backend_lists() -> frozenset[str]:
    return registry.words_of("rclone", "reads", "lists", subcommand=BACKEND)


def _root_commands() -> frozenset[str]:
    """The subcommands that read a remote: the ones that read every remote argument, those that copy
    from their first arguments into their last (the last one is written, not read), those that take an
    id, and `backend`."""
    return (registry.words_of("rclone", "reads", "subcommands", every_remote=True)
            | registry.words_of("rclone", "writes", "subcommands", subcommands_copy_to="last") | _takes_id() | {BACKEND})


#: `<remote>:<path>`, the remote named by letters that are no path (`http://host` is no remote).
REMOTE_WORD = re.compile(r"^([^/:\\\-][^/:\\]*):(?!//)")


def remote_of(word: str) -> str | None:
    """The remote a word names (`drive:folder/file` -> `drive`; parameters after a comma, as in
    `drive,root_folder_id=x:`, are not part of the name), or None for a local path or a flag."""
    found = REMOTE_WORD.match(word)
    return found.group(1).split(",", 1)[0] if found else None


def reads(words: list[str]) -> list[tuple[str, dict[str, str]]]:
    """(remote, arguments) for each remote the rclone command `words` reads from; none when it reads none."""
    rest = words[1:]
    verb_at = next((i for i, w in enumerate(rest) if w in _root_commands()), None)
    if verb_at is None:
        return []
    verb, after = rest[verb_at], rest[verb_at + 1:]
    if verb == BACKEND:
        verb_at = next((i for i, w in enumerate(after) if not w.startswith("-")), None)
        if verb_at is None or after[verb_at] not in _takes_id() | _backend_lists():
            return []
        verb, after = after[verb_at], after[verb_at + 1:]
    if verb in _takes_id() | _backend_lists():
        return _by_id(verb, after)
    positional = [w for w in after if not w.startswith("-")]
    sources = positional[:-1] if verb in registry.words_of("rclone", "writes", "subcommands", subcommands_copy_to="last") else positional
    return [(remote, {"path": word}) for word in sources if (remote := remote_of(word))]


def _by_id(verb: str, after: list[str]) -> list[tuple[str, dict[str, str]]]:
    """`copyid remote: ID dest` names the file by its id; `backend query remote: expression` lists the remote."""
    for index, word in enumerate(after):
        if (remote := remote_of(word)) is None:
            continue
        if verb not in _takes_id():
            return [(remote, {})]
        file_id = next((w for w in after[index + 1:] if not w.startswith("-")), None)
        return [(remote, {"id": file_id} if file_id else {})]
    return []
