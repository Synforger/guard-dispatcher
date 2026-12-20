#!/usr/bin/env python3
"""What a push sends: the one place that decides it.

Every check of a push judges what this file says goes out, and none of them reads the history on
its own. Checks that each chose their own commits judged one push three ways: after a history
rewrite they stopped it one after another, for the same reason.

  which commits   the ones no remote of the destination holds yet, less the tips this push has
                  already scanned; a push over a tip it does not descend from, or of a whole
                  history, is a rewrite. A new branch also leaves out what another remote holds
                  when a push there is checked against the same areas (corpus-scan --checked):
                  those commits have crossed every boundary this push crosses (a company's
                  history pushed for the first time to another machine of the company)
  of a rewrite    what the destination already holds is left out, compared by content: a rewrite
                  gives every commit a new hash, colleagues' too, and the destination has carried
                  them all along
                    a file          by its blob (the same bytes are already there)
                    a commit text   by the text itself
                    an author       by the address for the identity check, by name and address
                                    for the word scan (a rewrite that changed only the name sends
                                    the new name)
                  What the rewrite made new is checked as before.
  of the authors  a commit whose author, committer, both dates and text are those of a commit a
                  remote declared in the destination's boundary holds is that remote's own: a
                  history cut out of it (`git filter-repo`) numbers every commit anew and keeps
                  these. The tree is not compared (the cut changes it; the word scan and the
                  document scan read what is in it). Only a `repo:` line of destinations.txt
                  declares a boundary: a remote declared `outside` or not at all is not compared.
                  What a remote holds is read from the tips it reports itself (`git ls-remote`),
                  not from the refs under refs/remotes, which a command can write to anything: a
                  number is a digest of its history, so what is reached from a reported tip is
                  the remote's. The remote is asked at the very address its boundary was drawn
                  from, from a folder outside this repository and with only the environment that
                  is listed (KEPT_VARIABLES, the operator's own home): the repository's own
                  settings (`remote.<name>.url`, `url.*.insteadOf`) and the push line's variables
                  (GIT_SSH_COMMAND, GIT_SSH, GIT_EXEC_PATH, GIT_PROXY_COMMAND, *_PROXY, HOME) can
                  send a question for a name somewhere else. A remote that does not answer holds
                  nothing for this.
                  The question is put once per ref of a rewrite, by `kin`, which writes what it
                  found into a file (GUARD_DEST_KIN); every check of the push reads that file and
                  none asks again: the document scan leaves out the lines the original commit adds
                  too, the word scans (patch, messages, authors) and the identity check leave out
                  the matched commits. A push that is no rewrite does not ask for this.

pre-push fetches the destination once, for a rewrite only, and hands every check the folder
`build` wrote. An empty folder argument means the destination is known to hold nothing more than
its remote-tracking refs say.

    dest-known.py range <remote> <local sha> <remote sha> [^<tip>...]
                                            "rewritten" or "follows", then the revspec of the
                                            commits that go out; nothing when none do
    dest-known.py ranges <remote>           the same for every ref line pre-push reads (on stdin)
                                            together: one revspec of all they send
    dest-known.py build <dir> <ref>...      write what the refs hold into <dir>
    dest-known.py patch <dir> <rev>...      "+++ b/<path>" for every file a commit touches and
                                            "+<line>" for every line it adds to a file whose blob
                                            <dir> does not hold
    dest-known.py messages <dir> <rev>...   "<sha> <subject>\\n<body>" of the commits whose text
                                            <dir> does not hold
    dest-known.py authors <dir> <rev>...    "<name> <<address>> / <name> <<address>>" of the
                                            commits whose author or committer <dir> does not hold
    dest-known.py addresses <dir> <destination> <rev>...
                                            the author and committer addresses of the commits no
                                            remote holds, less those <dir> holds and those of
                                            a commit a remote of <destination>'s boundary holds
                                            (<destination>: a remote's name or a URL; the file
                                            GUARD_DEST_KIN names answers that when it is set)
    dest-known.py kin <destination> <rev>...
                                            write, into a new file, a JSON object of every commit
                                            of the revs a remote of <destination>'s boundary holds
                                            under another hash: its sha -> the lines that remote's
                                            commit adds; print the file's path
"""
from __future__ import annotations

