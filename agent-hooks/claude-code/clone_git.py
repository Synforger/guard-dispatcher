"""What a git run in the guard's deployed clone, or in a worktree of it, changes of what the guard runs from.

area-guard.py hands over each git call it finds in a command line (send_places), as its subcommand and the
words after it, with whether it runs in the clone or in a worktree of it, and refuses the call when
`clone_git_change` names a change. The judgement reads the words only: it touches no file and runs nothing.

In the clone, a git changes what the guard runs from when it changes the working tree, the index or HEAD, the
settings or the remotes, or a ref git may take one of the names the deployment reads (`develop`,
`origin/develop`, HEAD) for. A worktree has a working tree, an index and a HEAD of its own, so only the parts
it shares with the clone count there: the settings, the remotes and those refs. The subcommands are judged from
closed tables: one in none of them (an alias, `fast-import`, one git adds later) is refused, since the guard
does not know what it changes, and so is any but a reading one given a setting for the call (`-c`).

The same forms keep the refs the table of public text is read at, in the repositories it is read from:
`public_ref_change` names a git that writes `refs/remotes/origin/*` by hand there.
"""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Callable
from pathlib import Path

#: The reason given for a subcommand in none of the tables below.
UNKNOWN_CHANGE = "the guard does not know what it changes"
#: Subcommands that only read the repository, whatever their words (from `git help -a`; one that may write a file,
#: an object or a setting with some word, as `format-patch`, `archive -o`, `hash-object -w`, is not here).
GIT_READS = frozenset({
    "log", "status", "diff", "show", "rev-parse", "ls-files", "ls-remote", "ls-tree", "cat-file", "for-each-ref",
    "show-ref", "describe", "blame", "annotate", "grep", "shortlog", "merge-base", "name-rev", "rev-list", "var",
    "version", "help", "count-objects", "fsck", "verify-commit", "verify-tag", "verify-pack", "check-ignore",
    "check-attr", "check-mailmap", "check-ref-format", "cherry", "range-diff", "whatchanged", "diff-tree",
    "diff-index", "diff-files", "show-branch", "show-index", "get-tar-commit-id", "patch-id"})
#: Subcommands that write, but nothing the deployment reads: what they send away, objects and their packs, the
#: notes and the reflogs. `maintenance` passes only as `maintenance run` (its other words register settings).
GIT_WRITES_ELSEWHERE = frozenset({"push", "gc", "prune", "notes", "reflog", "pack-refs", "repack", "prune-packed",
                                  "commit-graph", "multi-pack-index"})
#: What a subcommand of git changes in the working tree, the index and HEAD it runs with, whatever its words.
GIT_CHANGES_TREE = frozenset({
    "checkout", "switch", "restore", "reset", "clean", "commit", "merge", "rebase", "cherry-pick", "revert", "am",
    "add", "rm", "mv", "read-tree", "update-index", "checkout-index", "bisect"})
#: What a subcommand of git changes that every worktree shares, whatever its words: what git hands back for a
#: commit (`replace`), every ref at once (`filter-branch`), and the settings and hooks (`init` copies hooks in).
GIT_CHANGES_SHARED = frozenset({"replace", "filter-branch", "init"})
#: A subcommand that only reads with these words as its first (or has none), and changes the part named with any
#: other; whether that part is shared with the worktrees.
GIT_READS_FIRST = {"stash": ({"list", "show"}, "its working tree", False),
                   "remote": ({"show", "get-url", "-v", "--verbose"}, "its remotes", True),
                   "submodule": ({"status", "summary"}, "its working tree", False),
                   "sparse-checkout": ({"list"}, "its working tree", False)}
#: The names the deployment reads (guard-update.sh: `checkout -B develop origin/develop`, `log origin/develop..develop`).
DEPLOYED_NAMES = ("develop", "origin/develop")
#: Every ref git may take one of DEPLOYED_NAMES for, in the order it looks (`$GIT_DIR/<name>`, `refs/<name>`,
#: `refs/tags/<name>`, `refs/heads/<name>`, `refs/remotes/<name>`, `refs/remotes/<name>/HEAD`), and HEAD: a ref
#: written at one of them changes what the deployment checks out, as a tag named `origin/develop` would.
DEPLOYED_REFS = frozenset({"HEAD", *(form.format(name) for name in DEPLOYED_NAMES for form in (
    "{}", "refs/{}", "refs/tags/{}", "refs/heads/{}", "refs/remotes/{}", "refs/remotes/{}/HEAD"))})
