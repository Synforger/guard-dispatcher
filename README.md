# Pitch

Machine-wide git hooks dispatcher for anonymous, AI-driven development.
One install arms every git repository on the machine with identity-leak
scanning at the commit, push, and PR boundaries — no per-repo setup, no
way to forget a repo.

The Claude Code plugin, and the folders and scheduled jobs it keeps on a machine, are named `guard-dispatcher`.

## Why

Per-repo hooks fail open: a fresh clone, a new repo, or a forgotten
`core.hooksPath` silently runs no checks at all. Pitch moves
the enforcement point up to git's global `core.hooksPath`, so a missing
setup surfaces as a failed commit instead of a silent gap. This matters
most when AI agents drive the development loop: agents commit and push
far more often than humans, and a single unscanned path leaks an
identity permanently into public history.

## What it watches

The text an agent writes — names, words on your list, and copies of a private
area's documents — on its way into a commit, a PR, a message, a search or a
document; and a session that read inside an area is kept from writing outside
it. What a program does on its own, images, data and numbers lie outside that
purpose, and a gap is counted against it (see *Scan guarantee*).

## What it does

| boundary | hook | check |
|---|---|---|
| commit (content) | `pre-commit` | staged files scanned against your word list |
| commit (identity) | `pre-commit` | `user.email` must be one of the allowed identities |
| commit (message) | `commit-msg` | commit subject/body scanned for words; secret keys in it refused in every repository |
| push | `pre-push` | outgoing commit range deep-scanned (blobs, messages, authors), and the text of an annotated tag as a commit's message is; secret keys in the added lines and in those messages; every author, committer and tagger must be an allowed identity, or a GitHub bot account |
| secret keys, every way out | `scanners/secrets/secret-scan.py` | a key in what is committed, pushed, sent, handed on or written to another session stops it, wherever it goes (*Secret keys*) |
| push (refs) | `pre-push` | branch/tag names scanned, the local one and the one the remote takes; direct pushes to main/develop and their deletion refused (initial branch-creating push exempt; `GUARD_ALLOW_PROTECTED_PUSH=1` overrides once) |
| PR | `scripts/pr-create.sh` | PR title/body scanned before `gh pr create` |
| any `gh` send | `gh-shim/gh-guard.sh` (PATH shim) | argument vector, body/notes/template files, release assets and stdin payloads scanned before the CLI runs; read-only subcommands pass through |
| AI agent tool call | `agent-hooks/claude-code/area-guard.py` (Claude Code PreToolUse hook) | a session that names the folder it works in reads only inside the areas that hold it; a session that read inside a private area cannot write a repository outside it, nor commit, push or send through `gh` there; no session can switch the guards off or around, start a Claude Code session of its own, or write Claude Code's settings |
| AI agent send (tool, network) | `agent-hooks/claude-code/outgoing.py` (called by the same hook) finds the send, `scanners/destinations/send-scan.py` judges it | what a tool sends to a service (MCP tools, Artifact) or a `curl` / `wget` sends with a body is scanned like a push, against the areas its declared destination is outside of; a destination can be blocked for sending outright |
| AI agent message to another session | `agent-hooks/claude-code/peers.py` (called by the same hook, and by a client that relays messages) | a message is judged by where the receiving session has read: text of an area it has not read inside is refused, words of the sender's own pass, in every direction |
| repair | `scanners/words/anon-fix.sh` | rewrites unpushed history in place (`git filter-repo`) so neither the leak nor the repair scar is published |
| health | `scripts/doctor.sh` | reports unarmed repos, hooksPath overrides, word-list drift, a tier's `boundary.txt` under an old folder name (`projects`, `subprojects`, `orgs`), which is not read |
| client health | `scripts/client-checks.sh --root <platform root>` | one line per judgement missing from the configuration of a client that relays messages and tickets (`agent_message_check`, `ticket_write_check`, ...), or not running `peers.py` with the options it needs; reads only, exit 1 when a line is printed, exit 0 on a machine without the client |
| alive | `scripts/guard-alive.sh` | asks the registered entry hook about a call it must refuse, sees that the after-call hook still looks, and looks at the switch, the deployed clone and what `doctor.sh` finds; one line, red when the guard is cut |
| records | `scripts/record-copies.sh` | clones the conversation records once a day, keeps fourteen days, and ends red when someone removed one |

A push every check passed is answered with what they said then when the same push is made again within ten
minutes (a push the remote turned away, say) and nothing the checks go by has changed: the refs, the
repository's settings and remotes, the environment, the guard's own code and settings, the word list, the
programs, the private documents (`git-hooks/_internal/push_memory.py`). Anything else, a push that asked the
destination or another remote what it holds included, is checked again. Only a guard installed under a platform
root keeps answers, beside the entry guard's marks, and the repository's own `pre-push` runs every time.

Content scanning is **default-on for every repository** — the only way
out is an explicit `exempt` opt-out. Identity and branch-flow
enforcement are additionally applied to repositories selected by
`origin` URL (see *Scope* below).

## Install

```sh
git clone https://github.com/Synforger/Pitch.git
cd Pitch
bash scripts/bootstrap-machine.sh
```

The guard needs [gitleaks](https://github.com/gitleaks/gitleaks) for secret keys (`brew install gitleaks`):
without it every push and send is refused (*Secret keys*).

`bootstrap-machine.sh` symlinks the hooks (the `scripts/` and `agent-hooks/` directories and
each scanner, for stable paths) into
`~/.git-hooks/`, points git's global `core.hooksPath` there, installs the
`gh` shim, verifies your word list and external tools, and finishes with a
doctor pass. It is idempotent.

The guards run from the clone in place, so keep it on the branch you want to
run and do work in progress elsewhere (a `git worktree`). An updater that moves the clone by
itself asks a new commit first: `bash scripts/self-test.sh`, run in a checkout of it, has that
checkout's entry guard judge a table of sample calls on the machine's own settings (running none of
them) and exits 1, naming the forms, when the guard raises, hangs or prints what is not JSON. A form
is given a base number of seconds, longer by the one-minute load per core when that is above 1 (up to a
ceiling), because a loaded machine only slows the guard; the whole run has a deadline under the 600 s
an updater gives a command, and a form left unjudged by it is named on a line of its own, as not
judged under load, with exit 3 when no form failed. The last line says the seconds, the load, the core
count and the longest time a form was given; `--times` adds the seconds of each form, `--limit` prints what
a form is given now (the numbers are the constants of `scripts/_internal/self_test.py`).

To hold Claude Code to the same areas, name each of its settings files
(one per config dir):

```sh
bash scripts/bootstrap-machine.sh --claude-settings ~/.claude/settings.json
```

The hook is registered through `$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py`,
so it keeps working whatever was installed last. Re-running leaves one
entry. The entry runs the hook inside a copy of `fail_closed.py` that the
installer puts in `~/.git-hooks/fail-closed/`, so a hook that cannot judge a
call refuses it unless the call only reads (*A guard that cannot judge*).
`doctor.sh` reports a missing hook.

The repository is also a Claude Code plugin marketplace. Its `guard-settings`
skill tells an agent who may write the guard's settings, what goes into which
file, and how to check a change:

```sh
claude plugin marketplace add Synforger/Pitch
claude plugin install guard-dispatcher@guard-dispatcher
```

### Word list

Scanners read one PCRE fragment per line from the first of:

1. `$ANON_WORDS_FILE` (explicit override)
2. `git config guard.wordlist` (scope-specific list — see *Local scope opt-in* below)
3. the operator master: `$ANON_TRUTH_PATH`, else `$HOME/.config/anon-words/master.txt`
   (recommended location; `<root>/config/guard/exit/words/master.txt` under a platform root)
4. a repo-local `<repo>/.tooling/local-ci/anon-words.txt` (legacy)

A `gh` send is scanned with the list of the repository it sends to, as a push
is: `gh-shim/_internal/words_folder.py` reads the git settings of that
repository's clone. A call that names its repository (`-R`, `--repo`,
`GH_REPO`, the path of `gh api`, a team's permission on a repository included)
takes the list of that repository's clone
inside an area, wherever the call is typed; one that names none, or names
only the remotes of the folder it is typed in, takes that folder's list. A
named repository with no clone inside an area, or with clones that disagree,
is scanned with the operator master. A private repository being created
(`gh repo create <owner>/<name> --private|--internal`, or `gh api -X POST
orgs/<owner>/repos` with `name` and a private `private` / `visibility` field)
has no clone yet: it takes the list of the boundary a `repo:<owner>/* <boundary>`
line of the destinations declares for it (`<boundary>.txt` beside the master
list). With no such line or list, no owner (an account's own repositories, a bare name), or a
repository that is not private, it is scanned as any call that names no clone.
A creation is read as private only when everything in it says so, and is
otherwise scanned the same way: a `--public` / `--private` / `--internal`
flag whose last value is not the only one that is true (or has a value `gh`
does not parse as a boolean), a `gh api` call that has `--input`, a field
whose value starts with `@`, `name`, `private` or `visibility` given twice
or as an array or an object (`visibility[]=…`), or `private` and `visibility` that disagree, grouped short flags such as
`-cr`, and a host other than github.com (`--hostname`, `GH_HOST`).

A send of a tool or a network command to a destination outside every area
skips step 2: it takes the operator master, whatever list the folder the
call is typed in names.

The word list is private operator data — it is never committed
anywhere. See `configs/anon-words.example.txt` for the format.

Fragments are matched case-insensitively, so a name is caught however it is
capitalised. Prefix a line `cs:` when the capitalisation *is* the meaning and
folding it would fire on unrelated text: the macOS home-root prefix, for one,
is a path carrying a username when capitalised and a common URL segment when
lowercased, so it belongs on a `cs:` line.

Each line is matched as a group of its own: a flag written inside a line
(`(?-i)`, for one) ends with that line and never reaches the lines below it.

### Places

The guard keeps its settings, its marks and its caches in six places in `$HOME`. When
`AGENT_PLATFORM_ROOT` names a platform root, the same files sit under that root instead, in a
folder per job; `_common/guard_places.py` is the one table every part reads (a script asks it
for a place: `python3 _common/guard_places.py marks`).

| On its own | Under `<root>` |
|---|---|
| `~/.config/guard/areas.txt`, `areas/`, `ignore.txt`, `patterns/` | `<root>/config/guard/boundaries/` (same names) |
| `~/.config/guard/background.txt` | `<root>/config/guard/boundaries/public.txt` |
| `~/.config/guard/agent-writes.txt`, `agent-off`, `guard-owners.txt`, `handoff.txt`, `work-folders.txt`, `closed.txt`, `no-put.txt`, `intake.txt`, `hand-writes.txt`, `trusted-scripts.txt`, `hook-repos.txt`, `trials.txt` | `<root>/config/guard/entry/` |
| `~/.config/guard/allow.txt`, `destinations.txt`, `routes.txt`, `orders.txt`, `public-names.txt` | `<root>/config/guard/exit/` |
| `~/.config/anon-words/` (the word lists) | `<root>/config/guard/exit/words/` |
| `~/.config/guard-dispatcher/weekly-audit.conf`, `known/` | `<root>/config/guard/audit/` |
| `~/.cache/area-guard/` (the marks) | `<root>/state/guard/marks/` |
| `~/.cache/area-guard/relayed/` (the prints of text each area's sessions relayed, inside the marks) | `<root>/state/guard/marks/relayed/` |
| `~/.cache/area-guard/text-reads/` (what was read of the files a Python call imports, inside the marks) | `<root>/state/guard/marks/text-reads/` |
| `~/.cache/word-tables/` (which words may go where, beside the marks) | `<root>/state/guard/word-tables/` |
| `~/.cache/trials/` (what each check on trial answered, beside the marks) | `<root>/state/guard/trials/` |
| `~/.local/state/guard-dispatcher/` (the audit's logs) | `<root>/state/guard/audit/` |
| `~/.cache/guard-corpus/` (the tables of the areas' text) | `<root>/cache/guard/corpus/` |

A variable that names one place — `GUARD_CONFIG_DIR` (the settings, kept in one flat folder),
`AREA_GUARD_STATE`, `GUARD_CORPUS_CACHE`, `ANON_TRUTH_PATH` — wins over the root for that place.
The operator's grant (`agent-writes.txt`) names settings the flat way under a root as well. The
sections below spell the places the first way.

## Scope

Every hook follows the same AND-composition:

1. If the repository ships its own `.githooks/<hook>` and the machine
   trusts the repository (*Repository hooks* below), run it first. A
   failing repo hook fails the operation — but a passing one does not
   skip the baseline. Repo hooks add rules; they never replace the
   guard.
2. **Content scans run on every repository by default** — staged files,
   commit messages, outgoing push ranges, ref names. An arbitrary remote
   is not an excuse: a personal identifier leaking is a fail-safe concern
   regardless of where the repo points.
3. **Identity and branch-flow enforcement** (committer allow-list,
   protected-branch refusal) applies only where a specific identity is
   required:
   - repositories in the enforced organisation (edit
     `dispatcher::detect_repo_kind` in
     `git-hooks/_internal/dispatcher-common.sh` to set yours),
   - repositories with no remote (fail-safe),
   - repositories opted in locally via `git config guard.scope enforced`.

   Third-party repositories keep their own committer identity and flow —
   they are content-scanned, never identity-rewritten.
4. The only hard opt-out is explicit: `git config guard.scope exempt`
   per clone, or a blanket
   `git config --global guard.exemptPrefix ~/some/private/tree` for
   every repo under a private state directory — useful when that
   directory's contents include the very words the master list flags,
   which makes the baseline structurally impossible.
5. Such a directory can still keep what it must not carry out of an area:
   `git config guard.scope corpus` skips the word and identity scans but
   runs the private-document scan — on the lines a commit adds, against the
   areas the repository sits outside of (a client's text staged into the
   company's notes), and on what a push sends, against its destination.
6. A repository inside an agent's own folder (`<platform root>/agents/<agent>/`,
   with `AGENT_PLATFORM_ROOT` set) that names no `guard.scope` of its own is
   `corpus`: it holds that agent's notes, whose words the word lists flag by
   design. The place decides, so a repository the agent has just made (a tier
   with a history of its own) commits from the start. A scope it names wins,
   and a repository elsewhere, inside an area or not, keeps the word scan.

### Local scope opt-in (no repo changes)

Blanket-enforce every repository under a directory — with its own word
list and identities — using git's conditional include. Nothing is
written into any repository:

```ini
# ~/.gitconfig
[includeIf "gitdir:~/path/to/corp-org/"]
    path = ~/.gitconfig-corp

# ~/.gitconfig-corp
[guard]
    scope = enforced
    wordlist = $HOME/.config/anon-words/corp.txt
    allowedEmails = you@users.noreply.github.com,noreply@github.com
```

`guard.wordlist` feeds the scanners a scope-specific list (resolution
order is single-sourced in *Word list* above).
`guard.allowedEmails` (comma-separated) replaces the built-in identity
list for that scope. The `.githooks/` of a trusted repository keep running
first (AND-composition), so per-repo rules still apply on top.

The push-time identity check additionally accepts GitHub bot accounts
(`<id>+<name>[bot]@users.noreply.github.com`) wherever they appear in the
outgoing range. A merged dependabot pull request puts one into the history,
and promoting that history to another branch would otherwise fail a check
with nothing left to protect — the commits are already public, and the
address belongs to GitHub rather than to a person or an organisation. This
exemption is push-only: `pre-commit` still requires `user.email` to be on the
allowed list, because the operator is never a bot.

A commit an agent's session makes (its launcher names the session's folder in
`GUARD_WORK_FOLDER`) takes no path another tab left in its own work folder.
Several tabs work in one checkout, each in a folder of it, and `git add -A` or
a staged folder picks up what another tab has not committed yet. The index does
not say which tab staged a change, so a staged path (an added, changed or
removed file) is judged by the innermost folder of `work-folders.txt` holding it:

- the session's own folder: the session's to commit;
- a folder around it (a tier above) or inside it (a tier below): the commit
  takes it only when the `git commit` names the file itself
  (`git commit -- <file>`, read from the running command and the folder it was
  typed in). A change a tab working there staged, or one a folder, `-A` or `-a`
  swept in, stops the commit;
- any other work folder (a tier beside it): another tab's, named or not.

A merge that met a conflict is closed by a commit that can name no path, and most
of what it holds is the other side's work. There a path of another tab's folder
passes where it holds just what `git merge-tree` gives it, or, in a file the two
sides changed against each other, the other side's version whole. Anything else
in such a folder was put there by hand, and stops the commit as above.

The refusal names each path and the command that unstages it. Paths outside
every work folder, the files every tab shares, are not judged, and with no file
or no work folder named nothing is. The check runs in an `exempt` repository
too: exempt skips the scans, not the tabs' folders. A commit made in another
worktree of the repository (a child's, beside the main checkout or inside a
tier's folder of it, such as `tiers/<p>/_wt/<name>`) judges each staged path
where it stands in the checkout the session's folder is named in.

```
# work-folders.txt
~/agent-platform/agents/*/tiers/*
~/agent-platform/agents/*/tiers/*/**/tiers/*
```

Scanners always come from this checkout's `scanners/` — individual
repositories need no toolkit of their own, and a copy a repository carries
(`<repo>/.tooling/local-ci/anon-scan.sh`) does not replace them. A repository's own
checks run from its `.githooks/` (when the machine trusts it), before the
machine's scan.

### Repository hooks

A repository's `.githooks/<hook>` runs with the operator's rights, so the
dispatcher runs it only for a repository the machine trusts. The decision comes
from the machine's git settings, the guard's own settings and the repository's
remote, never from a file the repository's own tree carries:

| Setting | Trusts |
|---|---|
| `guard.localHooks = true` | the repository it is set in (its local git config), or every repository under a folder that an `includeIf "gitdir:…"` file of the machine's config covers |
| a line of `hook-repos.txt` (`entry/`, among the guard's settings) | the one repository whose folder it is, not one inside it or beside it: for a repository of an area, whose own config the guard's tab does not reach |
| `guard.hookOwners = a,b` | the repositories whose `origin` fetch address is a GitHub address of owner `a` or `b` (case-insensitive) |
| built in | the Synforger org |

A GitHub address is `https://github.com/<owner>/<repo>`, or an ssh form
(`ssh://git@host/<owner>/<repo>`, `git@host:<owner>/<repo>`) whose host is
`github.com` or `github-<alias>`, an ssh host entry of the machine. The address
is the one git uses (`url.<base>.insteadOf` applied). A repository with no
`origin`, or an address of any other shape, is not trusted.

A hook that is not run does not stop the commit or the push: one line on stderr
names the hook and the two settings that allow it, and the dispatcher's own
checks run as always.

### Private documents

A word list only holds what someone thought to write down. Text copied out of a
real document — a sentence from a slide, a row of a table — is on no list.
`scanners/corpus/corpus-scan.py` compares what a push (or a `gh` call) sends with the
documents themselves. Everything it reads is configured on this machine only:

```
~/.config/guard/areas.txt               <name> <path> [<path> ...]   one area per line
                                        <prefix>* <path>/* ...       one area per sub-folder
                                        <name> <path>/* ...          every sub-folder joins <name>
                                        <name> host:<host>:<path>    a folder on another machine joins <name>
                                        _outside <path> ...          in no area
                                        _exempt <path> ...           never scanned
                                        _carries <area> <other> ...  what a repository in <area> may hold
                                        _shows <area> <name> ...     a name of <area> any session may be told
                                        _formerly <area> <name> ...  the names <area> went by before it was
                                                                     renamed: a session's mark of one is read
                                                                     as <area> (marks are never taken away)
~/.config/guard/patterns/<name>.txt     regular expressions for identifiers of a shape
                                        (product codes, client names), case-insensitive
~/.config/guard/allow.txt               phrases that are fine to send (in a program, strings beside each other are
                                        joined by a space: `<string before> <name> <string after>` is one phrase)
~/.config/guard/ignore.txt              folders inside an area that hold none of its
                                        documents (an external corpus, build logs); a name
                                        may hold `*`, `?` or `[...]`, matched within that one
                                        name (`~/notes/*/handouts`)
~/.config/guard/background.txt          folders of public text and code, and `published <dir>`
                                        for your own repositories as their remote has them
~/.config/guard/handoff.txt             <path> per line, `~` and `$VAR` expanded from the session:
                                        where a marked session may still leave notes (see below)
~/.config/guard/work-folders.txt        <path pattern> per line (`~`, `*` for one name, `**` for
                                        any number of folders): the folders agents' tabs work in,
                                        inside a checkout they share (see below)
~/.config/guard/agent-writes.txt        <name> [<area> ...] per line (a file, a folder, a glob;
                                        `*` for all): the settings an agent that has read inside
                                        no area, or only inside the areas named, may keep up to
                                        date (see *Agent entry guard*)
~/.config/guard/no-put.txt              <folder> per line: the folders no session puts anything
                                        into (see *Folders nothing is put into*)
~/.config/guard/intake.txt              <boundary> <folder> per line: the boxes through which the
                                        work of the areas inside a boundary reaches its common
                                        folders (see *Intake boxes*)
~/.config/guard/hand-writes.txt         one line, `stop` or `tell`: whether a write on this
                                        machine is refused before the call or looked at after it
                                        (see *Writes on this machine*)
~/.config/guard/trials.txt              `<check> stop` or `<check> record` per line: what this
                                        machine does with a check on trial (see *A check on trial*)
~/.config/guard/trusted-scripts.txt     <sha256> <file name> per line, a `#` after a blank starts a
                                        reason: the scripts of an agent's tools the settings guard and
                                        the guard of a session's start do not read, as the text the
                                        sha256 names (see *Agent entry guard*)
~/.config/guard/hook-repos.txt          <folder> per line, as a full path or from `~`: the repositories
                                        whose own hooks the dispatcher runs (see *Repository hooks*)
~/.config/guard/areas/<area>/           the settings an area keeps for itself (see below)
<tier>/boundary.txt                     a boundary declared in the folder of an agent's tier,
                                        under a platform root (see below)
```

The path of a folder that holds the roots of two or more areas (written from your home
folder, two folders deep or more) is fine to send without a line in `allow.txt`: every
area's documents name where the areas live, so a run over that path is no area's text.
What follows it in a line (an area's own folders and files, and any prose) is still compared.

A path that names an existing place inside the areas the destination lies in is fine to
send there as well: a client's repository may link to the client's own files, even when
the company's notes name the same path. A relative path is read from the folder of the
file it is written in, and from your home folder. A path naming a place outside those
areas, or one that does not exist, is compared as any other text. So is what follows a `#`
or a `?` behind a path: only the path itself names the place.

The same holds for a text that is written into a file, whatever folder the call is made in:
one about to be written, and one a call has left. There the place must lie most closely in an
area the text goes into (a client's folder under the company's is not the company's), and what
follows a `#` or a `?` behind the path is compared as text.

A path that names an existing place that no area holds, in an `_exempt` folder or in a clone
whose files make up the public text (a folder listed in `background.txt`, or a repository under a
`published` one), is fine to send anywhere, whatever the destination: the notes of an area that
copied a text naming that file hold the path too, and the file is nobody's document. It is written
absolute, from `~`, or from the root of the folder it lies in (a clone's file, named from the
clone's root); a place that an area holds inside such a folder (a tier declared by a
`boundary.txt`, a folder an `areas.txt` line opens) is still compared. What follows the path in a line is still
compared, and an identifier shape inside the path is still the area's.

An id that names a conversation record of this machine's Claude Code (a `<id>.jsonl` file under `~/.claude*/projects/*/`,
one `.claude*` folder for each account) is fine to send anywhere: a session that closes writes the id of its own
conversation into the records its tier keeps, and the notes of an area copy them. Only the names of the files are read;
an id with no record there (one a client's document holds) and the text around an id are still compared.

#### A whole file the private side holds

The text comparison never sees an image. So a push is also compared file by file
(`scanners/corpus/same_files.py`, run by `pre-push` beside the text scan): a file a commit of the
push adds or changes, one a later commit takes out again included, stops the push when the private
side holds the same bytes under any name. The refusal names the pushed paths alone, never a path,
repository or area of the private side.

The private side is every area the destination is outside of, the same the text is compared with
(`corpus-scan.py --checked`). No table of hashes is kept:

- a git repository in those areas is asked whether it holds the object, whether the file is tracked,
  staged or only in its history (one `git cat-file --batch-check` a repository);
- a document the text scan lists is read and compared when it has the size of a pushed file: a PDF
  or a text file outside any repository, an Office file, a PDF or a database a repository does not
  track, one that could not be read, and the files of a repository that keeps other bytes in its
  work tree than in its objects (git-lfs, git-crypt).

What passes all the same: an empty file; a license text, a lockfile and the other names the text
scan reads as no one's document; a file a public repository under a `published` line has on its
remote's default branch, or a folder of `background.txt` holds; a text whose every line is in the
table of public text or taken out by a phrase of `allow.txt`; a private copy in an ignored or
vendored folder, or in an `_exempt` one. A repository the push is sent from that lies outside the
areas is not asked, even when a work tree of it was put inside one.

A comparison that cannot be made (git fails or takes over 60 s) refuses the push. A file that is in
no object store and on no list is not found: an image outside any repository, or one a repository
does not track, and a tracked file changed and not yet staged. `GUARD_CORPUS_SKIP=1` skips this
with the text scan.

##### A check on trial

A new check can refuse pushes nobody expected, so this one starts on trial: what it says above about
stopping a push holds only on a machine whose `trials.txt`, among the guard's entry settings, says

```
# trials.txt
same-files stop
```

With `same-files record`, or no line for it, or no file, the push goes on. It says in one line that
this machine only records the check, after the pushed paths it found or the kind of the error that
kept it from comparing. Blank lines and lines that start with `#` count for none. A file that cannot
be read, names a check that is not on trial, says another word or names a check twice makes every
check on trial stop, and the push says so in one line; `doctor.sh` says the same.

Either way each push leaves one line in `<root>/state/guard/trials/same-files.jsonl` (*Places*
says where it is without a root): when, `stop`, `pass` or `unknown` (it could not be compared), how many pushed files were
found, up to 20 of their pushed paths, the seconds it took and the kind of the error. No content, and
no path, repository or area of the private side. Lines older than 30 days are dropped, and a record
that cannot be written is said and stops nothing.

`scripts/trials.sh` prints one line for each check on trial and exits 1 once one has recorded only for
more than 3 days (2 when a record cannot be read):

```
trials: same-files records only, for 4 day(s): 3 of 41 pushes would have stopped, 1 not compared, median 0.3 s, longest 2.1 s
```

The checks on trial are listed in `_common/trials.py` (`ON_TRIAL`); a check that is not listed there
always stops, whatever `trials.txt` says. **To end a trial, take the check's line out of `ON_TRIAL`**:
it then stops on every machine, with no setting. Take its line out of each machine's `trials.txt` too,
which would otherwise name a check that is not on trial.

#### A boundary declared in a tier

Under a platform root, an agent's folder is a tree of tiers, and a tier that is a boundary can
declare it in its own folder, in a file named `boundary.txt`, so the declaration moves with the
tier when the tree is rearranged. These files are read beside `areas.txt` and the areas' own
settings; a boundary named in several of them has the folders of all of them.

A tier is a folder under `<root>/agents/<agent>/` reached through its `tiers/`
folders, at any depth:

```
<root>/agents/<agent>/tiers/company/boundary.txt
<root>/agents/<agent>/tiers/company/tiers/client-x/boundary.txt
```

A tier set aside lies in the `_archive/` folder of the folder of tiers it came from
(`<root>/agents/<agent>/tiers/company/tiers/_archive/client-x/boundary.txt`) and is still a tier, with
the tiers inside it: its boundary stays where it was. Nothing else is looked into (not a tier's
records, any other folder that starts with `_`, or a hidden one), and the agent's own folder is not a
tier. A link is not followed, whether it stands for an agent, a
tier or a folder of tiers: what it leads to, a repository or someone else's folder, declares nothing.
The lines are those of `areas.txt`:

```
# <root>/agents/<agent>/tiers/company/boundary.txt
company  /srv/company/shared     # the tier's folder is inside without being written
_carries company client-x
```

| line | what it does |
|---|---|
| `<name> [<path> ...]` | opens the boundary, one in a file. The tier's folder is always inside it. A path is absolute, starts with `~` or `$VAR`, or is written from the tier's folder; `<path>/*` and `host:<host>:<path>` mean what they do in `areas.txt`. A path written inside the tier that a link leads out of it is not read: a folder outside comes in only by its own path |
| `_carries <area> <other> ...` | as in an area's own `areas.txt`: areas within the boundary, no globs. A line that lets a repository hold the text of an area outside it goes in the machine's `areas.txt` |
| not read | `_exempt` / `_outside` / `_shows`, a second line that opens a boundary, a name with `*` |

A tier that lies inside another boundary opens a boundary within it, held to what that area's own
`areas.txt` may say: a folder outside the outer boundary is left out (the tier's folder stays
inside), a name that is already an area outside it is not read, and a `_carries` line names areas
within the outer one. What is not read is named by `corpus-scan.py --settings`.

The tree is not walked on each call: the list of the files is kept beside the marks, with the time
each folder of tiers was last changed, and is made again when one of those has, so a boundary
made, moved or removed counts from the next call.

An agent writes a `boundary.txt` only where the operator's grant (`agent-writes.txt`, see *Agent
entry guard*) hands it the settings file that would hold the same lines; otherwise it is the guard's tab's
to write (*A change an agent does not make*). A `boundary.txt` that only the code of one of the guard's own
programs names (run from the deployed clone, as the corpus scan is) is that program at work and counts as no
write; one the command line, or a word handed to such a program, names is judged:

| the call | the grant it takes |
|---|---|
| an Edit or a Write of one in a tier inside another boundary, or one that makes it | `areas/<outer area>/areas.txt` |
| an Edit or a Write of an outermost one | `areas/<area>/areas.txt` of the boundary it opens, before the change and after it |
| an Edit or a Write of an outermost one that takes in more from outside its tier than it held: a path that leaves the tier, a root on another machine, or one whose end the file does not tell (`$VAR`, `<path>/*`) | `areas.txt`: the folder may be another boundary's |
| an Edit or a Write that makes one outside every boundary | `areas.txt` |
| a command that writes, makes, removes or moves one: a redirection, `rm`, `mv` of a tier, a copy that brings one in, `git rm` / `mv` / `checkout` / `restore` of it; Python code that moves or removes a tier's folder or one above it (`os.rename`, `os.replace`, `os.renames`, `shutil.move`, `shutil.rmtree`, a path's `rename` / `replace`, under the names code binds them to), judged as `mv` and `rm` are, and, in code the command holds itself (`-c`, a heredoc), a path the code does not hold (`os.environ`) judged as the agents' folder | `areas.txt`: what the file holds afterwards is not known before the command runs |
| a call of `scripts/tier-archive.sh` that sets a tier aside in its `_archive/` or brings it back (`tabs tier-close` and `tabs tier-reopen` likewise) | none: the folder is renamed with its `boundary.txt` unchanged, and the line count the script prints says what the settings still name by the old path |

A session working in the tier, or below it (`GUARD_WORK_FOLDER`), does not write it at all, as it
does not write the `guard-reads.txt` of its folder.

The grant says who declares a boundary, not what text may be moved there. A session that has read
inside areas, and may not write the tier otherwise because it lies outside them, writes the file with
an Edit or a Write only as the lines of a boundary: every line is one that is read, none holds a
comment, and the text is scanned for copies of other areas' private documents as a note in a handoff
folder is (see *Agent entry guard*).

#### Settings an area keeps for itself

An area can keep its own `areas.txt`, `destinations.txt`, `routes.txt`, `allow.txt`, `ignore.txt`,
`patterns/`, `reads.txt`, `readers.txt` and `senders.txt` in `~/.config/guard/areas/<area>/`, so whoever decides the area's
boundaries writes them without touching the machine's files. A line there works
inside the area only:

| file | read | not read |
|---|---|---|
| `areas.txt` | a sub-area whose folders lie inside the area's; a `_carries` line between areas within it | `_exempt` / `_outside` / `_shows` / `_formerly` (a former name no line holds cannot be told to have been inside the area), an area of the machine's own file outside it, a folder outside it |
| `destinations.txt` | a destination placed in the area or an area within it, or `block`ed; `+<area>` and `order` as in the machine's file (on a `repo:` line `order` holds a forced push and a deletion of a default branch) | `outside`, a pattern that catches every destination (`*`), an area outside it; a `+<area>` word that cannot stand is left out alone and the rest of its line is read |
| `routes.txt` | `<glob of hosts> <the whole ssh command>`: the one ssh command a send or a fetch to such a host may be given (`GIT_SSH_COMMAND`, `-c core.sshCommand`, the repository's `core.sshCommand`), for the hosts the area's own `destinations.txt` places inside it | a line for a host the area's `destinations.txt` does not place inside it (skipped, and the refusal says so) |
| `allow.txt` | a phrase fine to send of the text of the areas within it | — |
| `patterns/<name>.txt` | a shape of the identifiers of an area within it | a shape that does not compile |
| `ignore.txt` | a folder inside it that holds none of its documents; with a wildcard in a name, when the names before it lead to the area or a folder inside it | a folder outside it |
| `roles.txt` | `<role> <folder> [outside]`: the name the session working in a folder inside the area goes by (below) | a folder outside it, a line that is not two words and `outside`, an `outside` name that names an area or holds a listed word |
| `reads.txt` | a service whose reading calls read inside the area or an area within it; an `exclude` line, how a search is narrowed to leave them out (below) | an area outside it, a pattern that catches every destination, a line that is not `<destination> <area> [<argument>=<shape>]...` or `<destination> exclude <argument>=<term>` |
| `readers.txt` | which groups of sessions may make a reading call to a service; a group is the folders of the area its sessions work in (below) | a group folder outside the area, a catch-all pattern, a line that does not read; a line whose groups alone do not read lets nobody in |
| `senders.txt` | which groups of sessions may send, commit, push, upload or write to a destination (below), with the groups of `readers.txt` | what `readers.txt` does not read |
| `lists/<list>.drive` | a list of Drive files that a `reads.txt`, `readers.txt` or `senders.txt` line of the same area names with `<argument>=@<list>` (below) | — (a list that is missing or broken refuses the calls it would have judged) |

`reads.txt` places what a service holds inside an area, so a session that may not
read there is refused a reading call to the service before it runs, as it is a
folder of the area, and a session that may is marked with the area:

```
# areas/company/reads.txt
mcp__*Gmail*__*        hub                       # a mail search or a thread
mcp__*Slack*__*        hub                       # every channel the company has ...
mcp__*Slack*__*        client-x  channel_id=C0123ABCD   # ... but the one it hands to a case
browser:*.docbase.io   hub                       # a browser tab at the site, every call to it
host:api.hubapi.com    hub                       # a curl that only fetches
```

The destination is named as the send guard names it. A reading MCP call counts
(a tool whose name says it reads, as for a send); a call that sends or drafts
reads nothing here, its send is judged as before. Every call to a browser tab
opened at the site counts, and a `curl` / `wget` with no body.

A line with conditions (`<argument>=<shape>`, a glob) sets apart what those
values reach, and the lines with none take the rest:

- A call that gives no value to any argument those conditions name (a search over
  every channel) reads where every line with conditions points, and takes the
  lines with none as well.
- A call that gives a value to some of them is inside a line with conditions only
  when it gives each argument that line asks for: with one line on `channel_id`
  and another on `list_id`, a call that names only a list is judged by the list.
  A call that gives several values reads where each of them does.
- The lines with none are left out when every value the call gives to those
  arguments is claimed by a line it is inside.
- Among the lines with none, one that writes the destination in full (no `*`, `?`
  or `[`) stands alone, and the glob lines are left out. Without such a line,
  every glob line that matches adds its area.

Only the lines whose destination matches the call count, so conditions written on
the tools that take the argument leave every other tool of the service alone:

```
# areas/company/reads.txt
mcp__*Slack*__*                            hub
mcp__*Slack*__slack_read_*                 client-x  channel_id=C0123ABCD
mcp__<server>__slack_list_user_channels    company               # this one reads company, not hub
mcp__*Slack*__slack_search_public*         hub                   # a search may reach ...
mcp__*Slack*__slack_search_public*         client-x              # ... either of the two
```

So a search over every channel is refused to a session that may not read inside
one of them. An `exclude` line lets it run without those channels:

```
# areas/company/reads.txt
mcp__*Slack*__*                      company                       # every channel ...
mcp__*Slack*__slack_read_channel     client-x  channel_id=C0123ABCD  # ... but the one handed to a case
mcp__*Slack*__slack_search_public*   client-x                      # a search may reach it
mcp__*Slack*__slack_search_public*   exclude   filters=-in:<#{channel_id}>
```

It reads `<destination> exclude <argument>=<term>`: the term opens with `-` and
holds one `{<name>}`, and on this line a `#` opens a comment only after a space.
When the guard would refuse an MCP call to the destination, it adds to the
argument one term for each value of `<name>` that a line with that condition
places in an area the session may not read, after the words already there, and
hands Claude Code the new input (`updatedInput`, with no permission decision of
its own). The call then counts as reading what is left, the session is marked
with that alone, and the session's file among the marks keeps what was added
(`narrowed`). The channels of areas the session may read stay in, and a call it
may make as it stands is not touched. The narrowed call also asks for the detailed
answer (`response_format`), and once it has run the result is read: if it names a
channel that was left out, the session is marked with that channel's area, and if
it cannot be checked (the call failed, or not every result gives its channel's
id), with every area that was left out.

The call is refused as before, with nothing added, whenever it cannot be known to
stay out:

- no `exclude` line of the area, or of an area around it, names the destination
- an area to be left out has no value to name, has one written as a glob or a
  `@<list>`, or also holds the values no line names (a line of it with no
  conditions covers a tool where the lines tell channels apart)
- the terms would be more than 10
- the argument already holds anything but `from:`, `with:`, `creator:`, `has:`,
  `hasmy:`, `is:`, `before:`, `after:`, `on:` or `during:` words
- a word of `keywords` holds `in:`, a bracket, a bar or a quote, or is `OR`,
  `AND`, `NOT` or `-`
- the call gives an argument other than these two and the ones that choose no
  conversation or only narrow them (`after`, `before`, `channel_types`,
  `content_types`, `cursor`, `include_bots`, `include_context`, `limit`,
  `max_context_length`, `only_my_channels`, `response_format`, `sort`,
  `sort_dir`)

In Claude Code's auto mode, a call whose input a hook changed with no permission
decision can be denied.

`readers.txt` hands reads of a service to some sessions of an area and keeps
them from the others, where `reads.txt` cannot: placing a channel in an inner area
would mark the session that reads it, which could then no longer commit to what the
area shares. It only refuses a call before it runs. It marks no session, it says
nothing about what a session writes or sends, and a call it lets through is judged
by `reads.txt` as before, so it opens nothing that `reads.txt` keeps closed.

```
# areas/company/readers.txt
group  gatherer   ~/org/hub
group  research   ~/org/research  ~/org/lab
mcp__*Slack*__*              gatherer                                   # the rest: every channel no line names
mcp__*Slack*__slack_read_*   research,gatherer  channel_id=C0123ABCD    # a channel handed to a group
rclone:<remote>              research,gatherer  path=<remote>:lab/*
```

- `group <name> <folder>... [!<folder>...]` names the sessions working in one of
  those folders, or below it. A `!` folder and what lies below it is no part of the
  line's folders (`group direct ~/org !~/org/dept/hub`); it lies below one of them,
  and a line of `!` folders alone is not read. The folders lie inside the area that
  keeps the line, and the name holds within that file only.
- `<destination> <group>[,<group>...] [<argument>=<shape>]...` names who may make
  that read: a session in any one of the groups. The destination, the conditions,
  `@<list>`, and the lines with no conditions taking the rest are as in `reads.txt`
  above, the lines of every area's `readers.txt` taken together. An `rclone` call
  gives its `path` as the whole `<remote>:<path>` word.
- `root=<folder id>` on an `rclone:<remote>` line is met only by a call given that
  `--drive-root-folder-id` (also as `--drive-root-folder-id=<id>`, in the remote as
  `<remote>,root_folder_id=<id>:`, and by a variable of the line such as
  `RCLONE_DRIVE_ROOT_FOLDER_ID`; one that is not written out meets every such line), so that folders
  of one remote can be handed to different groups; everything below the folder is
  then `path=<remote>:*`. A call that reaches the same folder by its path, with no
  such flag, is judged by the other lines.
- A call that meets several lines (two channels, or a search that names none) passes
  only for a folder that is in a group of each.
- A read no line names is judged as without the file. Only a session with a work
  folder is held to it.
- A line that names a group the file does not have, no group, or a list of groups
  with a space in it lets nobody in, and `corpus-scan.py --settings` names it. A
  `readers.txt` that is there and cannot be read refuses the calls that read a
  service.
- The refusal names the groups that may read, and the role `roles.txt` keeps for a
  folder of those groups. A group's name is read by sessions it refuses: name it by
  what its sessions do (one that holds the name of an area is left out).

`senders.txt` is the same for what goes out and what changes: the destinations
some sessions of an area send, commit and write to, kept from the others. It only
refuses a call before it runs, opens nothing that `destinations.txt` or a mark
keeps closed, and leaves what no line names as it was.

```
# areas/company/senders.txt
group  gatherer   ~/org/hub
group  builders   ~/org/research  ~/org/lab
mcp__*Slack*__*                 gatherer            # send, draft and edit; reading calls are readers.txt's
repo:<owner>/*                  builders            # commit and push
repo:~/org/notes                gatherer            # a repository with no remote, by its folder
file:~/org/shared/minutes/*     gatherer            # write, copy into and remove
rclone:<remote>                 builders,gatherer   root=<folder id> path=<remote>:lab/*
```

Groups, conditions, `@<list>`, lines that do not read, the refusal and the
sessions that are held (those with a work folder) are as in `readers.txt`. A line
meets:

- a call of a tool that does not only read, a draft among them, named as the send
  guard names it (an MCP tool, `browser:<host>`), and a `curl` with a body, `ssh`
  or `scp` as `host:<host>`;
- `repo:<owner>/<name>`: a `git commit` in a clone with a GitHub remote of that
  name and a `git push` to it, also by `git -C`, in a script and in the command
  lines code runs (`subprocess.run`, `os.system`). A sending `gh` call is not held;
- `repo:<folder>`: a commit or a push in the repository whose root is that folder.
  The innermost repository counts, so one below it is not held, and a linked
  worktree counts as the repository it belongs to;
- `file:<path>`: a write by a file tool or a command, a copy into it, a move and a
  removal, of a folder above it too. A `file:` line of `destinations.txt` that ends
  with `copies` changes nothing here. The guard's own settings are not held by it;
- `rclone:<remote>`: what an `rclone` command changes there (`copy`, `sync`,
  `move`, `rcat`, `delete`, `purge`, `mkdir` ...), `path` the whole
  `<remote>:<path>` word, closed with a `/` where the command writes into that
  folder or empties it. A copy from the remote to this machine is not held.

A path that code puts together as it runs, and what is written through an
`rclone mount`, are not seen.

`roles.txt` names the sessions of an area by what they do, so another session
of the area can address one without learning where it works:

```
# areas/company/roles.txt
gatherer   ~/org/hub        # the one that reads the company's mail and channels
```

A role is shown only to a session that reads inside the area keeping the line
(it works inside it, or has read inside it). A role marked `outside` is shown to
every session, so one that may not read there can still address the session
that works there; its name says what that session does, never where:

```
# areas/company/roles.txt
gatherer   ~/org/hub    outside   # every session may send it a request
```

A name marked `outside` that holds a name an area goes by (the folders it is
made of) or a word of a word list (each list beside the operator's, or the one
`ANON_WORDS_FILE` names) is not read, and `corpus-scan.py --settings` names it. A refused read names the roles
that may read what was wanted (*Agent entry guard*), and a client that relays
messages between sessions lists the roles a session may see and resolves a
role to the session working in its folder: `peers.py --roles --folder <the
viewing session's work folder> [--session <its id>]` prints `<role>\t<folder>`
per line.

A condition can name a list of Drive files instead of a glob: `<argument>=@<list>`
fits a value that is the id of a file on the list. The list is the file
`lists/<list>.drive` beside the `reads.txt` that holds the line, and says which
files the area holds apart (the notes and transcripts of its meetings) without
placing the rest of a Drive in it:

```
# areas/company/reads.txt
mcp__*Google_Drive__*   hub   fileId=@meetings    # a tool call that names a file by its id
rclone:<remote>         hub   id=@meetings        # rclone copyid / backend copyid
rclone:<remote>         hub   path=@meetings      # rclone cat / copy / copyto / lsjson / lsf ...
# areas/company/lists/meetings.drive
remote <remote>
query name contains 'Notes by Gemini'
query name contains 'Gemini によるメモ'
```

A list file has one `remote <name>` line (an rclone remote that reaches the Drive)
and one or more `query <expression>` lines (a Drive search expression, as
`rclone backend query` takes it); `#` opens a comment on a line of its own. The
guard asks the Drive for each query and keeps the files it finds, by id and name,
in its cache.

- **Only a call that names a file fits.** A call that gives no value (a
  `search_files`, a `list_recent_files`) is outside such a line, unlike a glob
  condition, which a call that gives none of the arguments still fits. Files
  outside the list stay readable by everyone.
- **A new file is found.** A kept table of 60 seconds or less is trusted. An older
  one is trusted for a file it holds; for a file it does not hold the Drive is
  asked again before the call is judged, so a document made since (a meeting that
  has just ended) is caught.
- **A call that cannot be checked is refused.** When rclone is missing, the remote
  is not there, a query fails, the list file is missing or broken, or the file is
  only known when the command runs (`$ID`), the call counts as reading inside the
  line's area. A session that may read there passes and is marked; any other is
  refused with the reason in one line.
- **rclone is read as a service.** A command that takes content or a listing from a
  remote is a reading call to `rclone:<remote>`: `copyid` and `backend copyid` name
  a file by `id`; `cat`, `copy`, `copyto`, `sync`, `move`, `lsjson`, `lsf`, `ls`,
  `size`, `check` and the like name a path by `path`, which fits when its last
  name (with or without the extension an export adds) is the name of a file on the
  list. `backend query` and a bare listing give no value. A copy toward a remote is
  a send, judged as before. A command may also say where a remote is: in a flag
  whose value holds `://` (`--http-url https://…`, any flag name), or in settings
  written into the remote (`:http,url='https://…':path`, `drive,host=…:path`).
  Such an address goes with the call, a read or a write, and is judged with the
  path. A remote set up on the spot (it opens with `:`) whose `url`, `endpoint` or
  `host` is the loopback host, with no other value naming a place, stays on this
  machine and is not judged. A configured remote written that way is judged by its
  lines, since its kind of storage may not use the setting. Not read: an address
  given in the environment (`RCLONE_HTTP_URL=…`), a flag's value with no `://`,
  and `rclone copyurl`.

The machine's own files come first and win, and the areas' destination lines
come ahead of the built-in defaults (a connector the defaults put outside every
area can be placed in the company by the company). A line not read stops nothing
else: `corpus-scan.py --settings` names every one and why. A folder named for no
area is not read at all.

`client-* /srv/company/clients/*` makes every sub-folder of `clients/` its own area
(`client-acme`, `client-beta`, ...), so a client folder created tomorrow is
guarded from the moment it exists. A folder already named on an explicit line
keeps that name.

On a machine that is the company's, `company ~/*` puts every folder of the home
directory in the company, one made tomorrow included (hidden folders, which hold
tools and their settings, stay out). `_outside ~/personal ~/Library` names the
folders that belong to no area: a personal folder, or one that holds only
applications. Nothing read there marks a session and nothing there is a document.
An `_outside` folder inside an area is cut out of it too.

A path is compared in its composed spelling (Unicode NFC), whatever spelling the
disk stores: Finder, downloads and synced drives often store a voiced kana or an
accent decomposed (NFD), and macOS hands that spelling back from the working
folder and a folder's listing. A line typed `client /srv/company/クライアント` holds
the folder however its name is stored. A path spelled under macOS's data volume
(`/System/Volumes/Data` in front of it, whose folders a firmlink shows at the root too
and no link resolution folds) is the path at the root. Upper and lower case do not tell a path
apart from an area's folder either, on any file system: `~/Org/memo.md` is inside
the area whose line says `~/org`, as macOS opens the same file by both (where a
file system tells them apart, a folder differing only in case counts too). What
loosens goes by the letters as written: an `_exempt` or `_outside` line takes out
only a path spelled as it is, a repository goes unasked whether it publishes
outside only where its path is spelled as an area's line is, and a work folder
(below) reaches an area only when spelled as that line.

A place's own areas are the innermost ones holding it: those whose folder holding
the place lies deepest. Two areas that each hold a folder of the other (a company
folder made inside the hub, the hub inside the company) are around each other;
a place still has its owner, and `corpus-scan.py --settings` names such a pair,
since what is said of an area around another does not hold for them. Keep the
inner folder in one of them (an `ignore.txt` line for the other). An area around them — the
company around one of its clients — is still one a send there is checked against:
what goes to a client does not take the company's own text. Text the company's
templates also hold (the kit a client repository starts from, the deck template)
is no area's: list the template folders in `background.txt`. A git repository
there gives every file it tracks, those in hidden folders (`.github/`) too, as
an area's repository counts them; elsewhere hidden folders are passed over.

An area that gathers what others hold — the notes of someone who reads the
company's meetings and every client's mail — writes down text of each of them.
`_carries hub company client-*` lets a repository inside `hub` be committed to
with the text of `company` and of every `client-…` area (a name, or a glob over
names). It holds for a commit only, and only while the repository has no
remote: a commit stays on this machine, and a repository with no remote sends
what it holds nowhere. An agent's session that read those areas may write the
repository's files and commit there, for the same reason (*Agent entry guard*).
The line also holds for what is written into the ticket folder of `hub`
(`peers.py --to-place`), but only for the areas that folder's reader has read
inside already — the company around `hub`, not a client: only a session that
has read inside every boundary of that folder is let into it (`--covers-place`),
so the text reaches no one who has not read it. Its files are still documents of `hub`, and whatever leaves it — a
push, a `gh` call, a tool's send, a message to another session — is judged as
before. The scan says when it is at work (`it may hold the text of 2 areas
more`). The line is the operator's to write: the agent writes nothing in the
settings folder.

What such an area writes down of a client — the words a client's session sent
it, a line it took from that session's record — is the client's text, but kept
among its own notes it is printed as the gathering area's, and the client's
session that wrote the words first is refused for committing them in its own
repository. Keep it in a folder named on the client's line instead
(`client-acme /srv/company/clients/acme /srv/company/hub/from/acme`): the innermost name
wins, so the folder's documents are the client's, they are left out of the
gathering area's prints, and what the gathering area holds of its own is still
kept from the client.

What it writes down of a session outside every area it reads — a message such a
session sent it, the operator's words that came with one — is no area's text at
all, and kept among its notes it would stop that session's next push of its own
words. Keep it in a folder `ignore.txt` lists among the area's own settings
(`/srv/company/hub/from/outside`): its documents are no area's. Nothing finds
such text by itself: the area keeps it apart, so a session outside cannot make an
area's text no area's by sending it in.

An area goes by the names of its folders, and a message to a session that has
not read inside it may not say them. When a folder is named by an ordinary
word (`~/notes`), every such message holding that word is refused.
`_shows notes notes` in the machine's own `areas.txt` lets that name of that
area be said to any session. It shows only the names it gives: the area's text,
its other names, and the same name of another area are judged as before, and a
name marked `outside` in `roles.txt` still may not hold it. A line that gives
no name of an area refuses every message to another session until it is fixed.

An area's documents are everything under it that holds its words:

| kind | files | a sent line is a hit when it |
|---|---|---|
| prose | Office (`.pptx` `.docx` `.xlsx`, read from their XML, never their compressed bytes), PDF (`pdftotext`, wrapped lines rejoined), SQLite (`.sqlite` `.sqlite3` `.db` `.db3` that open with SQLite's header: every text value of every table, read-only, its write-ahead log read with it from a copy in the guard's cache that is removed once read), Markdown | holds a run of 14 characters at least two thirds Japanese, or 40 otherwise (twelve characters of English are two common words; six of Japanese around an English name are a common phrase) |
| rows | CSV, TSV, plain text | is, once whitespace is folded, a whole row of the same length bar |
| lines | every other file a git repository inside the area tracks — its code and its Markdown | is one of `GUARD_CORPUS_CODE_LINES` (default 2) consecutive sent lines that are each a whole line of the same length bar |

A run, a row or a line with no letter and no digit in it is never a hit: the separator row of a wide Markdown table, a horizontal rule, a banner of signs in a comment, an empty row of a CSV. It says nothing, and every document that has one holds the same one.

A line of a stylesheet is never a hit either: a one-line rule (`th, td { border: 1px solid var(--line); padding: 6px 8px; }`) or a declaration alone on its line (`border-collapse: collapse;`). It sets how a page looks, and every page sets its tables and headings the same way, so the same line stands in areas that never saw each other. A line of style that holds a character outside ASCII (a Japanese `content:` text) is compared as before, and so is an object of a script (`{ ok: true, view: body }`), whose keys are separated by commas.

The head of a link is never part of a hit either: its scheme, its host and the folders of its path written as names, words and short numbers joined by `-`, `_`, `.`, `~` or `+` (`https://developer.example.com/documentation/technotes/tn3127-inside-code-signing-requirements`). Whoever links to the same page writes the same characters, so a link in an area's document says where a page is, not what the area holds. The head ends before the first folder that holds a token, a piece of eight characters or more with a digit in it or of twenty-four or more (the id of a shared document, a commit hash, the key of a shared link), and where the path stops being names (a `%`, a character outside ASCII, a `?` or a `#`): those name one thing of whoever holds it, and a run over them is compared as before.

Code is matched line by line because that is how it is copied, and because
printing every run of every line of a code base would hold hundreds of
millions of values. It takes two consecutive lines because a lone common line
(an import, an idiom) is written by the same people in every code base: on
1,298 clean public commits one line blocked 14, two lines blocked 3. A row of
data is specific on its own, so one copied row is a hit. Inside a repository only what it tracks counts: untracked
output and vendored folders (`third_party/`, `vendor/`, ...) are someone
else's. Office files, PDFs and databases count wherever they sit: an attachment
or an app's data is the area's whether a repository tracks it or not. A Finder alias named like one of them (`report.pdf` that opens with `book` and four zero bytes) is not: it holds where its original lies, not the original's words, so it is passed over rather than listed as a document that could not be read. Runs and lines that also appear in the background text and code are
not specific to any area and are dropped.
A published repository is read as its remote holds it: a `git replace` in the
clone, which changes only what git shows, does not reach the table.
Its ref of the default branch is a file, which a command or a push from outside
can stand at a commit the remote never had, so a commit not read before is read
only once the remote itself says its default branch holds it (`git ls-remote`,
asked when the table is brought up to date, with the environment a question to a
remote of a boundary gets; a tip not here is fetched, which moves no ref). Where
the remote does not answer or does not hold it, the repository is read where it
was read before, and is asked again when the table is next brought up to date.
The address asked is the one the repository has for `origin`, and a folder
`background.txt` lists by itself is read as it lies.

The table of that public text keeps for a week, or until the remote default
branch of a published repository moves (= words it published since are not in
the table yet, and an area that took them up would otherwise stop the very
repository that published them). Past that a scan uses the
old table as it is, and a process of its own brings it up to date: a commit does not
wait for text that almost never changes, and until the refresh is done the
only cost is that text made public since may still be flagged. One process
refreshes at a time, and a scan that finds the table behind starts none while
one is starting or running (`background.started` marks the start).
An edit of `background.txt`, or of a file of areas, is read within the next scan.

A table that is only behind a published repository is extended, not built
again: the commit each repository was read at is kept beside the table
(`background.heads`), only the files that changed between it and the head now
(`git diff`, a repository not seen before is read whole) are read, their prints are
put into the sorted table, and the same prints are taken out of each area's
table, which was merged against the table before it. Nothing is walked or
merged anew, so a merge costs the files it changed, not the hundred thousand the
table holds. What was published stays public: a sentence once on the remote
lies in its history, so a file that was removed or rewritten takes nothing out
of the table until the next full build. The full build, which reads every file
of every published repository (the ones whose id held are copied from the kept
prints) and merges the areas' tables anew, comes only when the table is a week
past its last full build (an extension keeps that time), when `background.txt`
or a file of areas was edited, and when a head cannot be led on from the one kept
(a history rewritten, a commit the clone dropped, or no head kept): what the old
history held may no longer be public. A refresh looks at the heads again when it
is done, so a merge that came while it ran is caught up with by the same process.
The heads of the published repositories are read from the refs files of each
clone (git is asked only for a clone kept another way), so asking whether the
table is behind costs no process.

A file of a `published` repository whose place in the working tree lies inside
an area is not public text: it is the area's, wherever the repository was
pushed. An agent's own notes, pushed to a remote of the agent's own, hold a
folder for each client it works for; were they public, a line of a client's
document quoted there would leave the client's table, and a copy of that line
would no longer be caught. An area's table is merged
against one table of public text, and when that table changes the areas'
tables follow it — less the new prints for an extension, merged anew by the
process that built the table or within the scan that read an edited
`background.txt` — so a folder added to the list clears
what the areas already held of it. Every scan ends by saying how long it took.

Prints are kept per document and reused while a document is unchanged.
Documents changed since the last scan are found through Spotlight and added at
once. When Spotlight cannot answer (indexing off, an area it does not index, or
a process that can list the area's folder but not search it) the size and modification
time each document's print was built from are compared with what `stat` gives
now instead, and only the folders whose modification time moved are listed
again (creating, removing or renaming a file changes its folder's time) — an
edited, deleted or created document is caught at once without walking
everything. A full walk still comes at least every six hours, and when more than
200 documents changed since the last one. The changed documents are read before the
scan answers, however many there are (a new checkout of a large repository brings
thousands). Past 200, or when the reads so far say it will take more than 30
seconds, the scan says how many it reads and about how long that will take, then
how long they took and which kinds of file took most of it. The time each kind of
file (its extension) took per document is kept beside the tables
(`read-rates.json`, the last few hundred of each kind weighing most); with none
kept yet, only the count is said. A scan that finds another process adding the changed
documents waits for it, up to 10 seconds within the time it has, and goes on from what
that wrote; past that it says so and judges with the tables as they are. It does not
wait for a full walk. A scan that finds a full walk due starts it as a
process of its own and does not wait for it: it goes on with the tables it has just
brought up to date while the walk finishes, so a send is judged within its time limit
however long a walk takes. When no tables on disk fit the areas (a fresh
cache, a moved cache, or `areas.txt` naming other areas) the build is started the same
way: the scan waits up to a minute and, when the tables are not ready by then, refuses
to judge rather than judge without them; the build goes on and a scan a few minutes
later finds it done. A scan that finds the tables built against other settings or
another table of public text waits up to a minute for the walk in the same way, and
goes on with the tables on disk when it is not done. Only one process at a
time walks or writes the fingerprints; the rest use what is already on disk
rather than wait or walk beside it, and every file is written whole (a
temporary file, then renamed into place) so a reader never opens a half-written
one. A scan that cannot have the lock reads the documents changed since the last
look itself and judges with them as well, writing no table; past `MAX_DELTA` of
them, or past the time it has, it says so and judges with the tables as they are;
it says so too where one of those documents cannot be read, and judges with the
others.
A document that could not be read is listed by `--status`, with why —
timed out, its extractor is not installed, or its exit code — and `--summary`
/ `doctor.sh` show the same grouped by why, without naming any of them.

**Where the text is going decides what it may carry**: every area but the
destination's own is checked, and its own areas are the innermost ones holding
it. Areas nest — a client inside a company — so a client's repository carries
the client's text and not the company's, a company repository carries the
company's and not the client's, and a repository outside both carries neither.

The destination is the GitHub repository being sent to — the push URL, or for
`gh` the `-R` / `GH_REPO` / `api repos/<owner>/<repo>` target, falling back to
the current folder's remote — never the folder the command was typed in:

| destination | treated as |
|---|---|
| public on GitHub | outside every area, wherever its clone lives |
| private, cloned on this machine | where that clone lives |
| private with no local clone, visibility unknown, or not determinable (a gist, `gh repo create`) | outside every area (fail-closed) |
| a folder of this machine (a path, `file://`) | where the sending repository lives |
| a folder in a root `areas.txt` declares on another machine | the area of that root |
| a machine such a root is on, outside its roots | where the sending repository lives |
| any other host that is not GitHub | outside every area (fail-closed) |
| on GitHub or not, or which repository, cannot be told (ssh does not say what a host is, a GitHub path of more than one repository) | outside every area (fail-closed), unless it is a root `areas.txt` declares on another machine |

One creation is read by its owner instead: `area-guard.py` reads a private repository being created
(`gh repo create <owner>/<name> --private`, or `gh api -X POST orgs/<owner>/repos`, read as `gh-shim/_internal/created_repository.py`
reads it for the word list) as a send into the boundary a `repo:<owner>/* <boundary>` line declares for it, so a session that
read inside that boundary may create it there. A creation that is public or cannot be read as private, an owner no line declares,
one declared in another boundary or `outside`, and a command line that sets `GH_HOST`, `GH_CONFIG_DIR`, `XDG_CONFIG_HOME` or `HOME`
(which decide the host `gh` sends to) or runs what the reading of assignments cannot follow (`eval "$x"`, `source`, `enable`,
an `alias` or `shopt`, an integer attribute, a substring expansion) stay a send outside every area.

Visibility is asked without credentials first (only a public repository
answers), then as each account `gh` holds, and remembered for ten minutes.

Everything that depends on how a print is made (the run lengths, the share of
Japanese, the print format: the *print key*) is kept in a folder of its own,
`prints-<key>/` in the cache: the prints of each document, the areas' tables,
the summary, the table of public text and the locks. What does not depend on it
(`read-rates.json`, what GitHub said of a repository, the clones, the scratch
copies of databases) stays beside them. A version with another key neither reads
nor writes that folder, so a version that changes a value can be built before it
is deployed: run `corpus-scan.py --refresh` from a copy of that version on each
machine, and the running version goes on with its own folder; once deployed, the
new version finds its tables ready and no scan waits. A full build drops the
folders of other keys that nothing has written to for seven days (two versions
side by side are never dropped); the files an older layout left at the top of the
cache are not touched.

`corpus-scan.py --refresh` walks everything now and says only how many
documents could not be read; `--status` shows what is loaded and names what
could not be read; `--summary` (what `doctor.sh` runs) shows the same in
counts. A machine with no `areas.txt` prints `NOT CHECKED` and passes. One whose
`areas.txt` declared a boundary and is gone is refused instead: write the file again,
empty when no boundary is meant.

Every line printed without being asked — a clean scan, a rebuild, `--summary`,
`doctor.sh` and so bootstrap — counts areas and documents and names none: it
lands in whatever reads the output — an agent's conversation, a CI log — and
an area's name or a document's path says what the area holds. A refusal names
the area, for the operator to act on; `--status`, typed by the operator, names
everything.

### Secret keys

`scanners/secrets/secret-scan.py [--name <shown>] [<file>...]` reads files, or standard input, with the
default rules of the installed gitleaks, and prints one line per key, `<name>:<line>: <kind of key>`,
never its value (`--fingerprints` adds the print `secret-allow.txt` takes). Exit 0 nothing found, 1
found, 2 something could not be looked through and no key was found in the rest. Every way out asks it:

| way out | what is looked through |
|---|---|
| `git commit` | the lines the staged changes add, in every repository, `exempt` and `corpus` too; in a merge, the lines neither side had |
| `git push` | the lines the outgoing commits add, in every repository (the range is the one `dest-known.py` decides) |
| a tool or network send | the body and the files, to a destination `destinations.txt` does not name too; of a `curl`, the value of a header that does not sign in, on a fetch too, and what an `echo`, a `printf` or a plain `cat` pipes into it; of a curl config file (`-K`, `--config`, `-K -`, and the `.curlrc` curl reads by itself), what it puts in the body, a form or such a header |
| a file left for the operator | its text, after the call that wrote it, and before a copy puts it under a `copies` line |
| a message to another session, a ticket | its text |
| `gh`, `scripts/pr-create.sh` | the arguments, the bodies and the files sent (`gh secret set` is left out: a secret store is where a key belongs) |

A zip (a file, or one a commit or a push adds, that starts as a zip does: a `.docx`, a `.jar` or a
`.whl` too) holds its files compressed, where no key shows, so it is read file by file, with the reading
and the limits of a file handed on: 2,000 files, 64 MB once opened, 2 zips deep, 60 s. A key is told
under `<name>!<file in the zip>`, and the look after a call names the zip and the file. A zip that cannot
be opened, is past a limit or holds bytes outside its structure, and a file in one that is encrypted or
packed another way, is told as not read, never as holding no key: a push that adds one is refused, unless
a file pattern of `secret-allow.txt` names the zip. A zip in `node_modules` that the call did not name is
passed over after a call as every file there is, and is read on the way out. A changed zip is read whole, not
only what is new in it. Archives of other kinds inside (`.tar.gz`, `.7z`) are looked through as their bytes.

Only lines that stand together are read as one text. A run of added lines ends where the file holds a line
that was not added (an empty one too), and each run, each file and each commit is read apart, so a `curl`
on one and the `-u` of another command further down are not one key. Lines only taken out between two added
lines do not part them. A private key's rule has no limit of distance, but gitleaks reads its input a piece
at a time: a `BEGIN` line and an `END` line in blocks apart are found as one only when both fall in one piece,
which depends on where they lie in what is read.

5,000 lines or more are looked through by up to four gitleaks at once. The input is cut only where the commit
or the file changes, its order kept, and one gitleaks that fails means nothing was looked through (exit 2).

Lines a trailing backslash joins are also read whole, as the new file holds them: a commit that puts a user or
a token into a `curl` already there, and leaves its first line, is stopped. Such a key counts only when its
value stands on a line the commit adds, so changing another line of a command beside a key that was there
passes. Nothing else joins lines: not an empty line, the indents of YAML or an open bracket.

A push or a send is refused when gitleaks is not installed, with the line to install it. A commit goes on
and says nothing was looked for, since it has not left the machine, and so does a reading call (a search,
a fetch), which is stopped only for a key that was found. gitleaks is looked for on `PATH`, that of the
agent's hooks too.

Nothing the scanned repository holds turns a rule off: `.gitleaks.toml`, `.gitleaksignore`,
`gitleaks:allow` comments and git attributes that call a file binary are not heeded. A test's fake key
passes by a line of `secret-allow.txt`, one of the guard's settings, `<print or file pattern> # why`:

```
fp:3f4d344a7ce67ca3          # the made-up token of the upload tests
*tests/fixtures/*.pem        # keys made for the TLS tests, trusted by nothing
```

A print names one line of text, wherever it stands; a pattern (`*` crosses folders) names files, by the
path in the repository for a commit or a push. A line without a reason lets nothing through.

Not looked through, or not found:

- What stays on this machine: `local:` (the loopback host), a `curl --unix-socket` and `tmux:`.
- A key split over lines that do not stand together: a commit that adds a name and, past a kept line, its
  value (the rules of gitleaks do not read a name past a backslash to its value either), or the `-u` or the
  token of the `-H` of a `curl` that no trailing backslash joins to it; the two halves in two files or two
  commits.
- In a command of several lines: the `-u` or `-H` of a `curl` more than 5 lines below the `curl` (the rules of
  gitleaks reach no further), and a key put into a `curl` that already holds another in the file (one is told
  per `curl`, and it may be the one that was there).
- The user and cookies of a `curl` (`-u`, `-b`) and the headers that sign in (`Authorization`, `Proxy-Authorization`,
  `Cookie`, `X-Api-Key` and the others of `CREDENTIAL` in `scanners/secrets/curl_parts.py`), in the command or in a file:
  they sign the sender in. A key in a cookie, in the user agent (`-A`) or in the referer (`-e`) goes out
  unseen, and so does one in a header `wget` sends. The file `-b` or `-H @file` names is left unlooked only where that option reads it: the same
  file sent as a body (`-b f -d @f`), by that call or another one of the command, is looked through.
- The files that code which sends opens (`open('token.txt')` in `python -c` or a script): the same line reads
  the key it signs in with, so a key that code takes out of a file and sends as its body goes out unseen.
- A body known only when the command runs (a variable, a pipe from any program but those) to an undeclared destination, and a file
  whose text cannot be taken out (a compressed or binary file, such as a `.p12` keystore, or UTF-16 text with no byte order mark).
- Commit messages, tag texts and branch names: only the lines a commit adds are read by the key rules.
- A key of no known shape, such as a short password, and one encoded or split up on purpose.
- A number that code assigns or lists: `0x`, 16 hexadecimal digits at the most (what 64 bits hold) and
  nothing behind them but the suffix of an integer type (`U`, `L`, `ULL`, `n`, `u64`, `_u64` and the like),
  with `=`, `{`, `(`, `[` or `,` ahead of it; behind a `=` or a `,`, one with no suffix only where a blank
  stands between. A hash or a generator sets published constants to variables it calls keys. A secret of this shape
  passes too (`password = 0x...;`), and so does a longer key split over several such variables (a 256-bit one
  as four lines `secret_key_0 = 0x...`). Told as before: a longer number, a quoted one, one behind `:` or a word,
  and `NAME=0x...` or `name,0x...` with no suffix.
- The members of one object that a compiler empties in one chain (`t.a=t.b=void 0`), where a name that holds `key`
  reads as set to the next one. Only the `=` of the chain are kept from the rules, so a key with a shape of its own is
  told in a name too, and so is any value a chain sets.
- The name of a stored file in JSON, under `key` or a name that says so (`image_key`): folders of small letters, then 8
  to 16 small hexadecimal digits (what 64 bits hold) and an ending at the most (`"key": "scene/<hash>"`). A secret of
  this shape under such a name passes too; a longer one, one under `api_key` and one outside JSON are told.
- The name of the file itself, under the same fields of its JSON (`<id>.json` that holds `"key": "<id>"`): 8 to 32 small
  hexadecimal digits, the same as the file's name before its ending. Looked at only where the file's path is known, not
  for a text handed on by itself; any other value under the field is told.

A key written into code that a command runs, or into a URL it reads, is stopped like any other.

### Agent entry guard

The push-time scan catches copies. An AI agent can carry what it read without
copying a single line, so `agent-hooks/claude-code/area-guard.py` stops it one
step earlier, before each tool call, from the same `areas.txt`:

- **A session that names the folder it works in reads only inside its own
  areas.** Whatever starts the agent sets `GUARD_WORK_FOLDER` to that folder;
  the session may then read inside the areas that hold the folder, the areas
  around them (the company around its client), and the areas the folder's
  `guard-reads.txt` names, one or more per line (`#` starts a comment; a name
  written as a glob, `client-*`, reaches every area it matches, one added
  later too). A call
  that reads inside any other area — found the same way marks are, below — is
  refused before it runs, so the session never holds that area's text, and
  nothing is marked. A folder in no area reads inside none. The session does
  not write the `guard-reads.txt` of its own folder, by any way a command
  puts one there: a redirection, a copy, move or link of a file of that name
  into the folder (in any case), a `git mv` to that name. What it may read is
  kept by the operator, or by the guard's tab (a session of a folder in
  `guard-owners.txt`, no child tab): the file holds the names of areas, a
  setting of the guard like `boundary.txt`, not text of the area it lies in,
  so the guard's tab opens the `guard-reads.txt` of another folder with a
  `Read`, writes it with an `Edit` or a `Write`, and appends to or overwrites
  it by a redirection (`>>`, `>`, `tee`) without that counting as reading
  inside the area the folder is in: nothing is refused or marked for the file.
  The name is compared in any case; `guard-reads.txt.bak` and `xguard-reads.txt`
  are other files. What else the same call names counts as it always did
  (`cat <area>/a.md >> <folder>/guard-reads.txt` reads `a.md`), and a copy that
  names only the folder it puts the file in names that folder. The guard's tab
  does not write the file of its own folder either. The refusal names whom to ask: each
  role (`roles.txt`, below) the session may see whose folder reaches every area
  the call wanted, with the command that asks it (`tabs send <role> <file>`),
  or a session that works there when no role does.
- **A tier renamed while a session runs is judged by its new name.** The
  variable still names the old folder then, so the guard, its commit checks
  included, follows the client's record of renames
  (`<root>/state/claude-pwa-client/data/tier_moves.json`): only from a folder
  that is gone to a tier (`tiers/<name>`) of the same agent that is there. The
  name stays as given when the record does not read or leads to more than one
  folder. No agent writes, moves or removes the record, moves or removes a
  folder that holds it, or puts a file into its folder (a copy, an archive
  unpacked there). Reading the record's folder, and copying out of it, pass.
- A session that reads inside an area (a `Read` / `Grep` / `Glob` target, a file
  an `Artifact` call publishes or uploads (under its `root` too), an
  area path a `Bash` command names, a `Bash` working directory) is marked
  with the name of the area the path is in. A command names a path where the
  path **stands by itself**:
  - a word of the command line or the file of a redirection (`cat <path>`,
    `--file=<path>`, `A=<path>`, `host:<path>`, `-d @<path>`, a glob that
    matches it), and the same inside a command substitution, a shell's `-c`
    string, a command line handed on (`eval`, `trap`, `env -S`, `watch`,
    `find -exec` or `fd -x`), or a heredoc fed to a shell;
  - a string of code written into the command (`python3 -c`, `node -e`, a
    heredoc or a here-string fed to an interpreter): `open("<path>")`,
    `["cat", "<path>"]`, a line of a string that runs over lines;
  - a line of a heredoc or here-string fed to anything else, which may list
    files (`xargs cat`, `while read f`).

  The address of a URL that names a host is no path, though it opens with
  `//` (`https://…`, `s3://bucket/…`, `git+https://…`; `"https://**/*"` is no
  glob from the root). A `file:` URL and a URL with no host
  (`sqlite:////a/b.db`, `unix:///run/x.sock`) name a path on this machine, as
  does what follows a `=`, `:`, `,` or `@` further into a URL (`?path=/a/b`).

  A relative name counts as the absolute one does, read from the folder the
  command stands in when it reaches the word (`cd`, `pushd` / `popd` move it;
  a `( … )` subshell gives the place back): a word, what follows an option, a
  variable or an upload in a
  word (`--file=a`, `-d @a`, `rev:a`), a brace or a glob, a whole string of
  code written into the command or of the shell code it runs, and a line fed
  to a program. It counts only where it names something that is there now, so a
  word that is no path names nothing. What a walk holds the names it meets
  against (`--exclude`, `--include`, `find -name` / `-path`, a `case`
  label) is no name, and neither is a relative string of a script file in
  another language than the shell's, or a relative name in the shell code of a
  script of an agent's own tools as committed and run with no variable given
  (below).

  The braces of a word are expanded as the shell expands them, in an absolute
  path as in a relative one (`~/{a,b}/plan.md`, `{a,{b,c}}`, `file{1..3}`).
  A file `tar` packs is read from the folder `-C` / `--directory` has moved it
  to by then, each move starting where the one before left it
  (`tar -C ~ -czf x.tgz a`, `tar -c -C a x -C b y`). A variable in a folder
  `cd`, `pushd` or `-C` goes to has the value the same line or script sets it
  to, when it sets it to a literal by a command of its own at the top of the
  line, before using it (`T=/tmp; cd "$T"`,
  `T=/tmp; tar -C "$T" -czf x.tgz .`). Where the value is only known as the
  command runs (`T=$(mktemp -d)`), or may not hold there (set in a subshell,
  in a pipe, after `&&` or `||`), the command is read where it stood.
  Where `CDPATH` may take a `cd` or `pushd` to a bare name, the call is judged both
  ways: as the `cd` goes under `CDPATH`, and under the folder the command stands in
  as if `CDPATH` were not there. What either refuses is refused, and a commit, a
  push or a gh send whose place differs between the two is held. The first way
  reads a bare name as bash does
  (`cdpath.py`): the value the line sets before it, or the shell's own, and the
  first of its folders that holds the name now. Where the value is only known as
  the command runs, the folder is read as without it and a send from there is
  held as one from a folder not known. Code a child shell runs (`bash -c`, a
  script) has the values such a shell gets: an exported one, and one set for it
  (`CDPATH=… bash -c`, `env CDPATH=…`).

  A path inside a sentence is text, and names nothing: a commit message, a
  line of a note being written, a replacement string (`"the format is kept in
  <path> now"`). Nothing opens it, so writing about an area is not reading it.

  Asking the guard's own programs where a folder's boundary lies reads nothing
  inside it, so the folder it is asked about marks nothing:
  `corpus-scan.py --where --repo <folder>`, `send-scan.py --where <name>`, and
  `peers.py` with `--covers-place`, `--covers`, `--to-place`, `--place-for` or
  `--to … --text` for the folder they are asked about (the file of `--text` or
  `--gh-argv` is opened, and counts as any word does). That holds for the program
  as its deployment placed it, run by its own path or by `python` / `python3`
  (with `-I` or `-B` alone), on a line that holds nothing but such questions, an
  `echo` and a `cd` to an absolute folder, with no redirect but to `/dev/null` or
  another stream, no substitution and no variable set. Any other line, and any
  other form (`peers.py --roles`, `corpus-scan.py --status`), is read as before.

  A path that is not there yet, whose nearest folder above it that is there lies
  in another area than the path does (or in none), reads nothing inside the
  area: it is the first folder of an area whose line was just added, and
  nothing of the area is written under it yet (`mkdir -p <area>/tiers/x`,
  `cd <area>/tiers/x`, `git -C <area>/repo init`, links followed first). A new
  file in a folder the area already holds, and a file of the area that the same
  call reads or copies, count as before; so does what a session that read inside
  an area writes to another area, which is judged by its writes.

  A read that walks a folder reads inside the areas the folder lies in and
  every area whose root lies under it: a recursive `grep` (`-r`, `-R`,
  `--recursive`), `rg` / `ag` / `ack`, a
  `find` that runs a command on what it finds (`-exec`, `-ok`) or pipes the
  names to a program that reads them (`| xargs`, `| cpio`, `| pax`, `| tar -T -`),
  a recursive copy or a packing (`cp -R`, `rsync`, `ditto`, `zip -r`, `pax -w`,
  and `tar` / `bsdtar` / `gtar` in a mode that packs), and a `Grep` call,
  each on the folders it is given or on its working directory. A relative
  folder is the one the command stands in when it reaches it, as for a write
  or a send: `cd`, `pushd` / `popd` move it and a `( … )` subshell gives the
  place back (`cd /b && grep -r x .` walks `/b`). A `for` over words written out (16 at most) is walked once a
  word, so `cd $S/$d` in its body goes where each word says, unless the body names the variable in any way but
  `$d` / `${d}` (`read d`, `((d++))`), runs code the words do not show (`eval`, a function the line defines) or
  leaves a round early (`opened_loops.py`). What a command writes and removes is read a second time as it runs,
  beside the reading of the line as it stands: a `for`, `while` or `until` body that both writes and changes where
  the shell stands or what a name holds goes round again, and a call of a function the line defines runs its body
  there (`for i in 1 2; do cp x areas.txt; cd <folder>; done`, `f() { …; }; f; f`). A round is read twice and no
  more, so what only a third round reaches is not seen (`cd $d; d=<folder>`, a value handed on through two names).
  The same reading writes out what the line spells a name is given by other ways: the words of `set` as `$1`,
  `$@` and a `for` over them, after each `shift`; a slice of an array (`"${a[@]:1}"`); and what `$(echo …)`,
  `$(printf …)`, `$(dirname …)`, `$(cd <folder> && pwd)` or `$(realpath …)` prints of words written out. A value
  it does not hold is still not seen: what a file or another program gives (`read d < file`, `d=$(cat file)`,
  `$(find …)`, `$(python3 …)`) and a substitution that holds a variable (`$(echo $e)`). Nor are a substitution
  anywhere but in the value of an assignment (`for d in $(echo <folder>)`, `set -- $(echo <folder>)`), one that runs
  what prints through another program (`$(command echo …)`), and a word of `set` that code takes as an argument of
  its own (`python3 -c … "$1"`, read there as `sys.argv`). Where a command sends and what it reads are judged on the
  line as it stands. What a command names to read, and what
  it walks, is judged with the values the line holds written out too (`d=a; cat "$d/../x"`, the name `read` takes
  from an `echo`, an element of an array, what `xargs` takes from an `echo`). Code handed to a shell or an
  interpreter (`bash -c`, `eval`, a heredoc) is read with those values written out too, and Python that composes a
  path from `os.environ` or `os.getenv` with them, a file of code the line runs included. A value that is a
  pattern (`for s in ./*.py; do python3 "$s"`) runs each file it matches, 16 at most, and each of them is read.
  A value the line does not spell (`$(…)`, an argument) fills
  nothing. A value set ahead of `.`, `source` or `eval` is still that value after it: what they set is not read. A
  path that Python code composes from what it holds (`Path(d) / ".."`, `os.path.join`, an f-string, `__file__`) is
  read where a call that reads a file is handed it or the code walks it; one only the run tells is not. Not read as a
  write, before the call or after it: a composed path handed to a call not known to write it. What Python removes or
  moves away under a folder it composes (`for old in (root / "state" / name).glob("*.log")`, a name put under it that
  only the run tells) is judged in that folder, not at `root`, which its names only go through; code that may climb out
  of the folder (`..` anywhere in it, `.parent.parent`, `os.path.dirname`) and a folder that holds a place the guard
  keeps (its clone, settings, marks, tables and logs, the tabs' table, a boundary) are read as written, with all they
  name. A function that takes a path away (`os.remove`, `shutil.rmtree`) raises on an empty string, so one handed to it
  is no removal; `Path("")` and its methods, and `os.path.abspath("")`, are the folder the command stands in. So are
  `"."`, `os.curdir`, `os.getcwd()`, `Path()` (`PosixPath` too) and a path made relative to itself: code that names what
  takes a path away is read for them, so removing or moving that folder, or one above it, is judged as such. A folder that
  `grep --exclude-dir` keeps out of the walk is not read, and the word `--exclude-dir`,
  `--exclude` or `--include` takes is no folder or pattern of the call, in a word of its own
  as after `=`.
  `diff <(cd A && find .) <(cd B && find .)` lists under `A` and `B`: a `cd` inside `<( … )` is followed
  where every `<( … )` of the line is `cd <folder> && find …` (piped at most into commands that pass
  the names on) and `diff`, `comm` or `cmp` only compares them (`compared_listings.py`). Anywhere a
  listed name may be opened afterwards, the listing is read from the folder of the command as before. What runs
  inside a word (`"$( … )"`, backticks) or a `<( … )` is also read as commands of its own. A `cd` after
  `&&` or `||` may not have run once its list is over, so what follows is read from the folder before the
  list too. A folder the line links, copies or moves and then walks is read as its source too
  (`ln -s <folder> later; cd later && grep -r x .`, `made_walks.py`), also with the link's name left out; with
  `-r` / `--relative` (GNU `ln`, `gln`) the source is read from where the command stands as well as from the link's folder. The
  names a `find` picks are read where a later `read`, `mapfile`, `for` or `xargs` takes them, and where a `$( … )` or backticks
  hand them to any other program (`grep -l y $(find <folder> -name x)`) but one that only shows them (`echo`, `printf`, `ls` without
  `-R`, `basename`, `dirname`). The same holds for the names put in a variable (`x=$(find <folder> -name a); grep y $x`,
  an array too) that a later program other than those uses. A `cd` inside a
  `<( … )` that a program takes as an option's value moves nothing of the line. That, and a folder
  `find -name` prunes, counts only where the pattern takes the name as the disk
  holds it: a case only areas.txt writes keeps nothing out.
  A walk that follows symlinks reads what the links below its folders lead to,
  folders and files, and what the links below those folders lead to (`find -L` / `-follow`, `grep -R` / `-S`,
  `rg -L`, `cp -r` / `-L`, `rsync -L` / `-k`, `tar -h`, `zip -r` without `-y`,
  `diff -r`, `ls -LR`, `du -L`, `tree -l`, `eza -R --follow-symlinks`, `fd -L`,
  `cpio -L`; each declares it in its program's table, under every name it goes
  by, such as `gfind`, `gls` and `gdu`), so do `aws s3 cp --recursive` /
  `aws s3 sync` without `--no-follow-symlinks` and `rclone copy -L`, and so does
  Python code that asks for it (`os.walk(followlinks=True)`,
  `Path.walk(follow_symlinks=True)`, `shutil.copytree` without `symlinks=True`).
  A `find` that does not follow links still hands a link's own path to the
  program it runs or pipes to, and one that opens that path reads what it leads
  to (`find <dir> -exec cat {} +`): counted unless the expression passes no link
  (`-type f`, a `-name` the link does not match) or the program only looks at
  the name or keeps the link (`ls`, `rm`, `echo`, `tar`). A folder `find` is sure
  to prune is left out, and the links handed on are looked for nearest first, up
  to 50,000 entries; past that the rest is left, and nothing is refused.
  A walk that writes out names without picking by one (`find` with no name or
  path test that spells a name, `ls -R`, `tree`, `du`, `rg --files`, `rsync`
  given one folder) reads the areas below the folder too, though not the
  conversation records or the closed files under it; one level or totals
  alone (`ls`, `find -maxdepth 1`, `du -s`, `tree -L 1`) reads nothing more,
  and a folder `find -prune` leaves out of such a listing is not read, where
  find is sure to make that prune: `-path` written letter for letter as find
  spells the folder (no trailing `/`, the folder's own case) under a single
  starting point, no `-d` / `-depth`, and no other branch acting before it.
  A command line written as one string inside other code
  (`os.system("cat <path>")`) is a sentence too and is not read. A file of
  code the command hands to a program is read as that code written into the
  command (see *A script in a file* below).

  Python code walks folders itself, so the folders it walks are read the same way:
  the areas whose roots lie under them, and the transcripts under them (below). The
  code is the one the command runs (a script file, `python3 -c`, a heredoc or a
  here-string fed to Python). It walks when it goes down into folders (`os.walk`,
  `os.fwalk`, a path's `walk` or `rglob`, `shutil.copytree`, `shutil.make_archive`,
  a glob with `**` or `recursive=True`), or lists one level (`os.listdir`,
  `os.scandir`, `iterdir`) or globs and then either goes down with it, pointing
  a listing at what a listing gave, or also reads what files hold (`open`,
  `read_text`, `read_bytes`, a copy of a file, a call that opens a document, a
  table or an archive such as `openpyxl.load_workbook`, `pandas.read_*` or
  `zipfile.ZipFile`, or one that starts a program, `subprocess.run`): a listing
  of names alone, one level from folders the code names, reads no
  area. The folders are those the walking calls are pointed at, put together from
  what the code holds (strings, the home folder, `Path(...)`, `os.path.join`,
  `joinpath`, `/`, the default behind an environment variable, and the values its
  names are given; a relative one is read from where the command stands), and those
  among the words the command hands the code (`python3 walk.py a`). A folder the
  code only builds other paths from is not one. A glob that goes down counts the
  folder it starts in; one that does not is matched against the files, as a glob a
  command names is. The folder the code runs in, walked by itself (`.`,
  `Path.cwd()`), counts as any other, but for a script of an agent's own tools:
  a file under `<platform>/agents/<agent>/.tooling/` whose code is what the
  agent's repository holds for it at `HEAD`, or one under `<template>/src/.tooling/`, the
  template those tools come from (its clone at `<platform>/tools/Keel`, or `<platform>/tools/agent-template` before
  the rename, no worktree of it), as its `HEAD` holds it. Such a script looks over where it
  is run: the walk its Python code makes of that folder is not counted, nor are
  the relative names its shell code writes (an absolute or home path it names
  counts). A script changed since, one the repository does not hold, one the
  same command writes to and code written into the command are no such script,
  and a folder the command hands the code counts either way. A script the command writes and then
  runs is read as what it has written, and its relative strings count as those of code written
  into the command do (`cat > r.py <<'PY' … open('projects/a/plan.txt') … PY` and `python3 r.py`); one
  already in a file is not, as said above. Where a
  folder walked cannot be put together (`sys.argv`, `__file__`, what a call
  returns), every folder the code names standing by itself counts too (not in a
  comment or a docstring), and so does every folder a glob of the code matches
  (`for d in Path.home().glob(".claude*/projects/-a"): d.glob("*.jsonl")`). What
  the code still tells in one of three other ways is read besides those: strings
  added with `+` or written into an f-string, a list a comprehension makes, and the
  names a comprehension binds, which are its own there
  (`[os.path.join(home, n) for n in ("a", "b")]`, whatever else the code calls `n`).
  The way to the conversation records is read in pieces too, however it is put
  together (`str.format`, `%`, a name taken from a dict): code that holds the home
  (`expanduser`, `Path.home()`, `HOME`, a string that opens with `~`) and names in its
  strings a `.claude…` folder, `projects` and a `jsonl` ending reads the records under
  each such folder, or under the projects' folders it also names (a sentence and a
  regular expression name none of them). Not
  read: what an installed package walks, and code of another language.

  A glob names the first 64 files it matches; one that matches more, in a command or
  in code, also reads everything under the folders its names match, followed on the
  disk one level after another as long as there are 64 of them or fewer
  (`~/.claude/projects/-a` for `~/.claude*/projects/*a/*.jsonl`), and what the
  symlinks it matches lead to; a program that follows links (below) follows those under
  all of these too. Where its names cannot be followed so (`**`, `..`, a
  `[…]` or another sign of a shell's patterns, more than 20,000 entries or 64
  symlinks on its way), it reads everything under the folder before its first glob
  character (`~`). A pattern globbed from the home folder in code
  (`Path.home().glob("*/a.md")`) is such a glob.
  What a command or its code builds on from a folder a loop or a glob matched is not followed, since
  what the variable holds is the run's: `grep -r x "$d/../.."`, `"$d/link/"` through a link into an
  area, `d / ".."`. It takes a line written to climb out, and what is read so is still judged at every
  way out.

  A session connected to an editor is handed files with no tool call: the lines the
  operator selected, or the path of the file in front, come in with the operator's next
  message, and so does what an `@<absolute path>` in a message names. Before it judges a
  call, the guard reads what the conversation's record has gained since the session's
  last call, and marks the session as a `Read` of each such file does: the
  `selected_lines_in_ide` and `opened_file_in_ide` attachments of a terminal (`--ide`,
  `/ide`), the `file` and `directory` attachments an `@<absolute path>` makes (the same
  rows when another session's message carries it), and the blocks the editor's chat
  panel puts in a message, `<ide_selection>` and `<ide_opened_file>`, where a block opens
  with the tag and names an absolute path (a tag quoted further into a message is text,
  and so is an `@` the record shows no attachment for). A record that cannot be read
  marks nothing. Of the editor's own tools, `mcp__ide__getDiagnostics` is judged
  as a `Read` of the file its `uri` names and is refused without one (the editor would
  answer for every file it has), and `mcp__ide__executeCode` is always refused: the
  guard cannot tell what the code reads or sends.

  A command that only checks the paths it names marks nothing either: `test`,
  `[ … ]`, `stat`, `realpath`, `readlink` or `ls -d` run on its own, every
  argument literal (no second command, pipe, redirect, substitution, glob or
  variable other than `$HOME`). Nor does an `mv` run on its own, of literal
  paths and with no option but `-f`, `-n`, `-i` and `-v`, that opens nothing and
  only moves within the same areas: every source and where it lands, and each
  area's folder carried along, are in the very same areas and none is a link
  (the folder it runs in still counts). Anything else is taken to read what it
  names.
  Marks are kept per session under `~/.cache/area-guard/`, so they outlive the
  agent compacting its context; they are only ever added, also by calls that run
  at the same time, and a read that passed while the guard could not judge
  (*A guard that cannot judge*) is counted before the session's next call.
  Beside the marks lie files the checks keep for each conversation. `bootstrap-machine.sh`, after a new version
  is in place, removes two kinds of them once they were not written for 14 days: how far the editor's lines of
  the record were read (`.ide`; read from the start again) and the session's work folder (`.work`; written again
  by its next call). The marks stay however old, and so do the files without which a returning conversation would
  be judged more loosely: when its calls ran and where they looked (`.calls`, `.seen`), since when a look is
  due (`.hand`, `.area`, `.handed`) and which blocks of an order are spent (`.orders`). A sweep that fails says
  so and stops nothing.
- A marked session may write a file inside a git repository, commit there,
  push or send through `gh`, when the place is one it may carry its marks to
  (a folder no repository holds is judged by a wider line, below):
  - **a place in no area passes** — the guard stops what it knows leaves an
    area, not what is unlisted — unless the repository publishes outside every
    area: a public repository, or one `destinations.txt` declares outside
    (`repo:my-account/* outside`: a personal account, private or not, since
    its owner may publish it tomorrow);
  - a place in areas passes when it is inside every mark and in no other area
    but one around a mark. A session that read the client writes the client's
    repository (the company around it does not count against it) but not the
    company's; one that read only the company writes neither a client's
    repository nor a personal one;
  - **a repository with no remote, in an area whose `_carries` line names
    other areas, is written and committed to by a session that read them** —
    the line says the repository may hold their text, and with no remote it
    sends that nowhere. Only the areas the line names: a mark it does not name
    still refuses. A push from there, a `gh` call or a message is judged as
    above, and once the repository has a remote it holds nothing of the others.
  What a command removes (`rm`, `unlink`, `rmdir`, `shred`, the source of a
  `mv`) carries no text, in a repository or out of one: it passes where every
  area holding the place is one of the marks, an area around one, or an area
  inside an innermost mark (one no other mark lies inside). A session that read
  a client and its company removes a build in the company's repository; one
  that read only the company removes one in a client's; neither removes in
  another client's area or the personal one, nor in a repository in no area
  that publishes outside every area (a public one), as with a write there.
  The shell's writes are the paths a command names as written (a `>` / `>>`
  redirection, `tee`, `touch`, `truncate`, the destination of `cp` / `mv` /
  `install` / `ln`, `sed -i`, the file a `sed` script writes with `w` / `W` or a `print` / `printf` of `awk` with a
  `>` / `>>` outside every `( )` and a string, the file or folder `mktemp` makes where its template, `-p`, `--tmpdir`
  or `TMPDIR` says (`-u` makes none), `dd of=`, the archive `tar` makes, adds to or changes (`-c`, `-r`, `-u`, `-A`,
  `--delete`, with or without a dash: `cf`, `czf`; its `-f` / `--file`) and the one `zip` names first (every call of
  it but `-sf`, and `-T` on an archive named alone with no option that writes it: `-f`, `-u`, `-z`, `-@`, `--out` and
  any option the table does not list beside the test make it a write; options run together are read letter by
  letter, so that the value in `zip -rP word a.zip` is no archive; the log `-lf` names and the folder `-b` builds
  the archive in are written too, and the command of `-TT` is read as one), the folder `tar -x` and `unzip` open an archive into (`tar -t` reads, and so does `unzip`
  with an option that only lists, tests or prints: `-l`, `-v`, `-t`, `-p`, `-c`, `-z`, `-Z` with its `-Z1` and `-Z2`;
  a letter in the value of `-d` or `-P` written in the same word is no such option), and so for the other programs the
  program table gives an `archive` row (`cpio -i`, `-o` and `-p`, `pax -r`, `-w` and `-rw`, `7z`, `unrar`, `unar`, `jar`,
  `xar`, `aa`, `ar`, `cabextract`, `pkgutil`, `hdiutil`) and each file `gzip`, `xz`, `zstd` and their kin write beside;
  an archive opened to the names its members hold (`7z -spf`, `tar -P`, `cpio --insecure`) is refused to a session that
  has read inside an area. Not read: a program the table does not know passes before the run as before, and a
  destination the line does not spell (`"$(cat dest)"`) is not found by the look after the call either), the file an option names as output: `--output`,
  `--output-file`, `--log-file` and the like for any program, and the short ones of a
  program that means so, `curl -o`, `wget -O`, `sort -o`, a compiler's `-o`; the file a
  download is named after its URL in, the folder the command stands in or `--output-dir` /
  `-P`: `curl -O`, `wget` with no `-O`, and that folder itself where the server names it,
  `curl -J`, `wget --content-disposition`, a recursive fetch), whatever
  stands before the command:
  a variable, and every program that runs the next words, read past its options
  as a send is (`sudo -u USER`, `timeout 5`, `nice -n 10`, `ionice`, `stdbuf`,
  `heavy-run --label L --`, also as `python3 heavy_run.py`, `script <file>`, `xargs`, …). A command line handed on (`eval`, `trap`, `env -S`, `script -c`, `watch`, the
  command after `find -exec` or `fd -x`) is read as one standing alone, and the words an
  `echo` or a `printf` pipes into `xargs` are words of the command it runs, as are those of the lines it reads out of
  a `{ }` or `( )` group or a loop that prints them, and from a here-string or a heredoc. What another program prints
  into it (`cat`, `ls`, `find`) is not read, nor what an `if` or a `case` piped on prints.
  So is a line git hands to a shell by words of its call, in the folder `-C` names: the one of `rebase -x`,
  `difftool -x`, `filter-branch`'s filters, `bisect run`, `submodule foreach`, `--upload-pack` (a clone's `-u`),
  `--receive-pack`, `archive --exec`, `grep -O`, and of the settings and variables that name a program
  (`-c core.editor=…`, `-c alias.x=!…`, `GIT_SEQUENCE_EDITOR=…`). A `-c` alias that names a subcommand is read as that subcommand.
  A setting that names a program is read the same however it is written, since git runs it at a later step: by
  `git config` (either form, into any file), `--config-env`, the `GIT_CONFIG_KEY_n` pairs, the text `echo`,
  `printf` or a heredoc puts into a git config file, and a Write or an Edit of one. Not read: a key that names a
  program by its path alone (`mergetool.<tool>.path`) and a file another program writes (`sed -i`, a copy). A key
  held in a variable whose value the line says is read as that key; one the line does not say is not.
  So is a command line code of another language hands to a shell: the ones
  Python's calls that run a command run (`os.system("…")`, `shell=True`,
  `["sh", "-c", "…"]`), and every whole string of Node, Ruby, Perl, PHP or
  AppleScript code that calls a shell (`execSync`, `system`, backticks,
  `do shell script`).
  So is a program of `awk`, `gawk`, `mawk` or `nawk`, written in the line or in a
  `-f` file, that has `system` or a pipe outside its strings, comments and
  regular expressions (`agent-hooks/claude-code/programs/awk.toml`), and what it
  hands over is judged for switching the guards off as a typed command is. A
  program of `awk` that starts nothing is judged by its words. A value `-v` hands
  a program that starts one is judged as a command too.
  For switching the guards off, each string of more than one word in Node, Ruby,
  Perl or AppleScript code that calls a shell is likewise judged as a typed command
  (a value filled into it standing as not told), in code a shell's `-c` string
  starts as well. Not read for that: a command the code puts together of pieces,
  Perl's `qx{…}`, a file removed by the language's own function
  (`unlink glob(…)`), and the command a `sed` script of GNU runs with `e`.
  A relative name is a file of the folder the
  command stands in when it reaches that word: `cd`, `pushd` / `popd` move it
  and a `( … )` subshell gives the place back, so `cd /a && echo x > out`
  writes `/a/out`. A variable the command line set to a literal before
  (`D=/a/b; echo x > $D/out`) is written out, and so are its braces
  (`{orders,x}.txt` is both names). Where neither can be read
  (`cd $X`, a value that comes from a substitution), the name is judged as it
  was written, from where the command stood. A session that read an area is also
  refused a write or removal typed on the line whose folder is not told so, where
  it may be a folder the session may not write: what the line or a file it
  sources sets the name it begins with from spells one, the call already stands
  in one, or nothing sets that name (it is empty, so the path starts at the
  root). A value the line
  no longer holds (`read`, a loop, a function's `local`, a sourced file) is not
  written out for this. A shell's `-c` string, and a heredoc fed to a
  shell (straight, or through a `( )` or `{ }` group or `tee`; what the shell fills in standing as written), is
  read as a command line of its own. Python code written into the
  command (`python3 -c`, a heredoc or a here-string fed to it, or what an `echo` or a `printf` writes into the
  standard input of an interpreter that takes its code there, through a pipe, a group, `tee`, a `cat` of no file
  or `<( )`) is read as a
  syntax tree, and counts only the parts that reach a call that writes (an
  `open` in a writing mode, `Path.write_text` and the other methods of a path
  that write it, the destination of a rename) or a call the guard does not
  know (`shutil.copy`, a library's `save`), following a name
  back to the values it was given (a path Python takes away that it makes of another, by `.parent`, `dirname`,
  `with_name`, a cut or a replacement of its text, is read as the path it makes): a path handed to `os.path.relpath`, a
  string's or a set's methods (`isdigit`, `isdisjoint`, `union`), `print` or an `open` that reads is text. In the code
  the command runs, a constant taken from a local module (`from m import P`, `m.P` after `import m`) is also read as
  the one string or path the top of that module gives it. The program
  table (`agent-hooks/claude-code/programs/python/`) narrows what else counts: `zipfile.ZipFile`,
  `tarfile.open` and `wave.open` are read as `open` is, by their mode (handed `*args`
  or `**kwargs`, they count as writing); a call it marks as only reading
  (`pandas.read_*`, `openpyxl.load_workbook`, `PIL.Image.open`, `numpy.load`
  without `mmap_mode` or `allow_pickle`, `io.TextIOWrapper`; not `read_pickle`,
  `read_hdf`, `read_sql*`, `read_gbq` or `read_xml` with a `stylesheet`, which may run code or
  write) names no file it writes, and neither does
  the name an archive is asked for one of its members by (`getinfo`, `getmember`,
  `extractfile`), while what is saved back (`wb.save(p)`) is written. An archive
  opened into a folder (`extractall`, `extract`, `shutil.unpack_archive`) writes
  that folder, and the current one when it is handed none or one the code does not
  spell. A call that runs a
  command (`subprocess.run`, `os.system`) counts what it is handed, as a program
  the guard does not know may write any path it is given, but for the program
  itself (the first word of a list) and the variables it sets (`env=`); its
  command line is also read as one typed into Bash. A list that only reads names
  no file: a `git config` that reads, and, in a plain script, what `subprocess`
  runs from a list written out (or given to a name used nowhere else), with no
  option but the ones that capture, check, feed or time it and its `cwd=`. A
  plain script imports only a few standard modules, looks nothing up by a
  string, writes to no attribute, leaves its environment as it found it and
  runs where no file stands under a standard module's name, in a command that
  moves to no other folder but by a `cd` to a written path at its head.
  Such a list names no file when it runs a program no word of which writes
  (`cat`, `head`, `tail`, `ls`, `du`, `wc`, `grep`, `cmp`, `comm`, `nl`, `od`, `hexdump`, `md5`, `md5sum`,
  `shasum`, `sha256sum`, `otool`, `readlink`, `realpath`, `stat`), a git subcommand that writes none
  (`rev-parse`, `rev-list`, `cat-file`, `ls-files`, `ls-tree`, `merge-base`,
  `for-each-ref`, `show-ref`) and `diff`, `log`, `show` or `status` with every
  word written out and no `--output`. So does such a list that runs a shell on code handed words,
  when the code is nothing but such commands joined by `;`, `&&`, `||`, `|` and line ends, with no
  redirect, substitution or variable but `$1` and `$@` (`["bash", "-c", 'cat "$1"', "_", path]`).
  What the command gave back
  (`.stdout`, `.returncode`) is a value and names no file. A name the code
  rebinds (loops over, takes as a parameter, binds twice) is a call the guard
  does not know, whatever it is spelled; a name one plain assignment alone
  binds is read as what it is given (`esc = html.escape` is `html.escape`,
  `print = shutil.copy` is `shutil.copy`). A
  name is followed through the real modules it passes and read as the module
  it lands on names it (`glob.os.system` is `os.system`, `os.path.join` is
  `posixpath.join`). A function is known by its name in a list of the standard
  library's pure functions, not by its module: `uuid`, `typing` and `operator`
  also hold functions that run a command, evaluate a string or take an
  attribute by its name.
  Data is what a value holds, not what it runs, so handing it on writes nothing: a part of a
  path, a match or a date (`.name`, `.year`), a field of a stat result (any `st_…`,
  `os.stat(p).st_uid`), a module's value and what it holds (`sys.version_info.major`), and the
  name of a type or a function (`type(x).__name__`). So are the name, sizes and time of a zip's entry
  (`.filename`, `.file_size`, `.compress_size`, `.date_time` of a name every binding of which gives it entries:
  `for i in z.infolist()`, `i = z.getinfo(n)`). The `.open` of a name is a zip's, which takes a member's name and
  then its mode, where every value the name may hold is a zip made in the code, also as a parameter of a function
  that is only called, with that argument shown by every call. `map` or `filter` of a function that is one `return`
  of calls that only read, run on values shown to be data (what an archive lists, texts and numbers written out,
  `range`, `os.listdir`, `glob`, `.splitlines()` and the like; on other than what an archive lists, only where its
  body names nothing of the code that it could call, spreads no arguments and no parameter has a default), writes
  nothing, and nor does reading XML out of a text (`xml.etree.ElementTree.fromstring`, `XML`, `fromstringlist`,
  `xml.dom.minidom.parseString`) with no parser handed to it. Python that does not parse, that hands on other than by calling it a
  function the guard does not know, or a method of a value that is neither
  pure nor data (`key=shutil.copy`, `starmap(shutil.copy, …)`,
  `key=p.write_text`), and every other interpreter's code (`node -e`, `deno eval`, `ruby -e`,
  or a heredoc fed to it), counts every path it names, since code that reads a file cannot be
  told apart from code that writes it. What an `osascript` has a shell do (`do shell script`)
  is also read as a command line, for what it reads. An attribute of a value that is only compared
  (`parts.scheme in ("http", "https")`) or asked whether it is true (the test of an `if`, a `while`
  or an `x if y else z`, a `not`), written into an f-string, used as a
  subscript, put in a sum with a number written there (`entry.flag_bits & 0x800`; what
  `*` gives may be a list repeated, so it is followed on) or handed by position to `print`, `str`, `repr`, `int`, `float`,
  `len`, `bool` or `format` (where the code gives none of these names a value of
  its own, takes no `import *` and names no `globals`, `vars`, `locals`, `eval` or `exec`) goes no further, so it is not handed on. What is taken out of it, by
  a subscript, a loop's name or a method call on it, and what an `and` or an `or` may give of it, has to end the same way:
  one that reaches a call, a name, a result or a list or tuple is handed on, and
  so is a method that writes, wherever it stands. A path put together of
  names and strings that the code settles (`ROOT / "config/x"` where `ROOT` is
  given once, by a plain assignment, and so is every name it is made of) is that
  one path: what it goes through on the way (`ROOT`) is not counted as written,
  removed or linked. With a name given twice, a parameter, a loop's name, a
  choice between two values (`a if b else c`, `a or b`) or a value the program
  takes in, each piece counts on its own. A logger one plain assignment alone
  takes from `logging.getLogger` writes no file it is handed a name of, while the
  code does nothing else with `logging` or with a logger than call its methods
  (`basicConfig` without a handler or a stream, and the levels, aside): a handler
  or a filter of the code's own, a method put on a logger or a `getLogger` put in
  the place of the real one leaves every word of those calls counted. A string,
  or a tuple of strings, written out as what `startswith` or `endswith` asks a
  value about is no part of what is written, removed or linked (the same string
  given to a name or joined onto a path still is). Making a class the code
  defines once, with no parent, is no write of what it is handed while every call
  in its methods only reads, its methods keep what they are handed only in
  `self`, in names of their own and in lists and the like made there (not in a
  list of the module, the class or the caller, and with no `global`), its body
  holds nothing but methods and written-out values, and no function or lambda of the code that writes is handed on. Either way a path is an absolute or home path that stands by
  itself, as above, and a whole string that reads as a relative path (one word
  that holds a `/`, ends in an extension, or names something in the command's
  folder). A word quoted inside a longer string (`` "see `notes.md`" ``) is
  that string's text, and a media type (`application/json`, a header's value)
  is a path only where a folder of its first name is there to hold a file. A heredoc fed to anything else is text, not
  commands, unless the line runs what it holds (`heredoc_runs.py`), and then it is read once more as the lines of a shell: what
  the program prints goes, through any commands, groups and functions, into one that runs its input
  (`cat <<E | grep -v x | bash`, `> >(bash)`, `| at now`, `| xargs sh -c`) or is handed to `eval`; it is kept in a
  variable and the line runs a word it does not spell (`v=$(cat <<E …); eval "$v"`, `read -r cmd <<E …; $cmd`); or it
  is written to a file a later command of the line runs (`make`, `npm run`, `crontab x`, `at -f x`,
  `tmux source-file x`, `ssh host < x`, a git hook), whatever the file is named.
  Where its delimiter is unquoted and it holds a command substitution, a body that a `cat` writes into a `.md` or
  `.txt` file, on a line where nothing may run it, is text but for what each substitution runs; any other such body
  is read as lines of code. A path glued onto the
  home folder (`Path.home() / "a"`, `os.path.join(os.path.expanduser("~"), "a")`,
  `os.environ["HOME"] + "/a"`, `path.join(os.homedir(), "a")`) is a path under
  it, as far as its pieces are plain strings: `Path.home() / "a" / f"{x}.json"`
  names the folder `~/a`. A file of code the command hands to a program is read
  as that code written into the command (see *A script in a file* below). Destinations are judged
  exactly as the push-time scan judges them (`corpus-scan.py --where`). A marked
  session writes a folder that no repository holds when the folder is in the
  areas of its marks and the areas around them (one that read the client writes
  the company's plain folders too: the text stays on this machine, and a commit
  or a send from there is scanned when it leaves), in no area, or in `_exempt`,
  and never in the folder of another area. In areas, the one the folder lies in
  most closely must also be, for each innermost mark (a mark no other mark lies
  inside; of two that each hold a root of the other, the one whose shallowest
  root is deeper, and both at one depth), that very area or one around it. So a session that read two clients
  writes into neither client's folder, only into what is around both. Here an
  area is around a mark when it holds every root of the mark that lies inside
  some other area; a root in no other area does not count. An area that holds
  only one folder made for a client, somewhere inside the company, is therefore
  not around that client: a session that read the client writes that folder
  and not the rest of the area. Two declarations keep a folder writable that
  this last condition would close, and open none that was closed without it: a
  `_carries` line of the folder's area naming every mark that does not meet the
  condition, and a `file:` line of `destinations.txt` ending with `copies` that
  holds the file, since what is written there is compared with the documents of
  other areas. An `_exempt`
  repository commits and pushes wherever it sends. A commit there is
  compared with no area, `guard.scope corpus` or not (`corpus-scan.py
  --checked` prints `_exempt`), and so is a push to a private remote whose
  clone is that repository and no line of `destinations.txt` places: it lands
  where the clone lives (see `corpus-scan.py`'s table of destinations). A push to a
  remote a line places (`repo:<owner>/<name> outside`) is compared at that
  remote once `guard.scope corpus` lets the hook run. To have every commit
  compared as well, keep the repository out of `_exempt`.
- On every machine, areas or not, a `Bash` command that runs the client's `tabs` under another value of
  `PWA_SID`, `PWA_PARENT_SID` or `AGENT_CHILD` than the session has, or with one taken away, is refused: by these
  `tabs` knows which tab calls, so the call would act as another tab. Reading them, giving them the values the session
  has, and changing them for a command that runs no `tabs` (a test run) pass. `tabs` is known by its name, by a link
  to it and as the `tabs.py` a Python, `uv run` or a shell is handed; a copy under another name, a link made on the same
  line, and a name or a value the line builds out of what only the run tells are not known.
- On every machine, areas or not, a `Bash` command that switches the guards off
  or around is refused: `--no-verify`, `git commit -n`, the skip variables (set by a command, in front of a program,
  in `env` or `export`, in the code of a shell, or made without writing its value: `printf -v`, `read`, `mapfile`, `for`,
  `export NAME`, `declare -x NAME`, a name a variable completes (`"GUARD_$X=1"`), the text `xargs` hands to `env` or a
  shell, a text that spells a send after the setting (`alias p='GUARD_X=1 git push'`, `ssh host '…'`, `eval "$(echo …)"`,
  a pipe into a shell), code that puts it in its own environment (`os.environ[…]`, `process.env.X`, `$ENV{X}`), code
  a command hands the variable to (`GUARD_X=1 python3 push.py`, `env GUARD_X=1 bash push.sh`: a send the code runs is read with
  the variable in front of it, and code of another language that spells a send is refused; `make push GUARD_X=1` hands
  it to the recipes of the makefile `make` reads (under `-C`, bundled as `-kC` too, those of two folders: the one it
  leads to, spelled from where the call stands as `$(pwd)/sub` too, and the one the call is made from), which are read
  the same way, with those of the files it `include`s,
  and once more with each variable given a literal value there, by the call or in front of it (`GIT = git`, `make
  GIT=git`, `GIT=git make`; with `make -e` that one stands over the makefile's) put in, and with the variables the
  makefile `export`s (`PATH` aside) set ahead of them; `$(MAKE)` is `make`, what `define` holds is put where a recipe
  names it, and a value `$(shell …)` or a function makes is not read, but for one that only looks a program up,
  `$(shell command -v git)`); not
  spelled in a sentence a command only carries: a commit message, a pull request's text, an `echo`; where the
  variable stands only in the text of a file that `cat` or `tee` writes on the line, this refusal, and the one of a git
  that changes the guard's clone, say to write the file in one call and run git in another). The variables that move
  where the guards read their settings and word lists (`AGENT_PLATFORM_ROOT`, `ANON_TRUTH_PATH`) are skips of a send
  too, where the line gives one another place than the one the hook reads, or takes it away (`unset`, `env -u`); a
  value that says the place read now passes, and so does a line that sends nothing and makes no commit (`git merge`,
  `cherry-pick`, `rebase`, `am`, `revert`, `pull` make them), or whose git all stays in repositories it makes in
  folders of `mktemp -d` (a test with a platform of its own) but for what leaves nothing in history and sends nothing
  (a git that only reads, `add`, `worktree`, `stash`; a commit also stays where it runs in a folder of `mktemp -d`
  whose repository the line is not seen to make, as one a loop runs `git init` in, unless the line makes a link with
  `ln`, writes a `gitdir:`, copies or moves a folder in from outside them (`cp -r`, `mv`, `rsync`, `ditto`) or adds
  a work tree of a repository that was there),
  `git -c core.hooksPath=…`, a variable that swaps the git or the program it connects with
  (`PATH`, `GIT_SSH_COMMAND`, `GIT_SSH`, `GIT_SSH_VARIANT`, `GIT_EXEC_PATH`, `GIT_PROXY_COMMAND`, `GIT_SSL_NO_VERIFY`,
  `GIT_SSL_CAINFO`, `GIT_SSL_CAPATH`, and every `*_PROXY` and `*_proxy`) given to a `git push`, `fetch`, `pull`, `ls-remote`,
  `clone`, `remote update`, `submodule update` or `submodule sync` (in front of it, in `env`, or set before it by `export`,
  `declare`, `printf -v`, `read` and the others above; one in front of another command, `PATH=x make; git push`, is that
  command's; one in front of a function of the line, or set before its call, is given to what the function runs; taking
  one away with `unset`, `env -u` or `env -i` passes; `GIT_SSH_COMMAND` and the `core.sshCommand` of
  `git -c` or of the repository pass where a line of `routes.txt` (`<glob of hosts> <the whole ssh command>`, the
  machine's, or an area's own for the hosts its `destinations.txt` places inside it) spells that very command, as the shell
  cut it into words, for each host the call goes to, read as a push is read: the address of the remote, its `pushurl`,
  `url.*.insteadOf` resolved, and each host as the address writes it (an ssh alias stays its name, as
  areas.txt and destinations.txt name a host); the refusal names the file, and the area's owner tab writes the
  line), and the same call with `git -c` giving
  `core.gitProxy`, a `http.*proxy*`, `http.sslVerify`, `http.sslCAInfo`, `http.sslCAPath` or a `url.*`,
  writing the files git and ssh read their settings from (the operator's global git config files, the one in the home
  folder and the one in its config folder, whether or not `XDG_CONFIG_HOME` names it, and the machine's `/etc/gitconfig`,
  Homebrew's and the command line tools': by `Write`,
  `Edit`, a redirect, `git config --global`, `--system` or `--file`) with a key of `url.*`, `remote.*`, `include*`,
  `credential.*`, `core.sshCommand`, `core.gitProxy`, `http.*proxy*`, `http.sslVerify`, `http.sslCAInfo` or `http.sslCAPath`
  that the file did not hold (a repository's own settings, `git config` with no scope, `--local`, or its `.git/config`
  written by `Write`, `Edit`, a redirect or a file put there: only the keys the guard does not read back when it judges
  the send, `core.gitProxy` and `http.*proxy*`; a remote's address, `url.*.insteadOf` and `core.sshCommand` are read back
  from the repository, and pass) (any other key, a read and taking a key away pass), a file put in the place of one of them
  by `cp`, `mv`, `ln`, `install`, `rsync`, `ditto`, `dd of=` or `tee`, whatever it holds (a copy taken from one passes),
  and so is one a redirect carries there from anywhere but the words and heredocs of the command (`cat file >`, a pipe
  into `cat`, `sed … >`),
  code the command runs that writes one of them (`code_settings_change`): a setting of those keys spelled in any string of
  the code, and for the operator's and the machine's files a text the code does not spell out (copied, moved or linked
  from another file, read from one, taken in from an argument, the environment or standard input, or a `replace` of what
  the file held by texts that name no key); a harmless setting spelled in the code passes, and so does the home of a
  `HOME` the line or the code moves, and
  any write of ssh's own config file in the operator's `.ssh` folder; and a line that writes one of git's settings
  files, whatever it writes and however (a redirect, a heredoc, `sed -i`, Python), or has `git config` set
  `include.path`, `includeIf.*.path`, `url.*.insteadOf` or `pushInsteadOf`, and then commits or pushes from a repository
  that reads it, as the guard reads the settings before the line runs (`settings_then_send.py`; a line that sends first,
  a repository in a new folder of `mktemp -d` and another repository's settings pass). Not seen there: a file the
  settings already include, written ahead of the send; a bare repository's `config`; and a write a program makes
  without the line or its scripts naming the file. A push after the same line changed where it goes (`git remote add`
  or `set-url`, `git config remote.*.url`, `pushurl`, `pushDefault`, `branch.*.remote`) is judged there as well as
  where it went before (`rewritten_remotes.py`); an address the line does not spell is refused as one only known as it
  runs. After the line takes an address away or renames a remote (`--unset`, `set-url --delete`, `remote remove`,
  `remote rename`), a later push is judged at every address the repository held. A commit, push or
  `gh` call given a git dir (`GIT_DIR`, `--git-dir`, `GIT_COMMON_DIR`), as its own word, set earlier on the line,
  exported, or handed to a `-c` string or a script, is judged in that repository as well as in the folder the words
  lead to; one told a work tree alone is judged in the repository found from where it runs as well. An exported one
  whose value the line does not show leaves the send unread. A `for` whose list holds an option, a setting or a path
  is also judged with each word written into its body (`for f in --no-verify; do git commit $f`), for a refusal alone,
  and a script that keeps its own folder in a name it sets again (a loop, `read`) is read as it spells it too.
  Not read: a variable's name the command does not
  spell (`eval`, `export "$n"=…`), code of a language other than Python, a shell and `make` that is given a swapping variable
  from outside, and the files `Include` brings into ssh's config; a variable set inside a subshell counts for the push after it, setting `core.hooksPath` / `guard.scope` /
  `guard.exemptPrefix`, widening the trust in a repository's own hooks
  (`guard.localHooks` / `guard.hookOwners`, set or given to one call with `git -c`), clearing the marks, creating the off switch, removing
  the installed hooks, or sending from a repository the git hooks do not reach (a `git commit`, `git push` or `gh` call that
  `docker run`, `docker exec`, `docker compose run` or `podman` runs in a container is one, with or without a variable; a
  `run` of an image whose name ends in `git` or `gh` (`alpine/git push`) is read with that program as its entrypoint). No yes of the
  operator's opens one (see *A change an agent does not make* below). Setting `core.hooksPath` /
  `guard.scope` / `guard.exemptPrefix`, a skip, a git skip in code, sending from a repository the
  hooks do not reach and clearing the marks are the operator's own to do by hand; creating the off
  switch, removing the installed hooks and widening the trust in a repository's own hooks are the
  guard's tab's. One of these passes: a git config of the command's own (`GIT_CONFIG_GLOBAL`,
  `GIT_CONFIG_SYSTEM`, `GIT_CONFIG_NOSYSTEM`; the other `GIT_CONFIG_…` variables stay refused),
  as a test sets one to keep the machine's hooks out of its throwaway repository, where every git
  of the command, or of the shell script it runs, stays in what it makes in a new folder
  (`mktemp -d`):
  - each call runs in a repository the command made there with `git init`, `git clone` or
    `git worktree add` (a new folder it makes none in is not enough: git goes up from it), and so
    do `-C`, `--git-dir`, `--work-tree`, `GIT_DIR` and `GIT_WORK_TREE`. In a shell script the command
    runs after it made one, a subcommand that sends nothing and works in its own repository (`tag`,
    `cat-file`, `log`, …) also counts as staying when it runs at the top of that repository; a folder
    inside it may by then be a link or a repository that leads out. What such a script, or one it runs
    in turn, brings from a file into that repository's config or into the config of the command's own
    is read as below;
  - every address (what a clone is taken from, where a push, fetch, pull or `ls-remote` goes, the
    URL given to `git remote add` / `set-url`) is a path in a new folder, and a remote called by
    its name is one the command set;
  - the config file named is `/dev/null` or lies in a new folder, and the command neither sets
    (`git config`, `git -c`) any key but those of `user`, `commit`, `tag`, `advice`, `gc` and
    `protocol` and `init.defaultBranch` (not `init.templateDir`, which brings in hooks) nor writes `insteadOf`, `pushurl` or a `[url]`, `[include]` or `[remote]`
    section;
  - where the command pushes, what it brings from a file into that config, or into the config of a repository it
    makes, with `cp`, `mv`, `ln`, `install`, `rsync` or `cat >` (in a `bash -c` or a script it hands on too), is read
    as the hook judges and holds none of those words; a file that is not there to read, and another program that
    names the config or writes into it, count as going outside (`brought_settings.py`), and the refusal says which;
  - it sends nothing through `gh`, and nothing sets a name that holds a new folder or one of git's
    variables of places: no loop or builtin (`for`, `read`, `printf -v`), no arithmetic (`(( T = … ))`,
    `$(( T += … ))`, `let T=…`), no reference to it (`declare -n r=T`, `typeset -n`, `local -n`; one to a
    name that is spelled, or not given, counts too), and no setter (`declare`, `export`, `local`, `readonly`,
    `typeset`, `read`, `mapfile`, `readarray`, `getopts`, `printf -v`) whose name word a substitution or a
    variable spells, nor an `eval` of text that is spelled so, as no text of the command says which name
    these set. A `for each in …` in the body of a heredoc fed to Python or another language sets no name of
    the shell (the config text of such a heredoc is still read, as above); a file's text written by `cat` or
    `tee` does, as the command may read it in (`. file`). When the command also takes text into the shell as
    words (`eval`, `source`, `.`), the whole command is read, and a name assigned in such a body
    (`WORK=/elsewhere`) is refused, as that body may have made the text.

  A subcommand or an option the guard does not know for this (`git submodule`, `--receive-pack`,
  `"$@"` in a function that wraps git) counts as going outside. The refusal names the first thing
  that did (`new_repositories.py`). Not seen: the git that a program other than a shell runs, or a
  script the guard cannot read, what a program puts into a new folder without the command naming the config, and what a
  config file the command writes itself runs (`core.fsmonitor`, `filter.*`, `diff.external`): its
  text is read for the words above alone.
  Clearing the marks, creating the off switch and removing the hooks are read one command at a
  time, a command line handed on (`eval`, a shell's `-c` string, a heredoc fed to a shell) as
  commands of its own; the text of a heredoc fed to anything else is none. A line held by the
  spelling of the marks alone whose heredoc of Python writes a `.py` file is told to write that
  file with the editor tool (Edit / Write) instead.
  The three are also held by where a command's paths lead, not only by how it spells them: a
  link to the folder of marks, to the switch or to the folder of the installed hooks, and a name
  relative to the folder the command stands in (its working folder, a `cd`, `env -C`), written,
  copied over or removed, count as the full path does. A name that goes through a link the line
  made before it (`ln -s <target> zz && echo x >> zz`; `ln`, `cp -s`, `cp -l`, and `mv` of a link, which leads on
  where it led; not a link copied with `cp -P` or one inside a folder that is moved) is judged also as
  where the link leads, for what is written or removed and for the words a file of code is handed,
  here as for the areas (`line_links.py`); what is done to the link itself (`rm zz`, `mv zz yy`)
  is not. A link that Python code makes, and a `git` pointed through a link (`git -C zz …`), are
  not followed. A `${name:=word}` expansion gives its name that word beside what it holds, for the commands after it;
  the word the expansion itself stands in (`cp x "${d:=…}"`) is not read with it. An element of an array taken by a
  number the line does not spell (`"${p[$n]}"`, `"${p[@]}"`) is read as each of its elements; one added by `+=`, or
  taken with a default (`${p[$n]:-x}`), is not. Nor is a value `printf -v` takes from
  a name another `printf -v` wrote. The marks are held in the files of code the line runs too (a file
  of Python that removes or writes one; reading or naming one passes), but for the guard's own deployed programs.
  `rsync --delete` into a folder and `git clean` of one (its paths, else the folder it stands in or `-C` leads to,
  with `-f`, `-i` or `-c clean.requireForce=false`) take files the line does not name, so a folder above the marks is
  refused as the folder of marks is. A dry run takes none, a variable the line surely holds is written out, and one
  whose value is not known names no folder.
  A change of mode, flags or owner (`chmod`, `chflags`, `chown`, `chgrp`, typed, run by `find -exec`, `fd -x` or
  `xargs`, or written in a shell script the line runs) is refused on what the agent may not write, on the
  installed hooks, the marks and the word tables, and, with `-R`, on a folder that holds one of these, a deployed
  clone or the settings: a hook that may not run is as one removed. Elsewhere it passes, and so does the one the
  guard's own deployment makes.
  A command line that Python code runs (code written into the command or handed to it in a
  file: `subprocess`, `os.system`, `os.exec*`, `os.spawn*`, with the variables an `env=` mapping
  sets) is held to the same. A copy or a move into a folder spelled by dots alone
  (`shutil.copytree("lib", ".")`, `Path(a).rename("..")`), or by a bare name that is not there yet (`"sub"`), writes
  that folder. There the interpreter the code runs under (`sys.executable`,
  `shutil.which("python3")`) at the head of a command is `python3`, so the file it starts is read
  and what that file writes is judged. A file started with a Python is also read where the code
  spells its path from what it holds (`str(P)`, `P / "x.py"`, `os.path.join`, `__file__`, an
  f-string, `cwd=`); one only the run tells (an argument, a variable of the environment, a walk) is
  not. Such a file is not followed where it is one already being read there (a script that starts
  itself) or names the entry guard. The code of a shell handed words (`["bash", "-c", code,
  name, word, …]`, each word spelled there) is read with the words in place of `$1` and `$@`.
  So is a call that runs a command (or one made by name: `exec`,
  `getattr`, `__import__`) whose arguments hold git and a skip however the code builds them (`" ".join`,
  `+`, an f-string, a `*name` in a list, a name given such strings), every command the reading of sends finds
  (a helper called twice among them), and git run while the code sets a skip variable for
  the whole program (`os.environ[…]`, `os.putenv`). A command run through a value is one too, for both
  readings (`agent-hooks/claude-code/calls/run_values.py`): a runner handed to a call (`map`, `submit`, a thread, a helper),
  built into a `partial`, kept in a dict, a name or an attribute, or got by `getattr`; the words a method
  is handed or keeps in `self` are read with it. Words the code does not write out refuse nothing there. Another language's code is not read for the
  commands it runs (but `awk`'s, above): code that names git together with `--no-verify`, `core.hooksPath`,
  `GIT_CONFIG_…` or `HUSKY` is held as it stands, and so is code that names git together with another guard
  key (`guard.scope`, …) anywhere but in a `git config` that only reads it, written as one string
  (`git config --get guard.scope`; not as a list of words).
  Writing `guard.scope corpus` into the own config of a repository inside an agent's own folder
  passes: it is what the hooks read there anyway (`git config guard.scope corpus` in that
  folder, or `git -C <folder> config ...`; a command that moves with `cd` is judged as any other).
  A `git config` of a guard key is held the same in a command line the line hands to a shell
  (`bash -c`, `sh -c`, `eval`, `trap`, `find -exec sh -c`, `ssh <host> …`, one inside another, four
  deep), and `guard.scope corpus` passes there only through a plain `eval` or a shell's `-c` of a
  line that moves to no folder. A sentence nothing runs (`echo '…'`, a commit message) is none.
  The skips are read on the words of each git call as the shell splits them, not on the text of the
  line: quoted, followed by `;`, `&&` or `|`, inside a shell's `-c` string or `eval`. `--no-verify` is
  also matched shortened, as git accepts it (`--no-verif`), and `-c` / `--config-env` that set
  `core.hooksPath` are held for a commit or a push. A push's and a commit's options
  are read as git reads them, wherever the call stands (after `cd`, in a shell's `-c` string,
  in `eval`): `-qn` holds `-n`, while a message (`-m "… -PenableN …"`), an option's value
  (`-qm -nothing`), a path after `--` and a word with a switch git does not know (`-PenableN`,
  which git refuses) do not. A heredoc's body that is not shell (python with a quote the shell
  would leave open) is read as its words, so it does not change how the rest of the command
  is read.
  A command that runs the next one (`env`, `sudo`, `nice`, `xargs`, …) is read past its options,
  and an option that takes a value takes the next word (`env -u NAME`, `sudo -u USER`,
  `nice -n 10`, also at the end of a bundle: `sudo -Eu USER`), so the send after it is still seen.
  `direnv exec DIR` and `launchctl asuser UID` run the words after theirs, and are read the same way.
  So is what runs after a runner's subcommand or as the program of a package (`uv run`, `npm exec`,
  `pnpm dlx`, `yarn exec`, `mise exec`, `poetry run`, `pipx run`, `bundle exec`, `op run`, `npx`,
  `uvx`, `bunx`, `pnpx`), and the line `su -c` or `npm exec -c` hands on. `uv run x.py` stays `uv`
  running that file. What runs in a container (`docker exec`) is not read this way. `env -S '…'` is read as the words it splits, `script -c '…'` as the line it runs,
  and `env -C DIR cmd` as `( cd DIR; cmd )`. For what it reads and writes too, the program `env`
  runs in one folder stands there alone; a second folder, an `env` that is a word of the
  program, or a word before `env` that may name a file (`xargs -a FILE env -C DIR cmd`), leaves the
  folder of the line standing beside it. So does a line that spells a folder it
  stands or stood in anywhere (`$PWD`, `$(pwd)`, `~+`, `cd -`, also `$(…)`, backquotes and `..`), since
  the shell fills those before `env` moves.
  Taking a repository's own `core.hooksPath` away (`--unset` in the repository's config) is not
  refused at all: it puts the repository back under the machine's hooks. The same unset in the
  global or system config, or in a file named with `--file`, is refused like any other change.
- What the files of a container call run is held like the words of the call. A `docker compose up`, `run`, `create` or
  `start` (and `docker-compose`) is read from the project's files (`-f`, else what `COMPOSE_FILE` names on the line or
  in `.env`, else `compose.yaml`, `compose.yml`, `docker-compose.yml` or `docker-compose.yaml` in the folder or above it,
  with the override file beside it): the `entrypoint` and `command` of each service it starts, those it depends on too,
  with `extends` and `include` one file deep, `${X}` filled from what the line, `.env` or `--env-file` writes out, else
  from the default, and a variable of the service's `environment` or `env_file` that the command names filled with its
  value. A file that is missing, larger than 256 KiB or written in a form the reader does not know (a tag such as
  `!reset`, an alias of an alias, a `\u` escape) passes as before. Not read: what `healthcheck` and `post_start` of a
  service run, and the values `docker run -e` or `--env-file` gives a container. A `docker build` (buildx's and podman's
  too) is read from its Dockerfile (`-f`, else `Dockerfile` or `Containerfile` of the context), or from what the line
  feeds it on standard input (a heredoc, a here-string, `<`, a `cat`, `echo` or `printf` piped into it): the `RUN`
  lines of the stages it builds, and so is the Dockerfile a service's `build` names where `docker compose build`, `up`,
  `run` or `create` builds it. A `RUN` line is refused for what leaves the image, a `git push` or a `gh` call that
  sends; its `git commit` and a `gh` call that only reads pass. Not read: a context that is an address, a Dockerfile
  with an `escape` directive, the values of `ENV` and `ARG`, and what any other program piped into the build writes.
- On every machine, an agent's call that changes how the operator signs in is refused, and no yes of
  the operator's opens it (*A change an agent does not make*), as with switching the guards: a
  password, a PIN, a key, a token or a login (`credentials.py`). That is the machine's
  password and keychain (`passwd`, `dscl -passwd`, `sysadminctl -resetPasswordFor`, `security`
  but its `find-*` and other looks, `fdesetup`, a disk's passphrase, Touch ID, the login window),
  Kerberos, ssh keys and the hosts trusted (`ssh-keygen` but `-l`/`-y`/`-F` and the other looks,
  `ssh-add` but its lists, `ssh-copy-id`), gpg, openssl, age, minisign, signify and WireGuard keys,
  git's stored logins (`git credential approve|reject|store|erase`, a `credential.*` key), the
  logins, tokens, keys and secrets of a service's tool (`gh auth login|refresh|switch|setup-git`,
  `gh secret set`, `gh ssh-key add`, `gh api` writing to a keys, tokens or secrets endpoint,
  `tailscale login|logout|switch|cert`, `tailscale up --auth-key`, `tailscale lock` but its status,
  `npm login`, `npm token create`, a credential key set through `config`, `docker login`,
  `gcloud auth login`, `aws configure`, `kubectl create secret`, `claude setup-token`, a password
  store's changes, and the same words of the other tools of that kind, also run through `npx` and
  the like), and writing a file that keeps one (`~/.ssh/id_*`, `authorized_keys`, `~/.gnupg/`,
  `~/Library/Keychains/`, `gh`'s `hosts.yml`, `~/.netrc`, `~/.git-credentials`, a tool's
  credentials file, the platform's `secrets/`). The machine's and the operator's own sign-in is the
  operator's to change by hand: the machine's password, keychain, FileVault, disk passphrase, Touch ID
  and login window, Kerberos, ssh and gpg keys (`~/.ssh/`, `~/.gnupg/`, `authorized_keys`), the
  operator's password manager (`op`, `~/.password-store/`), `~/Library/Keychains/`,
  `/etc/kcpassword` and `gh auth setup-git`, which writes into the operator's own git settings. A service's login, token, key or secret (the rest above, and the platform's
  `secrets/`) is the guard's tab's. A command that only looks (`gh auth status`,
  `gh auth token`, `security find-generic-password`, `ssh-keygen -l`) passes. The command is read
  past what runs it (`sudo`, `env`, `xargs`), inside `bash -c`, `eval`, a command substitution
  and a heredoc fed to a shell, and in a shell script it runs from a file and the command lines
  Python code runs. So are the command lines a command hands on as text: `su -c`, `ssh <host> <command>`
  (the other machine runs it), `tmux send-keys`, `expect`'s `spawn` and osascript's `do shell script`;
  and the programs that run what follows their own words (`direnv exec`, `arch`, `script`, `op run --`,
  `launchctl asuser`). Taking away, moving away or opening up (`rm`, `trash`, `mv`, `chmod`) a file that
  keeps one, or a folder that holds one, is refused too. A script, and the code the line holds, is read with
  the words it is handed in place (above), so a key named by such a word is written or taken away as one the
  code spells; a word Python code hands to a command it runs is judged as that command line (`ssh -i <key>`
  passes). A shell function the command, a script it runs or a
  file it sources defines is read where it is defined, and its body once more behind each call of it with the
  call's words in place (`$1`, `$@`, `$*`, a loop over them, a `shift`; once for each number of words a `shift`
  or a `set` may have taken away where the text does not say), whatever the function is called. So is the code of
  a shell's `-c`, with the word behind it as `$0` and the rest as `$1` on. The words a script is handed take the
  place of `$1` only outside the functions it calls; a function it may call any other way (its name in a trap, a
  `$( )` or a string, a program filled in by the shell, a file it sources) has the script's words in its body as
  well. The `cd` of a `{ }` function holds
  for what follows the call, as in the shell, but for a body that declares variables of its own (`local`). The
  variables a called `{ }` function sets hold for what follows too, with or without words handed to it, and so do
  those a `{ }` group sets (not one in a pipe or in the background; behind `&&` or `||` the old and the new value
  are both judged). A definition alone sets nothing, and a `( )` function or group keeps what it sets. What a
  body declares its own (`local`, `declare`, `typeset`)
  holds inside the body, also where the body is read at its definition, and the outer value holds after it; where
  the declaration may not run (behind `&&` or `||`, inside an `if` or a loop), the name is judged with both values.
  A program held in a variable the line set to an interpreter or a
  shell (`PY=python3; $PY x.py`, `PY=$(which python3)`) is read as that program. A shell script run from a file is
  read with its own path (`$0`, `${BASH_SOURCE[0]}`, `$(dirname ...)`) and the words it was handed
  (`$1`) written out, so what it runs by them is read as the same call typed; a parameter no word was handed
  stays as written, and so do all of them in a script that shifts its words or defines functions. What judges what
  is sent reads the script as it stands as well. The folder the script takes from its own path is written out there
  where it is one value: the word of a `cd` or `pushd` that surely runs, the word right after `git -C`, and what a
  variable keeps that is set once and read by this shell alone. This holds where `bash` or `sh` runs the file by its
  name (`${BASH_SOURCE[0]}` under `bash` only) and the folder is there; for a file called by a relative name, up to
  its first move, and a variable only where nothing after it may move. A sourced or fed file, another shell, a script
  that defines `cd`, `dirname`, `git`, `pushd` or `pwd` anew, makes an alias, sets `BASH_ARGV0`, exports a function
  or moves in a trap, one that runs `eval`, `hash` or `enable`, and one that sets `PATH` while it uses `dirname`.
  For a push, a file the script sources is let by where its path is written out, it is read, and it sets none of this
  (no `cd`, no `git`, no `PATH`); for what else a script sends, any `source` or `.` keeps it refused. And a variable
  set again or read in single quotes, after a `\` or in a heredoc keep the word as written, so that send is refused as one from a folder only known as it runs. For what a script sends (where to, and
  the files it hands over), every other word that takes its path is written out as well, where this shell fills it in
  and no `..` after a link leads elsewhere than the text says (`dirname` only where neither the script nor the line
  sets `PATH`, and no word where the script file is itself a link). That reading takes the place of the script as it stands
  only when it leaves no such path unwritten; for a file called by a relative name, only when nothing in it may move.
  So `curl -d @"$(dirname "$0")/body.json" <url>` is judged as the same send typed. For writes, reads and the rest, the
  written-out reading is
  the only one where it is sure to say all the script does: each place it writes its own path stands at its top level,
  not beside `||`, `&&`, `|` or `&` and not redirected, and is either the folder kept as `$(cd <folder> && pwd)` gives
  it ahead of the first move (`cd`, `pushd`, `popd`, `source`, `eval`), or the folder or a file that the first move
  takes (`cd "$(dirname "$0")"`, `. "$(dirname "$0")/lib.sh"`). With its own path anywhere else (in a substitution, a
  heredoc's body, a trap, an argument of another command) it is read as it stands as well, since a relative `$0` read
  from another folder names another file. So it is where a parameter it names was handed words, and where it is sourced
  or fed on standard input and names its own path. The words a file of code is handed, and its path, are read with the
  values the line holds written out, each as the same word typed: a variable set to a literal, the variable of a `for`
  over words written out (16 followed), an array set to such words, what `read` takes from an `echo`, a `printf`, a
  here-string or a heredoc, and what `xargs` takes from an `echo` or a `printf`. A value known only as the command
  runs (`$(…)`, what `find` pipes on) is not filled.
  Not filled: a function of a file sourced by a name written with a variable, or from another folder than the
  one the command stands in, and the calls past the 200th body of one command. A script's function that takes no
  word is read where it is called only when that is its one call. The same call repeated with only `;` and line breaks
  around it is read 8 times and no more (once where its body only prints and sets), unless a run of its body may leave
  something else than the run before. What a script's or a sourced file's
  function sets is read as set behind `&&`, with the old value too. Where a script changes folder past its first
  function, it is read as it stands as well, so a `cd` a function is handed adds a folder and takes none away; the
  folder a sourced file's function moves to is not followed. What the operator types is not judged: the hook sees an agent's calls only.
- An unquoted `$( … )`, backtick or process substitution stands among its command's words: what
  follows its `)` belongs to the same call (`git -C $(pwd) push`, `X=$(pwd)/x git push`). A line
  where a command goes on past one is read a second time with the substitution kept in its word
  (`substitution_words.py`), beside the reading that cuts at its brackets, so that either one may
  refuse it. A `"` inside the substitution of a quoted string (`git commit -m "$(echo "a; b")" -n`)
  opens a string of its own: the guard reads the commands of such a line as the shell does (what a substitution
  runs first, each string one word), so the `|` of `F="$(grep -lE "a|b" *.py)"` is no pipe. The readers of what
  a line sends read it once more with the outer string kept one word, beside the reading that cuts at that `"`.
  One line has no cutting reading: a `<( )` in the words of a program that runs none of them and writes no file it is
  named (`cat`, `cmp`, `comm`, `cut`, `diff`, `echo`, `grep`, `head`, `join`, `paste`, `tail`, `tr`, `wc`) is one word
  from the start, so `diff <(…) run.sh` reads `run.sh` and does not run it. Only on a plain line: simple commands
  joined by `;`, `&&`, `||`, `|`, `&`, line breaks or a subshell's brackets, each one of those programs, `cd`, `ls`,
  `pwd`, `true`, `tabs`, `sort` without an output option or a git that only reads (`diff`, `log`, `rev-parse`,
  `show`, `status`), with no redirection but to `/dev/null` or another descriptor, no `$` or backtick anywhere and no
  `--output` however quoted, what each `<( )` runs being such a line too, and what the program prints piped to those
  readers alone. Both the line that is read and the line being judged are held to this, so a script the line runs is
  read as before.
- A word the shell may fill with nothing in front of a `git` leaves `git` the command: a variable
  that neither the line nor the environment sets, one set empty, or a substitution in backticks
  (``` `true` git commit --no-verify ```, `$EMPTY git push`). In front of any other command such a word
  is read as the program, as before.
- A commit or a push under a `HOME` or `XDG_CONFIG_HOME` the command moves (`HOME=… git push`,
  `export HOME=…`, `unset HOME`, `env -i`, `env -u HOME`, the same before a shell or a script that
  commits or pushes) is refused as a switch of the guards, unless it runs in a folder the command
  makes with `mktemp -d` (`config_home.py`). git reads the operator's settings from there: under
  another one the guard's hooks are not armed, and the push may be rewritten by settings the command
  writes just before it, which the guard cannot read ahead. Setting one to what it already is
  (`HOME="$HOME"`) moves nothing.
- On every machine, a `git` commit or push and a sending `gh` call are judged where they run:
  the command is followed through `cd`, `pushd` / `popd`, a subshell and `git -C`, with a
  variable set to a literal earlier in the command (`W=/a/b; cd $W`), to one built at its head
  from such a variable (`R=/a; W=$R/b; cd $W`) or in the session's environment (`$HOME`) written out. A folder still only known as the command runs
  (`cd $W` with `W` set elsewhere, `git -C "$(…)"`) is refused, with the reason asking for the
  folder written out: the guard cannot tell which repository's hooks and areas the send meets.
  So is a push whose remote or URL is still a variable or a substitution at that point
  (`git push "$URL" main`, a loop's `$remote`): the reason asks for it written out.
  A shell script the command runs from a file is read with the words the call hands it in place
  of `$1`, `$@` and `${1:-x}` (`bash init.sh /path` judges its `cd "$DIR"` there), and `X="${X/#\~/$HOME}"`
  of a known value is followed. A `\$1` is left for the shell it is handed to
  (`bash -c "cd \$1"`), so a send there stays untold; what such a script writes is read with the
  word put in as well. Where a `shift` sits inside a block, the script is read once for
  every number of words it may have taken away, and judged in every folder that gives. The words
  are not put in where they cannot be placed for certain: a word that needs quoting, a script that
  defines a function, sources a file, sets its words (`set a b`) or takes them by `getopts`,
  `eval` or `${!n}`.
  A path found as the command runs counts as such (`find -exec git push {}`, `fd -x git push`,
  `xargs -I{} git -C {} push`): as the address, or as the folder of a commit or a push. The folder
  of `find -execdir` / `-okdir` and of `cd {}` is such a folder, and `xargs` without `-I` adds what it
  reads after the words: a `git push` under it that names no remote is held, and so is one under GNU
  `parallel`, or under an `xargs` another program runs (`direnv exec . xargs`). A `gh` call that sends
  from a found folder is held as well.
  A variable set to a folder `mktemp -d` makes (`T="$(mktemp -d)"`, and the same folder spelled
  with its links followed, `T="$(cd -P "$(mktemp -d)" && pwd)"`) is known as that new folder, and a
  commit there is judged where it lies. A push from it is refused as one from a folder not known,
  since where it goes is not told, but for a command with a git config of its own whose every git
  stays in what it makes (above): that push stays on this machine. One that `mktemp` makes where the
  command stands (`mktemp -d x.XXXXXX`, a template with no `/` and no `-t`, `-p` or `--tmpdir`) is
  new only where the command stands in a new folder: elsewhere it may lie in a repository that was
  there, and git goes up into it.
  A literal the command gives a variable before a script it runs (`BASE=/a/b bash run.sh`) is
  known inside the script, unless the script may change it: the name stands anywhere but inside
  an expansion (`$BASE`, `${BASE:-…}`) or among the words `echo` prints, the script runs other code
  in its shell (`source`, `.`, `eval`, `exec`), or a file of code may run first (`BASH_ENV` or `ENV`
  named anywhere on the line, or set in the guard's own environment). An `if` whose condition is only a test of whether that variable is set
  (`[ -n "${BASE:-}" ]`, `[[ -z $BASE ]]`, `test -n "$BASE"`) is read as the shell runs it, its
  other branches left out; an `if` any of whose conditions holds more is read whole.
- What an agent writes into an area's folders is held to that area's word list when the area keeps
  one of its own beside the operator's (`company.txt` in the word lists' folder), as a send to that
  area is: the text an Edit or a Write puts there, and of a command line every command up to the
  last one that writes there (a redirection, `sed -i`, a program's code) and to the close of the loop
  or group around it: their words, what is fed to them and the code of the scripts they run. A copy's
  paths are read by their last name, and a file a program that writes what it holds reads (`cat`, `sed`,
  `sort`, `head` or `tail` of one file, …) not at all. Two more kinds of path are no words of what is
  written. The folder a `cd` goes to, when no command read can write the name of the folder it stands in:
  each is a `cd`, an assignment of a literal, or a `cat`, `cp`, `echo`, `grep`, `head`, `ls`, `mkdir`, `mv`,
  `printf`, `rm`, `sed` (a script that only prints, deletes or substitutes), `tail`, `tee`, `test`, `touch`
  or `wc` named bare or in a folder of the system's programs; no `cd` sends its output to a file or a pipe;
  and the line holds none of `pwd`, `dirs`, `PWD`, `DIRSTACK`, `CDPATH`, `BASH_EXECUTION_STRING`, `/proc/`, `$_`, `$(`, a backtick, `..`,
  `~+` and `~-`. With `pwd`, a script, `git` or any other program, the folder is read as a word. And, of a command
  whose output reaches no area (no redirection, no pipe, no group, nothing set for the commands after), the
  paths that are there and that it only reads or runs: every one for a program the program table knows only
  reads (`ls`, `grep`, `test`, `head`, `sed` without `-i`, a git subcommand that reads), else the program and
  the file of code it runs alone -- the words handed to that script stay, since it may write them into a
  file a later command copies. A line with `$_` or `BASH_EXECUTION_STRING` keeps them all. The commands after, which
  put nothing there, are not read for the list, unless one of them may write there to a name a command by itself
  does not tell: the line writes a place in the area that no command is seen to write (`> "$R/x"` after `R=…`), or
  holds a name with a part not read that may lie in an area (a loop's variable, `> "$(…)/x"`, an array), or hands
  `sed -i` a file held in a variable, or writes after a `cd` to a folder not told. Then every command of the line
  is read, as it is when no command by itself is seen to write there (then the files its redirections write are
  read too). A line with a command in the stretch read
  that acts later (sent to the background, a trap, a function, an `exec` that opens a file) is read whole, and
  so is one with `eval`, `source`, `.`, `alias` or `exec` where no command by itself is seen to write. A word of
  the list is refused before it is written, with the words it met. A file or folder a variable set to
  `$(mktemp …)` names is a new temporary place, outside the area, so what is written there (`> "$file"`
  after `file="$folder/${#files[@]}.yml"`, however the name is made) is not read for the list, unless
  the command or a script it runs names `TMPDIR` or fills that variable another way (`read`, a `for`
  loop, `+=`); where the environment's `TMPDIR` lies in the area, it is a place in it. A variable the
  command sets to an absolute value whose tail it cannot read (`L=/scratch/x/${TICKET}.log`, `f="$D/${n}.yml"`
  after `D=/scratch`) names a file under the folder that value spells before the unread part (`/scratch/x`),
  by the same rule, unless a boundary or a place the guard keeps (an area's root, the guard's clone and settings,
  the agents' folder, the transcripts) lies below that folder (`D=~/${X}`), or a link directly in it leads to one, or
  the value goes up by a `..` after the part not read (`/a/${X}/../b`): the name may be there, so it is read where
  the command stands, as a value with no such head (a relative or a `$X`-first one) is. A link deeper down is not
  looked for. An Edit, a MultiEdit or a
  NotebookEdit is held to it as the whole file it leaves as well, not the text it writes alone: the
  file as it is and as it will be are both read, and the call is refused when a word of the list
  stands in more places in the second than in the first (a word the file holds already, and keeps, is
  not a reason: the call writes nothing of it), so that taking out the text between two pieces of a
  word is refused though what the call writes holds none; a file the scan leaves out by its name
  (`*.lock`, `config.json`) is held to it in the same way. A file in an agent's own folder
  (`<platform root>/agents/…`) is the agent's notes and is not held to it, and neither is one in the
  platform's settings (`<platform root>/config/…`): the tools read those, no reader of an area does,
  and a path in them names an agent's folder (the client's list of Deck books names the folder each
  book is checked in). What a program reads
  from elsewhere and writes is not seen before the call, so a command that runs code (a script from
  a file, `python3 -c`, a heredoc fed to an interpreter, a module run by its name, a file `xargs` or
  `find -exec` hands to an interpreter) or copies a file there (`cat notes > file`, `cp`, `tee`) that
  may write into such a folder is looked at after it: the same hook that judges the files left for
  the operator (`handed.py`) reads the files that changed during the call, in the places the call
  may have written to, for the words of that area's list, and tells the agent which files hold them
  and in which list (the words themselves are not printed). The files stay where they are. The
  notice says that files changed during the call, not that its code wrote them: another hand may
  have changed them at the same time. Here a file has changed when its modification time lies in the
  window (from the last call the check looked after, so that what a command left running wrote after it
  is seen) and is not ahead of now, or its change time lies in the call itself, so a file renamed in,
  copied with its old time kept, or set back to an old one by the call is told as well. Every call
  of every session is recorded when it has run (when it began and ended, whether it left a mark, a line
  in a file beside the session's marks; the last 500 of a session kept), with the folder the session works
  in (`GUARD_WORK_FOLDER`). A file whose change time is in one of this session's calls that left no mark (a
  library it unpacked: a wheel, a bottle, with the old or future time of its archive and the change time of
  that call) is not told by the next call that writes another file. A file that is told, and whose change
  time is in no call of this session but in a call of another session that works in a folder that holds the
  file and lies in the area's folder or is it (a build another tab runs in its own folder), has `(changed
  while another session working in this area ran a call)` added to its line: nothing is left out for it, and
  the session and its folder are not named. A session that works above the area's folder, such as the
  agents' root, writes anywhere in it, so its calls add nothing. One a command this session left running put
  there between two calls (a copy that keeps the old time, an archive unpacked in the background) has its
  change time in no call, and the next call that looks tells it, with nothing added. A file that is gone when the scan comes to read it, or the folder it was in, is
  neither told nor counted among those that could not be read; one that cannot be read for another reason
  is. (A file left for the operator is judged by
  its modification time alone: the operator who opens, renames or gives another mode to a file they were
  handed has not written it. Under a `file:` line ending with `copies` it is judged by either time, see
  *A file left for the operator to hand to people*. The report on one that holds a listed word names the word and its line, as
  a refused send does.)
  The places are the folder a path the command names as written (or a script is
  handed as its destination) is, in full; the folder of a file it names, with all that is under it
  where code runs and only the files in it for a copy; and, when the code writes where it does not
  say (`open(os.environ["DEST"], "w")`, a path it reads from a file, another language's code), or
  where it was not read (a module run by its name, a file `xargs` hands on, a destination made of a
  shell variable, a module that is not of the standard library or a write through a file
  descriptor), the session's work folder (`GUARD_WORK_FOLDER`) in full, when that lies in such a
  folder. Code that uses the standard library alone and names where it writes is looked at there
  only. In picking these places, unlike in what is judged before the call, a variable set to
  `$(mktemp …)` is a new temporary place (`2> "$errors"` is not a file of the folder the command
  stands in; a template with no `/` and no `-t`, `-p` or `--tmpdir`, as in `mktemp x.XXXXXX`, does
  make it there, and where `mktemp` makes it in an area, the folder that holds it is looked at in
  full, its real name not being known), unless the command names `TMPDIR` or fills that variable
  another way (`read`, a `for` loop, `+=`), a path inside a sentence Python code only prints is not
  a place it writes, and of the words handed to a script that uses them where its text does not say,
  only one that holds a `/` or names something there now is a place, not a number or an option.
  A folder of an area the session may not read, inside an area it reads, is never looked at,
  and none of its files is named. A call with no such code and no such path leaves no mark and costs
  nothing after it: no folder is walked. The whole look, the walk of the places and the scan of what
  it found, takes at most four seconds (the walk two of them). A call that may write into more than
  one area's folders has the places of each walked for up to two seconds of their own, so that one
  large folder does not leave the next unwalked, and each walk after the first adds the time it takes
  to the four seconds (a call into three areas: eight seconds at most). The agents' own folders and
  the platform's settings are not walked. A binary file of 8 MiB or more whose first bytes name a form that keeps no text in it as
  it is (a video: MP4 and the like, Matroska and WebM, AVI; a sound: WAVE, MP3 with a tag, FLAC; an
  image: PNG, JPEG, GIF, WebP, TIFF; a compressed stream: gzip, xz, Zstandard, bzip2; also a NumPy
  array whose dtype, read from the header at its start, is a number (`f`, `i`, `u`, `b`, `c`); the
  table is `UNREADABLE_FORMS` in `area_after.py`) is left out before anything is counted: the scan
  reads a binary file at some 13 MB/s, so a few hundred megabytes used the whole look and left the
  files of text the same call wrote unlooked at. A big binary file of any other form (a tar archive, a
  SQLite database, a zip, a PDF, a pickle, an HDF5 file, a NumPy array of strings or objects: the text
  put in one stays in it) is held to the list, but after the files of text and the small files of the
  call, and alone in its scan, so that those are looked at first; if time runs out before it, it is
  counted in the notice that the look was cut off. A text file is held to the list at any size (one
  that starts with the letters of a header is not of its form), and a binary file below 8 MiB is read
  by the runs of text inside it, as before.
  A call that wrote more files than the scan holds in that time is told how many files
  were looked at, how many of the files that changed were held to the list, where the rest is, and
  that the rest were not looked at, rather than that it was clean. Where nothing found in what was
  looked at holds a word of the list, this is a note beside the call's result (`additionalContext`),
  not an error; a word found is an error, cut off or not. The scan takes the files in this order:
  those the command names as written, then the rest of the files the call changed, the newest first,
  then those an earlier look of the session did not reach. A walk that was cut off is told once to a
  session for the same places, every folder of it named, and is not gone on with here; a scan that was cut off before
  the call's own files were all held is told at every call it happens in, with its numbers. The files a scan did not reach are kept for the
  session and the area (20,000 files at most, the newest kept), and the session's next call that
  leaves a mark on that area holds them in the time its own files leave: a word found in one is told,
  and running out of time before them is not. A kept file that has changed since is held as that
  call's own when that call's walk finds it, and stays kept when it does not. A word found in a file is
  told each time. Each change of a file is told once. What a command leaves running
  (`python3 slow.py &`) writes after its own call has ended: it is not seen by that call, nor by a
  call that looks at no such place, but by the next call that leaves a mark on the same place,
  whatever calls run in between (a file tool's, or one after which the files left for the operator
  are judged).
- On every machine too, the agent writes nothing in the guard's settings folder
  (`~/.config/guard/`: `areas.txt`, `allow.txt`, `background.txt`, `ignore.txt`,
  `patterns/`, `destinations.txt`, `orders.txt`, `handoff.txt`, and a file put there tomorrow),
  nor removes it, nor writes a session's transcript
  (`~/.claude*/projects/**/*.jsonl`) or the history of what was typed to Claude Code
  (`~/.claude*/history.jsonl`), through Edit / Write or the shell: what the
  guard lets through is judged from the settings, and an order for a send from
  the transcript (see *A send the operator orders* below). An agent that could
  write them would draw an area around what it wants to send, call a phrase fine
  to send, or make an order itself. The same goes for the folders that hold the
  transcripts: the guard refuses a command that removes, moves, links over or empties
  `~/.claude*/projects`, a folder in it, or a folder that holds it (`~/.claude-work`), and one
  that copies or unpacks into them (`cp`, `mv` and `install` with or without `-t`, `rsync`,
  `tar -x`, `unzip -d`), or that deletes in them (`find -delete`, `find -exec rm`,
  `rsync --remove-source-files`), whether the path is written directly or reached
  through a link. A project's `memory` folder stays writable. Reading them and copying them
  out pass; a change of the settings is the guard's tab's, a change of a transcript nobody's.
  A setting only the operator writes (`orders.txt`, `agent-writes.txt`, `agent-off`) is also
  refused where a command hands it as a word to a program that may write it: any but one that
  only reads or names the files it is handed (`cat`, `grep`, `wc`, `diff`, `stat`, `ls`, …) or a
  copy, whose destination is judged as above. Fed on the standard input (`< orders.txt`) it is read. An `echo` or
  a `printf` typed on a line that sends no output anywhere (no pipe, redirect or substitution) only shows the word.
  Where the line holds `$_`, which hands the last word on to the next command, neither these nor a program that only
  reads the file is let by.
- **A change of the settings is told after the call.** A script handed a setting through a variable, a loop or
  another program is not read that far before the call, so after every call (`handed.py`, `settings_watch.py`), with
  either setting of `hand-writes.txt` and whatever the session read, the settings folder is walked: a file changed
  while the call ran (from the start the entry guard kept of it; without one, its duration and a second back), or a folder a file appeared in or went from, is told to a session that may not write it, to
  have the guard's tab put it back if this call changed it, and to do nothing if it did not. What a session that
  may write it changed, and what a file tool wrote, is noted and told to no other. The operator's edit by hand, and
  what a call of the guard's tab that is still running wrote, are told to a session whose call ran as they were
  saved; what a command left running writes after its call ends is not told. `audit/` is not looked at: the weekly
  audit rewrites what it keeps there (the findings already seen) with no call of a session.
- **The guard's clone is written only by the guard's own deployment.** The clone a machine runs the guard from
  (the folder over where `~/.git-hooks/scripts` leads; a worktree of it is a folder of its own) is written by no
  agent, marked or not: not by Edit / Write, a redirection, `cp`, `rm`, code that opens a file for writing, a
  table's cache or a `__pycache__` file named as a path. A program of the guard's own that a command runs from
  the clone (`cd <clone> && bash scripts/doctor.sh`, `python3 <clone>/scanners/corpus/corpus-scan.py`) is the
  guard at work: what its code writes as it runs is not counted, as long as the file holds what the clone's
  `origin/develop` holds at the same path (git hashes the file and reads the blob), or what the clone's HEAD holds
  while HEAD is in the history of `origin/develop`: a merge the startup check has fetched and `guard-update.sh` has
  not yet deployed leaves the clone behind, and the tools that run the hook (`may-read`, `reach`) must go on meanwhile. A file
  changed by hand there, or committed in the clone beyond `origin/develop`, is read as any other code, and so is a
  program's code an interpreter reads on its standard input: a filter on the line may have changed it, and a
  file name in a filter's own words (`sed 's/x/boundary.txt/' … | python3`, or written to a file that the line
  runs) counts as one the code writes). What the
  command line itself writes into the clone, a redirection of that
  program's output included, is still refused, and the file `GITHUB_OUTPUT` or `GITHUB_STEP_SUMMARY` names on a
  line counts as written, since a program of the guard's own appends to it. The file a list in Python code starts Python on
  (`subprocess.run([sys.executable, script, …])`, the program an interpreter the `may-read` form takes) is read by
  that Python and is not counted as written, unless it is the entry guard, whose lists are held to `may-read`,
  `may-write` and `reach`; the words after it are counted. A name holding a variable set to `$(mktemp …)` is a new
  temporary file or folder, not a file of the clone (`2> "$tmp"` after `tmp=$(mktemp)`), and so is a name
  made under such a folder that does not leave it by `..`, unless the command names `TMPDIR` (one that
  `mktemp` makes where the command stands, from a template with no `/`, is a file of that folder); any other
  variable whose value the command does not show is read from where the command stands, as everywhere. A plain word (a
  number, an option) handed to a script whose use of its words cannot be read is not taken for a file of the
  clone.
  A git that runs in the clone, wherever it is told to run (`-C`, `--git-dir`, `--work-tree`, `GIT_DIR`,
  `GIT_WORK_TREE`, `cd`), is judged from closed tables of subcommands: a subcommand in none of them (an
  alias, `fast-import`, one git adds later) is refused, since the guard does not know what it changes, and so
  is any but a reading one given a setting for the call (`-c`, `--config-env`, or a `GIT_CONFIG_*` variable the
  line sets, `GIT_CONFIG_NOSYSTEM` aside, or a `HOME` or `XDG_CONFIG_HOME` the line moves or takes away), which may
  change where it writes or name a program it runs. A merge
  driver that the settings of the repository or of the operator already name runs under `merge-tree` as it does
  under a merge: the guard lets no session write the clone's settings.
  A `git clone` writes neither the settings nor a ref of the repository it runs in: in a worktree of the clone it
  is read as anywhere else, and in the clone it passes where the folder it makes is spelled out and lies outside.
  A clone that names a folder in the clone, as the folder it makes or for `--separate-git-dir`, is refused
  wherever it runs. One given `-c`, another work tree or a common dir is refused in the clone and its worktrees.
  A `git archive` reads: to standard output, or into a file that `-o` names outside the clone, spelled out
  (`--exec` is refused). It is refused when it changes what the guard runs from or what the deployment reads: the working
  tree, the index or HEAD (`checkout`, `switch`, `restore`, `reset`, `merge`, `pull`, `rebase`, `commit`,
  `add`, `clean`, `stash` that writes, `apply`, `bisect`, …), what every worktree shares (`replace`,
  `filter-branch`, `init`); the settings, the remotes and the hooks (`config` that writes, its `set`, `unset`,
  `edit` and the section words included, `remote add` / `set-url` / `remove` / `rename`, a file of the hooks
  folder of its git folder); and a ref git may take `develop`, `origin/develop` or HEAD for, a tag or a
  branch named `develop` or `origin/develop` included, since git looks those up first, and in any case of
  letters, since a file system that does not tell `Develop` from `develop` holds them as one file
  (`branch -f develop`, `branch -D develop`, `branch -m` of the branch checked out, `update-ref` on one of
  them, `symbolic-ref` that writes one or points a name at one, a fetch whose refspec writes one as
  `+src:dst`, `src:dst` or `tag <name>`, `worktree add -B develop`). A fetch with `-u`, `--upload-pack`,
  `--refmap` or `--set-upstream` is refused whatever it fetches. A push from anywhere whose destination is the
  clone or a worktree of it (a path, a `file://` URL, or a remote whose URL is one) is refused whatever ref it
  writes, and so is a push from a repository where a git asked for that destination fails. Every other ref is made and removed (`branch <name>`, `branch -D <merged branch>`,
  `tag <name> <commit>`, `tag -d`, `update-ref` on another ref, `fetch origin pull/5/head:refs/remotes/pr/5`),
  and `push`, `worktree add -b` / `remove`, `gc`, `prune`, `repack`, `notes`, `reflog`, `maintenance run` and
  `merge-tree` (it adds at most objects; one given a strategy option, `-X`, which may run a filter of the
  repository's settings, is refused)
  pass, as do the shape `guard-update.sh` takes (a fetch, `checkout [-q] -B develop origin/develop`, a
  fast-forward or reset to `origin/develop`) and every read (`status`, `log`, `diff`, `show`, `rev-parse`,
  `ls-files`, `ls-remote`, `for-each-ref`, `config --get`, `config get`, `config list`, `branch --list`).
  The 10-minute catch-up runs outside the hooks. A worktree of the clone (its `.git` file leads into the
  clone's git folder) has a working tree, an index and a HEAD of its own, and a git there changes them freely
  (`commit`, `merge`, `reset`, `pull`, `push`, `branch -D <merged branch>`); what it shares with the clone is
  refused there too: the settings, the remotes, a ref git may take `develop` or `origin/develop` for (a pull's
  refspec is read as a fetch's), `replace`, `filter-branch`, and a checkout that makes `develop` again or
  takes the branch another worktree has out. A git whose folder only the run knows (`git -C "$G" …`) is not
  judged: the deployment script finds the clone that way.
- **The refs the table of public text is read at are moved by a fetch of origin alone.** In a repository the
  table is read from (`background.txt`: under a `published` folder or inside a listed one, or a worktree of
  one), a git that writes `refs/remotes/origin/*` by hand is refused: `update-ref`, a `symbolic-ref` that
  writes, a fetch or pull from anywhere but `origin` whose refspec writes one (a path, `.`, a `file://` URL,
  another remote), a fetch with `--refmap` or `--upload-pack`, pointing origin at a folder of this machine
  (`remote set-url`, `remote.origin.url`, `-c`), renaming another remote to `origin`, a push into the
  repository's remote-tracking refs, and a write to the git folder's packed or remote-tracking ref files. A commit never
  pushed would otherwise count as published, and the words of an area in it would be cleared. `git replace` needs
  no stop: the table reads objects as they are. A fetch or pull of origin, and every other
  ref, pass. So does one of the URL the repository has for origin, however it is spelled (`https://`, `ssh://`,
  `git@host:`, a host name of ssh's settings, read with `ssh -G`), with no `-c` but an empty `credential.helper`.
- **A transcript holds what its session read.** Every session's transcript sits under the
  same folders, wherever the session worked, and holds the words of each file it read; one
  Claude Code put aside (`<id>.orphaned-*.jsonl`, `<id>.jsonl.superseded-*`) is that
  session's transcript still. A
  call that reads one (`Read`, `Grep`, a command that names it, or a recursive read of a
  folder that holds it) reads inside the areas that session read inside (its marks, a
  child's inherited ones too): a session that may not read there is refused before it
  reads, and one that may holds those areas from then on. A transcript of a session that
  read inside no area, and a listing of names (`Glob`, `ls`), mark nothing: an `ls` without `-R`, a glob or not, alone or
  after a `cd`, and the names it writes out piped to `awk`, `sort`, `head`, `tail`, `wc` or `cut` given no file
  (`ls -l <folder>/*.jsonl | awk '{print $5}'`). `xargs`, `while read`, `cat $(ls …)`, a redirection and a program
  given a file open what they name, and mark.
  Config folders may share one `projects` through a link: a recursive read of any of
  them counts the records behind the link, whether or not the program would follow it.
- **A change an agent does not make** (`owner_refusal`): a call the guard keeps from an agent
  takes no yes of the operator's, in whatever words and from whichever tab. A refusal says whose it is
  to change:
  - *The operator's own to do by hand*, which no tab does, the guard's tab included: setting
    `core.hooksPath`, `guard.scope` or `guard.exemptPrefix`; `--no-verify`, `git commit -n`,
    `git -c core.hooksPath=` and the skip variables; a variable or a `git -c` setting that swaps the program a send
    connects with, and a write of the files git and ssh read their settings from; a git skip in code; a commit or push from a
    repository the git hooks do not reach; clearing the marks; the machine's and the operator's own
    sign-in; and a push that forces a default branch of a repository whose `repo:` line ends with `order`.
  - *The guard's tab's*: the guard's settings (the whole of `$GUARD_CONFIG_DIR`, the operator's own
    files `orders.txt`, `agent-writes.txt` and the off switch among them) and a `boundary.txt` outside
    the grant, the installed hooks, the trust in a repository's own hooks (`guard.localHooks`,
    `guard.hookOwners`), and a service's sign-in. A refusal tells the session to give that tab a task in
    Deck (`tabs deck add task "<title>" --assignee <the guard's tier> --needed-by <its own task> …`); the
    tier is read from `guard-owners.txt`, a folder that is there first.
  - *A tier set aside or closed* (`tier-archive.sh`, `tabs tier-close`, `tabs tier-reopen`) is no such
    change: a session runs it whether or not the operator has typed there, and it takes no grant for the
    tier's `boundary.txt` it moves. The guard still judges a move made by hand (`mv` of a tier) by the key of
    `areas.txt`. Each move the script makes is recorded in `archive-moves.jsonl` with its evidence.

  **The guard's tab** is a session whose work folder (`GUARD_WORK_FOLDER`) is a line of
  `guard-owners.txt` (one folder per line, `~` and `#` comments allowed) and that is no child tab
  (`AGENT_CHILD=1`). Its calls of the second kind pass: it writes the guard's settings and lines as their
  owner. A child of the guard's tab is no owner and asks its parent's tab like any other
  session. The one place that decides is `owner_refusal` in area-guard.py. The first kind is refused
  to an owner as to anyone. Only an owner writes `guard-owners.txt`: the operator writes the first line
  by hand, and `agent-writes.txt` never hands it over.

  A refusal shows no block to answer and names no words that count as a yes.
- **A forced push or a deletion of a default branch is the operator's own to make, to a
  repository whose `repo:` line ends with `order`.** A default branch is `main`,
  `master`, `develop` and the branch each remote's HEAD names
  (`refs/remotes/<remote>/HEAD`). A forced push or a deletion of any other branch goes as before. Two
  checks keep it, one for what the command line shows and one for what it hides:

  1. *Before the command runs* (area-guard.py): the pushes of a command are read
     as git reads them (`push_options.py`), wherever they stand (after `cd` or
     `git -C`, in a shell's `-c` string, in a script the command runs from a
     file). One that forces its ref and may write a default branch is refused: `-f`, `--force`,
     `--force-with-lease` (with or without `=<value>`), `--force-if-includes`,
     `--mirror`, a short option bundled with others (`-uf`), a refspec that
     starts with `+` (`+main`, `+HEAD:refs/heads/x`), and a shortened long option
     (`--force-w`). So is one that deletes a default branch: `--delete` or `-d`
     (`git push --delete origin main`, also shortened as `--del`) and a refspec with
     nothing before its `:` (`:main`, `:refs/heads/develop`, `+:main`). The value of an option (`-o -f`,
     `--push-option=-f`, `--repo <name>`) and what follows `--` are not read as options. The
     branch it writes or deletes is the destination of each refspec (`+main`,
     `HEAD:refs/heads/main`, `:main`) or, after `--delete`, each name; with none named a force
     writes the branch checked out and a deletion deletes nothing; a force that
     writes every branch (`--all`, `--branches`, `--mirror`, a refspec with `*`) or
     whose branch cannot be told (a detached HEAD) counts as writing a default
     branch, and a deletion with a `*` counts as deleting one. A refusal names the form that
     forces or deletes and the destination.
  2. *As git pushes* (`git-hooks/pre-push`): every push to such a repository,
     whoever makes it, is read by what it does to each ref (a shell can drop any
     variable that would tell an agent's push from a person's).
     A ref the push overwrites with a commit that does not descend from the
     one the remote holds (or a remote commit this repository does not hold) is a
     rewrite, and a ref the push removes is a deletion; a new branch and a fast-forward are
     neither. A force set in a config, an alias or code never shows on the command line, so only this
     check sees it. A rewrite or a deletion of a default branch stops; one of another branch or of a tag passes.
     A person pushing by hand who means it pushes with `--no-verify`.
- **A watch the Monitor tool starts** is judged as the Bash call of its
  command: what it reads, writes, sends and is kept from an agent for. A socket it
  listens to is judged as a client listening at that address, and subprotocols
  as a message sent there. A watch that runs a command the guard keeps from an
  agent is refused as that command is.
- **The operator may hand the upkeep of some settings to the agent**, when the
  settings grow with every area and every false alarm: `agent-writes.txt` names
  them, one per line (`destinations.txt`, `patterns/`, `*` for all). A session
  writes a named setting only while it has read inside no area, counting the
  call itself (`cat <area file> >> allow.txt` is refused: the mark is kept after
  the call). Drawing an area around a send needs reading inside the area first,
  and a session that has done so writes none of them. The grant itself,
  `orders.txt`, `guard-owners.txt`, `hook-repos.txt` and `agent-off` are never granted: an agent that wrote those on
  its own would grant itself, order its own sends, have a repository's own hooks run, or switch the guard off. They
  are the guard's tab's to change, with one exception: an Edit or a Write of
  `orders.txt` that only adds openings of relayed messages (`>` and `>>` lines,
  comments and blank lines), from a session that has read inside no area. Such
  a line only takes words out of what counts as the operator's; a line added
  through the shell is not known before the command runs, and is still the guard's tab's. `may-write` answers for the settings as an Edit of them is judged.
  A line may name areas after the setting (`areas/company/ company hub`): then a
  session whose every mark is one of those areas, or lies within one of them,
  writes it too. The session that gathers the company keeps the company's own
  settings that way, and what it writes there works inside the company only
  (*Settings an area keeps for itself*).
- **A guard that cannot judge** refuses what changes anything. Claude Code
  lets a call run when its hook fails, runs out of time or is not there, so
  the hook is run inside `fail_closed.py`. When the guard raises, ends half
  way, takes longer than 540 s (Claude Code gives a hook 600 s), cannot be
  loaded (a file half written), or its file is gone (waited for 2 s, as a
  clone being updated takes a file away for a moment), the call passes only if
  it only reads (a part the guard loads at its first use, `_common/later.py`,
  stops the calls that ask something of it; a call that asks nothing of it is
  judged as usual): a `Read`, `Glob`, `Grep`, `LS` or `NotebookRead`, or a
  `Bash` line whose every simple command is `cat`, `cd`, `date`, `echo`,
  `grep`, `head`, `ls`, `pwd`, `rg`, `tail`, `wc`, or `git` with `status`,
  `log`, `diff`, `show`, `rev-parse` or `branch --show-current`
  (`read_only.py`; a substitution, a subshell, a brace, an input redirect, a
  redirect into a file, or an option that writes a file or runs a program
  makes the line one that does not only read). The refusal names the kind of
  failure and the file and line it happened at. The installer copies those two
  files out of the clone (`~/.git-hooks/fail-closed/`), so they judge even
  with the clone gone; a copy follows the clone at the next install. Each file
  ends with a mark of a whole file, and one cut short is not copied; the entry
  runs the copy only when its last line is that mark, and the copy uses
  `read_only.py` only when that one ends with it and loads. A machine with no
  whole copy runs the hook as it is, and passes calls when the hook is not
  there. `doctor.sh` tells in a line when a copy differs from the clone, or a
  settings entry does not run the hook inside it. The operator's switch (below)
  passes every call all the same.
- **A path nobody can answer for** (a name longer than the file system holds, a
  folder that may not be looked into) is no failure of the guard: each judgement
  that asks about it takes the answer that holds the call to more
  (`path_checks.py`). A write or a commit whose repository cannot be told is
  refused, and so is `may-write` of it; a file to send counts as one that cannot
  be scanned; a word that may name it stays held to the word lists. A command
  that only reads it is judged as before. A browser call whose address cannot be
  read is refused, whatever the destinations declare.
- **An `areas.txt` that cannot be read**, the machine's or one an area keeps
  (`areas/<area>/areas.txt`), or a tier's `boundary.txt`, is such a failure:
  where the boundaries are is not known, so only reading calls pass. An `Edit`
  or a `Write` of one of those files is still judged, as any change of the
  guard's settings is (the operator's grant, or the guard's tab; a
  `boundary.txt` that does not read takes the grant for `areas.txt`), so it can
  be mended. A machine with no `areas.txt` and no `boundary.txt` has no areas,
  unless its `areas.txt` declared a boundary and is gone: that refuses as a file
  that cannot be read does, until it is written again.
- **The operator's switch** is one file: while `$GUARD_CONFIG_DIR/agent-off`
  exists, the entry guard passes every call. Installing or updating the guard
  leaves it alone, so a guard switched off stays off until the file is
  removed; `doctor.sh` reports it.
  A commit in a repository with no remote is let through there: it stays in the
  repository and has nowhere to go. So is a push of one that resolves to no URL
  and names no more than a plain remote, unless something may give it one first
  (a setting that names a URL or a path, a call in the same command that may add
  a remote, or a program on the command line that the guard cannot answer for);
  a push to a URL or a path is still refused. Where only such programs hold the
  push, the refusal names them and asks for the commit and push on their own.
  A `sed` that only prints or substitutes, and rewrites nothing but `.md` and
  `.txt` files outside `.git`, is a program the guard can answer for. A script
  file the line runs is read for its git calls only: another program it runs
  before the push is not judged.
- **A handoff folder lets a marked session close.** A session that read in two
  areas that do not overlap may write inside neither, so it cannot even leave a
  note for the session that redoes its work. `handoff.txt` names, one per line,
  the folders where it still may: `~` and `$VAR` / `${VAR}` expand from the
  session's environment, so a line like `~/notes/$TEAM/journal` gives each
  session its own folder, and a session without the variable (or with a `..` in
  it) gets none; a write it is refused then names the variable it lacks, so a
  launcher that renames the variable does not close the folder unseen. An Edit /
  Write there passes when what it writes holds no copy
  of a private document of an area the folder is outside of (the scan a send
  into the folder's area gets), and a commit in its repository passes when
  every change it takes lies in a handoff folder and passes the same scan. What
  a commit takes is read from the command: what is staged, the paths a `git add`
  in the same command names, every tracked change with `-a`, and the paths named
  on the commit; a change it leaves in the working tree is not read. A command
  that does not say (an `add -A` with no path, an interactive add, a `cd` or
  `git -C` between the add and the commit) counts every change. Every
  other file in the area stays refused, and a push is judged as before.
- **A script in a file is read as the code it holds.** A file a command hands
  to the program that runs it is read by every check above as the same code
  written into the command: an interpreter given a file after its own options
  (`python3 fix.py`, `bash run.sh`, `node`, `deno run`, `bun`, `ruby`, `perl`,
  `php`, `osascript`), `source` and `.`, a file run by its path (the program its
  `#!` line names, the shell when it has none) and `uv run fix.py`. It is
  followed where the command stands (`cd`, a subshell, `-c`, `eval`, a
  substitution the shell runs, in double quotes and heredocs too), and a
  script that runs another is followed a few steps. The file's name is read
  with each variable written out that the line itself sets to one value before
  it uses it (`D=t; python3 "$D/fix.py"`, `export D=t; …`,
  `bash < "$D/run.sh"`): set by a command of its own at the top of the line or
  earlier in the same `&&` chain, outside every condition and loop. The value is
  a literal, one from the home folder (`D=~/t`; a quoted `~` stays a `~`), or
  one built from variables set that way before it (`A=t; B=$A/x`, `$HOME`,
  `$PWD`). `$PWD` and `$(pwd)` in the name are the folder the command stands in, after any `cd`, and so is a
  name set to one of them with no `cd` after it (`here="$(pwd)"; python3 "$here/fix.py"`). A value from another
  substitution, a name set twice to two values, a prefix (`D=t python3 …`), a word in single quotes and a variable
  the line does not set leave the name as written. Not read either: a variable set in an `&&` chain and
  used after `;` (`cd x && D=t; …`), one set and used inside `bash -c '…'`, and a
  name built by a substitution (`$(dirname …)`). In a script file a run name is
  settled by what the script itself sets, the same way, and the script is read
  with it written out beside how it stands. A run file a script names that is left
  so (`declare F=…`, `local`, `${1:-…}`, `for`, `case`) is read as every file that
  fits it among those the line, and the shell scripts it names itself, spell: under
  each folder they spell where the end of the name is written (`"$D/src.py"`), else
  each spelled file of its kind. Only a script no branch of its origin holds as it
  is, and no agent's own tool as committed, is guessed from. A file written
  under a name whose last part the line does not set (`F=$(date +%s).py; cat > "$F" …`) is read where the line runs that same
  spelling (`python3 "$F"`). A Python file differs in
  one thing: the program only starts there, so a relative name in it is a file
  of the command's folder only where it reaches a call known to write it (an
  `open` in a writing mode, a path's method that writes, `os` and `shutil`
  writes) or one that runs a command (`subprocess`, `os.system`), through the
  names, operators and pure calls it is built from (`os.path.join("d", "a")`,
  `Path("d", "a")`, `d + "/" + n`). A name handed to a call the guard does not
  know (`setting("areas.txt")`) is that call's to place, and a piece joined
  onto a value the code does not hold (`Path(__file__).parent / "config"`) is a
  path under that value. Its absolute and home paths count as before. A syntax check at
  the head of the call runs none of it, so `bash -n run.sh` there is judged
  as `cat run.sh`: only `sh`, `bash`, `zsh`, `dash` or `ksh` (bare, or in
  `/bin` or `/usr/bin`) with `-n` or `-o noexec` and one file written out,
  one after another, after a `cd` to a folder written out at most; its output
  may be thrown away (`2>&1`, `>/dev/null`, `2>/dev/null`). Anywhere
  else (after another command, an assignment or a function, in a pipe, with
  another option) it is read as a run, since what stands before it can make
  that name run the file, and a refusal of a
  call that holds one says to run the check as a call of its own. `node --check`
  and `node -c` run nothing of the file, so the file is not read as code there
  (it is still read as a file the command names). That holds only where the check
  can be told from the command line alone: each of its other commands is another
  such check, one of `[`, `cat`, `cd`, `echo`, `false`, `grep`, `head`, `ls`,
  `printf`, `pwd`, `tail`, `test`, `true` and `wc`, or Python code written on
  the line that can start no program and imports no local file. A script, a `-c`
  string or a function on the line may set what `node` stands for where the guard
  does not look, so beside any other command the check is read as a run. It also
  holds only for `node` by its bare name or in `/bin`, `/usr/bin`,
  `/usr/local/bin` or `/opt/homebrew/bin`, with nothing but `--` and
  `--no-warnings` beside the option before the file. With an option that loads a
  file first (`-r`, `--require`, `--import`, `--loader`), with `NODE_OPTIONS`
  set, or on a line that sets `PATH` or `NODE_OPTIONS`, it is read as a run.
  Not read: a
  program found on PATH by its bare name, what the code starts in turn, an
  installed package, a file over 512 KiB and one that is not text. A script a
  shell runs is read without its NULs, which the shell drops, so a NUL in it
  leaves it text; a program the system loads itself (ELF, Mach-O) is not read as
  a script. What a Python
  call runs beside its own code is read as its file is: the modules it imports,
  or is told to run with `-m`, from the folder of its script (the folder it
  stands in, for code on the command line), from the folders of `PYTHONPATH` and
  from those the code adds to `sys.path` as written strings, and what Python's
  startup variables make it run. For the places the look after a call walks, a
  module of the guard's own (in its deployed clone, or a worktree git lists of it)
  gives only what can reach a call that writes: what such a module merely holds,
  or hands among the guard's own code, is no place. In such a variable `$PWD`, `$(pwd)` and
  `` `pwd` `` stand for the folder the call stands in; where the shell may move
  between the assignment and the call, the call is refused. It is refused too
  where the same command writes such a file or puts files where one would be
  looked for (a recursive copy, a move, a glob, an unpacked archive), and where
  one cannot be read (a file that is not text, a file over 512 KiB, one that is compiled only, or more files
  than any call can judge in time, about 1,370). One file over 512 KiB runs unread: a text under a folder
  named `site-packages` that a `*.dist-info/RECORD` there lists with the sha256 of what it holds now, outside
  every area or inside one the session's work folder reaches, not kept from every tab, and spelling none of what the guard keeps: its clone or settings, a
  boundary's folder or its name (a name of English letters alone only as part of a path), a closed file, a
  folder of Claude's records, `--no-verify`, `hooksPath`, `GIT_CONFIG_` or `SKIP=`. The refusal names which, and
  for a boundary only its kind and the line. Its imports are followed as any file's, and the command is
  refused where it writes under that folder. A RECORD is an ordinary file, which an install of one's own
  package writes too, so such a package, or a file rewritten together with its row, passes, and what such a
  file writes, sends or runs is not judged: a name it puts together as it runs is not found. A package too large to read in one call is read
  over a few: each call reads the files it can in its time and is refused until they are all read (it
  says how many of the files found so far were read, and to run the command again); what was read of
  a file's text is kept under the sha256 of the text, in a folder of the marks for each version of the
  readings, and taken from there by the next call. A file rewritten is read again; a kept reading that
  cannot be read back is read again. What git
  puts there (`clone`, `worktree add`, `checkout`, `pull`) and what code copies
  or unpacks itself is not counted. A
  shell script's comment lines are not held to the lines about switching the
  guards off. A file the same command writes first is read too: one it writes
  from text the line holds (a heredoc or here-string given to `cat` or `tee`,
  the text `echo` and `printf` print, written by `>` or `>>`), or puts there
  with `cp`, `mv`, `install`, `ditto` or `rsync` from a source the line can name
  (a file on the disk, or one the command writes). Where the source is a folder, a file below the new name is
  read as the one at the same place below the source (after `cp -R pkg out`, a script run out of `out` is the
  one in `pkg`), with the folder's contents put straight in where the command does so (`ditto`, a source that
  ends in a slash or a dot, a destination not made yet). A file that gets the output of a command, unless an
  interpreter's (but one that runs code of the line over each line of its files, `perl -pe` or `ruby -ne`),
  is read with all of each file that command may pass on, whatever the program: one named to it, `<`, a pipe, `( )` or
  `{ }`, into `>`, `tee`, `-o` or `of=`. So is one that a shell the command starts
  writes or puts there: a script it runs or sources, `bash -c`, a here-document
  fed to a shell, three starts deep, past what stands before it (`timeout`, `env`, `nice`), in what `eval`
  hands on, and with the words it hands a script or a `-c` string written out, each value a `for` of the line gives
  one of them, and the folder a script takes from its own path. So is one written or put there by a command
  Python code runs (`subprocess.run(["cp", a, b])`, then the run of `b`), in code handed with `-c`, fed, or
  in a script the command runs; such a run of a module (`python -m`) is held to what the command writes as a
  typed one is. So is one the Python code puts there itself (`shutil.copy`, `copytree`, `move`, `os.rename`,
  `symlink`, a file read and written to another), also from a word of the call (`sys.argv`) or from the folder
  `cwd=` names; a file it runs by `exec` or `runpy.run_path` is read as a script Python runs. A file written under one spelling is the file
  run under another, in whatever case or Unicode form (`Fix.py` and `fix.py`). The file is read as the disk holds it and,
  as a second reading, with what the command writes there added, since a write
  may fail and the old file then runs; nothing a command adds takes away what
  the disk's reading is refused for. Code the command line holds or writes is
  no file the guard has read before it runs, so a file only the operator writes
  handed to it is refused as before. A shell given its code on standard input (a heredoc, a
  here-string, or a pipe from `cat`, `echo` or `printf`) is read as that code.
  Where what feeds an interpreter its code names files on the disk (a pipe from any program, a group before a
  pipe, a `<( )`), each of them is read as that code too, for what it writes and for what it sends. So is a file
  whose content is the whole of the code a shell or an interpreter is handed (`eval "$(cat f)"`, `bash -c "$(< f)"`,
  `python3 -c "$(cat f)"`), and what an `echo` or a `printf` of written-out words prints as a shell's code
  (`bash -c "$(echo ...)"`). A pipe inside a substitution feeds as one outside it does. A shell told to parse only
  (`-n`) is fed no file this way.
  A file written another way (a download, `sed -i`, a copy from a source the
  line cannot name) is read as the disk holds it.
- **A script asks before it writes where its arguments say.** The guard reads
  the script, not where the words handed to it go, and a relative path handed
  to a script resolves where the script runs, not where the session stands —
  so a script that writes into a folder it is given can write where the
  session itself would be refused. Such a script asks first:

  ```bash
  python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" \
      may-write "$CLAUDE_CODE_SESSION_ID" "$destination" || exit 1
  ```

  It exits 0 when the session may write every path named (the judgement an
  `Edit` of the path gets; also with the switch off, with no areas, and for a
  session with no marks), and 1 with one line per refused path on stderr. A
  relative path resolves from the caller's working directory. It only
  answers: it adds no mark and changes nothing.

  One case needs no `may-write`: when a word handed to a script names the
  guard's settings, a session's transcript, or the folder that holds
  transcripts (or one in it), the guard reads the script with its arguments
  in place and refuses it if it writes, empties or fills there, with the
  reason the same write gets from a command. This reaches:

  - a Python file (`sys.argv[1]`, `sys.argv[1:]`, `from sys import argv`; with
    `argparse` or a loop over `sys.argv`, any write whose target the code does
    not say counts as writing every word);
  - a shell script (`$1`..`$9`, `${1:-x}`, `$@`, `$*`, `${@:2}`, a `for` loop
    over them, a `shift` at the top of the script; `getopts`, `eval` and a
    `shift` inside a loop count as writing every word when the script writes);
  - a script it runs in turn with those words (`python3 put.py "$1"`), and one
    that moves to the folder it is given (`cd "$1"`) before it writes a relative name;
  - a Node, Ruby, Perl or PHP file that takes its arguments (`process.argv`,
    `Deno.args`, `ARGV`, `$ARGV`, `$argv`) and spells a call that writes or runs a program
    (a Ruby call that reads as well, `open`, only in a form that writes: a mode that is not a read
    one, or a command behind a pipe; a call taken by a name the code does not spell, `send`, is not seen);
  - the code the line itself holds and hands words to, read as a file of that
    language is (`python3 -c '…' <path>`, `perl -e`, `ruby -e`, `node -e`, `-`
    fed by a heredoc, a here-string or a pipe, `bash -c '…' _ <path>`).

  A script that only reads the word, or writes somewhere else, passes. So does
  the guard's own scan of private documents (`corpus-scan.py --where`), as its
  deployment placed it, asked about a folder the session may not write, on a
  line that sets no variable: it writes only its own tables. What
  stays outside: a script in another language, a word passed on through an
  environment variable or a file, and a path the script builds from the word.
  The commands in the branches of a `case`, a `for` or an `if` are read as the
  commands they are, in the folder the command stands in there. A quoted word of
  a loop that spells a file with what runs it (`for c in "$PY x.py"; do $c; done`)
  runs that file in that language, not as a shell script. Where a variable
  stands for the program, or hands a shell its `-c` line, and holds a line of
  several words (`c="git commit -n"; $c`) or is a loop's, the line is also read
  with the held words written out.

- **A tool asks before it reads where the guard cannot see it walk.** A tool
  that goes over the tiers or the folders of the areas in a way the hook does
  not read (*Not covered*, below) asks first, and leaves out what it is
  answered with:

  ```bash
  python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" may-read "$@"
  ```

  It exits 0 when a session of `GUARD_WORK_FOLDER` may read every path named
  (also with the switch off, with no areas, and with no work folder named), and
  1 with each refused path on a line of stderr, as the caller wrote it. A path
  is judged by the area it lies in — one in no area or under `_exempt` may be
  read — so a tool asks about each folder before it goes into it: a folder that
  holds an area further down is not refused for that. A relative path resolves
  from the caller's working directory. When the areas cannot be read it exits 1
  with one line that says so and names no path, and the tool reads none of
  them. It does not answer for the files closed to every session, nor for what
  a conversation record holds. It only answers: it adds no mark and changes
  nothing, so a tool that runs it, as a shell command or as a list in Python
  (`subprocess.run([sys.executable, hook, "may-read", *folders])`), does not
  write the hook or the folders it asks about. `reach` (the areas a session of
  `GUARD_WORK_FOLDER` may read inside) and `may-write` only answer too, and pass
  the same way; any other command of the hook
  (`child add`) and a hook changed by hand still count as writing the clone. A
  list is read as a question only where it is written to run that hook: its path
  written whole or put together under the home folder (or the default of a
  variable that holds no other file), a plain run, and code that puts no other
  run in its place. `may-write` also asks that no variable set by the line or a
  file it runs, nor an `env=` of what asks or starts what asks, changes what the
  hook does (`PYTHON*`, `PATH`, `HOME`, the guard's own): an `env=` reaches that
  child alone. `may-read` and `reach` do not: the checks that ask `may-read`
  as a session starts and closes run on lines that cannot be followed to the end,
  and the tools that ask `reach` hand it a copy of their environment with the
  folder they ask for. Otherwise the words count as written. The
  program of such a list is the interpreter in use (`sys.executable`), a name with no
  `/` that the PATH finds (`python3`), a system interpreter by its whole path
  (`/usr/bin/python3`, `/opt/homebrew/bin/python3.12`) or one of the platform's
  environments (`<root>/envs/<tool>/bin/python`): any other name with a `/` is a
  file of the folder the command stands in (as `python` written with a leading dot and
  slash), a program it may have written, and counts.

- **A session may hand work to a child of its own.** The client that opens a child's
  tab registers it with the guard (`area-guard.py child add --child TAB --parent TAB
  [--writes FILE]`; `child check --parent TAB --text FILE` judges the task text first). The
  guard learns which session a tab runs from the tab id the client puts in `PWA_SID`, so a
  child is known by its tab, and a tab that was never registered is no child. A registered
  child is held to four things:
  - **Where it writes.** FILE lists the folders the parent declares, one per line. A write or
    a commit inside a git repository passes only inside one of them, and at the child's own
    note (`PWA_NOTE`). A child with no declared place writes in no repository. A place the
    parent itself may not write cannot be declared. Files outside every repository stay
    writable.
  - **What it starts with.** The child holds the areas its parent had read when it was
    registered, and the ones it reads itself afterwards. What the parent reads later is not
    the child's, and the child keeps what it was given when the parent's tab starts a new
    session. A message to the child (`peers.py`) is judged by the same areas.
  - **Whom it talks to.** Only its parent: `tabs send` addressed to the parent's tab id (a
    name or another machine is refused), `tabs report`, `SendMessage` to the parent's running
    session or the child's own subagents. The client's message endpoint is not called by hand.
    The send is read in the command line and in each line it hands to a shell (`bash -c`, `eval`, a
    substitution, a heredoc fed to a shell); the words standing in any other text are no send.
  - **A child that mends a tool** has places that all publish outside every area (a public
    repository, or one `destinations.txt` declares outside). It is the one child that does not
    inherit what its parent read, since no session that read an area could write such a place;
    the task text is judged as for a session that has read nothing. `child check` and
    `child add` print `area` or `tool`.

  `area-guard.py marks SESSION` prints the areas a session is held to. An agent does not run
  `child add` itself, in the line or in one it hands to a shell, nor write the register under the
  guard's state folder.

- **A conversation written out under a new session id carries what it read.** A client that forks
  a conversation, or moves it to another account, writes its lines out under a new id, and the
  new session would start with no marks while it holds the earlier one's text. The client runs
  `area-guard.py marks NEW --carry-from EARLIER` once it has written the new conversation: the
  areas EARLIER is held to (a child's inherited ones too) are added to NEW's own marks, which it
  then prints. It only adds, so it never lets a session reach further.

The hook is registered for every tool (`matcher: "*"`): a send can go through any tool, and a call the
guard is not asked about is one it cannot judge. A call that passes prints nothing, so nothing is added to the agent's context.
A refusal is one line naming the area and the destination. `doctor.sh` reports
whether the hook is installed and, per Claude Code config dir, registered; an
unregistered config dir is a finding on a machine that defines areas.

#### Which line a refusal met

A refusal of a command ends with where the command or the code it runs met it (`hit_places.py`):
`(from <file>:<line>: <the line, its first 80 characters>)`, or `the command line: <word>` for a word
of the command itself, `heredoc:<line>` and `-c:<line>` for code written into it. The first three
places are named and the rest counted. It covers a write or a removal a marked session may not make,
a read beyond the session's reach, a closed file (`closed.txt`), the guard's settings, a
conversation record and the start of a Claude Code session.

It is looked for only once the call is refused, and changes nothing about what is refused: each file
the call runs is put to the reader that refused it, alone, then narrowed to the lines that are enough
by themselves. The search has 2 seconds; a line it did not reach is left out, down to the file alone
or to the refusal as it is, and a search that breaks leaves the refusal as it is. The text of a line
is quoted only for a file in no area or in one the session is already marked with, and never for a
closed file, which is not named either. A refusal for a closed file quotes no word and no line, since
either may be the file's name: it gives the place alone (`(from <file>:<line>)`, `heredoc:<line>`,
`-c:<line>`, `the command line`). Of code the command itself writes into a file or feeds a program, which may be
copied out of another file, only a line the command spells is quoted.

#### Claude Code started by an agent

A Claude Code session an agent starts by hand is not held to the guard's hooks: it reads the settings
of whatever config folder it is pointed at (`CLAUDE_CONFIG_DIR`), can be told to read none of the user's
(`--setting-sources`) or to add its own (`--settings`, `--plugin-dir`, `--mcp-config`), and takes the
guard's own settings, marks and work folder from the environment it is given (`GUARD_CONFIG_DIR`,
`AREA_GUARD_STATE`, `GUARD_WORK_FOLDER`, `AGENT_CHILD`). A settings file does the same from inside:
`disableAllHooks` in a project's settings file switches the hooks off for the session that reads it. So
with or without areas, no session does either of two things (`agent-hooks/claude-code/nested_claude.py`):

- **Start a session of its own.** `claude` by name or by path, the package run by `npx`, `bunx` or
  `pnpm dlx`, a runtime that runs the package's `cli`, the launcher file `claude-launch.py` and the command
  that starts an agent's session (named like the agent's folder under the agents' folder),
  wherever the call stands: behind `env`, `sudo`, `nohup`, `timeout` or `xargs`, in a `-c` string, in
  `eval`, in the line `ssh` or `tmux send-keys` hands on, in code written into the command
  (`subprocess.run(["claude", ...])`, `os.system`, and a command Python puts together: asyncio's calls, a list
  added up with `+`, `+=`, `append` or `extend`, a program asked of `shutil.which`, `sys.executable` running a
  file) and in a script the command runs. The refusal does
  not look at the environment or the flags: a session started with the environment unchanged is as
  much the agent's own. `claude` passes when its first argument only prints, updates or lists:
  `--version`, `-v`, `--help`, `-h`, `doctor`, `update` and `mcp list` / `mcp get <name>`
  (`mcp serve` and `mcp add` start one), with a variable set before it or not. `claude setup-token`
  is a sign-in and no session: the check of sign-in changes judges it. A tab is opened through
  the client (`tabs new`, `tabs ask`), which passes. The name of `claude` in a quote, a search, a
  lookup (`which`, `command -v`) or a string handed to a judgement's own program starts nothing and
  passes, and so do the guard's tests that set `GUARD_CONFIG_DIR` or `AREA_GUARD_STATE` for a program
  that is no `claude`. A script of an agent's tools as the agent committed it (`agent_tooling.py`) is
  not read when `trusted-scripts.txt` lists its text (below) and the command line gives its run no
  variable that changes it: its tests start a stand-in for the session on purpose. The agent commits
  to its own master, so the text HEAD holds is no mark of the owner's hand: a script with no line in
  the setting, or with a text other than its line's, is read, and refused if it starts a session.
- **Write, remove or move a Claude Code settings file.** Any `settings*.json` in a folder named
  `.claude*` (a project's, or an account's `~/.claude`, `~/.claude-work`), whatever it holds: a
  permission list is refused as `disableAllHooks` is, since the guard does not judge a settings file by
  its content. A Write or an Edit, and a Bash command that writes it by a redirection, `tee`, `cp`,
  `mv`, `sed -i`, `jq` into a file, code that writes, or a script it runs. Taking one away is the same:
  `rm`, `unlink`, the source of an `mv`, the files a `tar --remove-files` is handed (the option may be shortened down to
  `--rem`), `os.remove`, `os.rename`, `shutil.move`, and a `.claude*`
  folder that holds one (`rm -rf ~/.claude`), since the tab opened next has no hooks. Reading one passes.
  In Python, emptying such a folder or the home in a loop over all of it (`iterdir`, `os.listdir`, `os.scandir`, a
  pattern that matches any name, `os.walk`) is taking it away, unless the loop picks what it removes by more than
  whether it is a file or a folder. In Node code, a removal or a move of the home, or of a path written out whole
  from it (`fs.rmSync(os.homedir())`), is too.
- **A link to a settings file, or to a `.claude*` folder that holds one, is refused, wherever the link is made.**
  `ln` (symbolic or hard), `cp -s` and `cp -l` (`--symbolic-link`, `--link`; `cp -rs` of a folder), and in Python
  code `os.symlink`, `os.link`, `Path.symlink_to` and `hardlink_to`, from a command line, a function it defines,
  a script it runs or a heredoc. The link's own place is not asked, a temporary place included: a write through it,
  in the same command or a later one, reaches the settings, and the line is judged before the link is there. What
  the link leads to decides: a link to a settings file in a temporary place, to `history.json`, or to a folder that
  holds no settings file passes. A symbolic link's relative name is read from the folder the link is made in, as
  the system leads it. A link made by an earlier command is followed by the write through it, as before.
- **A link to a place the guard keeps, or to a folder over one, is refused, wherever the link is made.** The places
  are those no agent writes (the guard's settings, clone, marks and installed hooks, a tier's boundary, the records
  of sessions, a file that keeps a password, a key or a token), and every folder above them, the home and the root
  included: `ln -s <folder over the settings> l` reaches them as `l/…/areas.txt`.
  The ways are the ones above, a copy or a move that puts a link down as a link (`mv`, `ditto`, `cp -P`, `-R`, `-a`,
  `rsync -l`, `-a`) of one that leads there, and a link call in Node, Perl, Ruby or PHP code, where every path the
  code names counts as one the link may lead to. A command is judged once, before it runs, so the second pass of a
  loop that writes through the link its first pass made is held here. The guard's own tab may link to what it writes
  (the settings, a service's sign-in, a tier's folder), and the guard's own programs link as they run. Not read:
  a link inside a folder that is copied or moved, one an archive or a `git checkout` brings, and a link to a name
  the line does not show (`ln -s "$(…)" l`, `find … -exec ln -s {} l`). A link to one of git's or ssh's settings
  files is made: what is refused there is the setting written into it.
- **A settings file named below a word the command does not spell, after a `..`, is refused.** `cp x
  "${T}/../settings.json"` with `T` set to something the line cannot read (`T=$(mktemp -d "$HOME/.claude/x.XXXXXX")`):
  the `..` goes when the path is made even, and the folder it comes to is not told, so it may be a `.claude` folder.
  Any other name passes.
- **A throwaway home is followed.** Where a command or a script it runs sets `HOME` to a folder
  `mktemp -d` makes (or to a path under a variable that holds one), `$HOME` after each such setting is
  that folder. `~` is still read as the real home, as bash 5.3 opens it at the home the shell started
  with. Every setting has to be a statement of its own the shell always reaches: one before a command,
  after `&&`, in a condition, a loop, a pipeline or a job leaves the real home read for the whole
  command, as does anything else that writes the word `HOME`.
- **A temporary place passes.** A settings file whose real path (links followed) lies under `/tmp`,
  `/private/var/folders` or the folder `TMPDIR` names is no write of one, unless it also lies under the
  home folder or the folder the session works in: a Claude Code session never reads settings there (an
  agent starts none, and the client opens a tab in the folder of its tier with the real home), and a
  test's throwaway home is there. A link from a temporary place into the home leads there, so it does
  not pass.
- **The distribution script runs on truths that keep the hooks on.** The one script that writes the
  settings for the operator, `sync-claude-settings.sh` of an agent's tools, passes as the agent's
  repository holds it and the settings list it (`trusted-scripts.txt`, below); the same name changed
  since the commit, with no line or another text in the setting, run with a variable given to it, or
  kept anywhere else, is read like any other script. It copies the two settings truths of its repository (`claude-settings.json` and
  `claude-settings.local.json`, in the `templates` folder) as they stand into every config folder, so it is refused while either one cannot be
  read, is not JSON, sets `disableAllHooks`, or (the first) does not register the guard's entry hook for
  every tool: the answer `scripts/doctor.sh` gives per config folder (`_common/guard_registration.py`).
  A command that writes a truth and runs the script in one line is refused too.
  Its test, `test-sync-claude-settings.sh`, passes the same way: as the agent's repository holds it and
  the settings list it, the guard does not read it, since it runs the script on a throwaway home with truths of its own and writes
  that home's settings files. The truths are not checked for it. The same name changed since the commit,
  another name with the same content, and a copy outside the agent's tools are read like any other script.
- **The scripts the guard does not read are the ones its settings list.** `trusted-scripts.txt` (`entry/`
  under a platform root) holds one line per script: the sha256 of its text, its file name, and after a
  `#` why (`shasum -a 256 <file>`). The setting is the guard's own, written by its owner alone. A
  script is not read only when three things hold: the repository's HEAD holds the same text, a line
  holds its hash and name, and the command line that runs it gives the run none of `BASH_ENV`, `ENV`,
  `PATH`, `SHELLOPTS`, `BASHOPTS`, `PS4`, `PROMPT_COMMAND`, `BASH_FUNC_*` (`export -f` too), `LD_*`,
  `DYLD_*`, `PYTHONPATH`, `PYTHONSTARTUP`, `PYTHONHOME` or `NODE_OPTIONS` (in front of the command, in
  `env`, `export` or `declare`, or anywhere earlier in the line or in a command line it hands on; an
  `eval` or a `source` in the line counts too, since what it sets cannot be told). A run that gives
  one is read as the file holds it, so a test run that way is refused where its text starts a session
  or writes a settings file. A file with no line, a line with another hash, and a machine with no
  setting are read: the guard stops. `scripts/doctor.sh` tells each line whose hash no agent's HEAD
  holds any more (`scripts/_internal/trusted_scripts_check.py`), without failing: the script is read
  until the line is renewed. The same two conditions of HEAD and of no variable given also decide the
  reads of a script of an agent's tools that walks the folder it is run in or names files by a relative
  name (above), which need no line. The template's copy of a script counts as the agent's does, a line for its
  text included, but for the two scripts that write Claude Code's settings and for a module a script imports: those
  pass from an agent's tools alone.

- **The file a shell runs as it starts is read as a script the shell is handed.** `BASH_ENV` and `ENV` name a
  file of code a shell reads before the script it runs, so a line that starts a shell (`bash`, `sh`, a script
  run by its path) and sets either one anywhere (in front of the command, in `env` or `env -i`, in `export` or
  `declare -x`, earlier in the line, inside a `-c` string it hands on) runs that file too. The file is read
  by every reader of what a call runs (`agent-hooks/claude-code/calls/startup_files.py`, found where `given_variables.py` finds the
  variables): what it writes, which Claude Code settings it writes, whether it starts a session, and where it
  sends. A name written in the same line, a relative name and a name built from the home folder are read as for a
  script. Both variables count whichever shell the line starts (`bash` reads `BASH_ENV`, `sh` reads `ENV` only
  when it is interactive): the line does not tell, so the guard does not either. `/dev/null`, an empty file and
  a file that is not there hold no code and pass. A name the line does not spell out (`BASH_ENV=$F`,
  `BASH_ENV=$(mktemp)`, `BASH_ENV+=…`) and a file with no text the guard reads (a binary, one over 512 KB) are
  refused for a call that starts a shell, since the shell runs it whatever the rest of the line does. A variable the shell's own
  commands write counts as set to such a name: the names given to `printf -v`, `read`, `mapfile`, `readarray`, `getopts`, `wait -p`
  and `unset`, the variable of a `for` or `select` loop, an arithmetic that assigns (`let`, `(( ))`, `$(( ))`), `${name:=…}`, and
  `exec {name}>…`; a name the line does not spell (`read "$n"`, `declare -n`) is a call whose writes cannot be followed.
  Not seen: a variable put in the
  environment by Python (`os.environ`, `subprocess` with `env=`), by a name an expansion spells
  (`env "$name=/x"`), or by the session's own environment.

Pinned in `tests/agent-hooks/claude-code/nested-claude.bats`, `agent-tooling.bats` and `startup-files.bats`.

#### A command run for another machine

`tabs remote-run <machine> ... -- <command...>` has the backend of another machine run a command in a
throwaway worktree of a pushed commit and hand the last lines of its log back to the tab that called. The
other machine's guard does not see that command, so a tab that has read inside a boundary could have it read
there what the tab may not, and the log would carry the text home. Two guards hold it, one on each side.

- **The calling side refuses the call.** A Bash command that runs `tabs remote-run` is refused when the session
  has read inside a boundary (the areas of its marks, counting what the call itself reads; `_exempt` and what is
  in no area do not count), or when the call is made from a folder inside a boundary (its working directory).
  The command is read as every other: behind `env`, `nice` and the like, in a shell's `-c` string, in `eval`, in
  a command line handed to `ssh`, in a script or in code that runs it, and with `--agent-dir <folder>` before the
  subcommand. The refusal says what stopped and that a new tab opened in a folder outside every boundary can run
  it. A machine that never had an `areas.txt` has no boundary, so nothing is refused there.
  A program may run it under a name the command line does not show (the repository template's `heavy_run.py
  --where`), so the client asks this guard as well, before it calls its backend. `peers.py --to remote-run
  --covers <the conversation's id>` ends with 0 only when the conversation has read inside no boundary, and
  `peers.py --to remote-run --shown-folders` prints the folder the command stands in only when no boundary holds
  it. No conversation is named `remote-run`, so as the receiver it has read nothing. On any other answer the client
  ends with 77 and sends nothing, and `heavy_run.py` then runs the command on this machine. The client asks when
  `CLAUDE_CODE_SESSION_ID` is set and the machine has `peers.py`: a run a person types in a terminal is not asked
  about, nor is a program that calls the backend itself.
- **The receiving side is asked before the command runs.** A machine that accepts such commands has its client
  run this guard once for each command, after the worktree is cut and before the command starts. What the client
  and the guard agree on:
  - The client's setting `remote_run_check` is a list of words, the command that runs this file as the guard's
    hook (`python3`, then the path of `agent-hooks/claude-code/area-guard.py` of the deployed clone). A machine
    with no such setting refuses every command.
  - The call is the JSON of a `PreToolUse` hook for `Bash` on standard input:
    `{"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": <the command, joined as
    the shell reads it>, "description": "remote-run <label>"}, "cwd": <the root of the worktree, or the folder
    `--cwd` names>, "session_id": "remote-run-<the 32 digits of the run id>"}`. There is no `transcript_path`
    and no `tool_use_id`. `nice` and the heavy-run wrapper are not added to the command.
  - The environment carries `GUARD_WORK_FOLDER=<the root of the worktree, or the folder `--cwd` names>`. What
    the command may read is what a session of that folder may read (the first point of this section's list):
    the areas that hold the folder, the ones around them and the ones its `guard-reads.txt` names. A folder
    outside every boundary reads inside none.
  - The command runs when the guard ends with 0 and prints nothing, or prints a JSON with neither a
    `permissionDecision` nor an `updatedInput`. It is refused when the guard prints `permissionDecision` `deny`
    or ends with 2. Any other end, a guard that takes more than 30 seconds, and an output that cannot be read
    refuse it as well (the client fails closed). A client that is handed an `updatedInput` refuses too.
  - The guard never hands back an `updatedInput` for such a call: a call it would have narrowed (a search that
    reads beyond the folder) is refused instead, since the client runs only what it asked about.
  - The guard keeps no mark of such a session: a session id that starts with `remote-run-` is one run long, so
    nothing reads it again, and neither the marks, the pages of a browser nor the reads of a call that
    passed unjudged are written for it.
  - A command with no `GUARD_WORK_FOLDER` is refused (fail closed): without it every boundary would be
    readable. A guard that breaks while it judges refuses the call, a read included: the reads that pass
    unjudged for a tab are marked to the session afterwards, and this session is never marked.

Pinned in `tests/agent-hooks/claude-code/remote-run.bats`.

#### Files closed to every session

Some files no session should ever hold: a service's signing key, its database,
the passwords of the people who use it. Areas cannot say that, since a session
of the area reads them. `closed.txt`, among the guard's entry settings, lists
them, one path or glob a line, from `/` or `~/`:

```
# closed.txt
~/services/board/config.yml
~/services/board/board.db*        # a `*` stands for the letters of one name
~/services/board/files            # a folder: everything under it
```

A call that reaches a listed file is refused whatever the session has read,
with no approval that lets it through (`agent-hooks/claude-code/closed_files.py`):
the file tools, a command or a script that names it however it is spelled (a
glob, braces, a variable set on the same line, a link that leads there, a `file:`
URI with or without its `?` part, a relative name after a `cd`, or one that
`git -C`, `make -C` or `env -C` reads from the folder it moves to), writes it,
removes it or hands it to a program. So is a call that takes a whole folder
holding one without naming it: a recursive search or copy, an archive, code that
walks the folder, `ln`, `mv`, `rm -r`, and a `Grep` of the folder; the folder is
read from where the call stands and, for that call alone, from the folder
`git -C` or `env -C` moves it to; `git grep` under `git -C` is read from that
folder alone, as git runs only there. `git grep` reads only what git tracks, so it
is refused only where git tracks a listed file under what it searches (or cannot
say what it tracks, or is told to look at untracked files: `--untracked`,
`--no-index`); a listed file git does not track is not read by it, and in a folder
that is no repository it reads nothing (unless `--no-index`). The
other files beside a listed one are used as before, and listing the folder's
names passes (`ls`, `Glob`). The refusal names the table and nothing of the
file. A line that cannot be read refuses every call but one on the table.

A glob that matches 64 files or fewer is matched out, and each file it
matches is asked about. One that matches more is compared with the lines of
the table instead, name by name and as deep as both go. The call is refused
when the glob can match a listed path, something under a listed folder, or a
folder that holds a listed path: with `~/services/board/files` listed, a
glob of everything in `~/services` can match the folder `board`. A glob that
can match none of these passes, however many files it matches and wherever it
starts. One with `**` is read as everything under the folder it starts in.

Starting the service needs none of this: `launchctl kickstart` and
`launchctl bootstrap <plist>` name no listed file.

Keep what is listed in a folder of its own, away from the folders sessions
search: a recursive search of any folder above it is refused.

Not seen: a path put together only while the command runs; a program the guard
does not know to read a whole folder (`aws s3 sync <folder>`, a backup tool, a
container's mount); a recursive copy or an unpacking *into* the folder; and
what the service itself prints or serves.

#### Folders nothing is put into

Some folders are a person's own place to put things: a download folder, a
desktop. `no-put.txt`, among the guard's entry settings, lists them, one folder
a line, from `/` or `~/`:

```
# no-put.txt
~/inbox
~/shared/drop        # a folder people hand files over in
```

No session writes, makes or copies anything into a listed folder or anywhere
under it, whatever it has read and wherever it works, with no approval that lets
it through (`agent-hooks/claude-code/no_put.py`). Refused: the file tools; a
command's redirection, `tee`, `touch`, `cp`, `mv`, `ditto`, `rsync`, `install`,
`ln`, `mkdir`, a download, an unpacking or an archive put there, `git init`,
`git clone` and `git worktree add`; and what code and scripts are read to write.
Where a link leads is what counts, so a link or a `..` into the folder is refused
too. Reading, listing and opening what is there pass, and so does copying or
moving it out; this setting changes nothing about `rm`.

Code may hand a name to a call the guard does not know, which may read the file
or save one (a reader the table does not list, a document's `save`). Such a call passes where
the named file or folder is there, and is refused where it is not: a new name is
taken for something put there.

Without the file, or with no line in it, nothing changes. A line that cannot be
read refuses every call but a `Read` or an `Edit` of the table. The table is a
setting of the guard, so it is written as the others are.

Passes, though it puts something there:

- a destination known only as the command runs (`> "$out"`, a name taken from the environment);
- a program whose writing the guard's tables do not know (`git archive -o`, `git bundle create`,
  `git format-patch -o`, `gh repo clone`, `gh release download`, `rclone copy`, `aws s3 cp`,
  `screencapture`, `sips --out`, `ffmpeg`, `convert`, `soffice --outdir`, `sqlite3`'s `.output`);
- code calling what the guard does not know with something already there: saving over a file, or
  unpacking into a folder (`extractall`, `shutil.unpack_archive`);
- Python writing or making, from inside a listed folder, a bare name with neither a `/` nor an extension
  (`open("notes", "w")`, `os.mkdir("new")`);
- what an app, a browser or a tool other than the file tools and commands saves.

Refused, though it only reads: Python that moves into a listed folder with `os.chdir`.

#### Writes on this machine

Most writes can be taken back, and reading out of a command where it writes is a guess:
it refuses commands that only read and misses commands that write. `hand-writes.txt`,
among the guard's entry settings, says what the guard does about that
(a sample is `configs/hand-writes.example.txt`):

```
# hand-writes.txt
tell
```

`stop`, or no file, is what the rest of this document describes: every write a
session that read inside an area may not make is refused before the call. A file
that does not hold one line that is `stop` or `tell` is read as `stop`, and a refusal
says why. It is a guard setting: only the guard's own tab writes it.

With `tell`, a write runs and is handed to the check after the call, with the
places the call names and whether there is one it does not say. A place is
**certain** when the call itself says it: a file tool's path, or a word or a
redirection of the command line (a shell's `-c` string and a heredoc fed to a shell
included). A place read out of Python or another language's code, out of a script
the command runs, or out of a value the line does not show is a **guess**.

A session that read inside an area is still refused before the call:

| What | Certain places only |
|---|---|
| a write into the folder of another area: not one the session read, nor one around what it read, nor one its work folder lies in (what the work folder may only read is another's). What `stop` lets through by a declaration still passes | yes |
| a write into a common folder outside the intake boxes (*Intake boxes*) | yes |
| a write into an area's folder by a session that read two areas that do not hold each other | yes |
| a write into a synced folder, which leaves the machine as it is written: `~/Library/Mobile Documents`, `~/Library/CloudStorage`, `~/Dropbox` | yes |
| removing or moving away a file of another area | no: a guess is refused too |
| a write into another area that code may take away: code of another language than Python, or Python that does not parse, names the place (what such code only reads is not told apart) | no: a guess is refused too |
| a write inside a `.git` of another area, or a folder there named `<name>.git` as a bare repository is: a config or a hook there runs before any check after the call | no: a guess is refused too |
| writing over what is already in another area, which does not come back: a file there, a folder there (a copy into it goes over the file of the same name), or a name there that holds a value the line does not show | no: a guess is refused too |
| a write a command makes into a handoff folder the session may not otherwise write (only a file tool's write can be scanned first) | no |

Nothing else changes: commits, pushes and other sends are judged before the call,
those that code runs too (*What code runs*, under *What an agent sends out*),
where `stop` first refuses most of them as a write of that code; reads (but for the
files named
below); the folders nothing is put into, the closed files, the guard's settings, the marks, the transcripts, key
files and hooks; the check of a tab's own folders for a child; and the answer of
`area-guard.py may-write`. A run for another machine is always judged as `stop`.
The words of an area's list are not held against a write here: they are judged where
text leaves, and in a handoff folder.

A file that the check after the call lists as left where it does not belong is not
read by name by a session that lacks a mark of the session that left it. The session
that left it reads it, moves it, trashes it and removes it where one of its own calls made it
(*Left outside*); any other file it is told to put back.

What a `tell` machine does not stop before the call, and only sees after it: a guessed
place that would be refused as a certain one and that the table does not refuse as a
guess, and words of an area written into its own folder.

#### Intake boxes

A boundary that holds others (a company around its clients) has common folders
that every one of them reads from, and what one of them writes there travels to
the next. `intake.txt`, among the guard's entry settings, names the one kind of
folder that work comes in through, a box, and the documents that are nobody's
own work:

```
# intake.txt
acme       ~/org/intake      # the boundary of areas.txt, then a folder inside it
_not-own   */received/*      # what was received: compared with, whoever puts it in
```

A box lies in its boundary and in no other one inside it, a boundary may have
several, and a `file:` line of destinations.txt ending with `copies` must hand
its files to that boundary (`file:~/org/intake/* @here copies`). With no table,
or no line for a boundary, nothing changes.

A table that cannot be read, or a line of neither form, refuses every call but a
Read or an Edit of it. A box that the other settings leave unusable is **shut**:
its folder does not lie in the boundary alone, or no `copies` line holds it. A
session that read an area inside that boundary then writes neither the common
folders nor that folder, and the refusal names the line and why; every other
call goes on. A line naming a boundary areas.txt does not have changes nothing.
`corpus-scan.py --settings` lists each unusable line.

**What may be written.** A session that has read inside an area the boundary is
around writes a folder of the boundary that no repository holds only in a box,
or where a `copies` line holds the file; a `_carries` line does not lift this.
The refusal names the box. A session that read the boundary alone, or nothing,
writes as before; so does a write into another boundary inside it.
Repositories, reads, removals and sends are not touched, and making an empty
folder is not judged.

**What goes into a box** is compared as under any `copies` line, except that a
file made in an area is not compared with itself where it already lies:

- left out for that file alone: documents that say the same as the file, and the
  file a `cp`, `mv`, `ditto` or `install` takes it from, **in one area** — the
  area the source lies in. A copy of it in another area is a hit
- with no source to name (a file tool's write, `rsync`, the look after the call),
  or one that lies in no area compared (a temporary folder, the box itself), the documents that say the same are left out when one area alone holds them,
  and none of them when two or more do
- nothing is left out when the source, or any document that says the same, is
  matched by a `_not-own` line. The pattern is written as a `file:` pattern of
  destinations.txt, without the `file:`, and is matched against the path spelled
  from `~`, from `/`, or from the folder of an area that holds it
- a line another document holds too is refused, as are the word list and the
  identifier shapes, with nothing left out
- a line that no page of the file shows (a title or an author in its properties,
  an outline) is compared with every document, the file's own included
- a file edited in the box no longer says the same as the one it came from: what
  it holds of an area is told or refused. Edit it where it was made and put it in
  again
- a document of a large area that a script moves into the box is not told after the
  call: no document holds its text any more. A `mv` the line shows is judged before

With no `_not-own` line, a whole copy of one area's document is that document and
so passes, but for its part numbers and listed words.

#### What an agent sends out

git and `gh` are not the only ways out: a tool can upload to a service (an MCP
tool, the Artifact tools) and a command can post over the network. The same
hook finds those sends (`agent-hooks/claude-code/outgoing.py`, which reads
Claude Code's calls) and has each judged the way a push is judged, whatever the
session read (`scanners/destinations/send-scan.py`, which any other entry point can call:
`send-scan.py --dest NAME --text FILE`, or `--where NAME`):

- **What the session has read** counts what the call itself reads: a command
  that copies a boundary's file and sends the copy is a send of a session that
  has read there.
- **What code runs**: where a session read inside an area, the command lines code
  runs (`subprocess.run(["curl", "-T", "notes.txt", url])`, `os.system(...)`,
  node's `execSync`) are judged as the same lines typed: `git commit` and `git
  push`, `gh` and the network commands below, from the folder the code runs them
  in (`-C`, `cwd=`, `os.chdir`, a `cd` before the code). Python is followed
  through assignments, loops over lists the code writes out, the arguments of its
  own functions, the path calls (`__file__`, `Path.home()`, `os.path.join`,
  `tempfile`) and `json.dumps` of a value written out. What the code does not hold
  is judged as a `$X` on a typed line is: a commit, a push or a `gh` send from a
  folder or to an address not told is refused and says to write it out. A function
  the code never names is not judged by what only its caller would say. Another
  language's code, and Python that does not parse here, is read for the whole
  strings it hands a shell, for a list of literal words that starts with `git`,
  and for a list of words or a command quoted by marks of its own (`qw(...)`,
  `%w[...]`, `qx{...}`, `%x(...)`); such Python that spells a git commit or push
  in pieces counts as running one. Not seen: a command made in a way that reading
  does not follow (a value another module returns, `getattr`).
  A file of code that such a line starts counts as sending only where it says
  both where and what: a call handed an address written out, or made on a client
  that was, that is handed a body too (`urlopen(url, data=...)`,
  `requests.post(url, json=...)`), or a command it runs that sends (`curl -d
  @notes.txt`). An address it merely holds, which would count for a file typed on
  the command line, is no send there, so a tool that starts another script of
  its own goes on. A folder a shell script makes with `mktemp -d` is told to the
  code it starts, where the variable that holds it is set once, by `mktemp`'s
  output alone or from such a variable (`O="$D/out"`). Not seen in such a file: a send through a library that takes no
  address written out (an SDK's client, `http.client`, a socket).
- **Which files a tool call uploads**: those under an argument that names files
  (`file_path`, `attachments` and the like) and, in a call that does not only
  read, those any other argument is the path of. A value of 64 characters or more
  written as base64 (hex apart) is decoded and read as the file it is. Bytes with
  no text to take out count as a file that cannot be read, unless they open as no
  known file and the value is shorter than 512 (a token, an id). A base64 inside
  a decoded file (a mail's parts) is not decoded again.
- **What is scanned**: every string of the tool call and the contents of the
  local files it uploads (Claude Code's WebFetch and WebSearch included: the
  URL, the prompt and the query reach the service; so are its RemoteTrigger,
  DesignSync, SendToProject and PushNotification, the last judged only where a
  line names it. A DesignSync upload is read from the folder the call is typed
  in, so a plan that names another `localDir`, an upload whose `localPath` is
  not a file there and encoded contents are refused); for `curl` / `wget`, the
  body and the files it sends
  (`-d`, `--data*`, `--json`, `-F`, `-T`, `--post-*`, or `-X POST|PUT|PATCH`),
  and the headers, user agent, referer and cookies written for it. An address is
  read as it is written and as its host reads it (`%20`, `+`). Code that sends
  (`python -c`, a script) is scanned with what it reads of the files it opens:
  those inside a boundary, and every one for a session that has read inside one;
  when it opens a file it does not name, a send outside from a session that has
  read inside a boundary is refused. A variable
  in a program's place (`PY=python3; $PY send.py`) and a folder put in front of
  PATH are followed where the line settles them, `python -m <module> <address>`
  is a send to that address, and `twine upload` and `huggingface-cli upload`
  send the files they name. The body includes what they read from standard input (`@-`, `-T -`) when it comes
  from `< file`, a here-string or a heredoc. A body only known when the command runs —
  a `$(…)` or backtick substitution, a variable this machine's shell fills in, standard
  input from a pipe, a heredoc whose delimiter is not quoted and that holds a `$`, a
  backtick or a backslash the shell takes out, a file named by a pattern the shell expands
  (`*`, `?`, `[ab]`, `{a,b}`), a file the command line writes or that is not there yet, the
  files `find -exec` is handed, or what the shell writes to `/dev/tcp/<host>/<port>` —
  cannot be scanned and is
  refused when it goes to a declared destination; write it to a file and send the file
  instead. Three such forms are read, because the line itself tells what goes: a `for` loop over
  words written out is read round by round, as long as nothing is fed to the loop and its name is set
  nowhere else (`written_loops.py`); a pipe from one plain `cat` of files written out carries those
  files; and a file the line writes from a quoted heredoc and then redirects in holds that text. The
  last two are read only when every command before the send is one that writes no file by itself, and
  then a `<` from a file that is not there, in the line as typed, feeds nothing (`told_inputs.py`).

  Braces that zsh takes stuck to a word are read as it runs them: `{ssh h …` at the head of a command opens a
  group and `key}` closes an open one (`{}`, `{a,b}`, `${T}` and a quoted brace stay words), also where bash would
  take them for words.

  Of an `eval` one of whose words is only known as it runs, the words that can be read are read, each run of
  them as a line of its own and all of them as they stand (`eval "$C" 'ssh h …'`).

  What flows in from outside a send is read in one place. Each command with no input of its own reads what the
  innermost group it stands in is fed (`{ … }`, `( … )`, `for` / `while` / `until` / `select`, `if`, `case`, by a
  redirection after it closes or a pipe before it, and what follows an `exec < file` in the same subshell); a line
  handed on (a substitution, `eval`, `bash -c`, `sh -c`, `find -exec`, a script file run with an input) reads what
  the command that hands it on reads; and the body of a function reads what its calls are fed. `<&N` reads what the
  line puts into that descriptor (`3< file`), and cannot be told where the line puts nothing there. `ssh -n` and
  `ssh -f` take none of what comes from outside. A command is read with every input written for it (`< a < b`, a
  pipe and a `<`), since zsh gives them all one after another where bash gives the last. `<( … )` as an input
  cannot be told. A file the line puts under another name with `cp`, `mv`, `install`, `ln` or `cat … >` before a
  send reads that name is read as what is put there too (`replaced_files.py`), and the send is refused where that
  cannot be read, or is written by the line itself. A file run after a copy onto a name the line took away first
  (`rm -rf out; cp -R pkg out`), or through a relative link put into a folder the line makes, is read as what lands
  there. A file the line writes before `scp` or `rsync` takes it is not
  known. Not read: a descriptor filled on another line than the one that reads it, and a file the line
  overwrites by `echo`, a heredoc or another program before `curl` sends it.
  A file that is there is read with what the line writes into it, and is not known where the line puts
  something else there (`cat x > $S; ssh h ... < y`), nor where the shell fills a part of a heredoc or a here-string
  in with what the line does not hold (`$(cat x)`). A loop that sets a name the shell reads itself
  (`PATH`, `HOME`, `IFS`) is not read round by round. A shell script is read as it stands and once more
  with the words the call hands it written in, so `ssh "$1" ... < "$2"` is judged for that machine and
  that file; a word that is not plain stays not known. A script with functions, `set --`, `getopts` or a
  `shift` in a block is read as it stands alone.
- **What `ssh` carries beside a command** is judged with the send, for `ssh`, `scp`, `sftp` and `rsync`: the text of a
  `-o SetEnv`, a variable the line sets that a `-o SendEnv` names, and a `LANG` or `LC_*` the line sets to something
  else than the name of a language (as many a machine's settings have `ssh` hand those on). `rsync`'s are the options
  of its remote shell (`-e`, `--rsh`, else an `RSYNC_RSH` the line sets). A copy from another machine sends these and
  nothing else. A value there that a variable fills in is left to the send gate, which lets only the name of a
  language go. A variable only the environment or a settings file holds is not read.
- **What only the running line can tell** of an `ssh`, `scp`, `sftp` or `rsync` (`T=/srv; ssh h "ls $T"`,
  `$(...)` in its words, a pipe into it) is judged right before it goes. Where that is the only reason to refuse a command, the guard
  hands Claude Code the command with its send gate ahead of each such program (`updatedInput`;
  `gated_words.py`), and the shell hands the gate the words as it has filled them in. The gate takes in the whole
  input, asks the guard about the call those words and that input make, as if they had been typed in the folder it
  stands in, and only then becomes the program (`send_gate.py`). A command that would pass goes behind the gate too
  where a program that sends to another machine is handed a word with a variable in it, as the shell may hold another value than the line reads
  as; where no gate can be put in, it passes as it did. A loop over words written out needs none where
  every command of the line is one that cannot set a variable (`gated_words.SETS_NOTHING`; a loop with an `sftp` in it
  keeps the gate, since the words of a round do not tell what comes on its input). The `RSYNC_RSH` the line set for an
  `rsync` is judged at the gate as it came out, with the words. A send that is refused there ends the whole line
  (`stop_line.py`), so that nothing goes on as if the send had failed (`ssh ... || ...`), and the reason is told again
  once the call has run; what stood before it in the line has run. How it is judged comes from a note
  the hook leaves among the marks (`send_tickets.py`), so no variable the line sets changes it. A value of a variable
  whose name says it is a secret, or a password in an address, is refused whatever it looks like, and so is a value
  handed on beside the command (`SetEnv`, a `LC_*` that names no language; `gate_checks.py`). The command is refused as before where the program
  is not typed plainly (`/usr/bin/ssh`, `"$S"`, an item of an array), is started elsewhere or as another user (`sudo`),
  or stands in a line inside a quoted word the gate does not reach (below), where a command of the line prints a password or a
  token or reads a `.env`, where one writes a text in another form (`base64`, `gzip` into a pipe), and for a
  destination that needs the operator's order. So is one where a pipe is fed by a program that is not known to leave the
  text as it was (`python3 x.py |`, `true |`) or that may never end (`tail -f`); where nothing refuses that command
  ahead of the run, the program so fed gets a gate that leaves its input alone (`--input-unread`):
  the words and the environment are judged, the input is neither read nor held back, and a machine a line names, told
  only as the line runs, is refused.
  A file the line writes, copies or reads by a name it only has as it runs (`> "$F"`, `< "$S"`) may be any the line
  sends, so those sends go behind the gate too (not where the value is written ahead of every command of the line and
  none of them can set a variable); and so does a `bash` whose script the line writes with what it does
  not hold, names by a filled word, or hands on to be run (`bash outer.sh "$D/x.sh"`). A script that lay on the disk
  before the call is not asked that of its own writes: it writes where its variables say all the time
  (`> "${WORK}/out"`), and one that so makes another script it then runs is not gated for it. At the gate a script that is
  no file of its own (`/dev/stdin`, a pipe) is refused.
  A script in a file is let run the same way: the gate stands before the `bash` that runs it (`bash run.sh words`),
  asks the guard about the script with the words it is handed, and starts it with functions named `ssh`, `scp`,
  `sftp` and `rsync` that come back to the gate (`BASH_ENV`). A script that runs one of them past a function
  (`exec ssh`,
  `nohup ssh`, `unset -f ssh`, a function of its own by that name), or a shell other than `bash`, is refused as before.
  Once the command has run, the agent is told where the gate was not in it after all (`gate_after.py`): what it sent
  was judged by nobody.
  A command that would pass with no gate in it, names `ssh`, `scp`, `sftp` or `rsync`, and either has a shell run what
  it hands on (a shell's name, `eval`, `source`, `.`, `alias`), or sends to another machine (`ssh`, `sftp`, a word
  such as `host:path`) and either hands its environment on (`export`, `declare -x`, `set -a`) or hands code to a
  python, perl, ruby or node (`-c`, `-e`) beside a sender typed outside quotes (`gated_words.catchable`) is run with four such functions read at its head
  (`. <file>; export BASH_ENV=<file>; <the line as typed>`), so its shell and every bash under it send through the
  gate, a `bash -c`, a bash fed by a pipe or a file, an `eval` of a variable among them. There a value handed on beside
  the command (a `LANG` or `LC_*` that names no language, a `SetEnv`, a variable a `SendEnv` names) is judged by what
  it holds and not refused for being there, and the input is left untouched at a machine no line names, except that of
  an `sftp`, whose commands come on it and are read. An `RSYNC_RSH` the line set is judged as a command line. The program is
  the one the line's own `PATH` finds. A run that outlasts its note (24 hours) is still looked at for a secret by its
  variable's name or a password in an address, and for nothing else. Where the file of the functions cannot be written
  the line is not run; where it cannot be read as the line runs, the line runs as typed. Not read there, so that a key
  goes as it did before:
  - `env ssh`, `env -i`
  - `command ssh`
  - `nohup ssh`, `timeout 5 ssh` and any other program that starts `ssh` itself
  - `xargs ssh`, `find -exec ssh`
  - `ssh` named by its path (`/usr/bin/ssh`), typed in the line too, at a machine no line names
  - `sh -c`, `dash -c`
  - `zsh -c`
  - `bash -p`, `bash --posix`, `bash -i`
  - a python's `subprocess`, or any other program that starts `ssh` with no bash between
  - a bash function of the line's own named `ssh`, `scp`, `sftp` or `rsync`, and a `BASH_ENV` the line sets
  - the input of `ssh`, such as a text one `echo` pipes into another, at a machine no line names (a secret key
    written there, or handed there in a variable, is still looked for, as the line is judged)
- **What a shell fills into code another shell runs** is a value there, never the name the line writes
  (`T=$(cat k); bash -c "ssh h 'echo $T'"`). The code a line hands on (the words of an `eval` or of a shell, what
  `echo` and `printf` print into a pipe or a file) is read once more with an unknown word in each such place
  (`gated_words.marked`), but for variables the line settles; a send that holds the word is not told. The gate stands
  ahead of a `bash -c`, and of a bash `echo` or `printf` pipes into, where such code sends, and judges the sends as the
  run makes them. It cannot stand ahead of `eval`, `source`, `sh -c`, `zsh -c`, `bash -lc` or `/bin/bash -c`: for a
  machine a line names those are refused, with the advice to send on a line of its own. Where nothing is refused, the
  functions at the line's head (above) judge what a bash among them sends as it runs; what those do not reach is
  listed there.
  A key written as who signs in at a machine (`-l`, `user@`, `-o User=`, a jump's), in the path a `scp` or `rsync`
  lands at or in the destination of an `sftp` is looked for too, and only a key: neither is held to a word list. So is
  a key among the words an `echo` or a `printf` pipes into an `ssh` or `nc`, as the line is judged; and where the line
  starts another shell or hands it code (`bash -c`, `sh -c`, `eval`), the values it hands there (set ahead of a
  program, exported, or set inside that code) are written in and what an `ssh` or `nc` then sends is looked at for a
  key. Not read there: a value that holds a quote, `$`, `;` or another sign of the shell, one a command or a file
  gives, and the contents of a script file. What `ssh` takes beside a command of the variables a line so hands on (a
  `LANG` or `LC_*` that names no language, one a `SendEnv` there names) is looked at for a key too, where the code of
  that shell names none of them (`LC_X=<key> sh -c 'ssh h uptime'`), for `ssh`, `scp`, `rsync` and `sftp`, in any
  shell the line starts. Not read:
  the login and path of a copy taken from another machine (`scp <user>@h:<path> .`).
- **Where a file is looked for**: a relative file name, in `curl` and in every command below, is looked for in
  every folder the command may stand in: the folder the line starts in, and the folder of each `cd` and
  `pushd` written before it (`_common/command_folder.py`). A `cd` in a subshell, a pipeline, the
  background, a function that is not called, or one that fails or does not run does not move the
  shell that goes on, and the reader does not tell those from one that does, so the folders it has not
  followed stay in the set. Every file found at that name is scanned, in each of the folders:
  `cd sub && scp a.tar host:/x/` scans the `a.tar` in `sub` and the one in the start folder, and a
  line that keeps two files of a name apart by a `cd` is refused when either is private. A name that
  is in none of them is a file that is not there, and cannot be scanned. A `cd` inside a `$(…)`,
  backtick or process substitution runs in a shell of its own and moves nothing outside it
  (`HERE="$(cd "$(dirname "$0")" && pwd)"; scp a.tar host:/x/` sends the start folder's `a.tar`);
  the commands inside it see it. After a `cd` to a folder only known when the command runs (`cd "$X"`,
  `cd $(…)`, `cd -`, `popd`) or not there yet, a relative name cannot be scanned. Where the line sets the
  variable to a value written out (`D=/a; cd "$D"`), what is run there is read in that folder too, and a relative
  name still cannot be scanned: the shell has more ways to set `D` anew than are read. A file of code run
  by a relative name (`bash run.sh`, `python3 tool.py`, `source env.sh`, or a program named by a path from
  the folder, as in a `./` or a `scripts/` path, whose name ends as a file of code does, such as `.sh` or
  `.py`) is read in the folders known before that `cd`, and is
  refused when none of them holds it, as it may be in the folder the `cd` goes to; run it by its absolute
  path or write the folder out. A name the shell fills in (`"$ROOT/lib.sh"`) is not taken for a relative
  one, and a file of the same name in the folder the `cd` goes to, with other contents, is not read. A
  program named by a path with no such ending (a build's output, the `python` of a virtual
  environment) is not refused: it may be machine code, which is not read wherever it is, and a script
  without an ending found nowhere passes as before.
  Two things widen where a relative name is looked for, and refuse nothing more. A `cd` (or `pushd`) to
  `$(git rev-parse --show-toplevel)` goes to the root of the git repository each folder of the set is
  in, found by looking up for a `.git` folder or file (git is not run), so those roots join the set and
  it stays known. In a file of code the guard reads, a `cd` only known as it runs may go to the folder
  the file is in or any one above it up to the root of its repository (`ROOT="$(cd "$(dirname "$0")"/..
  && pwd)"; cd "$ROOT"`), so a relative name there is looked for in those too, and every file found is
  read; the command line itself is not given those folders. The files are
  read as they are before the line runs, so a file the line writes and then sends is the one already
  at that name: `cd sub && cp a.txt new.txt && scp new.txt host:/x/` scans only a `new.txt` the start
  folder holds from before, and passes when that one is clean. A `$` inside
  single quotes is sent as written (the remote shell fills it in),
  and a variable the command line set to a literal before (`S=/a; ssh h < $S/x`) is
  written out. The command line is read as Bash runs it (`_common/shell_commands.py`):
  a send inside a loop, a condition, a `{ … }` group, a function, a `coproc`, a `$(…)` or
  backtick substitution (inside double quotes, `$((…))` and `${…}` too), a process
  substitution, after an assignment, behind a program that runs the next words (`sudo`,
  `env`, `timeout`, `nohup`, `nice`, `xargs`, …), in `eval`, `trap`, `watch` or GNU `parallel`, after `find -exec`,
  or in a command ssh runs on this machine (`-o ProxyCommand=…`, `LocalCommand`, rsync's
  remote shell: `-e`, `--rsh`, else an `RSYNC_RSH` the line sets) is read like one standing alone.
  Other network commands are read the same way: `scp` / `rsync` (the local
  files copied to a remote host, a host in brackets (`[host]:path`) read as the host; a folder
  counts as a file that cannot be scanned, and the files under it are read besides, as far as the limits of a zip
  reach, so that a key in one stops the send, those behind a link to a folder where the copy takes what the link leads to
  (`scp -r`, `rsync -L` and its kind, and in a copy to a bucket or a remote `aws s3 cp --recursive` / `sync` unless
  `--no-follow-symlinks`, and `rclone -L`); what an `rsync` leaves out by an `--exclude` or `--exclude-from` written
  out, a name or a `*`, is not read, unless another rule or a variable may send it after all), `ssh` / `nc` (the remote command and standard input), `mail` /
  `mailx` / `sendmail` (subject, body and attachments, named `mail:<domain>`),
  HTTPie (`http` / `https` / `xh`: request items and uploaded files),
  `websocat` / `wscat` (standard input and the message given to send),
  `aws s3` / `gcloud storage` / `gsutil` / `rclone` (local sources copied to
  `s3:<bucket>`, `gs:<bucket>` or `rclone:<remote>`, wherever the options stand and
  with a place the line keeps in a variable written out; the value of an option the
  program table lists is not taken for a file), and `aws s3api` (the file given as
  the body of an object). Where the line does not tell the place
  (`"$DEST"`), what can be read is judged as sent to `s3:?`, `gs:?` or `rclone:?`.
  `socat` to
  another host is refused, since what it sends is only known as it runs, and so is `sftp` with no `-b` to a host a
  line names. Otherwise what `sftp` is handed is judged as what goes: its commands (the file `-b` names, else standard
  input) and what `ssh` carries beside them; where the line does not tell them, the send gate judges them. A host that
  is blocked for sending takes neither, nor does anything go by way of one: a blocked jump host (`-J`,
  `-o ProxyJump`) of `sftp`, `scp` or an `rsync` over `ssh` stops the send. A machine written as an address
  (`sftp://`, `ssh://`) is judged by its host, and a dot at the end of a host (`blocked.`) is not part of its name. A `!` line of the commands, where the line tells them, and the command
  of `-D` run on this machine and are read as command lines of their own (`-D` with no shell between, as `sftp`
  starts it). Not read: the files the commands upload (`put`), the program `-S` names (`sftp` runs the whole value
  as one program's name, so nothing written in it is sent; what that program does is not read), a `-b` file that is
  only there as the line runs (`<( … )`), what a jump host is sent as words (only a key and whether it is blocked),
  and a `!` line of commands the line does not tell (a pipe from another program).
  A recipe that `make` runs is read as a typed line where it, a file it runs, or a
  recipe it has `make` run spells `scp`, `sftp` or `rsync`: the recipes of the
  targets the call names and of what they need. Under `-C` two makefiles are read,
  that of the folder `-C` leads to and that of the folder the call is made from, each
  with its paths taken from its own folder: the line may put the former there before
  `make` runs. Every recipe of a makefile is read where which ones run cannot be
  told: under `-C`, and where a recipe calls `make` by a variable whose value is not read (`M := $(shell echo
  make)`). Not read: a copy that a script of another language starts through a
  further script.
  A folder on another machine joins an area with a `host:<host>:<path>` root
  on the area's line in `areas.txt` (`client host:build1:/srv/work/acme`; the
  area needs a folder on this machine too, which holds the text scanned). A
  root under that machine's home is written as a command names it
  (`client host:build1:~/acme-link`): it is matched as written, so a link in
  the home that leads into the folder takes a root of its own, and `scp
  build1:acme-link/x` (a path the home holds) counts as `~/acme-link/x`. A
  `scp` / `rsync` landing in it, a `git push` to a repository in it
  (`build1:/srv/work/acme/x.git`, `ssh://build1/srv/work/acme/x.git`), or an
  `ssh` command whose command or standard input names a path in it, is a send
  into that area (`corpus-scan.py --where --dest <url>` names the area's folder
  here); a path in no root is
  judged by the machine's own `host:<host>` line. An `ssh` command is a send into
  the area alone only while it writes into such folders or only reads them
  (`remote_writes.py`): one that writes elsewhere, mentions the folder in an
  argument, a comment or its input, takes something beside the command, or runs
  what cannot be told to stay there (another program, a variable or a
  substitution) is judged by the machine's own line as well. A `git push` to a
  machine no root is on is a send outside every area, and what a remote there
  holds is not taken as sent already. Naming such a path marks an
  agent session as naming a folder here does.
  Every host a `curl` pattern stands for (`{a,b}`, `[1-3]`) is a destination, and
  a variable whose value the command line leaves in no doubt (a literal, `$HOME`,
  `$PWD`, and a value built from them) is written out in the machine and the paths
  of `scp`, `rsync` and `ssh`. A destination only known when the command runs (a
  remote path whose machine such a variable does not give, `"$H:file"`), and an
  address whose hosts cannot be listed or read, is `host:?`, treated like any
  destination no line declares: only a line that matches it, such as `*`, holds it.
  Code written into the command — `python -c`, `node -e`, a heredoc fed to an
  interpreter — sends to each host a URL in it names, carrying the code. Python
  code that can only compute and read or write this machine's files (it imports
  only such modules, names no `eval`, `exec`, `getattr` or dunder, hands on no
  function it does not know, and every call in it is one the file-write reader
  knows, read as above, or one that makes, copies, moves or removes the local
  files and folders it is handed, such as `os.makedirs` or `shutil.copy`, or tells the home or the
  working folder, `Path.home()` and `Path.cwd()`) sends nothing: a URL in it is text it holds, such as one
  it writes into a local file. When code is counted as sending, the refusal
  says why on a line of its own: the first call, import or name that may reach
  past this machine, or that the interpreter is not Python. A
  shell's `-c` string is read as a command line of its own. A script for
  `osascript` (its `-e` lines, or one fed on standard input) sends Apple events
  to each application it names, `app:<name>` in lower case (`tell application
  "Calendar"` and `Application("com.apple.iCal")` name `app:calendar` and
  `app:com.apple.ical`), carrying the script; one piped in from another command
  goes to `app:?`, since it is only known as it runs, and one in a text file
  the command names is read from the file. A file of code the command hands to
  a program is read as that code written into the command (a shell script as a
  command line, an interpreter's file as its `-c` code; see *A script in a
  file*). A command not listed here is not read.
  The text of an Office document or a PDF is taken out of it first. Of an Office
  document that is also what no page shows: the title, the author and the list of
  slide titles in its properties, comments, alternative text, the names of sheets
  and sections, links that lead outside, and the text of the documents embedded in
  it (the workbook behind a chart). Of a PDF that is also the fields of its
  information dictionary (title, author, subject, keywords and what an
  application adds), its XMP metadata, the titles of its outline and where its
  links lead, read with `pdfinfo` and `pdftohtml`; a part of these that cannot
  be read counts as unread, and the rest is still judged. A `.zip` is opened in memory, nothing written to
  disk, and each file in it is read as it would be alone, with the names and
  comments in the zip; a zip inside it is opened too. Text in it that is not
  UTF-8 is read as cp932 as well. The `.DS_Store` and `._` files macOS adds are
  read for the strings they keep (names of files, also of ones gone, Finder
  comments, where a download came from), as UTF-8 and as UTF-16BE. What can be
  read of a zip is judged, and a file in it that gives no text counts as unread,
  as does a folder entry (a name ending in `/`) that holds bytes: a refusal
  names the first three. A zip whose files are all read and hold nothing refused
  passes from a session that has read inside an area too, as a text file does.
  A zip counts as unscanned as a whole past a limit: zips
  nested more than 2 deep, more than 2000 files, more than 64 MB once opened,
  more than 8 MB of text, or more than 60s of reading (a PDF gets what is left
  of it, and what was read in time is still judged). It does too when a byte of
  it, or of a zip inside it, belongs to no part of the zip's structure (bytes
  before, between or after its entries and records, an entry the central
  directory does not name, bytes after the deflate stream of an entry); its files
  are still judged. The extra fields of its entries that hold more than times,
  ids and sizes are read for their strings. A `.zip` that does not open as a zip,
  inside another or alone, counts as unread, and what reads as text in it is
  judged. A file
  whose text cannot be taken out (over 8 MB, or not text, like an image)
  cannot be scanned: it is refused once the session has read inside an area,
  or when the file itself sits inside one, and passes otherwise.
  A reading call (a tool whose name says it reads: the first verb among the
  words of its name, joined by `_`, `-` or case, is get, list, search, read,
  fetch, query, view, find, export, ...; `notion-search` reads,
  `slack_update_list` and `notion-update-view` write) still hands the service its own
  strings, such as a search term, so those are scanned; the files it names are
  not uploaded and not read, and a service blocked for sending still takes
  reads, judged as outside every area. A fetch without a body is a reading
  call whose payload is its URL, decoded (a query string reaches the host).
  A POST to a host whose path reads is a reading call too: a word of the path
  is a verb that reads and none is one that writes, split as a tool's name is
  (`/v1/search`, `/v1/databases/<id>/query`, `search.messages`), since an API
  that searches with a body takes it by POST. Its payload is its body and its
  URL. A path with no such verb (`/v1/pages`, `/graphql`), PUT, PATCH and
  DELETE send, and so does any call to an endpoint of this machine. A reading
  call to a destination held to an order needs no order, and since the
  operator does not see it, its strings are compared with the private
  documents as well as the word list.
  A local path among a call's arguments — a file to upload, a folder to save
  into — is not scanned as text: the service receives the file, not its name.
  An argument whose name says id (`id`, `file_id`, `fileId`, `ids`) names an
  object the service already holds, such as the file to read or the page to
  write to. When its value is one word of ASCII it is not compared with the
  private documents: a file id that one of them links to can be used to open
  that file. It is still read against the word list, and the same id as a
  search term, or the whole link under another argument, is text like any
  other.
  Anything sent to the loopback host is not a send, unless a line names it
  (see *What stays on this machine* below).
- **A line that cannot be split** into its commands (a quote or a bracket that does not close as the reader takes it)
  and that names a program that sends, in the command or in a script it runs, is refused: a shell may read it otherwise
  and run it. `git` and `gh` are left out, as what they send is judged when it goes.
- **Against what**: the private-document scan compares the payload with the
  areas its destination sits outside of, exactly as for a push; a destination
  outside every area also gets the word-list scan, as a public repository does,
  and one inside an area gets that area's own word list when the machine keeps
  one beside the master (`company.txt` next to `master.txt`: the company takes
  real names but not the operator's handles).
- **Public names in a web search or a fetch**: a company's name is public and is
  on the word list all the same, so a search for it would be refused.
  `$GUARD_CONFIG_DIR/public-names.txt` lists such names, one a line (a line
  starting with `#` is a comment), and is a setting of the guard like the others.
  In a call of Claude Code's WebSearch or WebFetch, a hit of the word list whose
  whole text is one of those lines, in either case, is not counted. A longer hit
  is (a row that reads on past the name), so is a hit of any other word, in the
  same line as well, and the private-document scan stands. A hit is what the row
  of the list matched: where that row matches the name alone, a longer word or a
  host name that holds the name passes with it. In the host of a mail address a
  listed name is counted as ever, as the address names a person
  (`someone@name.example`, a full-width sign, `%40` in a URL); `@name` on its
  own and `name@example.com` pass, and an address spelled out in words is not
  looked for. Every other send is judged as
  without the file, a command that reaches the same host included (`curl`, `gh`),
  and so are commits and pushes. With no file, nothing changes.
- **Which words may go where**: a table built from the word lists and `destinations.txt` gives
  each list with the destinations it is held to, and each word with the lists that stop it and the
  places it passes. A send into an area takes that area's own list; a write into its folders takes
  the lists of the areas around it too. The guard writes one table per area into the folder of word
  tables beside the marks (`<root>/state/guard/word-tables/` under a platform root, `~/.cache/word-tables/`
  without one): `<area>.txt` shows that area and the areas around it, and `_none.txt` shows the
  operator's list alone, for a session that works in no area. A word-list refusal (a send, a write
  into an area, a commit's scan) ends with the file to read: the table of the innermost area that
  holds the session's `GUARD_WORK_FOLDER`, or `_none.txt`. The scan of a commit, which does not read
  the areas, names the folder and how the file in it is picked. A session opens a table as a file
  inside its area, so it reads only the tables of the areas it may read, and writes or removes none
  of them, as with the marks. A walk that only writes out names (`find`, `ls -R`) over the folder
  reads none of them, a table's name being its area's, while nothing but the screen, or a program
  that passes on or counts lines (`head`, `tail`, `wc`, `sort`, `uniq`, `grep` without `-r`), can
  take those names: with a redirection, a substitution, a loop or any other program on the line,
  the tables count as read. The install writes the tables (`area-guard.py export-words`), and a
  refusal writes them again when a word list, an areas file, a destinations file or a tier's
  `boundary.txt` is newer than the table it names. `area-guard.py words` prints the table for the areas the shell's
  `GUARD_WORK_FOLDER` may read, all of them with none named: it is the operator's to run, as an
  agent does not run the guard's own code.
- **Where a destination sits** is declared per machine in
  `$GUARD_CONFIG_DIR/destinations.txt`, first match winning:

  ```
  # pattern                 area [+area]... | outside | block   [order]
  mcp__*drive*              company     # company text may go there, a client's may not
  local:9999/*              company +lab    # the company's, and the lab's text may go there too
  host:*.corp.example.com   company
  browser:*.corp.example.com company    # a browser tool typing into a page there
  *slack*                   block       # sending refused outright; reading still works
  *chat*                    company order   # each send needs the operator's order
  repo:my-account/*         outside     # a push or gh call to these GitHub repositories, private or not
  repo:my-company/*         company     # the company's organization: its repositories belong to the company
  app:calendar              personal    # an osascript script that writes to the Calendar app
  ```

  A `repo:` line naming an area says who owns the repositories; one GitHub answers
  is public is outside every area whatever the line says. A private one
  cloned inside that area sits where its clone is, and the owner's text is its
  own too: a client's repository in the company's organization, cloned in the
  client's folder, takes the client's text and the company's, and still not
  another client's. One cloned elsewhere sits in the declared area.

  The pattern is a glob over the tool name, over `host:<name>` for a
  network command (and for a WebFetch of that host, when a `host:` line names
  it: `host:*.example.com company` lets a session that reads the company read
  the company's own pages), over `repo:<owner>/<name>` for a GitHub repository a push
  or a `gh` call sends to, over `app:<name>` for an application an `osascript`
  script names, or over `browser:<host>` for a browser tool (an MCP call
  naming a `tabId`) whose tab this session opened at a page there; a tab it did
  not open stays named by the tool, and one opened at a page keeps that host
  after a click takes it elsewhere. A line naming an unknown area stops every
  send until it is fixed, and so does any other word after it than `+<area>`
  and `order` (on a `file:` line also `copies`, see below), or `block order`.

  **`+<area>`** after the line's area lets the destination take the text of an
  area within it too (a team's tracker that one group inside the company writes
  its tasks into): that area's documents and identifier shapes pass there as
  they would at a destination inside it, and those of every other area within
  still do not. It widens what may be sent and nothing else: who reads inside by
  reaching the destination, and which word list it gets, stay the line's area's.
  So every session that reads the destination as the line's area sees that
  text without being marked for the area it came from: write a `+<area>` only
  when all of them may read it, say why in a comment above the line, and give a
  client's text a destination of its own rather than a `+<client>` on one
  that other clients read.
  A `+<area>` that is not within the line's area, that stands after `order`, or
  that sits on an `outside`, `block`, `unmarked` or `repo:` line stops every
  send until it is fixed (in an area's own file it is left out and named by
  `corpus-scan.py --settings`). Install a guard that reads `+<area>` before
  writing one: an older one stops every send on such a line in the machine's
  file, and skips such a line in an area's own file, which leaves its
  destination undeclared and unscanned.

  On a `repo:` line the third word `order` holds a push that **rewrites that
  repository's default branch** to the operator's own hand (*A change an agent does not make*,
  below); every other push goes as before:

  ```
  repo:my-company/*         company order   # a forced push or a deletion of main there is the operator's own to make
  ```

  The first `repo:` line that fits the repository decides, the machine's lines
  before an area's own. Where some line says `order` and the repository a push
  goes to cannot be told, the push is held as if its line said so; a place known
  not to be on GitHub (a folder, another host) is not. Two checks hold it: area-guard.py, which reads the
  command line before it runs (see below), and the pre-push hook, which sees what
  the command line did not show.

  A host written as a number is also read as the address it is, and so is a
  `host:` line written as one (an IPv6 address may stand in brackets). This
  reading only blocks: an address whose first line is `block` is blocked
  however it is spelled, and nothing is placed in an area by it. A root on
  another machine is still matched as it is written.

  **A destination no line names is undeclared.** From a session that has read
  inside no boundary it passes, unscanned: a build machine or an internal
  service is not stopped for being unlisted. From a session that has read inside
  one (what the call itself reads counts), what goes there is scanned as a send
  outside every area, and only a hit refuses it: a copy of a boundary's
  document, one of its identifier shapes, or a word of the word list. What
  cannot be told or read passes there (a body out of a pipe, a variable, a file
  with no text). One thing stays from every session: what `ssh`, `scp`, `sftp` or `rsync`
  hands such a machine and cannot be told, in a line that prints a key
  (`gh auth token`, `pass show`) or writes a text in another form (`base64`),
  since the send gate is put into no such line. The path a reading call looks at in an rclone remote, and the
  words it looks for on the page a browser tab shows, reach nobody else and pass
  there; one that names an address (for rclone, also one a flag or a setting of
  the remote gives) is scanned whole. A search of a connected
  service is scanned (some search public pages): a line names the services that
  are the operator's own.
  The `action_summary` of Claude in Chrome's tools is a note for the operator's
  screen, handed to no page, and is not read as sent.
  A host that an area's `host:<host>:<path>` root names is judged
  as a send into that area. Names that stay on this machine are left alone
  (`local:`, `app:`, the loopback host), and so is `PushNotification`, which
  reaches the operator's own devices. In a command typed on another machine or
  into a terminal (`ssh`, `tmux send-keys`), a word that is a path is not
  compared there, since it names a folder of that place. Code is judged there
  by what it hands to the address, not by all it holds: the text and the files
  that reach a call given an address, followed through assignments, `with`,
  loops, a client made with the address and the functions the code defines
  (`handed_to_addresses.py`). So a script that names a client in a comment and
  fetches a page goes, and so does one that writes a page linking to one. What
  cannot be followed passes: an address put together from a variable of the
  environment, a method of an object kept in another object, and code of another
  language out of a file (typed in the command, it is judged as a whole when it
  calls out: `fetch(`, `https.request`). A name under a host a line names
  (`<words>.api.example.com` under a `host:api.example.com` line) is judged for
  its words, whatever the session has read. What publishes to the internet or
  to a personal account is outside every area with no line — the Artifact
  tools, built in or over MCP (`mcp__claude-artifacts__*`), WebFetch,
  WebSearch, claude.ai's connectors (`mcp__claude_ai_*`), RemoteTrigger,
  DesignSync and SendToProject;
  a line in the file overrides that. To hold every other destination to the
  scan, end the file with `* outside`.

  A refusal by the word list names the word it hit and the line it sits on
  (`line 2: word list '<word>' in '<text around it>'`, the first five), as a
  refusal by the private-document scan names the run: the agent rewrites that
  word.

#### A file left for the operator to hand to people

Some files reach people through the operator's own hands: a folder whose files
the operator attaches or uploads. A `file:` line of destinations.txt names them
(`~` stands for the home folder, `*` reaches into subfolders):

```
# pattern                        area       third word
file:~/handout/*                 company               # the company's word list
file:~/org/*handout/*            @here      copies     # nothing of another area's
file:~/outbox/acme/*             client-a   copies     # the recipient named
```

A file tool's write there is judged before it is made, and a file another call
changed there is judged after it (`handed.py`), which reports it and leaves it
where it is. Such a file gets the area's word list and not the private-document
scan, unless its line ends with `copies`. What can be read of a file is judged, a
zip file by file, and what should give text and does not is reported, a `.zip`
that does not open as one among it; a file with no words to take out (an image, a
disk image), alone or in a zip, passes. A zip too large to be read here (below) is
not reported under a line without `copies`: a large download may lie there without
being handed on. One holding zips nested deeper than is opened is reported there
too, as not looked at all the way inside.

While `destinations.txt` cannot be read for a file, the look tells once what it still can of it and keeps the
file held, so it is judged when the table is mended.

A file is recorded as judged once what the look found is kept: a look that stops
before that judges it again when its sheet is looked at again. A look that fails is
named in place of what it would have found, beside what the other looks found; it takes
none of its files for judged, and the next call's look begins where it did, once. What a
look made in front found is kept before the look into area folders runs, and when that
look fails or cuts the check off, what was found is still told.

A link in such a folder is judged by the path written in it and, where it leads
to a file, by that file, wherever the file lies; a link to a folder or to nothing
by the path alone. The path takes the word list of the area handed to (under a
`copies` line the names and identifier shapes of other areas as well), but not the
word list where the link leads into an agent's own folder or the platform's settings.
A link counts as changed when it or what it leads to does, so one put there to an old
file is told, and it is not told again until one of the two changes.

The texts of the files a call left are scanned together, one scan of each kind
for all the files of a destination, and each file is told as it would be alone.
Every file refused is named in the reply, however many, since a change is told
once: what is hit in one hides nothing in another, and when a scan cannot judge,
the hits before it are told and the files it left are named as ones it could not.
A file the shared scan could not read or judge is judged by itself. A text the
word-list scan would read otherwise than line by line (one holding a NUL, or
starting as a zip does) is scanned apart from the others and, under a `copies`
line, read line by line there, a NUL taken for a space.

A line may name a folder of one name wherever it stands (`file:~/org/*handout/*`). The
tree around such folders is not walked after each call: the folders are kept in a list
(`<marks folder>/handed/folders.json`, `handed_folders.py`), and only those are looked
through. A folder a call names is on the list at once. Any other new one is found by a
look that runs on its own, every six hours or when a call names such a folder through a
value the line does not show, and its files are told after the next call; where the whole
tree is small, the look is made at every call. A word that only looks like such a folder
(`grep handout`) asks for a look too, so the looks calls ask for stand apart by 20 times
what the last one took. The walk after a call ends after 3 seconds whatever the lines
say. A note names the folders it left, once to a session, and a later call looks
at them first, from the time they were left out (`unwalked_folders.py`).

**`copies`** holds the file to the private documents and the identifier shapes
too. The line's area is who the file is handed to: that area's text and that of
the areas around it (the company around a client) pass, and the text of every
other area is refused; a file handed to the company holds no client's. A name of
an area the recipient does not sit in is refused as well, whether or not a word
list holds it (a `_shows` name excepted, and what goes into an intake box, which
is held to its documents). **`@here`**
in the area's place is the innermost area holding the file's folder, so one line
serves a folder of the same name in every area. A file it matches that no area
holds is refused until the line is fixed. Under such a line:

- the files a `cp`, `mv`, `ditto`, `rsync` or `install` would put there are
  judged before the command runs, when each source is there and named by words
  the line leaves in no doubt (`placed_copies.py`). A file a program writes, a
  source the same line makes, a file from another machine or an archive being
  made, and a command another command runs (`bash -c`, a script) are judged
  after the call. A link copied as what it leads to (`cp`, `install`) is judged
  as that file. One that lands as a link (`mv`; `cp -P`, `-R`, `-r` or `-a`;
  `rsync -l` or `-a`; a link in a folder `ditto` copies) is judged by the path
  written in it and by the file it leads to. A file named by itself out of an
  app bundle is judged as the same file anywhere else. A file of a folder being copied is in an app where it is one
  once it has landed, as the later look finds it: an app inside the folder, or
  the folder itself, stays one where its new name and contents make it one, and
  an app it is put into counts; an app the folder was only taken out of does not
- that later look takes a file as changed when anything about it changed, not
  only its content: one moved there or copied with its old time kept is told,
  and so are the files of a folder moved there whole. Opening or renaming a file
  has it judged again, which says nothing unless it holds a hit. A file carrying
  a download's quarantine mark is judged too, so another area's document moved
  straight from the downloads is seen
- **a program, and what comes packed with one**, is looked through for the names
  and identifier shapes of other areas, not compared with their documents (see
  below)
- any other file with no text to take out is refused, whatever the session has
  read. Pictures, video and sound (`.png`,
  `.jpg`, `.heic`, `.mp4`, `.mov`, `.mp3`, `.wav` and the like) pass, and what
  they show and say is not read. A zip is held to the same file by file: it
  passes when its text does and every file in it that cannot be read is a
  picture, video or sound; of the files macOS writes of itself (`.DS_Store`, the
  `._` files) the strings are judged, and none counts as unreadable. A refusal
  says how many files in it could not be read, never their names
- a file going into an intake box is not compared with itself where it already
  lies (see *Intake boxes*)
- a refusal names the file and the line numbers of its text, never the words,
  the text they stand in or another area. The word list of the area handed to
  holds, or that of the nearest area around it that keeps one
- a sentence of a shared template that another area's documents also hold is
  refused like the rest of them. To let it through, put a copy of the
  template's words in a folder `background.txt` lists, as a text file (`.md`,
  `.txt`, `.rst`): a presentation or another binary there is not read into the
  public text

`@here` and `copies` are read in the machine's own destinations.txt only, and
stand on `file:` lines only; written anywhere else they stop every send until
the line is fixed (in an area's own file the line is skipped and named).

**Programs and packed files.** Under a `copies` line an app bundle (`.app` with
its `Info.plist`), an executable or library (Mach-O, ELF, PE, WebAssembly, told
by its first bytes), a disk image (`.dmg`, `.iso`: mounted read-only where no
window shows it), an installer package (`.pkg`, unpacked without running its
scripts), a tar or a `.gz`, and a `.jar`, `.apk` or `.ipa` are handed on when
what they hold passes what follows. **What holds no program is not looked through
this way**: where a tar, a disk image, a package, a `.jar`-like archive or a
bundle folder holds no file that opens as a program does (by its first bytes,
never by its name; one in a folder of fetched parts, `.venv` or `node_modules`
say, does not count, since a work folder packed as it stands holds those), each file in it is read as it would be alone, its text held
to the private documents in full and a file with no text refused. A `.gz` of one
file is likewise read as that file.

- every document inside (Office, PDF, Markdown, text, CSV, a web page, a SQLite
  database) is held to the private documents, the identifier shapes and the word
  list, as a document handed on by itself is
- everything else gives its strings (what `strings` reads, wide strings too, and
  the names the archive keeps). They are looked for the names of the areas the
  file may not carry (their folders' names, less those a `_shows` line shows) and
  for those areas' identifier shapes (`patterns/`), and for the values of keys
  where the guard's key scanner is installed. In a program, **a key with no fixed
  beginning (`password = …` and the like) is not looked for**: the scanner is
  shown the lines that hold a key of a known beginning (a cloud or a service's
  token) and each private key that has its body, since a program is full of the
  markers with no key after them. A settings file of the package (`.env`, JSON,
  YAML, TOML, INI, plist, XML, PEM and the like, text of up to 1 MB) is shown
  whole, and so is every document. **The documents of other
  areas are not compared with them**: a sentence copied into a program's code or
  resources, with no name and no identifier in it, passes. What passes this way
  is said once: only names and part numbers were looked for
- a format that cannot be opened here (`.7z`, `.rar`, `.zst`, `.cab`, `.msi`,
  `.xip`), a disk image or package that does not open, and a document that cannot
  be read (`.ppt`, `.doc`, `.xls`, `.key`, `.pages`) are refused
- a zip is read as above. In one that holds a library or an executable (`.exe`,
  `.dll`, `.dylib`, `.so`, `.node`) that opens as a program does, every file is
  looked through the same way; in one that holds an app bundle with a program in
  it, the files of that bundle are. An empty file or a text under one of those
  names, and a library among fetched parts, changes nothing

**What is too large for a check.** A check that runs before or after a call stops
at its limits: a zip of more than 2000 files, one that opens to more than 64 MB
or says more than 8 MB of text, a text file over 8 MB, and more than 512 MB of
programs and packed files. Its refusal names the command that looks through all
of it:

```sh
~/.git-hooks/scripts/hand-over.sh <file or folder> <folder a `copies` line holds>
```

In an agent's session it first asks the entry guard whether the session may
write into that folder (`may-write`, below), since a script's own writes are not
read from the command. It takes a copy beside the folder, looks through all of the copy with no limit,
and renames it into the folder only when everything passes and the source has not
changed meanwhile; interrupted, it leaves nothing there. A refusal names each file
inside and the kind of what it holds, never the words. It writes nothing over a
file that is there, and refuses a link that leads out of the folder it hands on.
The check after a call leaves a file it placed alone while its content is the one
that was looked through.

#### Looking after a write: local writes that run

`hand-writes.txt` among the guard's settings holds one word, `stop` or `tell`. With `stop`, or no file, a
write on this machine is judged before the call and the look after it is the one above (the word list of
an area, in that area's folders). With `tell`, `hand_after.py` looks after every call that may write, and
the files stay where they are.

Where it looks: the places the entry guard let the call write (`hand_after.expect`), the repository the
command stands in and one it `cd`s to or names with `git -C`, and the session's work folder. Among the first,
a name Python adds to a word the command hands it (`root + "/name"`, `root` taken from `sys.argv`) is looked at
under that word; where the command does not tell the word (`"$(cat where)"`, an argument it does not hand), that
is a destination not said. `/name` itself is looked at only where some folder on its way is there, since the rest of
the command may write at it; else the look would walk `/` (`handed_joins.py`). A string misread as a path (a
regular expression in a script) gives no place where nothing on the way to it is there but `/`: this user cannot
have made it, unless the command runs something as another one (`sudo`, `doas`, `su`), when it is kept; `/` itself
is kept only where a word of the command, of its scripts or of a command line its code runs names it, or Python
writes there. A user who writes `/` has every place kept. In a
repository that is what git does not hold as it is: changed, new, or committed during the window and at no
remote. So the look does not rest on the guard having read the command right. The one exception is a command each part
of which is on the short list of what only reads (`read_only.py`: `ls`, `cat`, `grep`, `git status` and the like, with
no substitution and no redirection but to `/dev/null`): like a `Read`, it is given no look, and what a command left
running wrote meanwhile is seen by the next call that may write. So is what a program wrote that git ran for such a
command (`core.fsmonitor`, a hook, `diff.external`, a `textconv` or a filter): the call that set it up may write and has
its look. A change of the guard's settings is told after such a command too, and the folders of files left for the
operator are walked after it as after any call. A folder that is no repository is
read with all below it, but for home, what is above it, the root of the platform and the folders right below that
root: everyone writes below those, so only the files right in them are read, besides the places the guard named.
A walk that goes through macOS's data volume (`/System/Volumes/Data`) comes to a folder that stands at the root too
once, spelled from the root, as it is spelled where it is left out and where boundaries are drawn.

A place the guard named can be home itself, or a folder that holds it (`cp f ~/` names home): all below it is
then walked, and that says nothing of where the call wrote. The change time of thousands of files under home can move
at once with nothing written to them, so such a walk passes over a file whose attributes alone moved: its
modification time, its birth time and the modification time of its folder are all from before the call
(`attributes_alone.py`). Looked at as before are a file that came with a folder moved there, one right in home, one
right in a folder the command names by its whole path, a link, and whatever a narrower place, git or its own path
leads to. What such a walk no longer sees is a file further down that was written over in place and given its older
modification time back, with no name put into its folder or taken from it.

It also looks at the folders the command line spells a path of (as a script's argument, in the list of a loop,
inside a string) that are another boundary's to the session as it was before the call: 4 at
most, listed for 0.03 s before the call and walked for 0.03 s after it (`GUARD_HAND_NAMED_LIMIT_S`), a repository
as git names it, git stopped at the same time. What could not be looked through in that time is said once. A file that stood there, or in the command's folder where that is such a place, and is gone after
the call is told as removed; one the session left there itself is not.

Before the call, `hand_after.expect` keeps the names of the files that stand where that look will read: in a
repository those git does not call clean (untracked and added ones among them), in a folder that is no
repository and in a repository nested in one, its files. A program that replaces a file by renaming another over
it gives it a new creation time, and this list is what says the file was there. The walks of one call take
0.05 s together at most (`GUARD_HAND_LIST_LIMIT_S`). Where the list says nothing of a file, it counts as there:
below a folder that could not be listed (git gives no answer, or the walk ran out of time), and where git ignores
the file. The one exception is a path the guard named itself where no file was: what is made there is the call's.

A call that may go on after it returns (a command the tool runs in the background or that holds `&`, `nohup` or
`setsid`, a Monitor watch) leaves those places with its session, the newest 64, and every later look reads them
too, so that what is written after the call ended is told. Of those places, `/` and the top folders of the machine that came
several at once (below) are not kept: every later look would read through each of them.

**Made apart from the call.** The call does not wait for this look, nor for the look at the files left for the
operator. As it returns, what cannot be told later is kept on a sheet (the places, the folders its command
names, what stood there, when the call ran, what the session had read, the variables the guard reads; never what the
call printed, nor its command),
readable by its owner alone under `<marks folder>/behind/`, and removed once looked at. A worker apart from the tab
(`after_worker.py`; two at most on a machine, gone ten seconds after the last sheet) makes the
look, one look of a session at a time, with longer limits than a look a call waits for. What it finds is kept until a
conversation is told it (`after_found.py`):

- after the next call of the conversation
- as the conversation stops (the `Stop` hook waits 4 s at most for the looks still to be made, and holds it once
  where there is something to act on)
- after the conversation was replaced, to the next one of the same tab
- told to none for an hour, to a conversation that works in the same work folder, with the tab that left it named
  and without the lines that show a word

A later call may run before those looks, so some wait. Every call but a reading tool's waits while the check in
front of an earlier call of the session is still under way, and is then judged with the marks that check left. A call
that takes something out (a send, a commit, a push, `hand-over.sh`, a `tabs` command that hands a text or a file to
another tab or to a task) waits for the session's looks, 4 s at most, and
then makes the ones left itself, 10 s in all; where there is something to act on, it is stopped once and told it. So
is a send, or a read of a file, where another session's look not yet made stands there and read an area the caller has
not: that look may list the file. A read waits only for a file changed since that look's call began, and a read of a
folder waits 1 s and passes. Where 10 s are not enough the call is refused, to be run again.
Each such refusal leaves one line in `<marks folder>/behind/refused/<day>.log` (`refused_waits.py`): when and whose call
was refused, and for each look it waited for the call and the session it is after, the seconds since its sheet was put,
how many listed files that session's looks have left and the first folder. A day's file goes 7 days after its last line.
The refusal itself names none of these.

A call that takes something out only by a commit or by `tabs` commands (`send`, `report`, `new`, the writing words of
`deck`) waits for less, where its words tell every file it may carry: only the looks that may list one of those files,
and none where it carries no file, as for a `tabs deck log` whose words are written on the line. A `WebSearch` or a
`WebFetch` carries none either: all it sends is in the call, which the send check reads. A `tabs` line is told
only where every command of it writes what its words tell: `tabs`, a program that only reads, `git add` and `git
commit`, with a file written by a redirection only from `cat`, `echo`, `printf`, `head` or `tail` that no pipe feeds,
and with a `cd` only where it surely moves the shell that runs what follows: the `cd`s lead the line as
`cd <folder>` followed by `&&`, `;` or a line break, no parenthesis stands on the line, and the list they begin is
not sent to the background. A
line that runs a program (`python3`, `make`, a script, `bash -c`), one the shell fills part of in (a variable, a
substitution, a pattern), one that sends a file neither there nor written by it, or that names a folder, waits as any
send does.

A send of files does not wait for the looks of its own session where those files are held for nothing
(`carried_check.py`). Before the call runs they are checked by the checks a look makes (the place, words of the lists,
copies of documents, keys), with the areas each waiting call had read and with those read by now. Where all of them pass
to the end, the call goes: the sheets stay, and what their looks find in other files is told after it rather than
before. It waits as above where a file is held for something, where the check does not end in 4 s, where the line writes
a file or runs `git`, where a `tabs` command of it is not `send`, `report` or `new`, where a file is not named by its own
path (a link, a folder), is listed as left outside or lies in a folder of what is handed to people, where the call of a
sheet ran with other `GUARD_` variables, and where the file changes while it is checked. A file written between this
check and the send, as between the send check and the send, is left to the look at the call that wrote it.

A commit is not always to be told from the words of a call (`make`, a script that is run), so `pre-commit` waits,
however the commit was started (`left_outside.py --before-commit`): for the looks, of any session that had read an
area, that may list a file the commit holds, which is one changed, or moved in with its folder, since that look's
call began. Where 10 s are not enough the commit is stopped, to be run again.

A file changed after its call ended, by no call of the session, and not made during the call, is left to the look of
whoever changed it. A sheet whose looker died is looked at again, and after the
second time the session is told it was not looked at. Where no sheet can be kept or no worker started, and with
`GUARD_LOOK_IN_FRONT` set (which only makes the call wait), the call makes the look itself.

Where several sheets of one session wait, a look takes what was found in a file by a check that began after its call
had ended, under the same variables, while what the file held then is still at its start (a log that only grew): the
check of an earlier sheet,
or, where the later sheets go to places the first does not, one run of each check over the files of all of them
(`GUARD_LOOK_AHEAD_S`, 5 s). A file written over or replaced since is checked again, as is one no run reached, and
each sheet is told of its own files as it would be by itself.

A file that one of those looks judged to its end with nothing found is not judged by the later ones while the file, and
what its judgement went by, are as they were: the session, what it has read inside, the areas, the settings, the word
lists, the key scan and the variables. This is kept in the process that looks, never on disk. Until the file itself
changes, such a run does not see a repository that was made around the file or turned public since, a changed
`.gitignore`, or a document the file is a copy of that was added or changed since. A commit, a push and a send look at
the file as ever.

**Bounded.** The hook after a call answers within about a second of its start, whatever stage it is at
(`GUARD_FRONT_LIMIT_S`): it does its work in a process of its own, and what is not done by then goes on there, with a
sheet that says so, which a later send waits for. That work is given up after 60 s and told. Where the marks cannot be
written, the hook is ended at the same second and says the call's files were not looked at. One sheet's look puts off
the files it has not reached after 50 s (`GUARD_LOOK_LIMIT_S`) and its process is ended at 60 s
(`GUARD_LOOK_HARD_S`). Where files it put off are carried for the session, the sheet goes on with them under its own
name, behind the sheets that wait, until all are looked at; it is given up and told only where two looks in a row finish
not one more, and the files stay carried for a later call. While it waits, no other look of the session takes those
files, a commit or a `tabs` command waits for it where it carries one of them, or a changed file below a folder a walk
of the session left, and, while such a walk is left, one below the places the sheet stands at too. The sheet also looks
at what later calls left, so it is judged, and waited for, with the areas the session has read by then; with every area
where that cannot be read. A commit or a send also waits for it
while the record of what it goes on with is there and does not read. A sheet cut meanwhile leaves its own files to
it, and it then looks once more before it goes. At most 20,000 files are carried: how many were over that is told,
once, and they are not looked at until they change. Two looks of one session may run at once (a commit or a send
makes those it waits for itself): neither writes over what the other put off or left of a walk. A file leaves the
list of those carried only once what was found in it is kept, so a send of it waits until then; a record of the
list, or of what walks left, that is there and does not read is told as not all looked at before it is written
over. Once it has run 5 s
(`GUARD_LOOK_RUN_S`) with a sheet of another session waiting, it begins no other group of checks. With nothing carried,
a sheet cut off twice is told to its session.

**How long a look took.** A look of a worker that takes more than 2 s (`GUARD_LOOK_CLOCK_S`) leaves one line of
JSON in `<marks folder>/behind/looks.jsonl`: the seconds of its walks, git calls, word scan, key scan, comparison
with documents, telling and the look at the files left for the operator, how many files it found, judged and took
over, how many were judged because their repository holds a commit at no remote, and the size and extension of the
largest. No path, command, area or session is in it. A file of more than 1 MiB is set aside as `looks.jsonl.old`, in
place of the one before. A look made in front of a call is not timed, and what a look tells does not change.

What each changed file is held to:

| Kind | Told when |
|---|---|
| `place` | the session read inside a boundary, may not write there (the same judgement as before a write), and the file is in another boundary or in a repository that publishes outside every boundary. No word is needed |
| `names` | a word of the list of an area that holds the file; in a repository outside every area, a word of the list that repository is committed with. Not the `.git` file at the root of a worktree (a plain file of that name, of the one line `gitdir: <folder>`, where the `gitdir` file of that folder names it back), here or in the check of an area's folders |
| `copies` | text of a document of an area other than the one the file is in and those around it, as a file handed to people is compared. Compared only where the session has read something that would count |
| `secret` | a key value found by the key scan (nothing is told where that scan is not installed with the guard), except in a `secrets/` folder, a `.env` file, a file git ignores, or a profile a Chromium browser made (`Default`, `Profile 1` and the like, right below a folder that holds `Local State` and `Last Version`): a new one already holds a dozen values that read as keys. Nor in a file a package manager unpacked (below `node_modules`, or below what uv unpacked, an `archive-v<number>` folder of a folder that holds `CACHEDIR.TAG`), unless the call that changed it named a place there or wrote to a destination that could not be read: published packages hold example keys. What is committed or sent from any of these is scanned as ever |

Whose a changed file is, where the guard did not hand over its own path as a destination (a file below a folder
it handed over is judged so too), goes by when it changed and
where the calls then running were (their repository, `cd` targets, handed places and work folder, kept in
`<session>.seen`; for a call still running, its `expect` record). Only in another session's call there: theirs,
not told. In one of theirs there and one of this session's: told with `another session was working here too`,
and not listed. Else this session's. A file the guard handed over by its own path is told and listed as before.
A change that lies in no call of this session (another hand between two calls, a command left running) is told
with `changed outside this session's calls, so who changed it cannot be told`, and the file is not the session's
to remove. A call whose look never came (refused by another hook or at the permission prompt, broken off) is no call of
the session here: only one that began after the call being looked at is taken to be still running. For whose a file is,
such a call counts as running until the error the conversation record holds as its result (`errored_calls.py`), and
where the record holds none, for 660 s.
Where all that leads to such a file is a temporary folder of the machine let write whole (`/tmp`, `/private/var/folders`,
`$TMPDIR`: code that makes a file there under a name of its own names no narrower place), it is not told: every session
and every program writes there. One changed there in a call of the session is told, and so is one below a narrower place
of a call that may still be running, or in a folder the command names. What a command left running puts elsewhere in such
a folder is not told; where it goes from there (a commit, a push, a send) it is looked at as ever.

The session is told once of each content of a file, in one notice, a line a file: a tag for each kind at
its head (`[place]`, `[names]`, `[copies]`, `[secret]`), the path and the lines, never the word, the text,
the value or an area's name. Every such file is in the notice, however many. A look
that runs out of time says nothing of it: the next look of the session takes up the files it left.
The files are taken in groups of 2 MiB, each looked at to its end before the next, so what a look finished does not come
back and a pile is worked off over the next calls. A file larger than that is begun only with three quarters of the look's
time left; one not finished then is told once as too large, and is looked at again only once it changes.
The top folders of the machine (`/Library`, `/usr`), where a call names several at once, as a `/*` in the text of the
code it runs does, are looked at last, for the time of the broad folders (`GUARD_HAND_BROAD_LIMIT_S`), and told as one.
So is `/` itself, named with them or alone, as a `/` in that text does: what is looked at below it in that time starts
with the folders the command names.
`/proc` and `/sys` of Linux, and `/dev/fd`, are neither walked nor looked at: what the kernel shows there is no file a call
left, some of it has no end to read to, and under `/dev/fd` a look would read what it holds open itself.
The output Claude Code keeps of another conversation's background command
(`<temporary root>/claude-<user id>/<project>/<conversation>/tasks/<name>.output`) is not told, where the file was made
during a call of that conversation and no call of this one, and the guard did not hand it over as a destination.
Nor is what the tests of another conversation make in the folder of their bats run while it goes on (`bats_runs.py`):
a file that only a temporary folder led the look to, in a `bats-run-` folder that some process names as its
`BATS_RUN_TMPDIR` with another conversation's `CLAUDE_CODE_SESSION_ID`, and in none of this conversation's runs. A run
is this conversation's where a process that names it, or one that started that process, has this conversation's id or
its tab's (`PWA_SID`). The processes are asked only where a check found something; where none can be read (a run that
has ended, programs of macOS itself), the file is told as before.
A file of another user that this user may not write, in a folder it may not write either (a log of the system), is
not looked at: no call of the session, which has no `sudo`, put it there. In a folder this user may write, such a file
is looked at as any other, since a call can have put it there (a container through a mount, a `mv`).
Nor is the record Claude Code keeps of a session or its subagents (`~/.claude*/projects/<folder>/<session id>.jsonl`):
the entry guard lets no call write one, and it grows with every step, so each look would read it whole again. What lies
beside the records is looked at. The history of what was typed (`~/.claude*/history.jsonl`) is left out for the same
reasons. So is the key Claude Code keeps for each session that runs (`~/.claude*/sessions/<process>.<64 hex digits>.key`):
Claude Code makes one as any session starts, and the session it is of needs it. Nor is the signature it keeps of the
limits and of the settings it was handed (`~/.claude*/policy-limits.json.signature.json`,
`remote-settings.json.signature.json`), which it writes anew on its own, as long as the file holds a signature (a JWS) and its time alone: a file of that name that says anything else is looked at.
Nor is anything in the folder the guard keeps its marks in, where that folder is now (`AREA_GUARD_STATE` of the guard's
own process moves it; one a command line sets does not): the entry guard lets no session write there, and it holds tens
of thousands of files that grow with every call. What lies beside it and above it is looked at.
A folder too large to be walked in the time (2 s for the places the guard named, 1 s for the broad ones) is walked from
where a file of the call most likely lies: first the folders below it that the command names by their whole path, then,
of all the folders still to be read, the one something was put in or taken from last. What a walk cut off has not
reached is kept for the session (`walk_rests.py`), and its later looks go on from there, after any call, one that only
reads too: each looks at 500 entries at the least before it asks the time, so the walk comes to an end however slow
the machine is. What it goes on to is held to what the cut calls changed or made: what was changed later, in no call of
this session, is not told, and in a temporary folder let write whole neither is what no call of this session wrote at
all. Two walks are not gone on with and are named as cut off: `/` and the top folders of the machine a `/*` came to, and what would take the kept entries of a session
past 50,000. A call of `git` that runs out of time is not asked again either.

**What of a binary the look reads for keys.** A file of text is read whole. Of a binary one (a NUL in its first 8,000
bytes) the look reads its runs of eight or more printable characters (ASCII, or UTF-8), each with the byte on either
side, and its line ends (`scanners/secrets/_internal/printable_runs.py`): read whole, the pictures, videos and zips of
one artifact of a test run took more than a look has. No rule finds a key in fewer characters. A binary that holds the
header of a private key, or `airtable`, `facebook` or `sourcegraph` (words a rule needs that may stand outside what it
finds), is read whole. Every way out (a commit, a push, a send, a file left for the operator) reads every byte. In a
binary the look does not see a password whose characters past ASCII are written otherwise than in UTF-8, nor the
credentials of a `curl` whose name is followed at once by a byte that is not printable UTF-8 (a character in
Shift-JIS, say): that run is shorter than eight characters and is left out, and the rule needs it. A way out still
reads both. A key written in UTF-16, or packed inside a zip, is seen neither by the look nor by a scan of the
bytes. What the runs leave is mostly empty lines, so the look shares its input among several `gitleaks` by the lines
that hold something; a way out shares by all its lines.

**Looked at once.** The same content is checked again and again: by every session working in a repository after its
calls, by its commit, by its push. What a check found is therefore kept for all of them (`looked_files.py`, under the
marks folder, in `looked/`), by the content, and a later asker takes it without the check:

- the looks after a call keep the key scan's and the word scan's answer for each file;
- `pre-commit` takes the word scan's answer for a staged content, by git's object id, and reads only what has none;
- `commit-msg` takes it for a message the same way, by the id git would give its bytes (a commit made again with the
  message it had); the key scan of a message takes no answer and runs every time;
- gitleaks is not shown a block it found nothing in before (a commit, a push, a send, a look), before
  `secret-allow.txt` is asked.

An answer is taken only while everything it goes by is as it was: the content, the part of the name the check goes by
(the file's own name for the word scan, its path for `secret-allow.txt`), the code of the check and of what reads its
output, the word list, `secret-allow.txt`, the gitleaks and perl installed and the variables that change what they do.
Kept are the line numbers, or that nothing was found: never a word, a value, a line or a path. Who was told is each
session's own, as before.

Nothing is kept of a run that did not finish or could not be made, of a file it could not read, of one that changed
while it was read or less than 0.1 s before (2 s where the file system keeps whole seconds), or of one that holds the
header of a private key: gitleaks reads such a key across all it is given, so where one is, every block is shown to it
and none is kept. The comparison of copies goes by what each session read and is not kept. An entry is taken for 24
hours, and at most 10,000 stay (cleared once an hour).

What the git hooks take, and gitleaks' answers, are kept only by a guard installed as `<platform root>/tools/<name>/`, under that
root's marks, whatever `AREA_GUARD_STATE` and the other variables say: a hook inherits what is written ahead of its
command. A guard installed any other way reads every time there. The marks folder is not an agent's to write (the
entry guard refuses a command that writes or removes it); a program that builds the path itself is not read as
writing it, and an entry it put there saying nothing was found would
keep that content from being told until the content or the check changes.

**Left outside.** A file told as `[place]` is listed (`left_outside.py`, under the marks folder, which no
session writes). A listed file is not handed on to people, whatever it holds; the commit hooks ask
`left_outside.py --before-commit <path>...` (1 when one is listed, or a look that may yet list one is not made in
time; `--check` asks the list alone), and the entry guard asks `entry` and `own`
before another session reads it by name: by a reading tool, or by a command that names it (`cat`,
`grep <word> <file>`, `cp`, code that opens it), inside a boundary or outside every one. A command that only asks
about the file or lists it, one that only takes it away (`rm`, `trash`) and the guard's `left_outside.py` read
nothing of it and are not refused for it. The list outlives the setting: a file listed under `tell` stays
listed, and stays unread by those sessions, once `hand-writes.txt` says `stop` again or is gone. A file is
the own of the conversation that left it, and of the later
conversations of its tab, only where one of their calls made it: it was created during such a call, and the
path held no file before (the list taken before the call, or a commit made earlier, says so), and every change since
lies in a call of theirs. Only its own may
remove it; of any other the session is told to put back what it changed. It stays own while it holds what was
listed; changed by another tab, it is nobody's own. A file moved or copied with its times keeps the creation
time it had, so it is not the mover's to remove. The record goes when the file is removed, or is back to what git
holds (tracked, clean, and not the listed content); the id git stores the listed content under stays, and
`pre-push` (`--check-sent`) refuses commits that hold it, or a listed file. The guard runs no filter a
repository's own settings name, so for a listed file such a filter applies to (or where git does not say which
filter applies) the id cannot be told, and nothing of that repository is pushed until the entry is taken off; a
filter set or an attribute written after the file was listed is not seen. A wrong entry is taken off by the
guard's own tab: `left_outside.py --clear <path>`. The session's work folder, the agents' folders and the settings are
never listed.

What this look does not see:

- a write outside the places the guard named, the command's repository, its `cd` targets and the work
  folder (a script that builds its destination inside itself);
- what a process started from inside code writes later, where no later call stands there (the command holds no
  `&`, `nohup` or `setsid` to tell it by);
- inside a folder of an area the session may not read, a file the guard did not name a place for;
- in a repository, a file git ignores that the guard did not name, and a commit already pushed when the
  look runs;
- a folder too large to walk in the time given (said once), outside a repository;
- text of a document the session did not read (pasted by the operator, fetched from a service): it is not
  compared here, and is judged where it leaves;
- a listed file that is renamed or copied to a place that is no wrong place: the list is by path;
- a listed file its maker removed, put there again by another hand before anything asked about it, and then
  replaced by a rename in a call of the maker's: it still reads as made by that call;
- a file of a repository nested in a folder the outer one ignores, replaced below a folder the guard handed
  over while no call stands in the nested one: it reads as made by the call;
- a search or a program that walks a folder and opens a listed file the call does not name (`grep -r`): the
  refusal goes by the names a call gives;
- a file the guard did not hand over, changed while this session and another at that place both ran a call: it
  is told and not listed, so it is committed and handed on; one changed only during another session's call there
  is not told at all, though a command this session left running may have written it;
- where another session's running call `cd`s to, until it ends.

#### A message to another session

One agent session can write to another: Claude Code's `SendMessage`, or a
client that carries messages between the sessions it runs. The receiver may be
able to write where the sender is not, so a message is a send, and the
receiving session is its destination. No line declares where that destination
sits: **it sits where it has read**, the marks the entry guard already keeps
for it (`agent-hooks/claude-code/peers.py`).

| the receiving session has read inside | what a message to it may carry |
|---|---|
| no area | no area's text |
| the company | the company's text, not a client's |
| a client (with or without the company around it) | that client's text, not the company's |
| several areas that do not nest into one (two clients, with or without the company around them) | the text of each |

A session that has read inside a client writes inside that client, so the
company's text is kept from it. A session that has read inside two clients
writes inside neither client, in a repository or out of one (short of the two
declarations that keep such a folder writable, described where a marked
session's writes are, above),
so the text of each area it has read, the company's too, goes no further
through it than it already could.

Words of the sender's own pass in every direction, whatever the sender has
read: the scan is the private-document scan a push gets, and nothing else.
No word list applies, since only the operator's agents read the message; what
one of them sends on is judged where it leaves. So one rule covers every pair
of sessions, and a session that found a fault in a shared tool while working
inside a client can tell the session that owns the tool, in its own words.

- `SendMessage` names its receiver by the session's name: every running
  session of that name on this machine, under any of the operator's accounts
  (`~/.claude*/sessions/`), must take the message. A name no running session
  carries is taken to be a session elsewhere — another machine, the cloud —
  and judged as one that has read nothing. `main` and one of the session's own
  subagents (named by its agent id) are inside the session: nothing leaves it.
- A client that relays messages runs the same judgement before it delivers,
  naming the receiver by its session id, so every way into the client is
  judged at one place:

  ```sh
  python3 ~/.git-hooks/agent-hooks/claude-code/peers.py --to <session id | name> --text <file>
  # exit 0 passes, 1 refuses (one line why on stderr), 2 cannot judge
  ```

- A receiver that works in a tier of the platform has read the boundary of that
  tier even before it has read a document there, and a message that names the
  tier (a restart envelope carries its path) is no leak to it. The receiver's
  own process starts at the platform's root, so the client passes the tier's
  folder with `--folder`: the area holding that folder most closely and the areas
  around it count as read, but not the names its reads file gives; a folder
  cut out of an area by an `_outside` line is in none of them, and an area
  does not lie around a client whose folder is inside such a cut (the company
  is not around a client kept in a folder it has cut out). Without
  `--folder` only the areas the session has read inside count. The same
  `--folder` goes with `--covers`.
  The receiver also knows where it works, so with `--folder` the path of that
  folder is taken out of the text before it is scanned (a scanned copy; the
  message is not changed): whole, with `~`, or cut from the left at the edge of
  a name, from two names on (the form a restart envelope carries). That path is
  a copy of no one's document, even when a document of an area around the
  receiver writes it. A neighbouring tier's path, a path whose last name goes on
  and a folder below it are not taken out.

What the operator typed in a session is judged the way an agent's message is. A
client that passes it on to another session asks with `--typed-in`:

```sh
python3 ~/.git-hooks/agent-hooks/claude-code/peers.py --to <receiver> --text <file> --typed-in <the session they were typed in>
# scanned like any message
```

It passes unless it names an area the receiver has not read inside, or copies
its documents. What the session it was typed in has read does not hold it back:
an instruction to every session that names nothing reaches each of them. The
same goes for `--to-place`.

A message that passes is also kept as words of the area its sender works for.
A receiver in another area may copy it into its own documents (a journal, a
note), and the sender's own commit of the same words would then look like a
copy of the receiver's documents. A client that names the sender and the
folder it works in has the guard keep the message:

```sh
python3 ~/.git-hooks/agent-hooks/claude-code/peers.py --to <receiver> --text <file> --from <the sending session> --from-folder <its working folder>
# `--typed-in <session>` names the sender too, when the text is what the operator typed there
```

Only a sender that works in exactly one area and has read inside no other is
kept: a session that read another area's documents may be copying them, and
what it relays is no one's own. Of its text only what no other area's tables
hold yet is kept: a sentence quoted from another area's documents is theirs,
whoever relays it, and so is one that area's own sessions relayed (what they
relayed is left out of the kept text the same way). A sentence an area's session
wrote and relayed before any table held it is therefore not taken for the
words of another area's session that quotes it back, as long as the area's
sender was kept; when it was not (it had read inside another area), what it
relayed is not known, and a sentence of its own that no table holds yet can
still be quoted back and kept. The tables are the ones on disk, read when the
message has passed; while a walk of them runs, or one is not built, nothing is
kept. What
is kept are the prints of the text (hashes
of its normalized runs and lines, never the words), one file a day for each
area under `relayed/` in the folder of the marks, which an agent may not
write. A day holds at most 200,000 prints and a file older than 14 days is
removed. The corpus scan leaves out a hit whose print the areas the text goes
to relayed, whoever copied it elsewhere; a sentence of a document that none of
them relayed stays caught. Only what is relayed from then on is covered, never
what a receiver already copied. The judgement of the message is the same
whether it is kept or not (what is not kept is said on stderr). Only the client
names a sender: an agent's Bash command that runs `peers.py` with
`--from-folder` is refused.

#### Tickets: where a request between sessions is kept

A client that carries a request from session to session can keep it as a
ticket, a file in a folder named `tickets` that only the client's backend
writes. Where a ticket sits is the guard's to say, so the rule for it lives in
one place (`agent-hooks/claude-code/ticket_places.py`) and the relay asks it:

```sh
peers.py --place-for <session> [--typed-in <session>] [--folder <working folder>]   # the folder for a ticket this session opens
peers.py --to-place <folder> --text <file> [--typed-in <session>]
peers.py --to <session> --covers-place <folder> [--folder <working folder>]
peers.py --places [--session <session>]                 # every folder tickets sit in
peers.py --to <session> --shown-folders < <folders>     # which of many folders a session may be shown
```

A ticket opened by a session that has read inside no area sits in
`<platform root>/state/claude-pwa-client/tickets`. One opened by a session that
has read inside areas lying one inside the next (a client in its company) sits
in `<root>/tickets` of the innermost one. With `--folder`, the areas holding
the folder the session works in count as read: a session working inside an
area that has read nothing yet opens its tickets there, not outside. The names
the folder's reads file gives do not count here (they are areas the session
may read, not ones it has read), though `--covers-place` counts them. When that area has several roots, or
the folder is inside a git work tree, the area names the folder in its own
settings (`areas/<area>/tickets.txt`: one line, `~` allowed, `#` starts a
comment), which must lie in that area alone and outside every git work tree.
Areas that do not lie one inside the next (two clients of one company) take
the place of the innermost area around them all (the company's): what is
written there is judged for a reader of that area, so one client's text does
not go in. With no area around them all the ticket sits outside the areas,
like one opened by a session that has read none, and what is written there is
judged for a reader of no area: a copy of any area's document and any area's
name are kept out of it. A place that cannot be named is exit 2 with the
missing declaration in the line.

A folder stands for a reader who has read inside the areas it lies in most
closely and the areas around them (none, outside every area). `--to-place`
judges a message written into it as `--to` judges one to a session, and
`--covers-place` says whether a session may read all of those areas, by its
marks or by what its working folder reaches (`--folder`, or the folder its
running record says it started in). `--places` lists every folder, one per
line, and with `--session` only those that session may read.

`--shown-folders` answers for many folders in one call, for a client that lists
what runs in them: absolute paths in UTF-8 on stdin, one per line, and on
stdout those the session may be shown, as they were given. A folder in no area
is shown; one inside areas only when the session has read inside all of them
(or inside an area within them), whatever folder it works in. An empty
`--to ''` stands for a reader that has read none. Exit 0 is an answer, with no
line when none may be shown; exit 2 means it could not be judged, and then
nothing is on stdout and no area is named.

The entry guard holds three lines for them. An agent's Write, Edit or
NotebookEdit into one of those folders, and a shell command that writes or
removes there, is refused: a ticket is written through the client, never by
hand. Reading it passes, and marks the session as reading any file of the area
does. A command that runs `peers.py --places` without `--session` is
refused, because the list names the areas by their folders. And a command that
names another session than the calling one where `peers.py` prints what that
session's reads decide (`--place-for`, `--session` with `--places` or `--roles`,
`--typed-in` with `--place-for`) is refused for the same reason: the folder or
role printed carries the names of the areas that session has read inside.
Asking whether another session covers a place, or judging a text for it,
prints no folder and passes.

#### What stays on this machine

A service on the loopback host and a tmux session are not ways out of the
machine, so they pass, and a catch-all line (`* outside`) does not reach
them. Some of them the operator still wants closed to agents: a client's
endpoint that types into a session's terminal **as the operator would**, or
tmux typing into that terminal directly, would let an agent write the
operator's words. An endpoint that serves the operator's screen what no
check stands between (a list of every area's requests) would let an agent
read past the guard. Those are named, and a line that names the kind reaches
them:

```
# pattern                       area | outside | block | unmarked
local:8766/pty/*                block      # the client's own way of typing into a session
local:8766/ws/pty/*             block      # the socket its terminal view types through
local:8766/tickets              block      # the operator's list of requests
local:8766/tickets/*            block      # a request, read or added to by naming a tab
local:8766/stream/unified*      block      # the stream the operator's screen reads them from
local:3456/api/v1/login         block      # a task board's way of signing in as a person
tmux:agents-*                   block      # typing into the sessions the client runs
```

A proxy in front of the machine's services gives an endpoint another name
(`tailscale serve`). `local-names.txt`, beside `destinations.txt`, says which:
one `<host> <port> <local port>` a line, and a line that cannot be read sends
nothing. Taking a line away loosens the guard.

A blocked `local:` name holds for the endpoint, however its address is
written: the host and the path are both read as what they reach, with no
lookup on the network. An address no line blocks is judged as it is written.

A machine a `curl`, `wget` or HTTPie, a `git push` or a sending `gh` is told to
go through or to connect to (a proxy option, variable or setting, and of the
first three `--connect-to`, `--resolve`, `--doh-url` and a line of a `--alt-svc`
file) is a destination of what is sent, as the machine its URL names is. A value
a program that prints files takes from them (`$(cat a b)`, `$(< file)`,
`$(head -1 file)`, `$(sed -n 1p file)`) is read from them where the line names
them and leaves them as they are; where it cannot be told, the machines written
in the statements of the line that name the file count.

Not read: a relay another command makes (a pipe inside `$( )`, `grep`, `awk`,
code), and one in a file the line makes from text it does not spell (a copy, a
download, what a program prints into it).

A blocked `local:` name is closed to reads as well as sends: a fetch with no
body, a WebSocket client that only listens, a WebFetch of the address. A
blocked service out of this machine still takes reads.

A client often has more than one endpoint that types (a send call, a terminal
socket), and a pattern is matched from the start of the name: the line for one
does not reach another under a different path. Give each its own line; the
client's documentation should list them.

- `local:<port><path>` is a `curl` / `wget` / HTTPie call, a WebSocket
  client's (`websocat` / `wscat`), code written into the command (an
  `http://` or `ws://` address in it), or a WebFetch when a `local:` line
  names its address, bound for the loopback host. A browser tool's page and
  an MCP server on the port are not seen: those are named by the page's host
  and by the tool.
- An address written in parts is that endpoint too: a URL a variable is in,
  strings code adds up, a host, a port and a path code hands apart, a request
  written to a raw socket (`nc`, `socat`, `/dev/tcp`). How the parts go
  together is not worked out (`agent-hooks/claude-code/apart_addresses.py`):
  every host of this machine is paired with every port and path written
  beside it, and a pair counts only where a `local:` line decides it. So code
  that calls such a port for something else, and holds a closed path as a
  string, is refused too: put the two in calls of their own. A part that is
  worked out as the call runs (read from a file, decoded) is not seen.
- `tmux:<session>` is `tmux send-keys` / `send-prefix` / `paste-buffer` /
  `pipe-pane`. The session is the one tmux itself resolves the target to (a
  pane id, a prefix, the pane the command runs in); a target tmux cannot
  resolve is named as spelled, and a typing command wrapped in another
  (`run-shell`, `if-shell`) is `tmux:?`, which `tmux:*` reaches, or
  `tmux:[?]` alone (a bare `?` in a pattern is any one character).

##### An endpoint given to someone

A service on this machine may hold what only some sessions should reach: two
copies of a task board on two ports, one for the company's work and one for
the operator's own. A `local:` line can say whose an endpoint is instead of
closing it (`agent-hooks/claude-code/local_doors.py`):

```
local:3456/api/v*/login         block      # first: the first line that matches decides
local:3456/*                    unmarked   # read by every session, written by those with no marks
local:3457/*                    company    # the company's: reaching it is reading inside the company
```

- **An area's endpoint** (`local:<port><path> <area>`) is treated as a file in
  the area's folder. A call that reaches it, a read or a send, is refused
  before it runs for a session that may not read inside the area, and marks a
  session that may. What a call sends there is scanned as any send into the
  area is. The line may also sit in the area's own `destinations.txt`.
- **`unmarked`** is for what every session reads and nothing private may be
  written into. A session that has read inside any area, counting what the
  call itself reads, may fetch it (a `GET` or `HEAD` with no body, a
  WebFetch) and is not marked by that; a call with a body, an upload, or a
  `POST` / `PUT` / `PATCH` / `DELETE` is refused. So is code that names the
  address, and an address holding a variable, since neither says whether it
  only reads. A session with no marks reads and writes it, and nothing it
  sends there is scanned. The word stands only on a `local:` line of the
  machine's own file.

Both hold by every name the endpoint answers to, as a block does. A narrower
`block` goes above them. Block the endpoints that make or change a credential
(signing in, creating a token, setting a password): a session that can make
itself a person's token is no longer held by which token it was given.

#### A send the operator orders

Some destinations reach other people the moment a call runs: a chat message,
a mail. A scan says what the text may carry, not whether the operator meant
it to go. A destination declared with `order` takes a send only in this
exchange (`agent-hooks/claude-code/order.py`):

1. The agent shows the call in a fenced block, as it would make it:

   ````
   ```send
   tool: chat_send_message
   channel_id: C0123ABCD   the team channel
   message:
   The build is green.
   ```
   ````

   A key with a value on its line takes the first word (the rest is a label
   for the reader). A value that opens with `"`, `[` or `{` is read as JSON up
   to its end instead, so a value with spaces is written `summary: "A B on
   Friday"`, and one with line breaks `"line one\nline two"`. A key with
   nothing after the colon takes every line after it, so it comes last. `tool` is the tool's name, in full or its last part.
   A text holding a ``` line of its own goes in a longer fence.
2. The operator's next message orders the send.
3. The guard reads both from the transcript Claude Code keeps for the session
   and lets the call through only when its input is the shown one, key for
   key and letter for letter (a false or empty value counts as absent). One
   shown block is one send: a second call on the same block is refused, and a
   call that was refused or failed gives the block back.

A refusal tells the agent how to ask: it lists the phrases that count as an
order (and that no other words do), and it holds the block that shows this
very call, written so that the guard reads it back as the call. The agent can
show that block as it is.

What orders is the operator's own list, `$GUARD_CONFIG_DIR/orders.txt`: one
phrase per line, and a line starting with `!` is a cancelling tail, the words
right after a phrase that turn it into something else (asking leave, a
negation, the past):

```
send it
! later     # "send it later" puts it off
! if        # "send it if they agree" is not yet an order
```

A phrase counts when it stands outside quotes (`「…」`, `『…』`, pasted text),
in a sentence that holds no question mark and does not go on with a tail.
With no `orders.txt`, nothing is ever ordered. Only a message the operator
typed counts, whether it opens a turn or is typed while the agent works; a
tool's result, a task's notice, a hook's text and a subagent's conversation
never do, and a block the operator pasted is not one the agent showed.

A client that carries messages between sessions types them into the
receiver's terminal, where they are recorded as typed text. Such a client
opens each message with a fixed line; give that line to `orders.txt` after a
`>`, and a message that opens with it is never the operator's: it orders
nothing, it takes no order back, and a turn it opened takes no order. A
client delivers by pasting, and Claude Code records a multi-line paste inside
its pasted-text tag; the opening is looked for inside that tag too.

```
> Message from another session, relayed by the client:
```

This holds as long as agents cannot reach the client's own way of typing as
the operator: block it (see *What stays on this machine*).

The `>` and `>>` lines may also sit in `openings.txt`, beside `orders.txt`. A
line added there only takes words out of what counts as the operator's, so an
agent adds to that file under the operator's grant (`agent-writes.txt`) with
an Edit or a Write. Taking a line away, or writing the file
through the shell, is the guard's tab's, as is the same on a file an `include` line
names (which takes added openings with no grant) and taking away a folder that
holds one. Anything but a `>`, `>>` or `include` line there is not read, so it
never orders. `include <file>` there reads the `>` and `>>` lines of another file,
one level deep: a client keeps the openings of everything it types in its own
repository and adds one with no hand on the machine. An include is read only
when it names a regular file that reads as text, and a `>` or `>>` line only
when its opening holds at least 12 characters; adding a line that would not be
read is the guard's tab's to add.

```
# openings.txt
include ~/tools/client/contracts/openings.txt
```

`order.py --openings` prints every opening, one per line with its `>` or `>>`,
for whatever else has to tell a relayed message apart.

#### One operation of the phone held to an order

A client may let an agent ask the operator's phone to do things, through one
endpoint of the machine (`POST /device/ops`, the operation in the body's `op`)
and a command for it (`cpc device <type> <operation>`). The guard names such a
send after its operation, `local:<port>/device/ops/<op>`, so one operation can
wait for the operator's order while the others go:

```
local:8765/device/ops/app.open       outside order
local:8765/device/ops/shortcuts.run  outside order
local:8765/device/ops/[?]            outside order
```

- `cpc device <type> <operation>` is a send to that name, at the port of
  `CPC_URL` (set on the line or around it, 8765 without it). A listing, the
  screen, a screenshot and the widget's boards are no send.
- A request to `/device/ops` takes the name from the `op` the command line or
  the code itself writes. One that is not written there (a variable, a file, a
  pipe) is `?`.
- A name is added only where a line says of it what it does not say of
  `/device/ops` itself, or holds it to an order or blocks it. With no such line
  every call is judged as before.
- Where the client's app itself asks the person before it does the operation,
  the line of that operation needs no order (`outside`): the call goes, and what
  it carries is still read as what goes outside. Keep the order on `[?]`.
- The order is matched as any other: a `cpc` command or a request whose body is
  written in the command can be ordered; a body in a file cannot.

Not seen: a request written to a raw socket, and a program that builds the path
`/device/ops` from parts.

#### A message written on the screen of a row

A client may have the operator write on the screen of a row of its Deck (its
task board), which shows no block of the conversation. It types the words as
they are and ends them with a line of their own, naming the book and the number
of the row:

```
<the operator's words>
[Deck の行の画面から personal#123]
```

Such a message is the operator's like any other they typed, and it takes an
earlier order back, but it orders nothing: they order the send in the
conversation, where the block is. A message counts as written there when any of
its lines is that line and nothing else (spaces around it apart), so words
after it or a paste around it change nothing; a shorter line, or the line with
other words on it, is no mark. A client that joins the line to the words with a
space instead of a line break is therefore not seen. An order carried from
another tab (below) is taken back by such a message written in the receiving
session after the turn the order opened.

The mark only takes away. Whether a message is the operator's is told from the
transcript's row first, so a relayed message, a tool's result or a hook's text
holding the line stays what it was.

#### A message relayed with the operator's answer

The operator may answer in another tab than the one that asks: a tab that is
stuck waiting for an order is often not the one the operator is looking at. A
client may then relay the operator's last message in the sending tab at the
head of what it carries, a block only the client writes:

```
Message from another session, relayed by the client (the operator did not type this):
<agent-message from="<sending tab>" session="<sending tab's id>">
<operator-said>
送信して
</operator-said>
...
</agent-message>
```

A turn that such a message opened takes that answer as the operator's order for a
send when all of these hold in the sending tab's
conversation, found through the client's table of which conversation each tab
runs (`<root>/state/claude-pwa-client/data/jsonl_bindings.json`, an entry the
client confirmed; `GUARD_TAB_BINDINGS` names another file; no agent writes or
removes that table):

- the words are the last message the operator typed there,
- they order the send, as above,
- the agent there showed this very call in a `send` block just
  before them.

The operator has still seen the call they answer, in the tab where they
answered it, and the block is spent once, there or here. A message without
the block, from a tab with no confirmed conversation, or from another machine
takes no order.

This works between tabs that have read different boundaries: asked with
`--typed-in`, the operator's words are held back only for what they say, so a
bare order phrase, which names nothing, is relayed with them.

#### A message from another machine

A client may also carry messages between machines. Whoever sits at the other
machine can have such a message written, so it is held to more than a message
from a session here: it **holds the session it came into** until the operator
has seen it. Have the client open those messages with a line of their own, and
give that line to `orders.txt` after `>>`:

```
>> Message from a session on another machine, relayed by the client:
```

- From the moment such a message comes in until the operator types a message
  of their own, the session's tool calls are refused, all but the ones that
  only read (`Read` / `Grep` / `Glob`) and a question to the operator. The
  refusal tells the agent to say what the message asks and wait.
- The operator's next message lifts the hold, whatever it says: typed to open
  a turn, or while the agent works. The agent then goes by that message.
- A message relayed from a session on this machine does not lift it, and
  neither does a tool's result, a hook's text or a task's notice: only typing
  does. Going back from the end of the conversation, the guard looks for a
  message from another machine before any message the operator typed.
- A `>>` line is a `>` line too: the message orders nothing and takes no
  order.
- This is on every machine, with or without areas, and is read from the
  session's transcript (`transcript_path`). With no `>>` line nothing is held
  and the transcript is not read for it.

As with `>`, this holds while agents cannot type as the operator or reach the
other machine's client themselves: block the client's typing endpoint, and
declare the other machine's host (`host:<name>   block`).

A reading call and a tool that only drafts (its name says `draft` and nothing
beyond drafting: `create_draft`, not `send_draft`) need no order.
A command (`curl` and the like) is matched against a shown call only when
everything it sends is written in the command itself: a body in `-d '...'`, or
in a heredoc whose delimiter is quoted (`<<'EOF'`). A body it reads from a
file, a pipe, a config or a variable is refused, since the shown call does not
hold it. What a send there carries reaches people only
after the operator has read it (the shown call, or the draft the operator
sends), so its words get the word list and not the private-document scan: a
client's text the operator has read may go to the company's chat, and a handle or
a name the agent wrote without knowing is still stopped. What a file it hands
over holds (a path, or base64) is on no screen, and is compared with the
documents there too. A destination whose sends the operator does not read first
takes no `order`, and keeps the scan.

Claude Code writes the transcript behind the conversation. The guard checks
that the transcript holds the message the call belongs to (the call's
`prompt_id`) and refuses until it does; the same call passes on a later try.
What an order has let through is kept beside the session's marks
(`~/.cache/area-guard/<session>.orders/`), since the transcript does not hold
a call until it has run.

## When the guard is cut, or a record is lost

Two things cannot be stopped before they happen for good: the guard being
switched off or left behind, and a conversation record being removed. These two
scripts make them noticed, and the record recoverable. Neither runs on its own:
call them from whatever patrols the machine, with the same
`AGENT_PLATFORM_ROOT` the sessions have.

`scripts/guard-alive.sh` takes each Claude Code config folder's `settings.json`,
runs the entry hook's command it registers, with that file's `env`, on a Write
into the folder of the guard's marks (a call refused to every session on every
machine; the hook is only asked, nothing is written), and expects the guard's
own refusal. A guard that
broke refuses too, in other words, and is told as cut. That call asks for few of
the guard's parts, so each part the guard leaves until a call asks for it is
loaded apart (`scripts/_internal/guard_parts.py`), and one that cannot be is told
as cut, by its name. It hands the command
registered for after a call (`handed.py`) two made-up finished calls as well, each
with a marks folder thrown away afterwards. With the machine's settings the check
must run to its end and say of nothing that it could not look. With a made-up
setup (a boundary, a list of one word, a file holding it, `hand-writes.txt` as the
machine has it) it must tell of that file, since a check that catches its own
errors ends well all the same. Where the command is registered as a conversation stops too, it is
handed a finished call that leaves its look to a worker and then that `Stop` event, and must tell of the file
then. It also tells the
operator's switch (`agent-off`), a deployed clone whose guard code is not what
`origin/develop` holds (as last fetched; a clone that is only behind, with no
change of its own in the guard, is what each merge makes until the clone's
update takes it, and is told once it has been behind for an hour), and every
finding `doctor.sh` marks
(the hooks' registration, git's `core.hooksPath`). It prints one line and exits
1 when anything is cut, with since when this check has seen it cut and when it
last saw the guard stand.

`scripts/record-copies.sh` clones (`cp -c`; a reflink on Linux) every
`~/.claude*/projects`, the one of `CLAUDE_CONFIG_DIR`, and each folder named on
a line of `record-folders.txt` in the settings folder, into
`<platform root>/state/guard/record-copies/<date>/` (under
`~/.local/state/guard-dispatcher/` without a platform), readable by its owner
alone. It copies once a day, one run at a time (a run that finds another copying
says so and ends 0), and keeps the newest fourteen days. A clone shares
its blocks with the original, so a day costs what the originals later lose or
rewrite. A record that was in the day before and is nowhere now counts as
*aged out* when it is older than the days Claude Code keeps records
(`cleanupPeriodDays` of its config folder's `settings.json`, 30 when unset), as
*removed* when it is younger, and the run ends red for any removed one. A record
that only moved between folders is not gone. A file that was made and removed
between two runs is in no copy.

The copies hold the words of the records, so the entry guard holds them the
same way: reading one is reading inside the areas its session read inside, and
no session writes, removes or moves a copy or a folder that holds the copies.
To put a lost record back, the operator copies it out of a day's folder by hand.

## Scan guarantee

The contract a machine-wide install provides, stated precisely — both
directions.

### Guaranteed

`doctor.sh --machine` lists the repositories those exceptions leave out:
it walks the areas (the `_exempt` ones too), the weekly audit's
`REPOS_GLOB` and the platform's `agents/` and `tools/`, and names each
repository that runs hooks of its own (`core.hooksPath`), opts out
(`guard.scope exempt`, `guard.exemptPrefix`), or lies in an `_exempt` area
with a remote a push to which is compared with no area. A session that
works in a folder sees the lines of the areas it reads and a count of the
rest. The walk takes about a minute on large areas, so `--save` keeps the
list (`unchecked-repos.txt` beside the weekly audit's logs, one
`outside<TAB><area><TAB><repo><TAB><why>` line each), and the weekly audit
refreshes it. A repository its owner keeps outside on purpose (a private
record that should hold no scan at all) is named in `unchecked-kept.txt`
beside the weekly audit's settings, one `<path>  # <reason>` per line: it is
then said as kept, with its reason, on a `kept<TAB>...` line, and not counted,
so the list on every screen names only what nobody has decided. A line
without a reason keeps nothing.

On a machine where `doctor.sh` reports no gaps, for every repository
except an explicit `exempt`. Each behavioural guarantee names the test
file that pins it — the bats suite is the executable form of this
contract:

- **No commit is created** whose staged file contents or commit message
  match the word list (`pre-commit`, `commit-msg`). The scan reads the
  staged blobs, not the working tree — cleaning a file after staging it
  does not unblock the leak. Pinned in `tests/git-hooks/hooks.bats`.
- **A file is read by what is in it**, and passed by its name only where no
  text of the agent's can be in it: an image (`.png`, `.jpg`, `.jpeg`, `.gif`),
  a compressed stream (`.gz`), a file a build made (`.so`, `.dylib`, `.dll`,
  `.exe`) and a `.pdf` (its body is a compressed stream; a document is read
  with `pdftotext` by the corpus scan). A `.zip`, a `.tar`, a `.npy` and a `.bin`
  keep the text put in them as it is, so they are read: a zip member by member,
  a file with a NUL in its first 8,000 bytes by the runs of text in it, where a
  word of four characters or fewer counts only with no letter or digit going on
  from it on either side (the bytes of weights and packed data hold three letters
  between letters by chance; a path a build wrote has a symbol around the name),
  and a longer word counts wherever it stands. The matches in a run are taken
  from the left, one place at a time: where the reading the word list's pattern
  chooses first does not count, the other readings of the pattern at that same
  place are tried in the pattern's order and the first that counts is the hit;
  nothing is tried across places. Pinned in
  `tests/scanners/words/scanners.bats`.
- **No push publishes** matching content: every outgoing commit is
  deep-scanned — all blobs (full diffs), the message, and the
  author/committer name+email — and the pushed branch or tag name is
  scanned as well (`pre-push`). On a push to
  `git@github.com:<owner>/<repo>` or `https://github.com/<owner>/<repo>`,
  what that account already shows of itself passes in the author/committer
  fields alone: a name that is exactly `<owner>`, and an address that is
  exactly `<owner>@users.noreply.github.com` or
  `<digits>+<owner>@users.noreply.github.com` (`--dest <push URL>` of
  `anon-audit-deep.sh`; pinned in `tests/scanners/words/scanners.bats` and
  `tests/git-hooks/hooks.bats`). A new-branch push scans exactly the
  commits the remote does not already have, less those another remote holds
  when a push there is checked against the same areas
  (`corpus-scan.py --checked`): they have crossed every boundary this push
  crosses, so a company's history pushed for the first time to another
  machine of the company is not scanned whole again. A remote on a machine
  no `host:` line of `areas.txt` names is not counted among them: what it
  holds may never have been judged. What a push sends is decided in
  one place, `scanners/destinations/dest-known.py`: which commits go out, whether the push
  rewrites history, and of a rewrite what the destination already holds. No
  check reads the history on its own, and pre-push turns `git replace` off
  for all of them: a push sends the objects as they are. pre-commit does the
  same for what is staged. A rewritten history (a force push, or a whole history sent again) gets a new hash for every commit, colleagues'
  too, so the destination is fetched once and every check leaves out the
  same things — files whose blob it holds, commit texts it holds, authors
  and committers it carries. What the rewrite made new is checked as before.
  A commit whose author, committer, both dates and text are those of a commit
  a remote declared in the destination's boundary (`repo:` lines of
  `destinations.txt`; a remote declared `outside`, or not at all, is not
  compared) holds counts as that remote's own in the identity check: a history
  cut out of a repository with `git filter-repo` numbers every commit anew and
  keeps these, so a colleague's commit in it is not taken for one made here.
  The tree is not compared (the cut changes it; the word scan and the
  document scan still read what is in it), and one thing differing, a date or a
  word of the text, sends the commit to the check as before. What the remote
  holds is read from the tips it reports itself (`git ls-remote`, one call per
  remote of the boundary), not from the remote-tracking refs, which a
  command can write to anything: a commit number is a digest of its history,
  so what is reached from a reported tip is the remote's. The remote is asked
  at the very address its boundary was drawn from (its push address), from a
  folder outside the repository, so the repository's own settings
  (`remote.<name>.url`, `url.*.insteadOf`) cannot send the question somewhere
  else. The question goes out with a listed environment only: `PATH`, `LANG`
  and `LC_*`, `SSH_AUTH_SOCK` (ssh's keys), `GH_TOKEN` and `GITHUB_TOKEN` (what
  the `gh auth git-credential` helper reads), and the operator's own home
  from the password database, not the variable. Every `GIT_*` variable and
  every proxy variable is dropped, because a push line can carry
  `GIT_SSH_COMMAND`, `GIT_SSH`, `GIT_PROXY_COMMAND`, a `GIT_EXEC_PATH` with a
  helper of its own, or a proxy with `GIT_SSL_NO_VERIFY`, and they reach the
  question but not the push, which goes the real way. A proxy the operator
  needs is read from git's own settings in the home, not the environment.
  A remote that does not answer holds nothing for this, and `dest-known.py`
  names it on stderr with git's first line of the reason, so the one who
  pushes can tell a remote that was not asked (a token in the environment it
  refuses, for one) from a remote that holds none of what goes.
  The question is put once per ref, by `dest-known.py kin`, which writes, for
  each commit of the range a remote of the boundary holds under another hash,
  the lines the original adds, the paths it touches and the ids of the files
  it writes into a file; every
  check of that ref reads the file named in `GUARD_DEST_KIN` and asks nothing
  more. A rewrite (a whole history sent again counts as one) asks, and so does
  a push that only goes further when a remote besides the destination is
  declared in the boundary and checked against the same areas (a history cut
  out and sent in pieces). With no such remote a push that only goes further
  puts no question ahead, so a clean one asks no remote beyond what the
  identity check asks; when a check refuses one of its refs, the question is
  put then, and if a remote of the boundary holds commits of the ref under
  another hash it is judged once more without what they add, with one line
  saying how many commits, lines and paths that leaves out. The document scan
  leaves out of such a commit a line the original adds too (only the lines the
  original added, read in one `git log --no-walk` call), and the `clean (...)`
  line says how many it left out. The deep word audit leaves out the same:
  those lines, the commit's text and its author and committer, which are the
  original's whatever the cut did to the tree, and a path the original touches
  too. The comparison of whole files leaves out a file the original writes with
  the same bytes, at whatever path. A line, a path or a file the cut made new
  is still compared and scanned. A
  `GUARD_DEST_KIN` that cannot be read leaves out nothing and says so. A
  question that fails refuses a rewrite; ahead of a push that only goes
  further it leaves every line judged.
  Only a destination GitHub answers is private has remotes of its boundary: a
  public one is outside every boundary whatever a `repo:` line says, and one
  whose visibility is unknown is taken the same way, with one line on stderr
  saying it could not be told, so nothing a private remote holds is left out
  of a push to it, for the identity check either.
  Pinned in `tests/git-hooks/hooks.bats` (a check added without what the destination
  holds fails it) and `tests/scanners/corpus/corpus-scan.bats`.
  The scan runs while git holds the connection to the remote open, so a
  push that sends a whole history (a new or recreated repository) can
  outlast an idle SSH connection: set `ServerAliveInterval 30` for the host
  in `~/.ssh/config`.
- **A word list that does not compile refuses to scan** (exit 2,
  configuration error) — a broken fragment can never silently disarm a
  boundary. Pinned in `tests/scanners/words/scanners.bats`.
- **A private-document scan that breaks refuses as not judged** (exit 2)
  — an error inside the scan is never taken for a finding, and the
  refusal says the call could not be judged, not that it carried private
  text. Pinned in `tests/scanners/corpus/corpus-scan.bats`.
- On identity-enforced repositories (enforced org / no-remote /
  `guard.scope enforced`), additionally: the committer and every author
  in the outgoing range must be on the identity allow-list, and direct
  pushes to protected branches of a pull-request host are refused. That
  host is GitHub as `_common/github_host.py` reads it, an alias of ssh's
  settings too, and an address it cannot tell of counts. A remote without
  pull requests — a plain ssh host holding a rail's history, a folder of
  this machine — has no review flow to bypass, so a direct push there is
  allowed. A host with a label that begins `github` (a GitHub Enterprise
  one) counts as such a host too. The enforced org is read the same way:
  by an address that spells `github`, and by any other name of the host
  that reaches it. Pinned in `tests/git-hooks/hooks.bats`.
- PRs opened through `scripts/pr-create.sh` have their title and body
  scanned before `gh pr create` runs.
- **Nothing the `gh` CLI sends leaves unscanned** while the PATH shim is
  installed: the argument vector, any file passed as a body, notes,
  template or request payload, the assets of `gh release create|upload`
  and a payload piped in on stdin are all scanned first. A body, notes or
  template file is read however its option is written (`-F f`, `-Ff`,
  `-F=f`, `-dF f`, `-T f`, and `-F -` for stdin). Not read: a field of `api`
  or `workflow run` joined to its option (`-Fkey=@f`, `-fkey=value`), and the words of a
  body, notes or template file in UTF-16. An asset is read
  by its name and by its text: a text file whole, an Office document, a
  PDF and a zip as a file `curl` uploads is read, the files a pattern finds
  where `gh` expands the pattern itself, and the file before a
  `#<label>`. Not read: what a program, a disk image, a `.tar.gz` or
  another file with no text holds, and what of a zip is past the limits of
  *Private documents* -- the asset goes, its name scanned, and the call
  prints one `not read` line. An asset that is not a regular file (a pipe)
  is refused. Read-only subcommands (`view`, `list`, `status`, a plain
  `GET` through `api`, …) pass through untouched, because those
  legitimately name accounts and repositories. An unrecognised subcommand
  is scanned rather than assumed harmless, and an unresolvable scanner
  refuses the command. The word list is the one of the repository the call
  sends to (see *Word list*), not of the folder it is typed in. Pinned in
  `tests/gh-shim/gh-guard.bats` and `tests/gh-shim/release-assets.bats`.
- **A Claude Code session with the agent entry guard registered** does not
  write a repository outside the areas it read, and does not commit, push or
  send through `gh` outside them; with or without areas, it does not run a
  command that switches the guards off or around, does not start a Claude
  Code session of its own and does not write Claude Code's settings. Pinned in
  `tests/agent-hooks/claude-code/area-guard.bats`, `area-guard-writes.bats`,
  `area-guard-handoff.bats`, `area-guard-switch-off.bats`, `nested-claude.bats`
  and `approval.bats`;
  installing and registering it in `tests/scripts/install.bats`.
- After the fact, `anon-audit-deep` sweeps 11 sources — tracked files,
  every history blob, commit messages, branch names, tag names +
  annotations, author/committer fields, GitHub PR + Issue title/body +
  comment threads, repo description/topics/homepage, releases, and
  Actions run titles.
  The weekly audit runs it scoped to the week's activity.
  10,000 lines or more are compared with the word list by up to four processes; a comparison that fails
  counts as a hit.
  Findings that will not be rewritten (history, PR text) can be accepted as
  known: `scripts/weekly-audit.sh --accept <repo>...` records each
  repository as it stands in `~/.config/guard-dispatcher/known/<repo>.known`
  (the ref tips, HEAD's commit, the time, and the matching lines of branch
  names, tags, metadata and releases). From then on only what appears later is
  red — a new commit carrying a known word included. A hit in a tracked file is
  known when its line stood in the same file at the recorded commit, or the
  file is unchanged since; a record that names no commit scans the files whole
  (`anon-audit-deep.sh --known FILE` / `--record-known FILE`).
  A run whose word scan did not read everything (a `perl` that failed, a tracked
  file that could not be read, a `git log`, `branch`, `tag` or `for-each-ref`
  that failed) is not clean and writes no record, `--next-known` or
  `--record-known`: what it did not read stays to be read. Nor does
  `--record-known` write one, and it fails, when a GitHub source was not reached
  (a `gh` that is not signed in, a call that failed); a machine with no `gh`
  records what it can read.
  A finding stays reported, week after week, until the operator decides to
  accept it: one no one has looked at is not taken as seen. With
  `ACCEPT_REPORTED=1` in `weekly-audit.conf`, each weekly run instead writes the
  record anew from what it looked at (`--next-known FILE`): what one run
  reported, the next takes as seen, so a finding is reported by the run that
  first finds it and not again. A run that could not reach GitHub leaves the
  record as it was.
  A repository under a folder named `archive` or `_archive` is not audited
  (`left out: <folder> (archive)` in the log).
  `--accept --as-of <UTC time>` (`2026-10-19T15:00:00Z`) records what had gone
  out before that time instead: each ref's newest commit before it is its tip,
  and PR / Issue text and run records are read from that time, so whatever came
  later is red at once. The matches of branch names, tags, metadata and releases,
  which carry no time to cut by, are recorded as they stand.
- Each repository in the weekly log opens with
  `--- <repo> (<sweep>[, known findings accepted], area <name>) ---`: the
  innermost area holding it, `-` for one outside every area, so its findings
  reach the sessions that read there. `area-guard.py reach` prints the areas a
  session of `GUARD_WORK_FOLDER` may read inside, one per line, to match against.
- **A finding a fixed scanner no longer reports is looked at again with
  `scripts/weekly-audit.sh --recheck [<repo>...]`.** A weekly log is the record
  of one run and is never rewritten, so the finding stays in it until the next
  run. `--recheck` audits again, with today's guard, the repositories the
  newest weekly run that reached its `=== done:` line reported
  (`scripts/_internal/audit_recheck.py` reads it), or only the ones named; a
  repository the weekly audit does not cover is refused. Each is scanned as the
  weekly run scans it: the same settings, the same known record (`ACCEPT_BEFORE`
  included, made in a scratch folder when the weekly run would make it) and the
  same area. It changes nothing the weekly run keeps: no weekly log, known
  record, incremental state or `MESSAGE_DIR` report, and it takes no decision as
  the operator's (that is `--accept`). With `ACCEPT_REPORTED=1` the known record
  already holds what the weekly run reported, so a recheck shows what the next
  weekly run would report. Exit: 0 all clean, 1 findings remain, 2 no settings,
  no finished weekly run, or a repository named that the audit does not cover.
  The result is a log of its own, `recheck-<UTC time>.log` (`2026-12-14T03-10-00Z`),
  in the folder of the weekly logs; `weekly-audit-*.log` does not match it, so it is
  never taken for a run:

  ```
  recheck of weekly-audit-2026-12-13.log at 2026-12-14T03:10:00Z
  left out: <repo> (not audited now)
  --- <repo> (<sweep>[, known findings accepted[ before <time>]], area <name>) ---
  <what the scan printed>
  --- <repo>: clean ---                  (or `--- <repo>: FINDINGS ---`)
  === done: <n> repo(s) with findings ===
  ```

  The first line names the log the run came from; a `left out:` line is a
  repository of that run the audit no longer covers; each repository opens and
  ends as in a weekly log. A log with no `=== done:` line stopped half way and is
  not a result. Pinned in `tests/scripts/weekly-recheck.bats`.
- **A GitHub source that cannot be fetched is reported as a finding, never
  as clean.** The audit settles reachability once before scanning and falls
  back to the keyring credential when an environment token cannot see the
  organisation; if no credential resolves the repository, every GitHub-side
  source counts against the run. Silence is not proof — an erroring API call
  used to collapse into empty output, which a scan reports as clean, leaving
  a whole organisation green forever. Pinned in `tests/scanners/words/scanners.bats`.
- **The GitHub-side sources are asked for an `origin` that names a repository on
  GitHub**: over https, `github.com` or `www.github.com`; over ssh, `github.com`,
  a `github-<alias>`, or a host that `ssh -G <user>@<host>` resolves to `github.com` or
  `ssh.github.com` (a dot that closes the host's name is dropped; one ssh cannot be asked about counts as GitHub, and so does an
  alias it does not know where `core.sshCommand` or `GIT_SSH_COMMAND` is set, or git fails to say whether one is,
  if its name has no dot or is `github.com-<name>`). An `origin`
  on any other host has none of them to read. This is wider than what lets a
  repository's own hooks run, which takes no other ssh name than
  `github-<alias>`.

### Outside the purpose — not watched

What the guard is for is in *What it watches*; these lie outside it.


- What a program does on its own after the call: a script or a program that
  posts over the network by itself is not read.
- A file that is not text (an image, an archive) is not compared.
- Numbers are not compared at all — short numbers are not specific to
  anything.
- What a person types or pastes: text the operator pastes into the
  conversation marks nothing, and other tools and hands are not held to the
  entry guard.
- Words of the agent's own pass by design: the private-document scan catches
  copies, and a sentence restated in the agent's own words carries no run of
  the original. Restating is how an agent tells another area what it needs to
  know without carrying the documents across.
- Someone else's code cloned into an area (`third_party`, fetched sources) is
  left out of the weekly audit: its history holds words strangers wrote.

### Not covered — gaps inside the purpose

- A pushed file is compared byte for byte (*A whole file the private side holds*): an image saved
  again, resized or put inside a zip or an Office file is another file. Nor is an image found that
  lies outside any repository or that a repository does not track, and a `gh` upload is not compared.
- `gh ssh-key add`, `gh gpg-key add` and `gh repo deploy-key add` send a
  public key: what the key file holds is not scanned.
- What a send carries in another spelling is not read: base64, a copy joined
  with `-` or another sign, an address taken from the environment.
- `dig`, `ping`, `telnet` and `open` are not read as sends, nor are
  `npm publish` and `docker push`, whose files are picked as they run.
- A string Python writes into a file the line runs that is not in its code (put together of pieces, decoded,
  read from another file) is not read, nor is what a file of Python code the line runs writes: only code the
  line holds (`-c`, a heredoc) is read for what it writes.
- A script `cat` writes and the same line runs is run unread. A file that code
  other than Python opens by a name it puts together, or that Python reads
  through a library (`pandas.read_csv`), is not added to what it sends.
- To a destination no line names, a session that has read inside no boundary
  sends anything (computer-use typing among it), and one that has sends what
  cannot be told before the run (a pipe, a variable) and files with no text.
  What an `osascript` hands an application is this machine's (`app:`) and is
  not scanned unless a line names it.
- A redirection or a program's output into a `file:` folder is told after the
  call, not refused before it.
- A file that is sent is not read for the text of a note a PDF holds off its
  pages (a sticky note, the comment on a highlight) or the name of who wrote
  it, since no poppler tool prints them; a note drawn on the page is read with
  the page. Nor are the files attached inside a PDF, or the pictures inside an
  Office document or a PDF.
- A tier's `boundary.txt` is changed unseen by a git that names no file
  (`pull`, `rebase`, `reset`, `stash`, a `checkout` of a branch), by a program
  that edits in place a file it is handed and the guard does not know to write
  (`perl -pi`), and by an unpacked archive that holds one.
- A walk made by an installed package, and one over a path put together
  from `__file__`, an argument or what a call returns, are not read. A tool
  that walks the tiers or the folders of the areas that way asks with
  `may-read` before it walks, and leaves out what it may not read.
- The hold a message from another machine puts on a session is read from the
  session's transcript, and only a tool call is refused: the agent still
  reads the message and still answers in words. A script the agent started
  before the message came in keeps running. A message is known to be from
  another machine by the line it opens with, so the hold is as good as the
  client's promise to open every such message with that line.
- `git commit --no-verify` skips the commit-time scan by design; the
  content is still caught at `pre-push` — but `git push --no-verify`
  skips that too. Bypass is a deliberate operator action, never a
  default.
- Text typed straight into the GitHub web UI — a wiki page, a gist, an
  edit made in the browser — never passes through this machine, so nothing
  scans it live. The deep audit covers PR/Issue title+body and comment
  threads (conversation + inline review comments) after the fact; a PR
  review *summary* body, wikis, and gists stay out of scope there too.
- The `gh` shim only guards calls that resolve through PATH, and PATH order
  is per-shell: a login `bash` rebuilds it from the system defaults and
  never reads a `zsh` profile, so the shim can sit first in one shell and
  behind the real binary in another. `bootstrap-machine.sh` resolves `gh`
  in every installed login shell and names the ones that miss it. Invoking
  the binary by absolute path goes around it regardless.
- A repository whose local `core.hooksPath` overrides the global one
  runs no baseline; `doctor.sh` exists to surface exactly that.
- The scan folds case and Unicode width (NFKC) before matching, but is
  otherwise literal PCRE against your word list — it cannot flag an
  identifier whose base form the list does not contain.
- A tool whose name says it reads is trusted to only read.
- An order is read from what the machine keeps, not from the operator's
  hand: the phrases are matched as written (a wording no tail covers is taken
  as an order), a message typed while the agent works may not be in the
  transcript yet when a call is judged, and a script the agent runs from a
  file is not read, so one that wrote the transcript would not be seen. What
  goes out is still only a call the agent showed, with the text it showed.
- A message between sessions is judged where the guard can see it: a
  `SendMessage` call, and a client that asks before it delivers. A client that
  does not ask delivers unjudged. A blocked local endpoint or tmux session is
  closed to the commands the guard reads (above), not to a script run from a
  file; and a machine's own name other than the loopback host is a `host:`
  name, so an endpoint reachable under it needs its own line.
- The agent entry guard sees tool calls only: a program that runs git for
  the agent (a script in another language) is left to the git hooks.
- A Claude Code session started by a name the command only builds as it runs
  (`$BIN -p`, a list the code puts together before it hands it to `subprocess`),
  by a script of the agent's tools as committed, listed in the setting and run with
  no variable given, or by a program the guard does not read, is not seen; nor is a Claude Code settings file in a folder whose
  name does not start with `.claude` (the folder `CLAUDE_CONFIG_DIR` names), or
  a settings file a program the guard does not know writes or takes away. A
  link to a settings folder made by code in a language other than Python, one
  made from a path that code joins out of pieces (`Path(home) / ".claude"`) and
  `Path.link_to` are not seen. The settings truths the distribution script copies are read as they
  stand when the call is judged: a program the guard does not read that changes
  one while the script runs is not seen.
- A listed script is trusted as its text is: what it does with the files it is
  handed, or with a variable the session's own environment already holds
  (`BASH_ENV` exported by an earlier call; the guard sees one command line), is not
  seen. A program option that loads code (`node -r`, `python3 -m` with a module of
  the folder) beside a listed script is not read as a variable.
- While the guard cannot judge, the calls that only read pass unjudged: they
  mark nothing, and the folder a session works in does not hold them back.
- While the guard cannot judge, `tabs send` and `tabs report` are refused too,
  so sessions cannot tell one another; what reaches the operator is a session's
  reply in its chat.
- A heredoc's body is not followed through a numbered descriptor (`exec 3> >(bash)`, then `>&3`), through a pipe
  into `docker exec`, to a program the line writes and then runs by its bare name (one found on `PATH`), or into
  what `cmake` reads.
- A hook whose process is killed from outside, or a machine with no `python3`
  on `PATH`, ends the hook without an answer, and the call runs.

## Escape hatches

- One-off bypass: `git commit --no-verify` / `git push --no-verify`
  (hooks are a guardrail, not a prison — but see your own policies).
- Per-repo bypass: set a local `core.hooksPath`.
- One-off `gh` bypass: `GH_GUARD_SKIP=1 gh …`.
- One-off private-document bypass: `GUARD_CORPUS_SKIP=1 git push …` (or `gh …`).
- Tuning the private-document scan: `GUARD_CORPUS_RUN` / `GUARD_CORPUS_LATIN_RUN`
  (run length for prose; changing either makes every kept print be made again,
  in a folder of its own, so before shipping a version that changes a value run
  `corpus-scan.py --refresh` from a copy of that version), `GUARD_CORPUS_CODE_LINES` (how many consecutive whole
  lines of an area's code a sent file must hold to be a hit),
  `GUARD_CORPUS_WALK_WAIT` (seconds a scan waits for the walk or the build it needs when no tables on disk can judge, default 60),
  `GUARD_CORPUS_DUE_WALK_WAIT` (seconds a scan waits for a full walk that is due while tables that fit are on disk, default 0),
  `GUARD_CORPUS_CATCH_UP_WAIT` (seconds a scan waits for another process's catch-up, default 10),
  `GUARD_VISIBILITY_TTL` (seconds a repository's visibility is remembered).
- An AI agent is held to none of these: the agent entry guard refuses any
  command that carries them: it is the operator's own to do by hand.
- Full uninstall:
  `git config --global --unset core.hooksPath && rm -rf ~/.git-hooks`,
  `rm ~/.local/bin/gh`, and the `area-guard.py` entry in each Claude Code
  settings file.

## Repository layout

```
git-hooks/          entry points git calls: pre-commit / commit-msg / pre-push
  _internal/        the dispatcher library they share (dispatcher-common.sh) and
                    force_push.py, the check of a push that rewrites or deletes a default branch
gh-shim/            entry point PATH resolves as `gh`: gh-guard.sh
agent-hooks/        entry points an AI agent calls before each tool:
                    claude-code/fail_closed.py, which runs area-guard.py and
                    refuses what changes anything when it cannot judge
                    (read_only.py says what only reads);
                    claude-code/area-guard.py (with outgoing.py, the send guard,
                    placed_copies.py, what a copy would put where a `copies` line holds,
                    hit_places.py, which line a refusal met,
                    closed_files.py, the files closed to every session,
                    boundary_keys.py, who may write a tier's boundary.txt,
                    local_doors.py, the endpoints of this machine given to
                    someone, order.py, the operator's order for a send, push_options.py,
                    how a `git push` is read for a force, substitution_words.py, a substitution
                    kept in its command's words, new_repositories.py, whether a
                    command's git stays in the repositories it makes, config_home.py,
                    whether a command moves where git reads the operator's settings,
                    nested_claude.py, whether a command starts a Claude Code session of its own
                    and which files are Claude Code's settings, peers.py,
                    another session as a destination, and children/, the
                    register of a session's children and what each may do);
                    claude-code/programs/, the table of what each program does
                    with its arguments, one TOML file per program (see below);
                    claude-code/calls/, the code a call runs, read for every
                    reader (see below)
scanners/           the judgement the entry points call, one folder per role:
  secrets/          secret keys: secret-scan (files, a commit, a push), secret_check (what the other
                    parts import), curl_parts (what of a curl is not looked through)
  words/            the word lists: anon-scan, anon-pattern, anon-audit-deep
                    (11-source audit), anon-fix (history scrub), anon-sync-truth
  corpus/           what was copied out of the private side: corpus-scan (text), same_files (whole files)
  destinations/     where a send goes: send-scan (a payload bound for a declared
                    destination, or for another session), dest-known (what a
                    push sends)
  _internal/        log-lines.sh, the log lines the shell scripts share
_common/            guard_places.py: where every setting, mark and cache sits
                    (read by the hooks, the scanners and the scripts);
                    guard_registration.py: whether a Claude Code settings file
                    registers the guard's entry hook (read by doctor.sh and the entry guard);
                    trials.py: the checks on trial, what a machine says of them and their record;
                    judging_git.py: the git the guard runs about a repository while it judges,
                    which runs none of the programs that repository's settings name;
                    git_program_settings.py: the line a git setting hands to a shell, however
                    the setting is written
configs/            anon-words.example.txt, the format of a word list
skills/             the plugin's skills (guard-settings), listed by
                    .claude-plugin/ (plugin.json and marketplace.json)
scripts/            setting up and checking a machine: bootstrap-machine.sh,
                    install.sh, doctor.sh, pr-create.sh, tier-archive.sh,
                    weekly-audit.sh, install-weekly-audit.sh, self-test.sh
                    (whether a checkout's entry guard still judges calls),
                    hook-verdicts.sh and new-stops.sh (what a change of the
                    entry guard would stop), guard-alive.sh and record-copies.sh
                    (noticing a cut guard, keeping the records recoverable), trials.sh (what
                    each check on trial would have stopped)
tests/              bats suite, the same tree as the parts it tests
  _internal/        helpers.bash, the fixtures every test loads
docs/               documents for contributors: internals/verification.md
.githooks/          the repository's own commit hook: branch guard, secret
                    scan, template check
.tooling/           this repository's gates, run by `task ci`; repo/ holds
                    its own values
```

`.githooks/` and most of `.tooling/` come from the repository template and are
changed there (see `CONTRIBUTING.md`).

### The program table

What a program does with its arguments (`sudo` runs the words after its options, `tar -x -C` unpacks into
a folder, `curl -d` sends a body, `os.walk` reads every file under a folder) is a row of a table, not a
list of names in the code that reads a command. `agent-hooks/claude-code/programs/` holds one TOML file
per program (`tar.toml`, with the other names it goes by in `names`) and, for a language's calls, one per
call (`agent-hooks/claude-code/programs/python/os.walk.toml`). `agent-hooks/claude-code/programs/registry.py`
is the only reader of the files; the guard's modules ask it (`names_with`, `words_of`, `entries`) and keep
the verdict (what to refuse, and whose it is to change) to themselves.

A file holds tables of the seventeen kinds of work a program does (`runs_rest`, `code`, `code_file`,
`stdin_code`, `no_exec`, `writes`, `removes`, `moves`, `links`, `unpacks_into`, `archive`, `reads`, `walks`, `sends`,
`changes_credential`, `skips_hooks`, `carries_text`), and under them the keys that say how the arguments are used.
`agent-hooks/claude-code/programs/_template.toml` lists every kind and key with what it means; a table of any
other kind is refused. Adding a program is one new file; nothing else changes. The table is read with
Python's `tomllib` (3.11 or later) once per process, and kept parsed beside the files in a `__pycache__`
folder, which is rebuilt whenever a file changes.

### The code a call runs

A command that hands a file to a program (`python3 fix.py`, `bash run.sh`, a script run by its own path, `bash < run.sh`) runs
code the guard has not been shown in the line, so it reads that code as if it had been written there.
`agent-hooks/claude-code/calls/` is the one place that does it. A reader builds a `Call` (the program and
its words, the folder the command stands in, the files its standard input comes from, the variables it was
given) and asks `calls.read(call)`: the answer holds the code of the file as the disk holds it, the same
code with what the command line being judged writes there first (`cat > fix.py <<EOF ... EOF; python3
fix.py`), the words handed to it and the file it came from. `calls/arguments.py` puts those words into the code
(`$1`, `$@`, `shift`, `sys.argv[1]`) for a script that writes where its arguments say. What the code does with
a path, a folder or a host is still judged by the reader that asked.

What Python code of the line puts into a file is read with that file in the same way
(`agent-hooks/claude-code/code_writes/python_texts.py`). The whole text is read where the code puts it together
of strings, `+`, f-strings, `sys.argv[n]`, `open(p).read()`, `read_text()`, `str.replace`, `write` and `write_text`,
one statement after another. Where it does not (a loop, a function, a slice), each string of the code that may go
into a file is read, if it reads by itself, beside what the file already holds. A file the code names by a word
whose folder a variable gives (`"$S/x.sh"`) is taken for any file of that last name.

What the shell of the line writes or copies into a file whose folder the line names only as it runs (`S=$PWD; echo …
>> "$S/m.sh"; bash "$S/m.sh"`, or `S=$(mktemp -d)`) is read with the file of that last name, in whatever folder the
line runs it (`line_writes.by_last_name`). It may be another file of the name, so each such text is read only as it
reads by itself.

What an edit in place puts into a file the line runs is read with it in the same way (`sed -i`, `gsed -i`,
`perl -i -pe`:
`agent-hooks/claude-code/calls/edit_texts.py`): the replacement of each `s`, and the text of `a`, `i` and `c`, whether or not
the edit finds what it looks for. What a script in a file (`sed -f`) or other Perl puts in is not read, nor is
a replacement of one word in a file of Python, where it is a name or part of a string.

A shell handed a process substitution as its script (`bash <(cat run.sh) a`, `sh <(…)`, `source <(…)`, `. <(…)`) is
judged as the pipe that runs the same code (`cat run.sh | bash -s -- a`;
`agent-hooks/claude-code/calls/substituted_scripts.py`), so
`<(curl …)` is judged as `curl … | bash` is. A `<( )` handed to a program that is no shell (`diff <(cat a) <(cat b)`)
is not read as a script. What the pipe does not read stays unread this way too: the output of anything but a plain `cat`
of named files or a text the line spells, and `bash < <(…)`.

### Reading a command line from its syntax tree (side by side)

The guard is moving its reading of Bash command lines to mvdan/sh's syntax tree. `_common/shfmt_tree.py`
reads a line with `shfmt --to-json` in the bash dialect, and `_common/shell_tree.py` builds from the tree
the steps the entry guard judges; a line with no tree is refused with why (no shfmt, no answer in time,
or not bash). No hook calls them yet.

Until the guard switches, `scripts/tree-parallel.sh` runs both readers side by side over the Bash calls
of the conversation records, once a day, and appends to `<root>/state/guard/tree-parallel/differences.jsonl`
(`~/.local/state/guard-dispatcher/tree-parallel/` with no platform root) one line per command they read
differently: an HMAC of the command under a key made once per machine, its length and the kinds of the
difference, never the command's text. A difference is opened by finding the command with that HMAC in
the records, from a session that may read where it ran. Register it with
`bash scripts/install-tree-parallel.sh` (launchd, asked every hour and at login); a machine without shfmt
(`brew install shfmt`) records that it skipped.

### Counting what a tightening would stop

Before a change that tightens the entry guard is merged, a reviewer asks which real commands it would start to
stop. `scripts/hook-verdicts.sh <tree of the guard> <cwd> <file of commands>` gives one tree's verdict on each line of
a file, with the kind of its reason (`area`, `records`, `settings`) and never the reason. `scripts/new-stops.sh`
does the whole count in one command:

```sh
bash scripts/new-stops.sh <version before> <version after> --match <regex> [--match <regex> ...] \
    [--with <regex>] [--tool <glob> ...] [--days 14] [--records unmarked|<folder or file of records>...] \
    [--count-only] [--partial] [--workers N] [--show]
```

It exports both versions with `git archive` (the copies are removed at the end) and takes each conversation record
as one conversation. All its tool calls (Bash, the file tools, MCP tools and the rest) are replayed in the order of
the record through the area-guard.py of each version, under a trial session of that conversation's own: what the
conversation read marks it as it did then, and marks no other. Each is judged with the work folder the guard kept
for that session (none when it kept none), never with the one of the session that counts, and as no child tab.
Conversations run side by side, `--workers` calls at once (4 unless said). Nothing is run.

The verdicts and kinds of reason of each conversation are kept, for each version, as soon as that conversation ends, so
a run that was stopped goes on where it was when started again with the same arguments, and `--partial`, run from
another terminal while a count is at work, judges nothing and prints `judged N of M conversations` and the count of
those N (each call under the number it has in the whole count). What is kept is read again only while all of these are
what they were: the version's commit, the settings, word lists and tiers' `boundary.txt` files of the machine, the
folder of `--after-settings` (for the version after alone, so a changed version after reads the judgements of the
version before again), the `GUARD_*`, `ANON_*` and `AREA_GUARD_*` variables, the platform root, `HOME`,
`CLAUDE_CONFIG_DIR` and `XDG_CONFIG_HOME` (a terminal that has other ones sees none of it), the interpreter,
the count's own files, the calls replayed of the conversation with their folders, and the scripts those commands name.
A conversation still being written is judged again, whole, once it holds a new call to count. Not among them are the
other files the guard looks at (a script that a script runs), the tables of private documents, the programs the guard calls and `PATH`: after a change of one of those, remove
the folder to judge again. It holds no command, path or reason, only the owner reads it, and a file written over 14
days ago is removed by the next run: `<platform root>/cache/guard/new-stops`, or `~/.cache/guard-new-stops`
without a platform root. A conversation with a call the guard did not answer or broke on (its verdict is `broke`, not `stop`), and one judged after a
setting changed, are not kept.

The calls counted are those made within the last `--days` whose tool fits a `--tool` glob (every tool when none is
given) and that a `--match` pattern finds (and `--with` too, when given). The patterns search the command of a Bash
call, the path of a Read, Edit, Write, MultiEdit, NotebookEdit, Grep or Glob call (a search naming none: the folder
of the call), and the input as JSON of any other. Every call counts, a repeated one each time; a call that two
records carry counts once.

It prints two lines, what was read (`records N / commands N / matched N`) and the pairs of verdicts
(`pass->stop=3 pass->pass=40`), then one line for each counted call whose verdict changed: its number, the verdict
before and after, and the kind of the reason. After them come the changes by tool name (`tool <name> <pairs>`) and
by kind of reason (`kind <kind> <pairs>`, `-` for a reason of no kind). It prints no command, path or reason, which
may carry a word of a boundary; `--show` adds the first 80 characters of each changed call's command, path or
input, for records that hold none.

The kind of a reason is `records`, `area` (a read outside the session's area) or `settings` as `hook-verdicts.sh`
tells them, and for the other refusals, by their words: `carry` (a session that read inside an area writes or sends
outside it), `handoff`, `words` (a word list), `send`, `closed`, `own` (the guard's own lines), else `-`. With the
direction of each pair (`pass->stop` newly stopped, `stop->pass` newly passing) the `kind` lines say what a change
starts and stops stopping, by why.

The hook judges against the files as they are now, not as they were. A counted call of a file tool whose path is
gone is told in a line `missing=N changed=M`: the N - M that did not change are in no pair, so they are not read as
unchanged. A Bash or MCP call names no path the count can check.

Before it judges, it writes one line to the standard error, `matched N of M commands in R records; replaying K
calls, judging takes about T min` (kept judgements counted in; a second line says how many there are), so a wide
pattern shows its size first. `--count-only` writes that line and stops
with exit code 0, without exporting a version or judging a call; narrow the patterns until the time is short, then
run the count.

`--records unmarked`, the default, reads the records of every session whose mark file names no area (a session with
no mark file counts), found by the names and times of the entries of the folders of records, so the record of a
marked session is never opened; give folders or files of records instead where the reader may
read them. The `--match`, `--with` and `--tool` of a pull request, written in its description, let a reviewer on
another machine repeat the count with the one command.

The trial marks stay in the folder of marks: one file for each conversation and version that read inside an area.

`--after-settings <folder>` counts what a change of the settings would stop: the version after reads the settings the
folder holds, by their flat names (`destinations.txt`, `closed.txt`, ...), in place of the machine's, and the version
before reads the machine's. Give the same version twice to count a change of settings alone. The settings of the
machine are not written, and only the exported tree of the version after is told where to read them, so every other
place the guard knows its settings by stays as it is. The names are those of that version's table of settings; any
other name is refused unread. A setting that is a folder is the machine's folder with the given files laid over it.
The word lists are not a setting of that table and cannot be swapped. With `areas.txt` or `areas` swapped, the key a
write of a tier's `boundary.txt` takes stays the machine's file. Writes of the settings files themselves may be judged
differently when `openings.txt`, `agent-writes.txt`, `orders.txt`, `agent-off` or `guard-owners.txt` is swapped: the
guard also names those files by where `setting()` puts them.

The tables of private documents are made with `areas.txt`, `areas`, `allow.txt`, `ignore.txt`, `background.txt` and
`patterns`. Swapping one of them gives each version its own copy of the cache of those tables, brought up to date
(`corpus-scan.py --refresh-public`, then `--walk`) before anything is judged: that takes a walk of the private documents
for each version, which the estimate does not count, and the cache of the machine is not written. The copies are
clones (`clonefile(2)`, macOS); where the files cannot be cloned the count of those six is refused rather than copying
them whole, and the other settings are counted as above. The copies hold prints of private documents: they sit in a
folder only the owner reads, removed when the run ends, also on an error, Ctrl-C or TERM (a KILL leaves it, as
`new-stops-private-*` in the folder for temporary files). Only the line of each exported tree that says where the cache
is is changed, and a version without that line, or with two, is refused. The tables of the Drive lists
are not among them: the trial reads and writes those of the machine, as a call does.

`scripts/count-gated-lines.sh` counts what a change of the send gate would reach without judging a call: the Bash
lines the version's gate may be put ahead of (`gated_words.catchable`), and the `ssh`, `scp`, `sftp` and `rsync`
calls in them and in the code they hand on.

```sh
bash scripts/count-gated-lines.sh <version> [--days 10] [--records unmarked|<folder or file of records>...] \
    [--lines <file>]
```

It exports the version with `git archive` (the copy is removed at the end) and reads the records as `new-stops.sh`
does, `--records unmarked` by default. It prints numbers only: how the machine's settings hold each machine called
(`declared`, `needs an order`, `undeclared`, `variable`, `no machine`), whether the call is written on the line or in
handed code, whether the line loops, and for a declared machine, one needing an order or a variable what feeds the
call. It names no machine and no command; `--lines` writes the lines a person has to read, commands included, to a
file that stays on the machine; in an agent's session the guard is first asked (`may-write`) whether the session may
write that file, and a refusal ends the run before anything is read. A version with no `catchable` is said so and
nothing is counted.

#### Counting the notices of the watch after a call

`new-stops.sh` counts verdicts given before a call. `scripts/after-notices.sh` counts what the watch after a call
would tell the agent about the files its calls wrote:

```sh
bash scripts/after-notices.sh <version> [--days 14] [--records unmarked|<folder or file of records>...] \
    [--after-settings <folder>] [--count-only]
```

The writes of each record are made again, in order, in a disposable copy of the machine, one copy for each
conversation and two conversations at a time, under a private folder removed at the end. Each write is judged by the
version's `area-guard.py` before it and, unless that refuses, by its `handed.py` after it. Written again are:

- the Write, Edit, MultiEdit and NotebookEdit calls,
- what a command's heredoc with a quoted delimiter puts into one file whose path the line spells out
  (`cat > <path> <<'EOF'`, `tee <path> <<'EOF'`). The command is not run: the hooks are asked about a command that
  does that write alone,
- the calls the record says the guard refused then (their result starts with `area-guard:`, `outgoing:` or
  `handed:`). Calls that failed for another reason are left out.

Where the record does not tell the whole file before an Edit or a MultiEdit, the text it takes out stands for the file
before and the text it puts in for the file after, at the path it names; these are counted in `partial`. For them a
`place` notice, which the path alone decides, is counted right, and `names`, `copies` and `secret` are at least what
is shown.

The copy holds the settings and the tiers' `boundary.txt` files, moved to it (a list of folders names the machine's
folder and the copy's), marks of its own, and for a written file in a repository that repository's history, remotes
and root ignore rules, its objects borrowed and not copied. The tables of private documents are the machine's as they
are: the few files a scan reads are cloned, the prints kept per document are read where they are, and the exported
scan is told neither to walk nor to rebuild (where the machine has no tables, they are built in the copy). No file,
setting or mark of the machine is written. For records named by folder or file, the calls that write nothing are
judged too, so that what the session read marks it; `unmarked` sessions read no area, so only their writes are.

It prints counts and times, never a path, a word or a line:

```
records 3 / calls 120 / writes 40
replayed=35 stopped=2 failed=1 errors=0
not replayed=52 edit=2 bash=50
heredoc=21 notices=2
partial=4 notices=1
refused=3 notices=1
notices=4 notes=0
kind	names=3 copies=1 place=0 secret=0 other=0
day	2026-01-05	writes=40 notices=4
timed 38 writes one at a time
seconds before	median=0.45 p95=0.70
seconds after	median=0.10 p95=0.16
seconds both	median=0.55 p95=0.86
```

`stopped` writes were refused before they were made; `failed` ones are left out; `errors` are hooks that ended badly,
whose writes were not judged. `not replayed` are notebook edits whose file the record does not tell, calls that name no file
or no text, and the commands none of whose writes can be written again; a command with a replayed
heredoc may have written more. `heredoc` and `refused` count those writes among all, with the notices they got.
`notes` are remarks beside a result that tell of no finding. The times are taken apart, from up to 100 writes judged
one at a time: the hook before the call, the one after, and both. A notice can be of more than one kind.

Not held by the copy: files the calls did not write, `.gitignore` files below a repository's root, documents changed
since the tables were last brought up to date, and a folder of an area reached through a link. A version whose watch
is switched by a setting keeps the machine's value unless `--after-settings` gives another. One line counts the writes
of a version with `hand-writes.txt` set to `tell`:

```sh
tell="$(mktemp -d)" && echo tell > "$tell/hand-writes.txt"
bash scripts/after-notices.sh <version> --after-settings "$tell"
```

## Tests

```sh
brew install bats-core parallel jq go-task   # once
task ci
```

`task ci` runs every gate of the repository, ending with the bats suite, and is
what GitHub Actions runs on a pull request. The suite runs in parallel, one
test per core (`--jobs` needs GNU parallel); `bats -r tests/` runs it alone,
one test after another.

Every test builds a throwaway git repo and a sentinel-only word list
under the test tmpdir — no operator data is read and nothing outside
the tmpdir is touched.

`tests/contracts.txt` says in one row what each test file keeps (the code it
guards and the promise); `task lint:test-contracts` fails when a test file has no
row or a row names a file that is gone. A new test file comes with its row. The
suite ends with its ten slowest tests.

## License

Apache-2.0
