"""The text of a file once an Edit, a MultiEdit or a NotebookEdit has run on it.

Called by area_edits.py. Nothing here touches a file: the caller reads the file and passes its text.
A call whose result cannot be told from the text and the call (an Edit whose old text is not in the
file once, a cell the call names by something other than its id, a cell whose type it changes, a cell
it adds, whose id the tool makes up) gives None, and the file is then not known to be as the tool leaves it.
"""

from __future__ import annotations

import json

import orders_edit


def text_after(tool: str, arguments: dict, before: str) -> str | None:
    """The file's text once the call has run on `before`, or None when that cannot be told."""
    if tool == "NotebookEdit":
        return _notebook_after(arguments, before)
    return orders_edit.text_after(tool, arguments, before)


def _notebook_after(arguments: dict, before: str) -> str | None:
    """The notebook as the tool writes it: its cells as JSON indented by one space, a replaced cell's
    source one string, a newline at the end."""
    try:
        notebook = json.loads(before)
        cells = notebook["cells"]
        found = [cell for cell in cells if cell.get("id") == arguments.get("cell_id")]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    mode = arguments.get("edit_mode") or "replace"
    if len(found) != 1 or arguments.get("cell_type") not in (None, found[0].get("cell_type")):
        return None
    if mode == "delete":
        cells.remove(found[0])
    elif mode == "replace" and isinstance(arguments.get("new_source"), str):
        found[0]["source"] = arguments["new_source"]
    else:
        return None
    return json.dumps(notebook, indent=1, ensure_ascii=False) + "\n"