#: DEPLOYED_REFS as a worktree shares them: its HEAD is its own.
SHARED_DEPLOYED_REFS = DEPLOYED_REFS - {"HEAD"}
#: The refs a published repository's text is read at (corpus-scan.py): what its remote carries.
PUBLIC_REFS = frozenset({"refs/remotes/origin/*"})
#: The URLs that name a repository on a host: `https://`, and over SSH `ssh://` and `user@host:path`. Each is
#: (whether it goes over SSH, its form, which gives the host and the path).
HOSTED_URLS = ((False, re.compile(r"(?i:https)://(?:[^/@]*@)?([^/@]+)/(.+)")),
               (True, re.compile(r"(?i:ssh)://(?:[^/@]*@)?([^/@]+)/(.+)")),
               (True, re.compile(r"[^/@:]+@([^/:]+):(.+)")))
#: A setting for one call that leaves where a fetch comes from and what it writes as they are: it asks for no
#: stored credential.
NO_CREDENTIAL_HELPER = "credential.helper="
BRANCH_VALUED = frozenset({"-u", "--set-upstream-to", "--sort", "--format", "--contains", "--no-contains",
                           "--merged", "--no-merged", "--points-at"})
BRANCH_LISTS = frozenset({"-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at",
                          "--show-current"})
BRANCH_DELETES = frozenset({"-d", "-D", "--delete"})
BRANCH_MOVES = frozenset({"-m", "-M", "--move"})
BRANCH_COPIES = frozenset({"-c", "-C", "--copy"})
#: What a branch keeps in the settings for itself: its upstream and its description.
BRANCH_OWN_SETTINGS = frozenset({"-u", "--set-upstream-to", "--unset-upstream", "--edit-description"})
TAG_VALUED = frozenset({"-m", "--message", "-F", "--file", "-u", "--local-user", "--cleanup", "--sort", "--format",
                        "--contains", "--no-contains", "--merged", "--no-merged", "--points-at"})
TAG_READS = frozenset({"-l", "--list", "-v", "--verify", "--contains", "--no-contains", "--merged", "--no-merged",
                       "--points-at"})
FETCH_VALUED = frozenset({"--depth", "--deepen", "--shallow-since", "--shallow-exclude", "-j", "--jobs",
                          "--upload-pack", "--refmap", "--negotiation-tip", "--filter", "-o", "--server-option",
                          "--recurse-submodules-default", "--submodule-prefix"})
#: Options of a fetch that run a program the line does not show (`--upload-pack`), write the branch checked out
#: (`-u`), send the fetched refs where the words do not say (`--refmap`), or set the upstream of the branch checked
#: out (`--set-upstream`).
FETCH_REFUSED = frozenset({"--upload-pack", "-u", "--update-head-ok", "--refmap", "--set-upstream"})
#: Those of them that change what a PUBLIC_REFS ref is given: the others write the branch checked out or its settings.
PUBLIC_FETCH_REFUSED = frozenset({"--upload-pack", "--refmap"})
#: A pull's options that take a value, beside a fetch's: the merge's strategy and its options.
PULL_VALUED = FETCH_VALUED | frozenset({"-s", "--strategy", "-X", "--strategy-option", "--cleanup"})
WORKTREE_VALUED = frozenset({"-b", "-B", "--reason"})
#: The options of `checkout` and `switch` that make or reset the branch they name, and the one that checks out a
#: branch another worktree has out (where a commit then moves it).
CHECKOUT_MAKES = frozenset({"-b", "-B", "-c", "-C", "--create", "--force-create", "--orphan"})
CHECKOUT_VALUED = CHECKOUT_MAKES | frozenset({"--conflict", "--pathspec-from-file"})
CONFIG_READS = frozenset({"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list", "--show-origin"})
#: The first words of `git config` that name what it does (git 2.46 on): these read, the others write.
CONFIG_READ_VERBS = frozenset({"get", "list"})
CONFIG_WRITE_VERBS = frozenset({"set", "unset", "rename-section", "remove-section", "edit"})
CONFIG_ELSEWHERE = frozenset({"--global", "--system"})
#: The options of `git archive` that take a value.
ARCHIVE_VALUED = frozenset({"--format", "--prefix", "-o", "--output", "--remote", "--exec", "--add-file",
                            "--add-virtual-file", "--mtime"})