import fnmatch
import functools
import hashlib
import importlib.util
import json
import os
import pwd
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ZERO = "0" * 40
CORPUS = Path(__file__).resolve().parents[1] / "corpus" / "corpus-scan.py"
# How long a destination's areas may take to tell (a GitHub repository's visibility is asked once).
CHECKED_TIMEOUT_S = 60
# How long a remote may take to report its tips.
LS_REMOTE_TIMEOUT_S = 30
OBJECTS = "objects.txt"
MESSAGES = "messages.txt"
ADDRESSES = "addresses.txt"
IDENTITIES = "identities.txt"
KIN_VARIABLE = "GUARD_DEST_KIN"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, errors="replace",
                          check=True).stdout


def is_commit(sha: str) -> bool:
    return subprocess.run(["git", "rev-parse", "--verify", "-q", f"{sha}^{{commit}}"],
                          capture_output=True).returncode == 0


def text_id(text: str) -> str:
    """A commit text as compared: its digest (the scans read it with git's own decoding)."""
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def log_rows(fields: str, *revs: str) -> list[list[str]]:
    """One row per commit of `git log`, a column per git placeholder of `fields` (`%H`, `%B`, ...)."""
    names = fields.split()
    out = git("log", "--date=raw", "--format=" + "".join(f"%x00{name}" for name in names) + "%x00", *revs).split("\0")
    width = len(names) + 1
    return [out[i:i + len(names)] for i in range(1, len(out) - len(names), width)]


def commits(*revs: str) -> list[tuple[str, str, str, str, str, str]]:
    """(sha, text, author name, author address, committer name, committer address)."""
    return [tuple(row) for row in log_rows("%H %B %an %ae %cn %ce", *revs)]  # type: ignore[misc]


def stamps(*revs: str) -> list[tuple[str, str, str, tuple[str, ...]]]:
    """(sha, author address, committer address, who and when and what) of each commit: the last is what
    makes two commits the same one under another hash, the tree apart."""
    return [(sha, ae, ce, (an, ae, ad, cn, ce, cd, text_id(text)))
            for sha, text, an, ae, ad, cn, ce, cd in log_rows("%H %B %an %ae %ad %cn %ce %cd", *revs)]


def held(folder: Path | None, name: str) -> set[str]:
    if folder is None:
        return set()
    try:
        return set((folder / name).read_text().split("\n")) - {""}
    except OSError:
        return set()


def checked_by(url: str) -> str | None:
    """The areas a push to `url` is checked against, as corpus-scan --checked prints them, or None
    when that cannot be told (no areas, a time-out, an error)."""
    try:
        r = subprocess.run(["python3", str(CORPUS), "--checked", "--dest", url,
                            "--repo", git("rev-parse", "--show-toplevel").strip()],
                           capture_output=True, text=True, timeout=CHECKED_TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError, subprocess.CalledProcessError):
        return None
    lines = r.stdout.splitlines()
    return lines[-1] if r.returncode == 0 and lines else None


@functools.lru_cache(maxsize=None)
def same_boundary(remote: str) -> tuple[str, ...]:
    """The other remotes a push to `remote` is checked against the same areas as. What they hold has
    already crossed every boundary this push crosses, so it carries nothing new across one.
    `remote` is a remote's name, or the URL itself when the push names one (`git push host:/x.git`)."""
    names = git("remote").split()
    url = {name: git("remote", "get-url", "--push", name).strip() for name in names}
    this = checked_by(url.get(remote, remote))
    if this is None:
        return ()
    return tuple(name for name in names if name != remote and checked_by(url[name]) == this)


