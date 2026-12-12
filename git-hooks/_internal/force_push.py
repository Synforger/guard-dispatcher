"""The check of a push that rewrites history, for a repository whose destination line says `order`.

git-hooks/pre-push runs `force_push.py check <url>` for every push to such a repository (a shell
can drop any variable that would tell an agent's push from a person's). It sees what the agent's
command line did not show (a force set in a config, an alias or a script's code): a push that
rewrites a ref stops. A person who means the rewrite pushes with --no-verify.

    force_push.py check <url>     ref lines of the pre-push hook on stdin; exit 0 lets the push on,
                                  1 stops it with the reason on stderr
"""

from __future__ import annotations

import re
import sys

# A ref that does not exist on one side is named by a sha of zeros, 40 of them or 64 in a SHA-256 repository.
ZERO_SHA = re.compile(r"0+")
REFUSAL = (
    "[pre-push] this push rewrites {refs} on {url}, whose history destinations.txt holds to the "
    "operator's own hand (`order`): no tab, the guard's tab included, rewrites it. A person pushing by "
    "hand who means the rewrite pushes with --no-verify"
)


def rewrites(ref_lines: str) -> list[str]:
    """The remote refs a push's ref lines (`<local ref> <local sha> <remote ref> <remote sha>`)
    overwrite with a commit that is not their descendant. A new ref and a deletion rewrite nothing;
    a remote commit this repository does not hold counts as rewritten, since it cannot be shown to
    be an ancestor."""
    import subprocess   # loaded where it is used: the hook runs this for every push to such a repository
    found = []
    for line in ref_lines.splitlines():
        fields = line.split()
        if len(fields) != 4:
            continue
        _, local_sha, remote_ref, remote_sha = fields
        if ZERO_SHA.fullmatch(local_sha) or ZERO_SHA.fullmatch(remote_sha):
            continue
        ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", remote_sha, local_sha],
                                  capture_output=True)
        if ancestor.returncode != 0:
            found.append(remote_ref)
    return found


def check(url: str, ref_lines: str) -> str | None:
    """None when the push may go on, else why it stops: it rewrites a ref."""
    refs = rewrites(ref_lines)
    return REFUSAL.format(refs=", ".join(refs), url=url) if refs else None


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
