"""The check of a push that rewrites or deletes a default branch, for a repository whose line says `order`.

git-hooks/pre-push runs `force_push.py check <url>` for every push to such a repository (a shell
can drop any variable that would tell an agent's push from a person's). It sees what the agent's
command line did not show (a force set in a config, an alias or a script's code): a push that
rewrites or deletes a default branch (`main`, `master`, `develop`, and the branch the remote's HEAD names)
stops. A rewrite or a deletion of any other branch passes. A person who means it pushes with --no-verify.
area-guard.py asks `touches_default` of the forced push or the deletion a command line shows.

    force_push.py check <url>     ref lines of the pre-push hook on stdin; exit 0 lets the push on,
                                  1 stops it with the reason on stderr
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: The branches that are default whatever the remote says.
DEFAULT_BRANCHES = ("main", "master", "develop")
BRANCH_PREFIX = "refs/heads/"
#: How a refspec names the branch checked out (`+HEAD`, `HEAD:main`).
CURRENT_BRANCH = "HEAD"
REMOTE_PREFIX = "refs/remotes/"
# A ref that does not exist on one side is named by a sha of zeros, 40 of them or 64 in a SHA-256 repository.
ZERO_SHA = re.compile(r"0+")
REFUSAL = (
    "[pre-push] this push {changes} on {url}, a default branch of a repository whose history "
    "destinations.txt holds to the operator's own hand (`order`): no tab, the guard's tab included, "
    "makes the change. A person pushing by hand who means it pushes with --no-verify"
)


def git_output(arguments: list[str], repo: Path | None) -> str | None:
    """What `git <arguments>` prints in `repo` (the current folder when None), or None when it fails."""
    import subprocess   # loaded where it is used: the entry guard imports this file for every call
    command = ["git", *(["-C", str(repo)] if repo else []), *arguments]
    answer = subprocess.run(command, capture_output=True, text=True)
    return answer.stdout.strip() if answer.returncode == 0 else None


def default_branches(repo: Path | None = None) -> set[str]:
    """The names of the default branches of the repository at `repo` (the current folder when None):
    DEFAULT_BRANCHES, and the branch each remote's HEAD names (`refs/remotes/<remote>/HEAD`)."""
    found = set(DEFAULT_BRANCHES)
    listed = git_output(["for-each-ref", "--format=%(refname) %(symref)", "refs/remotes/*/HEAD"], repo)
    for line in (listed or "").splitlines():
        refname, _, target = line.partition(" ")
        remote = refname.removeprefix(REMOTE_PREFIX).partition("/")[0]
        if target.startswith(f"{REMOTE_PREFIX}{remote}/"):
            found.add(target[len(f"{REMOTE_PREFIX}{remote}/"):])
    return found


def touches_default(branches: list[str] | None, repo: Path | None = None) -> bool:
    """Whether a forced push that writes `branches` (push_options.forced_branches: None for every branch,
    empty or `HEAD` for the current one) may rewrite a default branch of the repository at `repo`. A
    current branch that cannot be told counts as one."""
    if branches is None:
        return True
    names = [name for name in branches if name != CURRENT_BRANCH]
    if len(names) < len(branches) or not branches:
        current = git_output(["symbolic-ref", "-q", "--short", CURRENT_BRANCH], repo)
        if current is None:
            return True
        names.append(current)
    return bool(set(names) & default_branches(repo))


def rewrites(ref_lines: str) -> list[str]:
    """The remote refs a push's ref lines (`<local ref> <local sha> <remote ref> <remote sha>`)
    overwrite with a commit that is not their descendant. A new ref and a deletion rewrite nothing;
    a remote commit this repository does not hold counts as rewritten, since it cannot be shown to
    be an ancestor."""
    import subprocess   # loaded where it is used: the hook runs this for every push to such a repository
    found = []
    for _, local_sha, remote_ref, remote_sha in ref_fields(ref_lines):
        if ZERO_SHA.fullmatch(local_sha) or ZERO_SHA.fullmatch(remote_sha):
            continue
        ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", remote_sha, local_sha],
                                  capture_output=True)
        if ancestor.returncode != 0:
            found.append(remote_ref)
    return found


def deletions(ref_lines: str) -> list[str]:
    """The remote refs a push's ref lines delete (a local sha of zeros: `(delete) 000... <remote ref> <sha>`)."""
    return [remote_ref for _, local_sha, remote_ref, _ in ref_fields(ref_lines) if ZERO_SHA.fullmatch(local_sha)]


def ref_fields(ref_lines: str) -> list[list[str]]:
    """The four fields of each ref line of a push (`<local ref> <local sha> <remote ref> <remote sha>`)."""
    return [fields for fields in (line.split() for line in ref_lines.splitlines()) if len(fields) == 4]


def default_refs(refs: list[str], defaults: set[str]) -> list[str]:
    """The refs among `refs` that are a default branch."""
    return [ref for ref in refs if ref.startswith(BRANCH_PREFIX) and ref[len(BRANCH_PREFIX):] in defaults]


def check(url: str, ref_lines: str) -> str | None:
    """None when the push may go on, else why it stops: it rewrites or deletes a default branch of the
    repository the hook runs in."""
    defaults = default_branches()
    changes = [f"{verb} {ref}" for verb, found in (("rewrites", rewrites(ref_lines)), ("deletes", deletions(ref_lines)))
               for ref in default_refs(found, defaults)]
    return REFUSAL.format(changes=" and ".join(changes), url=url) if changes else None


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "check":
        print("usage: force_push.py check <url>  (ref lines on stdin)", file=sys.stderr)
        return 2
    why = check(argv[1], sys.stdin.read())
    if why:
        print(why, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