@functools.lru_cache(maxsize=None)
def corpus_scan():
    """corpus-scan.py as a module (its name is no identifier): it reads the `repo:` lines."""
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def declared_place(url: str) -> str | None:
    """The boundary the first `repo:` line that fits the GitHub repository at `url` declares, or None
    when no line fits, the address is no GitHub one, or the line says `outside`: what sits outside is
    in no boundary, and a repository nothing declares is in none we know of."""
    corpus = corpus_scan()
    slug = corpus.github_repo(url)
    place = next((target for pattern, target, _ in corpus.repo_rules()
                  if slug and fnmatch.fnmatchcase(slug, pattern)), None)
    return None if place is None or place.lower() == "outside" else place


def kin_urls(destination: str) -> list[str]:
    """The push addresses of the remotes whose `repo:` line declares the boundary the destination's does
    (`destination` is a remote's name, or the URL itself): the address a boundary is drawn from is the one
    to ask."""
    url = {name: git("remote", "get-url", "--push", name).strip() for name in git("remote").split()}
    target = url.get(destination, destination)
    place = declared_place(target)
    # A `repo:` line names a boundary, but a public repository is outside every boundary whatever a line says
    # (corpus-scan's destination): only a destination GitHub answers is private has remotes of its boundary.
    slug = corpus_scan().github_repo(target)
    if place is None or slug is None or corpus_scan().visibility(slug) != "private":
        return []
    return sorted({address for address in url.values() if declared_place(address) == place})


# What the question to a remote keeps of the environment. A push line can carry any variable, and it
# passes from git to the hook to this question: the ones that move the program that talks to the remote
# (GIT_SSH_COMMAND, GIT_SSH, GIT_PROXY_COMMAND, GIT_EXEC_PATH's helpers, *_PROXY with GIT_SSL_*) answer
# the question as a remote that is not the one the push goes to, while the push itself goes the real way.
# So nothing is taken out by name: only what is listed stays. A fake `ssh` or `git` first in PATH would
# subvert the hook's own git and the push too, which is for the guard of the command line, not this.
KEPT_VARIABLES = (
    "PATH", "LANG",
    "SSH_AUTH_SOCK",               # ssh's keys
    "GH_TOKEN", "GITHUB_TOKEN",    # the credential helper `gh auth git-credential` reads them
)


def question_environment() -> dict[str, str]:
    """The environment of the question to a remote: the listed variables and the locale, the operator's own
    home (not the variable, which a push line moves: the settings git reads there hold the credentials) and
    no prompt."""
    env = {k: v for k, v in os.environ.items() if k in KEPT_VARIABLES or k.startswith("LC_")}
    env["HOME"] = pwd.getpwuid(os.getuid()).pw_dir
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def without_userinfo(text: str) -> str:
    """`text` with the user and password of every URL in it taken out (`https://user:secret@host/` -> `https://host/`)."""
    return re.sub(r"(\w+://)[^/@\s]+@", r"\1", text)


def say_no_answer(url: str, why: str) -> None:
    sys.stderr.write(
        f"dest-known.py: {without_userinfo(url)}, a remote of the destination's boundary, did not answer git ls-remote "
        f"({without_userinfo(why)}): nothing it holds is left out, so every line, text and author is judged. "
        "A token in the environment the remote refuses (GH_TOKEN, GITHUB_TOKEN) is one cause\n")


def reported_tips(url: str) -> list[str]:
    """The commits at the tips of the branches and tags the remote at `url` itself reports (`git ls-remote`)
    that this repository holds; none when it does not answer. A ref under refs/remotes says what a command
    wrote there, and a tip it names is a commit of the remote only when the remote reports it too.

    The question is put from an empty folder outside any repository, so what this repository's settings say of
    the address (`remote.*.url`, `url.*.insteadOf`) does not move it, and with the environment of
    question_environment, so what the push line says of the program that talks to the remote does not either;
    the operator's own settings (credentials) are the ones git reads there.

    A remote that does not answer is told on stderr: nothing it holds is left out then, and the one who pushes
    can tell "the remote was not asked" from "the remote holds none of it"."""
    try:
        with tempfile.TemporaryDirectory() as outside:
            r = subprocess.run(["git", "ls-remote", url, "refs/heads/*", "refs/tags/*"], capture_output=True,
                               text=True, timeout=LS_REMOTE_TIMEOUT_S, env=question_environment(), cwd=outside)
    except subprocess.TimeoutExpired:
        say_no_answer(url, f"no answer in {LS_REMOTE_TIMEOUT_S}s")
        return []
    except OSError as error:
        say_no_answer(url, str(error))
        return []
    if r.returncode != 0:
        # the first line names the cause (`remote: Repository not found.`); git's last is the tail of its advice
        first = next((line.strip() for line in r.stderr.splitlines() if line.strip()), "")
        say_no_answer(url, f"exit {r.returncode}" + (f": {first}" if first else ""))
        return []
    # the peeled line of an annotated tag (`<sha> refs/tags/x^{}`) is its commit
    shas = sorted({line.split("\t")[0] for line in r.stdout.splitlines() if "\t" in line})
    if not shas:
        return []
    kinds = subprocess.run(["git", "cat-file", "--batch-check=%(objecttype) %(objectname)"], input="\n".join(shas) + "\n",
                           capture_output=True, text=True).stdout.splitlines()
    return [line.split()[1] for line in kinds if line.startswith("commit ")]


