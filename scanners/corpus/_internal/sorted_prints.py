"""Arithmetic on sorted tables of prints, without a Python loop over the table: corpus-scan.py adds
what a published repository made public since to the table of public text (`inserted`), and takes
that same text out of each area's table (`without`). Both tables are sorted arrays of unsigned
64-bit prints without a repeat; the cost is one copy of the table, however few prints move.
"""

from __future__ import annotations

import bisect
from array import array


def new_to(table: array, values: set[int]) -> array:
    """The values the table does not hold, sorted."""
    return array("Q", sorted(v for v in values if not _holds(table, v)))


def inserted(table: array, added: array) -> array:
    """The table with `added` (sorted, none of it in the table) put in its place."""
    out, at = array("Q"), 0
    for value in added:
        found = bisect.bisect_left(table, value, at)
        out.extend(table[at:found])
        out.append(value)
        at = found
    out.extend(table[at:])
    return out


def without(table: array, removed: array) -> array:
    """The table less `removed` (sorted); the table itself when it holds none of them."""
    out, at, taken = array("Q"), 0, False
    for value in removed:
        found = bisect.bisect_left(table, value, at)
        if found < len(table) and table[found] == value:
            out.extend(table[at:found])
            at, taken = found + 1, True
    if not taken:
        return table
    out.extend(table[at:])
    return out


def _holds(table: array, value: int) -> bool:
    found = bisect.bisect_left(table, value)
    return found < len(table) and table[found] == value
