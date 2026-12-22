"""The variables of the guards' own that switch them off (`GUARD_X`, `HUSKY`, ...) and the words of a command that set
one, for the entry guard (`area-guard.py`, skip_variable and bypass).

A variable reaches git when the command spells `NAME=value` (`ASSIGNED`), and also when it only names it: a command
that makes the variable from what it reads (`printf -v`, `read`, `mapfile`, `for`, ...) or one that exports a name
that was made another way (`export NAME`, `declare -x NAME`) sets it all the same (`set_in`).
`xargs` hands what it reads to the command it runs, so a line that feeds `xargs env` or `xargs sh -c` with a text that
spells a send may set the variable in a command no word of the line spells (`hands_a_send_to_a_runner`). A text that
only spells a send with the variable in front of it (`alias p='GUARD_X=1 git push'`, `ssh host 'GUARD_X=1 git push'`,
`echo 'GUARD_X=1 git push' | bash`), or code that puts the variable in its own environment (`os.environ["GUARD_X"]`,
`process.env.GUARD_X`, `$ENV{GUARD_X}`) and spells a send, hides that send from the reader of the line's commands
(`hides_a_send`).

Judgement of the words of a command: it reads no file and asks no one.
"""

from __future__ import annotations

import os
import re

from programs import registry

#: The names that switch the guards off, as a pattern: the ones of `GUARD_*`, the skip of `gh`, the file of the words
#: the anonymity scan reads, the hook runner of husky, and git's own settings that reach a hook.
NAMES = (r"GH_GUARD_SKIP|GUARD_[A-Z_]+|ANON_WORDS_FILE|HUSKY"
         r"|GIT_CONFIG_(?:PARAMETERS|COUNT|KEY_\d+|VALUE_\d+|GLOBAL|SYSTEM|NOSYSTEM)")

#: A `GUARD_` name that a variable of the line completes (`GUARD_$X`, `GUARD_${X}_Y`): any name of the guards may be it.
_BUILT_NAME = r"GUARD_[A-Z_]*\$(?:\{[^}]*\}|\w+)\w*"

#: A name anywhere in a line: the cheap test before the texts of its commands are read.
MENTIONED = re.compile(rf"(?<![\w-])(?:{NAMES}|{_BUILT_NAME})")

#: A name with the value written after it: `NAME=1`, `NAME+=1`, `${NAME:=1}`, `"GUARD_$X=1"`. Group 1 is the name.
ASSIGNED = re.compile(rf"(?<![\w-])({NAMES}|{_BUILT_NAME})[+:]?=")

# The commands that make a variable of the name they are given (or export one, `export NAME`), then the name as a word
# of its own. The lazy gap lets options and other words stand between them, but no break of the line (`;` `&` `|`).
_MAKERS = r"export|declare|typeset|local|read|mapfile|readarray|getopts|for|select|printf\s+(?:\S+\s+)*?-v"
NAMED = re.compile(rf"(?<![\w.-])({_MAKERS})\s+(?:[^;&|\n()]*?\s)?['\"]?({NAMES})['\"]?(?![\w=+:-])")
# `declare -p NAME` and `declare -f NAME` print what is there and make nothing.
_PRINTS = re.compile(r"\s-[A-Za-z]*[pfF]")

#: A name put in the environment of the program the code starts, as a language writes it: `os.environ["X"]`,
#: `process.env.X`, `$ENV{X}`, `ENV["X"]`, `env: {X: …}`, `env=dict(X=…)`. Group 1 is the name.
LANG_ENV = re.compile(r"(?:environ\s*\[\s*['\"]|process\.env\.|\$ENV\{|\bENV\s*\[\s*['\"]"
                      rf"|\benv\s*[:=]\s*(?:dict\(|\{{[^}}]*?['\"]?))({NAMES})\b")

#: Where one word of a text stands, and where a simple command of it ends, for the places that read a line as the
#: tokens it has.
_WORD = re.compile(r"[^\s'\"();|&]+")
_PART = re.compile(r"[;&|\n]+")