def push_range(remote: str, local: str, remote_sha: str, scanned: list[str]) -> tuple[bool, str] | None:
    """(rewritten, revspec) of what a pushed ref sends, or None when nothing goes out.

    What goes out is what the new tip reaches and neither the old tip nor any tracking ref of the
    remote (or of a remote checked against the same areas) does: a branch brought up to date with
    the default branch carries the default branch's commits, which the remote already holds.
    Ranging a new branch from the default branch would scan published history forever under a
    squash-merge flow; commits an earlier ref of this push already scanned count as published.
    A push over a tip it does not descend from, or of a whole history, is a rewrite."""
    held = [f"--remotes={name}" for name in [remote, *same_boundary(remote)]]
    known_old = remote_sha != ZERO and is_commit(remote_sha)
    old = [f"^{remote_sha}"] if known_old else []
    lines = git("rev-list", "--boundary", local, *old, *scanned, "--not", *held).splitlines()
    if not any(line and not line.startswith("-") for line in lines):
        return None
    bases = sorted({line[1:] for line in lines if line.startswith("-")})
    if len(bases) == 1:
        spec = f"{bases[0]}..{local}"
    elif not bases:
        spec = local                           # nothing reachable is published: the whole history
    else:
        spec = " ".join([local, *(f"^{b}" for b in bases)])
    # The old tip gone here, or one the new tip does not descend from: the history was rewritten.
    replaced = remote_sha != ZERO and (not known_old or subprocess.run(
        ["git", "merge-base", "--is-ancestor", remote_sha, local], capture_output=True).returncode != 0)
    return not bases or replaced, spec


def push_ranges(remote: str, ref_lines: list[str]) -> tuple[bool, str] | None:
    """(rewritten, revspec) of what all the pushed refs send together, or None when nothing goes out.

    Every commit a ref's own range leaves out is one the destination holds, so leaving out all of
    them at once drops nothing new: the union is each tip less everything any ref leaves out."""
    tips: list[str] = []
    bounds: list[str] = []
    rewritten = False
    for line in ref_lines:
        words = line.split()
        if len(words) != 4 or words[1] == ZERO:
            continue
        decided = push_range(remote, words[1], words[3], [])
        if not decided:
            continue
        rewritten = rewritten or decided[0]
        spec = decided[1]
        if ".." in spec:
            base, tip = spec.split("..", 1)
            spec = f"{tip} ^{base}"
        for word in spec.split():
            if word.startswith("^"):
                bounds.append(word)
            else:
                tips.append(word)
    if not tips:
        return None
    return rewritten, " ".join(dict.fromkeys(tips + bounds))


def added_by(log: str, objects: set[str]) -> list[tuple[str, str, list[tuple[str, str]], list[str]]]:
    """(sha, text, added lines as (path, line), paths) of each commit in `git log --format=%x00%H%x00%B%x00 -p`
    output: a file whose blob `objects` holds adds no line."""
    parts = log.split("\0")
    rows = []
    for sha, text, patch in zip(parts[1::3], parts[2::3], parts[3::3]):
        added, paths, current, kept = [], [], "?", True
        for line in patch.splitlines():
            if line.startswith("diff "):
                kept = True
            elif line.startswith("index ") and ".." in line:
                kept = line.split("..", 1)[1].split()[0] not in objects
            elif line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else line[4:]
                paths.append(current)
            elif line.startswith("+") and kept:
                added.append((current, line[1:]))
        rows.append((sha, text, added, paths))
    return rows


