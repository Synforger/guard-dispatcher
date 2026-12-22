"""Whether the arguments of a `git push` force it, and which repository they name, read as git reads them.

area-guard.py hands over the words after `push` when it walks a command line to its sends
(send_places). The words are read the way git's option parser reads them, so a value that only
looks like an option (`-o -f`, `--repo -f`) is not taken for one:

- a word of short options is read letter by letter: `-uf` holds `-f`;
- a letter that takes a value (`-o`) takes the rest of the word as that value, or the next word
  when it ends the word; a letter git does not know makes git refuse the whole command, so
  nothing after it in that word is read;
- a long option may be shortened to a prefix; a prefix that fits several options is refused by git,
  and is held as a force when one of them is (refusing costs nothing);
- `--force-with-lease` and `--signed` take a value only as `--name=value`, never from the next word;
- `--` ends the options: what follows are the repository and the refspecs, and a refspec that starts
  with `+` forces its ref (`+main`, `+HEAD:refs/heads/x`).

`forced_branches` names the branches such a push writes, for the check of a default branch. `deletes`
names the branches a push deletes (`--delete`, `-d`, a refspec with nothing before its `:`), for the same check.
"""

from __future__ import annotations

import functools
from typing import Iterator

from force_push import BRANCH_PREFIX
from programs import registry

NEGATION = "--no-"
# `--no-verify` skips the pre-push hook; git takes a prefix of it down to this length (a shorter one
# fits `--no-verbose` too, and git refuses it as ambiguous; holding it costs nothing).
SKIP_LONG_SHORTEST = len("--no-ver")
FORCING_REFSPEC = "+"
#: The options that write every branch the repository holds, whatever refspecs are named.
EVERY_BRANCH_OPTIONS = ("--all", "--branches", "--mirror")
#: The options that make every refspec the name of a ref to delete (`git push --delete origin main`).
DELETING_OPTIONS = ("--delete", "-d")
#: A refspec of a deletion has nothing before its `:` (`:main`).
DELETING_REFSPEC = ":"
#: The option whose value is the repository, where no operand names one.
REPOSITORY_OPTION = "--repo"


@functools.cache
def grammar(key: str) -> str | tuple[str, ...]:
    """The option grammar of `git push` the program table gives (`sends` of `push` in git.toml): the short options
    that take a value (`valued_letters`: the rest of the word, or the next word) and those that take none
    (`flag_letters`, `-f` among them), the letter of the force (`force_letter`), the long options that take the next
    word as their value unless written `--name=value` (`valued_long`), those that take a value only when written
    `--name=value` and those that take none (`other_long`), and what forces a push: it may overwrite a ref
    with a commit that is not its descendant (`forcing_long`)."""
    value = registry.find("sends", subcommand="push")[key]
    return tuple(value) if isinstance(value, list) else value


def skip_long() -> str:
    """The long option that skips the pre-push hook (`skips_hooks` of `push`)."""
    return registry.find("skips_hooks", subcommand="push")["skip_long"]


def _all_long() -> tuple[str, ...]:
    return (*grammar("valued_long"), *grammar("other_long"))


def _forcing_options() -> tuple[str, ...]:
    return (*grammar("forcing_long"), f"-{grammar('force_letter')}")


def forces(arguments: list[str]) -> str | None:
    """The form that forces a `git push` (the words after `push`, up to the end of that command), as
    one word: `-f`, `--force`, `--force-with-lease`, `--force-if-includes`, `--mirror`, or the
    refspec that starts with `+`. None when nothing forces it."""
    for kind, word in words_of(arguments):
        if (kind == "option" and word in _forcing_options()) or (kind != "option" and word.startswith(FORCING_REFSPEC)):
            return word
    return None


def forced_branches(arguments: list[str]) -> list[str] | None:
    """The branches a `git push` (the words after `push`) writes, as the words name them: the destination of
    each refspec without its `+` and its `refs/heads/` (`+main`, `HEAD:refs/heads/x`, `src:dst`), and
    `HEAD` (force_push.CURRENT_BRANCH) for one that names the current branch. A refspec of another ref (a tag)
    names no branch. An empty list when no refspec names one: the push writes the current branch. None
    when it writes every branch (`--all`, `--branches`, `--mirror`, a refspec with a `*`)."""
    targets: list[str] = []
    for kind, word in words_of(arguments):
        if kind == "option" and word in EVERY_BRANCH_OPTIONS:
            return None
        if kind == "refspec":
            target = word.removeprefix(FORCING_REFSPEC)
            targets.append(target.partition(":")[2] if ":" in target else target)
    return branches_named(targets)