#: What makes an archive more than a read: a file it writes (`-o`), and a program it runs for `--remote` (`--exec`).
ARCHIVE_CHANGES = frozenset({"-o", "--output", "--exec"})


def clone_git_change(sub: str, rest: tuple[str, ...], *, worktree: bool = False,
                     configured: bool = False) -> str | None:
    """What `git <sub> <rest>` changes of what the guard runs from or what its deployment reads, or None, run in a
    deployed clone of the guard, or with `worktree` in a worktree of one.

    In the clone it changes: the working tree, the index or HEAD (GIT_CHANGES_TREE, the writing forms of
    GIT_READS_FIRST, an `apply` that applies), what every worktree shares (GIT_CHANGES_SHARED), a ref of
    DEPLOYED_REFS (`branch`, `tag`, `fetch`, `worktree add`, `update-ref`, `symbolic-ref`), the settings (`config`
    that writes) or the remotes. The deployment's own steps (deploys) pass. In a worktree, its own working tree,
    index and HEAD are its own to change; a checkout that makes or resets a branch of DEPLOYED_REFS, or takes the
    branch another worktree has out, is still refused. Any other ref may be made and removed (`branch x`,
    `branch -D x`, `tag t`, a fetch into `refs/remotes/pr/5`), GIT_READS read and GIT_WRITES_ELSEWHERE pass. A
    subcommand in no table changes what the guard does not know (UNKNOWN_CHANGE), and with `configured` (a
    setting given for the call: `-c`, `--config-env`) any but GIT_READS may change what its words do not say."""
    flags = {word.partition("=")[0] for word in rest if word.startswith("-")}
    words = [word for word in rest if not word.startswith("-")]
    deployed = SHARED_DEPLOYED_REFS if worktree else DEPLOYED_REFS
    if sub in GIT_READS:
        return None
    if configured:
        return "what a setting given for this call (-c, --config-env) makes it do"
    if not worktree and deploys(sub, rest):
        return None
    if sub in GIT_WRITES_ELSEWHERE or (sub == "maintenance" and words[:1] == ["run"]):
        return None
    if sub in GIT_CHANGES_SHARED:
        return "what every worktree of it shares"
    if sub in GIT_CHANGES_TREE:
        return checkout_change(sub, rest, deployed) if worktree else "its working tree, index or HEAD"
    if sub in GIT_READS_FIRST:
        reads, part, shared = GIT_READS_FIRST[sub]
        first = words[0] if words else None
        changes = not (first in reads or flags & reads) and (first is not None or sub == "stash")
        return part if changes and (shared or not worktree) else None
    if sub == "archive":
        # to standard output an archive only reads (`git archive <commit> | tar -x -C <elsewhere>`)
        options, _ = git_words(rest, ARCHIVE_VALUED)
        written = sorted(options.keys() & ARCHIVE_CHANGES)
        return f"what {written[0]} does" if written else None
    if sub == "apply":
        writes = not flags & {"--check", "--stat", "--numstat", "--summary"}
        return "its working tree or index" if writes and not worktree else None
    if sub == "pull":
        return fetch_change(rest, deployed, PULL_VALUED) if worktree else "its working tree, index or HEAD"
    if sub == "config":
        if flags & CONFIG_ELSEWHERE or words[:1] and words[0] in CONFIG_READ_VERBS:
            return None
        writes = bool(flags & {"-f", "--file", "-e", "--edit"}) or bool(words[:1] and words[0] in CONFIG_WRITE_VERBS) \
            or not flags & CONFIG_READS and (
            len(words) > 1 or bool(flags & {"--unset", "--unset-all", "--add", "--replace-all", "--rename-section",
                                           "--remove-section"}))
        return "its settings" if writes else None
    if sub == "branch":
        return branch_change(rest, deployed)
    if sub == "tag":
        return tag_change(rest, deployed)
    if sub == "fetch":
        return fetch_change(rest, deployed)
    if sub == "worktree":
        return worktree_change(rest, deployed)
    if sub in ("update-ref", "symbolic-ref"):
        return named_ref_change(sub, rest, deployed)
    return UNKNOWN_CHANGE