def patch_log(*revs: str) -> str:
    """The commits of revs with their patches, each as \\0<sha>\\0<text>\\0<patch>. --cc gives a merge the
    same patch `git show` would; --full-index names each blob in full."""
    return git("log", "--format=%x00%H%x00%B%x00", "-p", "--cc", "--full-index", "--no-color", "--no-ext-diff", *revs)


def kin_lines(destination: str, revs: list[str]) -> dict[str, set[str]]:
    """For each commit of revs a remote of the destination's boundary holds under another hash (the same who,
    when and what, as `addresses` compares), the lines that remote's commit adds: sha -> lines. Nothing when
    the boundary has no other remote, none answers, or the commit it holds is not here.

    Only the commits that match are read, in one git call; a line a cut-out commit adds that the original
    did not (a `--replace-text` made it) is not among them."""
    urls = kin_urls(destination)
    if not urls or not (tips := [tip for url in urls for tip in reported_tips(url)]):
        return {}
    origins: dict[tuple[str, ...], list[str]] = {}
    for sha, _, _, who in stamps(*tips):
        origins.setdefault(who, []).append(sha)
    matched = {sha: origins[who] for sha, _, _, who in stamps(*revs) if who in origins}
    if not matched:
        return {}
    read = {sha: {line for _, line in added}
            for sha, _, added, _ in added_by(patch_log("--no-walk", *{o for found in matched.values() for o in found}), set())}
    return {sha: set().union(*(read.get(o, set()) for o in found)) for sha, found in matched.items()}


def read_kin() -> dict[str, set[str]] | None:
    """What `kin` wrote, as sha -> lines the original commit adds, from the file GUARD_DEST_KIN names; None
    when the variable is not set. A file that cannot be read says nothing is matched (every line, text and
    author is judged), and says so: an unreadable answer is never taken for a clean one."""
    path = os.environ.get(KIN_VARIABLE)
    if not path:
        return None
    try:
        return {sha: set(lines) for sha, lines in json.loads(Path(path).read_text()).items()}
    except (OSError, ValueError, AttributeError, TypeError):
        sys.stderr.write(f"dest-known.py: {KIN_VARIABLE} ({path}) cannot be read: nothing is left out for it\n")
        return {}


def history(folder: Path | None, revs: list[str]
            ) -> tuple[list[tuple[str, str | None, list[tuple[str, str]], list[str]]], int]:
    """(rows, skipped): rows are (sha, text, added lines as (path, line), paths) of each commit of revs, as
    it is sent: a text <folder> holds comes as None, and a file whose blob it holds adds no line. A line a
    commit adds that the commit a remote of its boundary holds under another hash adds too (what `kin`
    wrote) is left out as well, and `skipped` counts those lines.

    One git call for the whole range."""
    objects, texts = held(folder, OBJECTS), held(folder, MESSAGES)
    kin = read_kin() or {}
    rows, skipped = [], 0
    for sha, text, added, paths in added_by(patch_log(*revs), objects):
        if sha in kin:
            kept = [(path, line) for path, line in added if line not in kin[sha]]
            skipped += len(added) - len(kept)
            added = kept
        rows.append((sha, None if text_id(text) in texts else text, added, paths))
    return rows, skipped


