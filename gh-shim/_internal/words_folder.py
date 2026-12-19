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
  read the list from, and a folder the call is typed in says nothing about where it goes. Every other
  creation (no owner, an account's own `user/repos`, an owner nothing declares, a repository that
  is not private, a boundary with no list) is read as below;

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
#: `gh api` options that take their value as the next argument.
API_VALUE_OPTIONS = {"-X", "--method", "-f", "--raw-field", "-F", "--field", "-H", "--header", "-q", "--jq",
                     "-t", "--template", "--input", "--hostname", "--cache", "-p", "--preview"}
API_FIELD_OPTIONS = {"-f", "--raw-field", "-F", "--field"}
PRIVATE_VISIBILITIES = {"private", "internal"}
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
        positionals = _positionals(argv[argv.index("create") + 1:], REPO_CREATE_VALUE_OPTIONS)
        private = any(arg in ("--private", "--internal") for arg in argv)
        found = OWNER_AND_NAME.match(positionals[0]) if len(positionals) == 1 else None
        return f"{found.group(1)}/{found.group(2)}".lower() if found and private else None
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


def _api_created_repository(arguments: list[str]) -> str | None:
    """`<owner>/<name>` of the private repository `gh api <arguments>` creates under an organization
    (`POST orgs/<owner>/repos` with `name` and a private visibility among its fields), else None."""
    method = ""
    fields: dict[str, str] = {}
    for index, argument in enumerate(arguments):
        following = arguments[index + 1] if index + 1 < len(arguments) else ""
        if argument in ("-X", "--method"):
            method = following
        elif argument.startswith("--method="):
            method = argument.split("=", 1)[1]
        elif argument.startswith("-X") and not argument.startswith("--"):
            method = argument[2:]
        elif (field := _field(argument, following)) is not None:
            key, _, value = field.partition("=")
            fields[key] = value
    positionals = _positionals(arguments, API_VALUE_OPTIONS)
    endpoint = ORG_REPOS_ENDPOINT.match(positionals[0]) if len(positionals) == 1 else None
    private = fields.get("private") == "true" or fields.get("visibility") in PRIVATE_VISIBILITIES
    name = fields.get("name", "")
    if method.upper() != "POST" or not endpoint or not private or not OWNER_AND_NAME.match(f"x/{name}"):
        return None
    return f"{endpoint.group(1)}/{name}".lower()


def _field(argument: str, following: str) -> str | None:
    """The `key=value` a `gh api` field option carries (`-f key=value`, `--field=key=value`, `-fkey=value`),
    or None when `argument` is not one."""
    if argument in API_FIELD_OPTIONS:
        return following
    long_form = next((argument[len(option) + 1:] for option in API_FIELD_OPTIONS
                      if option.startswith("--") and argument.startswith(f"{option}=")), None)
    if long_form is not None:
        return long_form
    if argument[:2] in ("-f", "-F"):
        return argument[2:].removeprefix("=")
    return None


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
