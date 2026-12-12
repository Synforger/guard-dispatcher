"""Who may write a tier's `boundary.txt`: which of them a call writes or takes away, and whose key
that takes. area-guard.py asks before a call runs.

A tier's boundary.txt is a setting of the guard kept in the tier it draws, so it takes the key of the
settings file that would hold its lines (a line of agent-writes.txt hands that file to a session):

- a tier inside another boundary: that boundary's `areas/<area>/areas.txt`
- an outermost tier: the `areas/<area>/areas.txt` of the boundary it opens, before the change and
  after it
- a new one outside every boundary, an outermost one that takes in a folder from outside its tier it
  did not hold, and any change whose new text is not told (a command of the shell: written, made,
  removed, moved): the machine's `areas.txt`

A session working in the tier, or below it, does not write it whatever keys it holds, as it does not
write the guard-reads.txt of its folder.
"""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scanners/corpus/_internal"))
import guard_places  # noqa: E402
import orders_edit  # noqa: E402
import tier_files  # noqa: E402
import tier_lines  # noqa: E402
from path_forms import holds, holds_below, resolved  # noqa: E402

#: The tools whose input tells what the file holds afterwards.
TELL_NEW_TEXT = ("Write", "Edit")


def _same(one: Path, other: Path) -> bool:
    """Whether two real paths name one place, in whatever case either is written."""
    return len(one.parts) == len(other.parts) and holds(one, other)


@functools.cache
def _listed() -> tuple[tuple[Path, Path, Path | None], ...]:
    """(file, where it lies, where its link ends or None) of each tier's boundary.txt there is, the
    places followed to their ends; none when the tiers cannot be listed (the areas do not read then,
    and the call is refused for that). Kept for the one call the hook judges."""
    try:
        files = tier_files.files()
    except OSError:
        return ()
    return tuple((file, resolved(file.parent) / file.name, resolved(file) if file.is_symlink() else None)
                 for file in files)


def boundary_file(path: Path) -> Path | None:
    """The tier's boundary.txt that writing `path` writes: one by where it lies, there or not, or one
    whose link ends at `path`. None for any other path."""
    if guard_places.agents_folder() is None:
        return None
    if (tier := tier_files.tier_of(path)) is not None:
        return tier / tier_files.NAME
    end = resolved(path)
    return next((file for file, _, link_end in _listed() if link_end is not None and _same(link_end, end)), None)


def touched(written: list[Path], removed: list[Path]) -> list[Path]:
    """The tiers' boundary.txt files a call writes or takes away: each one it names, those under a
    folder it removes or moves, and those a folder it moves into the agents' folder brings along."""
    agents = guard_places.agents_folder()
    if agents is None:
        return []
    found = [file for path in [*written, *removed] if (file := boundary_file(path)) is not None]
    roots = (agents, resolved(agents))
    moves_in = any(holds_below(root, resolved(path)) for path in written for root in roots)
    for folder in removed:
        above = resolved(folder)
        found += [file for file, place, _ in _listed() if holds_below(above, place)]
        if moves_in:
            found += tier_files.brought_by(folder)
    return list(dict.fromkeys(found))


def git_changes(sub: str, rest: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """(the words a git writes, the words it removes) for the subcommands that name the files they
    change. One that replays history (`pull`, `reset`, `stash`) names none."""
    words = [word for word in rest if not word.startswith("-")]
    if sub == "rm":
        return [], words
    if sub == "mv":
        return words[-1:], words[:-1]
    if sub in ("checkout", "restore"):
        return words, []
    return [], []


def copied_named(destination: Path, sources: list[Path], name: str) -> list[Path]:
    """The files called `name` that a copy makes or overwrites in the folder `destination` without
    naming them: a source called `name` (in whatever case) put into the folder."""
    if not destination.is_dir():
        return []
    return list(dict.fromkeys(destination / source.name for source in sources
                              if source.name.casefold() == name.casefold()))


def copied(destination: Path, whole: bool, sources: list[Path]) -> list[Path]:
    """The boundary.txt files a copy makes or overwrites without naming them: a source called
    boundary.txt put into a tier's folder, and the tiers a folder copied whole into the agents'
    folder brings along."""
    agents = guard_places.agents_folder()
    if agents is None or not holds(resolved(agents), resolved(destination)):
        return []
    inside = tier_files.tier_of(destination / tier_files.NAME)
    found: list[Path] = []
    for source in sources:
        if copied_named(destination, [source], tier_files.NAME) and inside is not None:
            found.append(inside / tier_files.NAME)
        elif whole and source.is_dir() and (brought := tier_files.brought_by(source)):
            found += brought
            if inside is not None:
                found.append(inside / tier_files.NAME)
    return list(dict.fromkeys(found))


def works_in(file: Path, work_folder: Path | None) -> bool:
    """Whether a session working in `work_folder` works in the tier of this boundary.txt or below it."""
    return work_folder is not None and holds(resolved(file.parent), resolved(work_folder))


def keys(file: Path, tool: str | None, args: dict, boundaries: list[tier_lines.Boundary] | None,
         areas: dict[str, list[Path]]) -> list[Path]:
    """The settings files whose keys a write of this boundary.txt takes, every one of them. `tool` and
    `args` are the call's, None for a command of the shell; `boundaries` is what the tiers declare now,
    None when it does not read."""
    machine = [guard_places.setting("areas.txt")]
    if tool not in TELL_NEW_TEXT or boundaries is None:
        return machine
    tier = resolved(file.parent)
    held = next((b for b in boundaries if _same(resolved(b.file.parent), tier)), None)
    outer = held.around if held else tier_lines.around(tier, areas)
    if outer is not None:
        return _of_areas([outer]) or machine
    if held is None or held.name is None:
        return machine
    try:
        before = file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return machine
    after = orders_edit.text_after(tool, args, before)
    if after is None:
        return machine
    old, new = _lines(before), _lines(after)
    # Which folders another boundary holds is not for this one's keeper to change.
    if tier_lines.folders_outside(new, file.parent) - tier_lines.folders_outside(old, file.parent):
        return machine
    return _of_areas(list(dict.fromkeys([held.name, tier_lines.opened_name(new) or held.name]))) or machine


def text_after(file: Path, tool: str, args: dict) -> str | None:
    """What the boundary.txt would hold after this call, or None when that is not told."""
    if tool not in TELL_NEW_TEXT:
        return None
    try:
        before = file.read_text(encoding="utf-8") if os.path.exists(file) else ""
    except (OSError, UnicodeDecodeError):
        return None
    return orders_edit.text_after(tool, args, before)


def _lines(text: str) -> list[str]:
    """The lines of a boundary.txt that say something: no blank one, no comment."""
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def _of_areas(names: list[str]) -> list[Path]:
    """Each area's own areas.txt, or none at all when a name is not one a folder can have."""
    if any(os.sep in name or name in (".", "..") for name in names):
        return []
    return [guard_places.setting("areas") / name / "areas.txt" for name in names]