def deploys(sub: str, rest: tuple[str, ...]) -> bool:
    """Whether `git <sub> <rest>` is the shape the guard's deployment (`guard-update.sh`) takes a clone to
    develop with: `checkout [-q] -B develop origin/develop`, and the fast-forward or reset to `origin/develop`.
    Any other branch or commit for the checkout, the reset and the merge is not."""
    flags = [word for word in rest if word.startswith("-")]
    words = [word for word in rest if not word.startswith("-")]
    quiet = {"-q", "--quiet"}
    if sub == "checkout":
        return tuple(word for word in rest if word not in quiet) == ("-B", "develop", "origin/develop")
    if sub == "reset":
        return set(flags) <= quiet | {"--hard"} and words == ["origin/develop"]
    if sub == "merge":
        return set(flags) <= quiet | {"--ff-only"} and "--ff-only" in flags and words == ["origin/develop"]
    return False


def git_words(rest: tuple[str, ...], valued: frozenset[str]) -> tuple[dict[str, str | None], list[str]]:
    """({option: its value, None for one that takes none}, the operands) of a git subcommand's words. A cluster
    of letters (`-fD`) is read letter by letter; an option in `valued` takes what follows its `=`, the rest of its
    cluster, or the next word; `--` ends the options."""
    options: dict[str, str | None] = {}
    operands: list[str] = []
    at, ended = 0, False
    while at < len(rest):
        word = rest[at]
        at += 1
        if ended or not word.startswith("-") or word == "-":
            operands.append(word)
        elif word == "--":
            ended = True
        elif word.startswith("--"):
            name, equals, value = word.partition("=")
            if name in valued and not equals:
                value, at = (rest[at] if at < len(rest) else ""), at + 1
            options[name] = value if name in valued else None
        else:
            for place, letter in enumerate(word[1:], 2):
                option = f"-{letter}"
                if option in valued:
                    value = word[place:] or (rest[at] if at < len(rest) else "")
                    at += not word[place:]
                    options[option] = value
                    break
                options[option] = None
    return options, operands


def deployed_ref(ref: str, deployed: frozenset[str]) -> bool:
    """Whether a ref written out in full, or a pattern of refs (`refs/heads/*`), reaches one of `deployed`, each
    a ref or a pattern of refs (PUBLIC_REFS). Case does not count: on a file system that does not tell `Develop`
    from `develop`, both are one file."""
    ref = ref.casefold()
    return any(fnmatch.fnmatchcase(each, ref) or fnmatch.fnmatchcase(ref, each)
               for each in (each.casefold() for each in deployed))


def checkout_change(sub: str, rest: tuple[str, ...], deployed: frozenset[str]) -> str | None:
    """The ref of `deployed` a git that changes a worktree's own tree writes as well, or None: a `checkout` or a
    `switch` that makes or resets a branch of `deployed` (`-B develop`), or takes a branch another worktree has
    out (`--ignore-other-worktrees`), where a commit then moves it."""
    if sub not in ("checkout", "switch"):
        return None
    options, _ = git_words(rest, CHECKOUT_VALUED)
    if "--ignore-other-worktrees" in options:
        return "the branch another worktree has out"
    made = next((options[option] for option in CHECKOUT_MAKES if options.get(option)), None)
    return f"the ref refs/heads/{made}" if made and deployed_ref(f"refs/heads/{made}", deployed) else None


