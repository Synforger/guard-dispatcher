"""Which of the variables that say where git reads the operator's settings (`HOME`, `XDG_CONFIG_HOME`) a
command line has moved. Those settings arm the guard's hooks (`core.hooksPath`) and may rewrite where a
push goes (`url.*.insteadOf`), and the line may write the other ones just before its git runs: a send under
them is not one the guard can read. area-guard.py (send_places) hands over each variable the line sets or
takes away and keeps the answer; names and words alone are judged here. The other variables that move git's
settings (`GIT_CONFIG_*`) are held by the words of the line's commands (skip_variables there)."""

from __future__ import annotations

import os

NAMES = ("HOME", "XDG_CONFIG_HOME")


def after_setting(moved: frozenset[str], name: str, value: str) -> frozenset[str]:
    """`moved`, the variables moved so far, once the line has set `name` to `value` (written out as far as
    it can be). Setting one to the folder git reads now moves nothing and takes it off."""
    if name not in NAMES:
        return moved
    if os.path.normpath(os.path.expanduser(value) or ".") == os.path.normpath(_read_now(name)):
        return moved - {name}
    return moved | {name}


def after_removing(moved: frozenset[str], name: str) -> frozenset[str]:
    """`moved` once the line has taken `name` out of the environment (`unset`, `env -u`). Without
    `XDG_CONFIG_HOME` git reads `~/.config`, so taking away one that already says that moves nothing
    (a CI runner sets it so); without `HOME` git reads no settings of the operator's at all."""
    if name not in NAMES:
        return moved
    if name == "XDG_CONFIG_HOME":
        same = os.path.normpath(_read_now(name)) == os.path.normpath(_default_config())
        return moved - {name} if same else moved | {name}
    return moved | {name} if os.environ.get(name) else moved


def _default_config() -> str:
    """Where git reads `XDG_CONFIG_HOME`'s settings when the variable is not set."""
    return os.path.join(os.path.expanduser("~"), ".config")


def _read_now(name: str) -> str:
    """The folder `name` says to git in the guard's own environment, its default when it is not set."""
    return os.environ.get(name) or (_default_config() if name == "XDG_CONFIG_HOME" else os.path.expanduser("~"))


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