def deletes(arguments: list[str]) -> tuple[str, list[str] | None] | None:
    """What a `git push` (the words after `push`) deletes, as (the word that deletes, the branches it names as
    forced_branches gives them), or None when it deletes no branch. The word is the option (`--delete`, `-d`:
    every refspec is then the name of a ref to delete) or the refspec with nothing before its `:` (`:main`,
    `+:main`). The branches are None when a deleted name has a `*`."""
    option = None
    refspecs: list[str] = []
    for kind, word in words_of(arguments):
        if kind == "option" and word in DELETING_OPTIONS:
            option = option or word
        elif kind == "refspec":
            refspecs.append(word)
    targets = {word: word.removeprefix(FORCING_REFSPEC) for word in refspecs}
    deleted = {word: target.removeprefix(DELETING_REFSPEC) for word, target in targets.items()
               if option or target.startswith(DELETING_REFSPEC)}
    names = branches_named(list(deleted.values()))
    if names == []:
        return None
    return option or next(word for word in deleted), names


def branches_named(targets: list[str]) -> list[str] | None:
    """The branches the destinations of a push's refspecs name, without their `refs/heads/`: a destination of
    another ref (a tag) and an empty one name none. None when one has a `*`."""
    names: list[str] = []
    for target in targets:
        if "*" in target:
            return None
        if target.startswith("refs/") and not target.startswith(BRANCH_PREFIX):
            continue
        if target := target.removeprefix(BRANCH_PREFIX):
            names.append(target)
    return names


def skips_hooks(arguments: list[str]) -> bool:
    """True when the words after `push` hold `--no-verify` (or a prefix git reads as it) as an
    option, so the push runs without its pre-push hook. The value of an option and what follows
    `--` are not options."""
    return any(kind == "negation" and len(word) >= SKIP_LONG_SHORTEST and skip_long().startswith(word)
               for kind, word in words_of(arguments))


def remote(arguments: list[str]) -> str | None:
    """The repository a `git push` names: its first operand, else the last value of `--repo` (git takes the operand
    over it), or None when it names none."""
    words = list(words_of(arguments))
    return next((word for kind, word in words if kind == "repository"), None) \
        or next((word for kind, word in reversed(words) if kind == "repo"), None)


def words_of(arguments: list[str]) -> Iterator[tuple[str, str]]:
    """Each word of a `git push` as (kind, word): an `option` (a short one as `-f`, a long one
    written out in full), a `negation` as written (`--no-verify`), the `repository` (the first
    operand) or a `refspec` (the operands after it). The value of an option is not a word of its own,
    but the one of `--repo`, given as `repo`."""
    takes_next = False
    names_repository = False
    operands = 0
    options_end = False
    for word in arguments:
        if takes_next:
            takes_next = False
            if names_repository:
                names_repository = False
                yield "repo", word
        elif not options_end and word == "--":
            options_end = True
        elif not options_end and word.startswith("--"):
            name, has_value, value = word.partition("=")
            if name.startswith(NEGATION):
                yield "negation", name
            for found in long_options(name):
                yield "option", found
            takes_next = not has_value and takes_value(name)
            is_repository = long_options(name) == [REPOSITORY_OPTION]
            names_repository = is_repository and not has_value
            if is_repository and has_value:
                yield "repo", value
        elif not options_end and word.startswith("-") and len(word) > 1:
            letters, takes_next = short_letters(word[1:])
            for letter in letters:
                yield "option", f"-{letter}"
        else:
            operands += 1
            yield ("repository" if operands == 1 else "refspec"), word


def long_options(name: str) -> list[str]:
    """The long options a written name stands for: itself when it is one, else every option it is a
    prefix of (git takes the one it fits alone and refuses a name that fits several). A negation
    (`--no-force-with-lease`) stands for none."""
    if name in _all_long():
        return [name]
    if name.startswith(NEGATION) or name == "--":
        return []
    return [option for option in _all_long() if option.startswith(name)]


def takes_value(name: str) -> bool:
    """Whether a long option written without `=` takes the next word as its value: the name must
    stand for one option, and that option must be one that does."""
    fitting = long_options(name)
    return len(fitting) == 1 and fitting[0] in grammar("valued_long")


def short_letters(letters: str) -> tuple[list[str], bool]:
    """(the options of a word of short options, whether the last takes the next word as its value)."""
    found: list[str] = []
    for at, letter in enumerate(letters):
        if letter in grammar("valued_letters"):
            return found, at == len(letters) - 1
        if letter not in grammar("flag_letters"):
            break
        found.append(letter)
    return found, False