def branch_change(rest: tuple[str, ...], deployed: frozenset[str]) -> str | None:
    """The ref of `deployed` a `git branch` writes, removes or sets the settings of, or None: the branch it
    makes or forces (`branch x`, `-f x`), deletes (`-d`), moves (`-m`; one name moves the branch out, HEAD's) or
    copies onto (`-c`), or whose upstream or description it sets; `-r` names remote-tracking branches."""
    options, names = git_words(rest, BRANCH_VALUED)
    if options.keys() & BRANCH_LISTS:
        return None
    if options.keys() & BRANCH_DELETES:
        touched = names
    elif options.keys() & BRANCH_MOVES:
        touched = names if len(names) > 1 else ["HEAD", *names]
    elif options.keys() & BRANCH_COPIES:
        touched = names[-1:]
    elif options.keys() & BRANCH_OWN_SETTINGS:
        touched = names[-1:] or ["HEAD"]
    else:
        touched = names[:1]
    kind = "refs/remotes/" if options.keys() & {"-r", "--remotes"} else "refs/heads/"
    found = next((ref for name in touched
                  if deployed_ref(ref := name if name == "HEAD" else kind + name, deployed)), None)
    return f"the ref {found}" if found else None


def tag_change(rest: tuple[str, ...], deployed: frozenset[str]) -> str | None:
    """The ref of `deployed` a `git tag` makes, forces or deletes (a tag named `develop` or `origin/develop`),
    or None; listing and verifying write nothing."""
    options, names = git_words(rest, TAG_VALUED)
    if options.keys() & TAG_READS or not names:
        return None
    touched = names if options.keys() & {"-d", "--delete"} else names[:1]
    found = next((ref for name in touched if deployed_ref(ref := f"refs/tags/{name}", deployed)), None)
    return f"the ref {found}" if found else None


def fetched_into(destination: str) -> str:
    """The ref a fetch writes for the right side of a refspec, as git spells it out (`develop` is a branch)."""
    if destination.startswith("refs/"):
        return destination
    if destination.startswith(("heads/", "tags/", "remotes/")):
        return f"refs/{destination}"
    return f"refs/heads/{destination}"


def fetch_change(rest: tuple[str, ...], deployed: frozenset[str], valued: frozenset[str] = FETCH_VALUED,
                 refused_options: frozenset[str] = FETCH_REFUSED) -> str | None:
    """What of the clone a `git fetch` (or the fetch of a `git pull`, whose options `valued` names) changes that
    the deployment reads, or None. A fetch writes where its refspecs' right sides say (`src:dst`, `+src:dst`,
    `tag <name>`) and FETCH_HEAD; a source alone, from origin, another remote, a path or a URL, writes what the
    remote's own settings say, and those an agent does not change in the clone. `refused_options` are refused
    whatever they write."""
    options, words = git_words(rest, valued)
    if refused := sorted(options.keys() & refused_options):
        return f"what {refused[0]} does"
    specs = [] if options.keys() & {"--all", "--multiple", "--stdin"} else words[1:]
    for at, spec in enumerate(specs):
        if spec == "tag" and at + 1 < len(specs):
            destination = f"refs/tags/{specs[at + 1]}"
        else:
            _, colon, right = spec.removeprefix("+").partition(":")
            if spec.startswith("^") or not colon or not right:
                continue
            destination = fetched_into(right)
        if deployed_ref(destination, deployed):
            return f"the ref {destination}"
    return "the refs its standard input names" if "--stdin" in options else None


def worktree_change(rest: tuple[str, ...], deployed: frozenset[str]) -> str | None:
    """The branch of `deployed` a `git worktree add` makes, forces or checks out in a new worktree (where a
    commit moves it), or None: `-b`/`-B <name>`, the branch `develop` named as what to check out, or with neither
    and no `--detach`, the branch named after the new folder."""
    if rest[:1] != ("add",):
        return None
    options, names = git_words(rest[1:], WORKTREE_VALUED)
    if options.keys() & {"--detach", "-d"}:
        return None
    made = options.get("-B") or options.get("-b")
    if made is None and len(names) > 1:
        out = names[1].removeprefix("refs/").removeprefix("heads/")
        return f"the ref refs/heads/{out}" if out.casefold() == "develop" else None
    made = made if made is not None else Path(names[0]).name if names else ""
    return f"the ref {ref}" if made and deployed_ref(ref := f"refs/heads/{made}", deployed) else None


