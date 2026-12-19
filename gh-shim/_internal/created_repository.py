"""Whether a gh call creates a private repository, and which one: `<owner>/<name>` of the repository a
`gh repo create` or a `gh api POST orgs/<owner>/repos` makes. Read by gh-guard (words_folder.py, which scans the
call with the word list of the owner's boundary) and by area-guard (which reads the send as one into that
boundary), so that both read a creation the same way.

A creation is read as private only when everything in it says so: a visibility flag or field that cannot be read
(a value gh does not parse, a field or body read from a file, a key given twice or as an array or an object
(`visibility[]=...`, `private[x]=...`), `private` and `visibility` that disagree, grouped short flags) or a host
other than github.com leaves it unread, and an unread call has no owner here (None).
"""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Iterable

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


def created_repository(argv: list[str]) -> str | None:
    """`<owner>/<name>` (lower case) of the private repository a call creates, or None when it creates none
    or does not say all of: who owns it, what it is called, and that it is private."""
    words = [arg for arg in argv if not arg.startswith("-")]
    if words[:2] == ["repo", "create"]:
        return _repo_create_repository(argv[argv.index("create") + 1:])
    if words[:1] == ["api"]:
        return _api_created_repository(argv[argv.index("api") + 1:])
    return None


def declared_boundary(slug: str, rules: Iterable[tuple[str, str, bool]]) -> str | None:
    """The boundary the first of `rules` (the `repo:` lines of the destinations, as corpus-scan.py's
    `repo_rules()` gives them) that fits `slug` declares, or None when no line fits or the line puts the
    repository outside every boundary. Reads no file: the caller hands the lines over."""
    boundary = next((target for pattern, target, _ in rules if fnmatch.fnmatchcase(slug, pattern)), None)
    return None if boundary == "outside" else boundary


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