def build(folder: Path, refs: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    objects = git("rev-list", "--objects", *refs).splitlines()
    (folder / OBJECTS).write_text("\n".join(line.split(" ", 1)[0] for line in objects) + "\n")
    rows = commits(*refs)
    (folder / MESSAGES).write_text("\n".join(sorted({text_id(r[1]) for r in rows})) + "\n")
    (folder / ADDRESSES).write_text("\n".join(sorted({a for r in rows for a in (r[3], r[5])})) + "\n")
    (folder / IDENTITIES).write_text("\n".join(sorted({f"{n} <{a}>" for r in rows
                                                        for n, a in ((r[2], r[3]), (r[4], r[5]))})) + "\n")


def patch(folder: Path | None, revs: list[str]) -> None:
    for _, _, added, paths in history(folder, revs)[0]:
        # the path is sent with the push whatever the blob holds
        for path in paths:
            sys.stdout.write(f"+++ b/{path}\n")
        for _, line in added:
            sys.stdout.write(f"+{line}\n")


def messages(folder: Path | None, revs: list[str]) -> None:
    known, kin = held(folder, MESSAGES), read_kin() or {}
    for sha, text, *_ in commits(*revs):
        # a matched commit has the text of the original: the text is part of what matched
        if text_id(text) not in known and sha not in kin:
            subject, _, body = text.partition("\n")
            sys.stdout.write(f"{sha} {subject}\n{body.strip(chr(10))}\n")


def authors(folder: Path | None, revs: list[str]) -> None:
    known, kin = held(folder, IDENTITIES), read_kin() or {}
    for sha, _, an, ae, cn, ce in commits(*revs):
        # a matched commit has the author and committer of the original: they are part of what matched
        if sha not in kin and (f"{an} <{ae}>" not in known or f"{cn} <{ce}>" not in known):
            sys.stdout.write(f"{an} <{ae}> / {cn} <{ce}>\n")


def addresses(folder: Path | None, rest: list[str]) -> None:
    # Only commits no remote holds yet were made here: a colleague's commit or a workflow's, fetched
    # from the org and pushed on to another remote, has its own right author. So is one that a remote
    # of the destination's boundary reports holding under another hash (a history cut out of it).
    destination, revs = rest[0], rest[1:]
    known = held(folder, ADDRESSES)
    sent = stamps(*revs, "--not", "--remotes")
    kin_file = read_kin()
    if kin_file is not None:
        found = {a for sha, ae, ce, _ in sent if sha not in kin_file for a in (ae, ce)}
    else:
        kin: set[tuple[str, ...]] = set()
        if sent and (urls := kin_urls(destination)):
            if tips := [tip for url in urls for tip in reported_tips(url)]:
                kin = {row[3] for row in stamps(*tips)}
        found = {a for _, ae, ce, who in sent if who not in kin for a in (ae, ce)}
    for address in sorted(found - known):
        sys.stdout.write(f"{address}\n")


def write_kin(destination: str, revs: list[str]) -> None:
    """Write kin_lines(destination, revs) into a new file and print its path (the caller removes it)."""
    found = kin_lines(destination, revs)
    handle, path = tempfile.mkstemp(prefix="guard-dest-kin-", suffix=".json")
    with os.fdopen(handle, "w") as out:
        json.dump({sha: sorted(lines) for sha, lines in found.items()}, out)
    sys.stdout.write(f"{path}\n")


def main(argv: list[str]) -> int:
    commands = {"range", "ranges", "build", "patch", "messages", "authors", "addresses", "kin"}
    needs = {"range": 4, "addresses": 3, "kin": 3}
    if not argv or argv[0] not in commands or len(argv) < needs.get(argv[0], 2):
        sys.stderr.write(__doc__ or "")
        return 2
    command = argv[0]
    if command == "kin":
        write_kin(argv[1], argv[2:])
        return 0
    if command in ("range", "ranges"):
        if command == "range":
            decided = push_range(argv[1], argv[2], argv[3], argv[4:])
        else:
            decided = push_ranges(argv[1], sys.stdin.read().splitlines())
        if decided:
            sys.stdout.write(f"{'rewritten' if decided[0] else 'follows'}\n{decided[1]}\n")
        return 0
    folder, rest = (Path(argv[1]) if argv[1] else None), argv[2:]
    if command == "build":
        if folder is None:
            sys.stderr.write("build needs a folder\n")
            return 2
        build(folder, rest)
    else:
        {"patch": patch, "messages": messages, "authors": authors, "addresses": addresses}[command](folder, rest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