def named_ref_change(sub: str, rest: tuple[str, ...], deployed: frozenset[str]) -> str | None:
    """The ref of `deployed` an `update-ref` or a `symbolic-ref` writes or deletes, as it names it (a name with
    no `refs/` is a file of the git folder, which git reads first: `update-ref develop` makes `$GIT_DIR/develop`),
    or None; a symbolic-ref that only reads (one name, no `-d`) writes nothing. A `symbolic-ref` whose value is
    a ref of `deployed` counts as writing it too (`symbolic-ref HEAD refs/heads/develop`: a commit then moves it)."""
    options, names = git_words(rest, frozenset({"-m"}))
    if sub == "update-ref" and "--stdin" in options:
        return "the refs its standard input names"
    writes = sub == "update-ref" or len(names) > 1 or bool(options.keys() & {"-d", "--delete"})
    touched = names[:2] if sub == "symbolic-ref" else names[:1]
    found = next((name for name in touched if deployed_ref(name, deployed)), None) if writes else None
    return f"the ref {found}" if found else None


def hosted_repository(url: str) -> tuple[str, str, bool] | None:
    """(the host as written, the path, whether over SSH) of the repository a URL names, the path spelled one way
    for every scheme: no `/` or `.git` at its end. None for anything else (a path of this machine, `file://`)."""
    for over_ssh, form in HOSTED_URLS:
        if found := form.fullmatch(url):
            return found[1], found[2].rstrip("/").removesuffix(".git"), over_ssh
    return None


def same_repository(url: str, other: str, ssh_hostname: Callable[[str], str]) -> bool:
    """Whether two URLs name one repository on a host: the same path, and the same host in any case. Where the
    hosts differ, the one an SSH URL writes is read as `ssh_hostname` reads it (a name ssh's settings give)."""
    named, kept = hosted_repository(url), hosted_repository(other)
    if named is None or kept is None or named[1] != kept[1]:
        return False
    if named[0].lower() == kept[0].lower():
        return True
    first, second = ((ssh_hostname(host) if over_ssh else host).lower() for host, _, over_ssh in (named, kept))
    return first == second


def public_ref_change(sub: str, rest: tuple[str, ...], *, origin: str = "", settings: tuple[str, ...] = (),
                      ssh_hostname: Callable[[str], str] = str) -> str | None:
    """What of PUBLIC_REFS a `git <sub> <rest>` writes by hand, or None, run in a repository the table of public
    text is read from: the table counts what such a ref holds as published, so a commit never pushed is not to
    reach it. An `update-ref` or `symbolic-ref` that writes one; a fetch, or the fetch of a pull, from anywhere
    but `origin` (a path, `.`, a `file://` URL, another remote) whose refspec writes one; and a fetch that sends
    refs where its words do not say (`--refmap`) or runs a program of its own to serve them (`--upload-pack`).
    A fetch of origin, which brings what the remote holds, passes. So does a fetch of a URL that names the same
    repository on a host as `origin`, the repository's `remote.origin.url` (same_repository, `ssh_hostname`), with
    no setting for the call (`settings`) but NO_CREDENTIAL_HELPER: a clone fetched without signing in."""
    if sub in ("update-ref", "symbolic-ref"):
        return named_ref_change(sub, rest, PUBLIC_REFS)
    if sub not in ("fetch", "pull"):
        return None
    valued = PULL_VALUED if sub == "pull" else FETCH_VALUED
    options, words = git_words(rest, valued)
    of_origin = words[:1] == ["origin"] or (bool(words) and all(each.lower() == NO_CREDENTIAL_HELPER
                                                                for each in settings)
                                            and same_repository(words[0], origin, ssh_hostname))
    if of_origin and "--upload-pack" not in options:
        return None
    return fetch_change(rest, PUBLIC_REFS, valued, PUBLIC_FETCH_REFUSED)