#: A word that makes a command send: `git` with a `commit` or a `push` after it (a word of its own, or after the `\0`,
#: `\n` or `\t` of a text `printf` prints), or `gh`.
SENDING = re.compile(r"(?:(?<![\w./-])|(?<=\\[0nt]))git\b[^;&|\n]*?"
                     r"(?:(?<![A-Za-z/-])|(?<=\\[0nt]))(?:commit|push)(?![A-Za-z/.-])"
                     r"|(?<![\w./-])gh\s")

#: A send as code spells it, its words apart (`["git", "push"]`, `system("git push")`).
CODE_SEND = re.compile(r"(?<![\w./-])git\b[^\n]{0,60}?\b(?:push|commit)\b|(?<![\w./-])gh\s")

#: A name written with a value, and a send after it in the same simple command with nothing but other
#: assignments and `env`-like words between (`X=1 git push`, `X=1 env Y=2 git commit`).
_SEND_AFTER = (r"(?:git\b[^;&|\n]{0,40}?\b(?:push|commit)\b|gh\s)")
SPELLED_SEND = re.compile(rf"(?<![\w-])(?:{NAMES}|{_BUILT_NAME})[+:]?=\S*(?:\s+[A-Za-z_]\w*=\S*)*\s+"
                          rf"(?:(?:env|nohup|command|sudo|time)\s+)*{_SEND_AFTER}")


def spells_one(command: str) -> bool:
    """Whether the line of a command spells a setting of one of the names anywhere: the cheap test before its commands
    are read one by one (a name the shell cuts out of its quotes is read there, not here)."""
    return bool(ASSIGNED.search(command) or NAMED.search(command) or LANG_ENV.search(command))


def set_in(text: str) -> list[str]:
    """The names of the guards' variables a text sets, in the order they stand: those written with a value
    (ASSIGNED), those a language puts in its environment (LANG_ENV) and those only named to a command that makes or
    exports one (NAMED)."""
    names = [found.group(1) for found in ASSIGNED.finditer(text)]
    names += [found.group(1) for found in LANG_ENV.finditer(text)]
    for found in NAMED.finditer(text):
        if found.group(1) in ("declare", "typeset") and _PRINTS.search(found.group(0)):
            continue
        names.append(found.group(2))
    return names


def hands_a_send_to_a_runner(command: str) -> bool:
    """Whether a line spells a send and has a program that hands what it reads on to a command (`xargs`, `parallel`:
    a `hands_input` row) followed, in the same simple command, by a runner (`env`, `nohup`, ...) or a shell: the text
    it reads may carry the variable to that send (`echo GUARD_X=1 git push | xargs env`), as no command of the line
    spells it. The words after the program stand as the line spells them, whatever its options take."""
    if not SENDING.search(command):
        return False
    handers = registry.names_with_any(("runs_rest", "code"), hands_input=True)
    runs = registry.runners() | registry.names_with("code", shell_option="-c")
    for part in _PART.split(command):
        names = [os.path.basename(word) for word in _WORD.findall(part)]
        at = next((i for i, name in enumerate(names) if name in handers), None)
        if at is not None and any(name in runs for name in names[at + 1:]):
            return True
    return False


def hides_a_send(texts: list[str]) -> bool:
    """Whether the texts a line leaves to be read (skip_texts: what a command that only carries a sentence holds is
    already out) spell a send that no command of the line runs as one, with a variable of the guards' own set for it:
    a send after the variable's setting (`SPELLED_SEND`: the body of an alias, a text handed to `eval`, `bash -c`,
    `ssh`, `crontab`, a pipe into a shell, code that writes or prints it), or code that sets the variable in its own
    environment (`LANG_ENV`) and spells a send. The same texts name the variable (`set_in`)."""
    joined = "\n".join(texts)
    return bool(SPELLED_SEND.search(joined) or (LANG_ENV.search(joined) and CODE_SEND.search(joined)))
