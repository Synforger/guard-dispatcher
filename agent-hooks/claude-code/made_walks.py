"""The walks of a command line into what the line makes itself: a folder it links, copies or moves and then
reads holds what the source holds, and is not there yet when the line is judged. area-guard.py
(recursive_reads) reads what a line makes with `made_by` and looks for a walked folder in `places`."""

from __future__ import annotations

from pathlib import Path

from calls import line_writes


def made_by(line: str, cwd: str) -> dict[str, list[str]]:
    """What `line`, run from `cwd`, makes from another place (calls.line_writes): each real path, and the
    real paths it is made from."""
    return line_writes.of(line, cwd).copies


def places(folder: Path, made: dict[str, list[str]]) -> list[Path]:
    """`folder`, and the same place under the source of each thing of `made` it lies at or under."""
    return [folder, *(Path(source) / folder.relative_to(target)
                      for target, sources in made.items() if folder.is_relative_to(target)
                      for source in sources)]
