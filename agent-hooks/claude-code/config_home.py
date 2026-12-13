"""Which of the variables that say where git reads the operator's settings (`HOME`, `XDG_CONFIG_HOME`) a
command line has moved. Those settings arm the guard's hooks (`core.hooksPath`) and may rewrite where a
push goes (`url.*.insteadOf`), and the line may write the other ones just before its git runs: a send under
them is not one the guard can read. area-guard.py (send_places) hands over each variable the line sets or
takes away and keeps the answer; names and words alone are judged here. The other variables that move git's
settings (`GIT_CONFIG_*`) are held by the line's text (BYPASS_ENV there)."""

from __future__ import annotations

import os

NAMES = ("HOME", "XDG_CONFIG_HOME")


def after_setting(moved: frozenset[str], name: str, value: str) -> frozenset[str]:
    """`moved`, the variables moved so far, once the line has set `name` to `value` (written out as far as
    it can be). Setting one to the folder git reads now moves nothing and takes it off."""
    if name not in NAMES:
        return moved
    now = os.environ.get(name) or (os.path.join(os.path.expanduser("~"), ".config")
                                   if name == "XDG_CONFIG_HOME" else os.path.expanduser("~"))
    if os.path.normpath(os.path.expanduser(value) or ".") == os.path.normpath(now):
        return moved - {name}
    return moved | {name}


def after_removing(moved: frozenset[str], name: str) -> frozenset[str]:
    """`moved` once the line has taken `name` out of the environment (`unset`, `env -u`)."""
    return moved | {name} if name in NAMES and os.environ.get(name) else moved


def after_env_option(moved: frozenset[str], option: str, value: str) -> frozenset[str]:
    """`moved` after one option of `env` and the value it takes: `-i` and `-` take every variable away,
    `-u NAME` one."""
    if option in ("-", "-i", "--ignore-environment"):
        for name in NAMES:
            moved = after_removing(moved, name)
        return moved
    if option in ("-u", "--unset"):
        return after_removing(moved, value)
    return after_removing(moved, option[2:]) if option.startswith("-u") else moved
