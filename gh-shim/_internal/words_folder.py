"""The word list a gh call is scanned with: the git settings of the clone of the repository the call
sends to, or the list of the boundary a repository being created is declared in. Called by
gh-guard.sh before the word scan.

A repository's word list is named by the git settings of its clones (`guard.wordlist`, set by a
conditional include for the folders of an area), so a push is scanned with its own repository's
list. A gh call is scanned the same way: by the repository it sends to (`-R`, `--repo`, `GH_REPO`,
the api path), not by the folder it is typed in.

    words_folder.py <argv file> <folder the call is typed in>

prints one line, or nothing:

- `list:<file>`, when the call creates a private repository (`gh repo create <owner>/<name>`, or
  `POST orgs/<owner>/repos` through `gh api`) under an owner that a `repo:` line of the destinations
  declares in a boundary which has a word list of its own: the call is scanned with that list, as
  a push to a clone of such a repository is. A repository that does not exist yet has no clone to
  read the list from, and a folder the call is typed in says nothing about where it goes. A call is
  read as private only when everything in it says so: a visibility flag or field that cannot be read
  (a value gh does not parse, a field or body read from a file, a key given twice or as an array or
  an object (`visibility[]=…`, `private[x]=…`), `private` and
  `visibility` that disagree, grouped short flags) or a host other than github.com leaves it
  unread. Every other creation (no owner, an account's own `user/repos`, an owner nothing declares,
  a repository that is not private, a boundary with no list, a call that is not read) is read as below;

- the folder the call is typed in, when the call names no repository (gh sends to that folder's
  own), when every repository it names is one of that folder's remotes, or when what it sends to
  cannot be told (a gist, a repository created in a way the first item does not read): the scan is
  what it was before;
- else a clone, inside an area, of every repository it names, when those clones agree on the word
  list;
- nothing, when a repository it names has no clone inside an area or its clones disagree: the call
  is scanned with the operator's whole list (the strictest).

The argv file holds the call's arguments, NUL-separated, as gh-guard writes it for the corpus scan.
corpus-scan.py is loaded from its path because its name, the command the hooks call, is not an
importable one; send-scan.py loads it the same way.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

CORPUS = Path(__file__).resolve().parents[2] / "scanners" / "corpus" / "corpus-scan.py"


#: What gh prints for a word list named by file, ahead of the file (a folder is an absolute path).
LIST_PREFIX = "list:"
#: `gh repo create` options that take their value as the next argument.
REPO_CREATE_VALUE_OPTIONS = {"-d", "--description", "-g", "--gitignore", "-h", "--homepage", "-l", "--license",
                             "-r", "--remote", "-s", "--source", "-t", "--team", "-p", "--template"}
#: The short options of `gh repo create` that take a value (the rest of the argument, or the next one).
REPO_CREATE_SHORT_VALUE_OPTIONS = {option for option in REPO_CREATE_VALUE_OPTIONS if not option.startswith("--")}
#: The visibility flags of `gh repo create`.
VISIBILITY_FLAGS = ("--public", "--private", "--internal")
#: What Go's strconv.ParseBool takes for a boolean flag's value (`--private=<value>`).
TRUE_VALUES = {"1", "t", "T", "TRUE", "true", "True"}
FALSE_VALUES = {"0", "f", "F", "FALSE", "false", "False"}
#: `gh api` options that take a value, by the long name each short one stands for.
API_SHORT_VALUE_OPTIONS = {"-X": "--method", "-f": "--raw-field", "-F": "--field", "-H": "--header",
                           "-q": "--jq", "-t": "--template", "-p": "--preview"}
API_LONG_VALUE_OPTIONS = {"--method", "--raw-field", "--field", "--header", "--jq", "--template", "--preview",
                          "--input", "--hostname", "--cache"}
API_FIELD_OPTIONS = {"--raw-field", "--field"}
#: The fields of a creation that only one value may be given for.
SINGLE_FIELDS = ("name", "private", "visibility")
PRIVATE_VISIBILITIES = {"private", "internal"}
GITHUB_HOST = "github.com"
OWNER_AND_NAME = re.compile(r"^([\w.-]+)/([\w.-]+)$")
ORG_REPOS_ENDPOINT = re.compile(r"^/?orgs/([\w.-]+)/repos$")


def words_folder(argv: list[str], here: Path) -> Path | None:
    """The folder whose git settings pick the call's word list, or None for the operator's whole list."""
    corpus = _corpus_module()
    slugs = corpus.gh_destinations(argv, here)
    if not slugs or slugs <= corpus.remote_repos(here):
        return here
    known = corpus.clones(corpus.load_areas())
    folders: list[Path] = []
    for slug in sorted(slugs):
        clones = [Path(clone) for clone in known.get(slug, [])]
        if not clones:
            return None
        folders += clones
    if len({_word_list(folder) for folder in folders}) != 1:
        return None
    return folders[0]


def created_repository(argv: list[str]) -> str | None:
    """`<owner>/<name>` (lower case) of the private repository a call creates, or None when it creates none
    or does not say all of: who owns it, what it is called, and that it is private."""
    words = [arg for arg in argv if not arg.startswith("-")]
    if words[:2] == ["repo", "create"]:
        return _repo_create_repository(argv[argv.index("create") + 1:])
    if words[:1] == ["api"]:
        return _api_created_repository(argv[argv.index("api") + 1:])
    return None


def boundary_list(slug: str, corpus: ModuleType) -> Path | None:
    """The word list of the boundary the first `repo:` line that fits `slug` declares, or None when no
    line fits, the line puts it outside every boundary, or the boundary has no list on this machine."""
    boundary = next((target for pattern, target, _ in corpus.repo_rules() if fnmatch.fnmatchcase(slug, pattern)), None)
    if boundary is None or boundary == "outside":
        return None
    path = corpus.guard_places.words_folder() / f"{boundary}.txt"
    return path if path.is_file() else None


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: words_folder.py <argv file> <folder the call is typed in>", file=sys.stderr)
        return 2
    argv = Path(sys.argv[1]).read_bytes().decode("utf-8", "replace").split("\0")
    if argv[-1:] == [""]:
        argv = argv[:-1]
    created = created_repository(argv)
    declared = boundary_list(created, _corpus_module()) if created else None
    if declared is not None:
        print(f"{LIST_PREFIX}{declared}")
        return 0
    folder = words_folder(argv, Path(sys.argv[2]))
    if folder is not None:
        print(folder)
    return 0


def _positionals(arguments: list[str], value_options: set[str]) -> list[str]:
    """The arguments that are neither an option nor the value an option in `value_options` takes."""
    found: list[str] = []
    takes_value = False
    for argument in arguments:
        if takes_value:
            takes_value = False
        elif argument.startswith("-"):
            takes_value = argument in value_options
        else:
            found.append(argument)
    return found


def _repo_create_repository(arguments: list[str]) -> str | None:
    """`<owner>/<name>` of the private repository `gh repo create <arguments>` creates, else None."""
    if _is_other_host([]):
        return None
    positionals = _positionals(arguments, REPO_CREATE_VALUE_OPTIONS)
    found = OWNER_AND_NAME.match(positionals[0]) if len(positionals) == 1 else None
    if not found or _created_visibility(arguments) not in PRIVATE_VISIBILITIES:
        return None
    return f"{found.group(1)}/{found.group(2)}".lower()


def _created_visibility(arguments: list[str]) -> str | None:
    """`private` or `internal` when, reading the `--public`, `--private` and `--internal` flags of `gh repo
    create` left to right with the last value of each, exactly one is true and every value could be read;
    else None."""
    last_values: dict[str, bool] = {}
    takes_value = False
    for argument in arguments:
        name, equals, value = argument.partition("=")
        if takes_value:
            takes_value = False
        elif _is_grouped_short(argument, REPO_CREATE_SHORT_VALUE_OPTIONS):
            return None
        elif name in VISIBILITY_FLAGS:
            if equals and value not in TRUE_VALUES | FALSE_VALUES:
                return None
            last_values[name] = not equals or value in TRUE_VALUES
        elif argument.startswith("-"):
            takes_value = argument in REPO_CREATE_VALUE_OPTIONS
    chosen = [name.removeprefix("--") for name, is_true in last_values.items() if is_true]
    return chosen[0] if len(chosen) == 1 else None


def _api_created_repository(arguments: list[str]) -> str | None:
    """`<owner>/<name>` of the private repository `gh api <arguments>` creates under an organization
    (`POST orgs/<owner>/repos` with `name` and a private visibility among its fields), else None."""
    parsed = _api_options(arguments)
    if parsed is None:
        return None
    options, positionals = parsed
    if _is_other_host([value for option, value in options if option == "--hostname"]):
        return None
    if any(option == "--input" for option, _ in options):
        return None
    fields = [value.partition("=")[::2] for option, value in options if option in API_FIELD_OPTIONS]
    if any(value.startswith("@") for _, value in fields):
        return None
    # `gh api` sends `key[]=…` as an array and `key[sub]=…` as an object under `key`: such a key of a
    # field that takes one value is not read, and counts as giving that field once more.
    bases = [key.partition("[")[0] for key, _ in fields]
    if any(bases.count(base) > 1 or key != base for (key, _), base in zip(fields, bases) if base in SINGLE_FIELDS):
        return None
    values = dict(fields)
    is_private = values.get("private") == "true" if "private" in values else None
    has_private_visibility = values.get("visibility") in PRIVATE_VISIBILITIES if "visibility" in values else None
    if is_private is not None and has_private_visibility is not None and is_private != has_private_visibility:
        return None
    method = next((value for option, value in reversed(options) if option == "--method"), "")
    endpoint = ORG_REPOS_ENDPOINT.match(positionals[0]) if len(positionals) == 1 else None
    name = values.get("name", "")
    if method.upper() != "POST" or not endpoint or not (is_private or has_private_visibility) \
            or not OWNER_AND_NAME.match(f"x/{name}"):
        return None
    return f"{endpoint.group(1)}/{name}".lower()


def _api_options(arguments: list[str]) -> tuple[list[tuple[str, str]], list[str]] | None:
    """(option, value) pairs of the options of `gh api` that take a value (a short one under the long name it
    stands for, `-fkey=value` and `--field=key=value` read as `-f key=value`) and the positional arguments,
    or None when an argument is not read: grouped short flags, or an option with no value."""
    options: list[tuple[str, str]] = []
    positionals: list[str] = []
    waiting = ""
    for argument in arguments:
        name, equals, value = argument.partition("=")
        if waiting:
            options.append((waiting, argument))
            waiting = ""
        elif argument.startswith("--"):
            if name in API_LONG_VALUE_OPTIONS and equals:
                options.append((name, value))
            elif name in API_LONG_VALUE_OPTIONS:
                waiting = name
        elif argument.startswith("-") and len(argument) > 1:
            if _is_grouped_short(argument, set(API_SHORT_VALUE_OPTIONS)):
                return None
            long_name = API_SHORT_VALUE_OPTIONS.get(argument[:2])
            if long_name and len(argument) > 2:
                options.append((long_name, argument[2:].removeprefix("=")))
            elif long_name:
                waiting = long_name
        else:
            positionals.append(argument)
    return None if waiting else (options, positionals)


def _is_grouped_short(argument: str, value_options: set[str]) -> bool:
    """Whether `argument` is several short flags written together (`-cr`), whose first letter does not take
    a value: any letter after it may take the value that follows, so the call cannot be read."""
    return len(argument) > 2 and argument[0] == "-" and argument[1] != "-" and argument[:2] not in value_options


def _is_other_host(hostnames: list[str]) -> bool:
    """Whether `GH_HOST` or one of the `--hostname` values names a host other than github.com, where the
    boundary a `repo:` line declares an owner in does not apply."""
    return any(host and host.lower() != GITHUB_HOST for host in [*hostnames, os.environ.get("GH_HOST", "")])


def _corpus_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _word_list(folder: Path) -> str:
    """The `guard.wordlist` the git settings of `folder` name, or "" when they name none."""
    found = subprocess.run(["git", "-C", str(folder), "config", "--get", "guard.wordlist"],
                           capture_output=True, text=True, check=False)
    return found.stdout.strip()


if __name__ == "__main__":
    sys.exit(main())
