# guard-dispatcher

Machine-wide git hooks dispatcher for anonymous, AI-driven development.
One install arms every git repository on the machine with identity-leak
scanning at the commit, push, and PR boundaries — no per-repo setup, no
way to forget a repo.

## Why

Per-repo hooks fail open: a fresh clone, a new repo, or a forgotten
`core.hooksPath` silently runs no checks at all. guard-dispatcher moves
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
| commit (message) | `commit-msg` | commit subject/body scanned |
| push | `pre-push` | outgoing commit range deep-scanned (blobs, messages, authors); every author/committer must be an allowed identity, or a GitHub bot account |
| push (refs) | `pre-push` | branch/tag names scanned; direct pushes to main/develop refused (initial branch-creating push exempt; `GUARD_ALLOW_PROTECTED_PUSH=1` overrides once) |
| PR | `scripts/pr-create.sh` | PR title/body scanned before `gh pr create` |
| any `gh` send | `gh-shim/gh-guard.sh` (PATH shim) | argument vector, body/notes/template files and stdin payloads scanned before the CLI runs; read-only subcommands pass through |
| AI agent tool call | `agent-hooks/claude-code/area-guard.py` (Claude Code PreToolUse hook) | a session that names the folder it works in reads only inside the areas that hold it; a session that read inside a private area cannot write a repository outside it, nor commit, push or send through `gh` there; no session can switch the guards off or around, start a Claude Code session of its own, or write Claude Code's settings |
| AI agent send (tool, network) | `agent-hooks/claude-code/outgoing.py` (called by the same hook) finds the send, `scanners/destinations/send-scan.py` judges it | what a tool sends to a service (MCP tools, Artifact) or a `curl` / `wget` sends with a body is scanned like a push, against the areas its declared destination is outside of; a destination can be blocked for sending outright |
| AI agent message to another session | `agent-hooks/claude-code/peers.py` (called by the same hook, and by a client that relays messages) | a message is judged by where the receiving session has read: text of an area it has not read inside is refused, words of the sender's own pass, in every direction |
| repair | `scanners/words/anon-fix.sh` | rewrites unpushed history in place (`git filter-repo`) so neither the leak nor the repair scar is published |
| health | `scripts/doctor.sh` | reports unarmed repos, hooksPath overrides, word-list drift, a tier's `boundary.txt` under an old folder name (`projects`, `subprojects`, `orgs`), which is not read |
| client health | `scripts/client-checks.sh --root <platform root>` | one line per judgement missing from the configuration of a client that relays messages and tickets (`agent_message_check`, `ticket_write_check`, ...), or not running `peers.py` with the options it needs; reads only, exit 1 when a line is printed, exit 0 on a machine without the client |

Content scanning is **default-on for every repository** — the only way
out is an explicit `exempt` opt-out. Identity and branch-flow
enforcement are additionally applied to repositories selected by
`origin` URL (see *Scope* below).

## Install

```sh
git clone https://github.com/Synforger/guard-dispatcher.git
cd guard-dispatcher
bash scripts/bootstrap-machine.sh
```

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
claude plugin marketplace add Synforger/guard-dispatcher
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
`GH_REPO`, the path of `gh api`) takes the list of that repository's clone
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
| `~/.config/guard/agent-writes.txt`, `agent-off`, `guard-owners.txt`, `handoff.txt`, `work-folders.txt`, `closed.txt`, `trusted-scripts.txt` | `<root>/config/guard/entry/` |
| `~/.config/guard/allow.txt`, `destinations.txt`, `routes.txt`, `orders.txt`, `public-names.txt` | `<root>/config/guard/exit/` |
| `~/.config/anon-words/` (the word lists) | `<root>/config/guard/exit/words/` |
| `~/.config/guard-dispatcher/weekly-audit.conf`, `known/` | `<root>/config/guard/audit/` |
| `~/.cache/area-guard/` (the marks) | `<root>/state/guard/marks/` |
| `~/.cache/area-guard/relayed/` (the prints of text each area's sessions relayed, inside the marks) | `<root>/state/guard/marks/relayed/` |
| `~/.cache/area-guard/text-reads/` (what was read of the files a Python call imports, inside the marks) | `<root>/state/guard/marks/text-reads/` |
| `~/.cache/word-tables/` (which words may go where, beside the marks) | `<root>/state/guard/word-tables/` |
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
from the machine's git settings and the repository's remote, never from a file
the repository's own tree carries:

| Setting | Trusts |
|---|---|
| `guard.localHooks = true` | the repository it is set in (its local git config), or every repository under a folder that an `includeIf "gitdir:…"` file of the machine's config covers |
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
~/.config/guard/allow.txt               phrases that are fine to send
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
~/.config/guard/trusted-scripts.txt     <sha256> <file name> per line, a `#` after a blank starts a
                                        reason: the scripts of an agent's tools the settings guard and
                                        the guard of a session's start do not read, as the text the
                                        sha256 names (see *Agent entry guard*)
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
areas, or one that does not exist, is compared as any other text.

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
to write (*A change an agent does not make*):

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
`patterns/` and `reads.txt` in `~/.config/guard/areas/<area>/`, so whoever decides the area's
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
| `lists/<list>.drive` | a list of Drive files that a `reads.txt` line of the same area names with `<argument>=@<list>` (below); with a `guests` line, `domains.txt` and `people.txt` beside it say who the company's people are | — (a list that is missing or broken refuses the calls it would have judged) |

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
  a send, judged as before.

**Telling the company's own meetings apart (`guests`).** A list can take a part
of what its searches find, by who was invited to the meetings: the notes of a
meeting only the company's people were at can then be placed wider than the notes
of a meeting with someone from outside. Two lists with the same `remote` and
`query` lines, one `guests inside` and one `guests outside`, divide the files
between them, and `reads.txt` places each:

```
# areas/company/reads.txt
mcp__*Google_Drive__*   hub       fileId=@meetings-outside
mcp__*Google_Drive__*   company   fileId=@meetings-inside
rclone:<remote>         hub       id=@meetings-outside
rclone:<remote>         company   id=@meetings-inside
rclone:<remote>         hub       path=@meetings-outside
rclone:<remote>         company   path=@meetings-inside
# areas/company/lists/meetings-inside.drive     (meetings-outside.drive: the same, with `guests outside`)
remote <remote>
query name contains 'Notes by Gemini'
guests inside
# areas/company/domains.txt                     the company's mail domains, aliases too
example.com
# areas/company/people.txt                      the addresses of its people
someone@example.com
```

- **`guests inside`** takes a file that is attached to one event of the calendar or
  more, when every one of those events was the company's own. **`guests outside`**
  takes every other file the queries find, one attached to no event included. Keep
  the `outside` line: it is what holds everything that cannot be told.
- **An event is the company's own** when everyone invited is named in `people.txt`
  at a domain of `domains.txt` (one entry a line, `#` opens a comment). A room or
  a piece of equipment is not counted. An organizer who is not the token's owner
  counts as invited, listed or not.
- **Someone from outside is taken to be there** when the guest list is missing, cut
  short or has nobody on it, when guests are hidden from the others and the token's
  owner did not organize the event, when a guest brings others without naming them,
  and for any address `people.txt` does not name (a group's address looks like a
  person's, and may hold outsiders).
- **The calendar read is the primary calendar** of the account the token belongs
  to. An event that is only on another calendar is not seen: notes attached to no
  event the account has are outside.
- **The calendar's table** is kept in the guard's cache and read again when it is
  older than the Drive's table (a file found since has its events read) or than ten
  minutes (a guest invited since is seen; until then the earlier guest list
  counts). When it cannot be read again (no token, Google refuses or does not
  answer within 20 seconds), or `domains.txt` or `people.txt` is missing, the
  inside list is empty: every file the queries find is on the outside list, and a
  refusal says why.
- A file named by a path is on the inside list only when every file of that name is.

**The calendar token.** The calendar is read with a token that allows nothing but
reading calendars (`https://www.googleapis.com/auth/calendar.readonly`), kept in
`~/agent-platform/secrets/guard-dispatcher/google-calendar.json` (under the
platform's root) with the keys `client_id`, `client_secret` and `refresh_token`.
The guard only reads it. A person makes it, once, on the machine:

```sh
python3 scripts/google_calendar_token.py            # sign in once in the browser, keep the token
python3 scripts/google_calendar_token.py --check    # read the calendar with it, and say how long it took
```

The script takes the OAuth client of rclone's Drive remote (`client_id` and
`client_secret` in rclone's config; `--remote <name>` when several differ) and
receives the sign-in on `127.0.0.1`. It prints:

```
Sign in with the Google account whose calendar the guard should read:
  https://accounts.google.com/o/oauth2/v2/auth?client_id=...
Waiting for the sign-in (300 s)...
Kept the token: <home>/agent-platform/secrets/guard-dispatcher/google-calendar.json (keys: client_id, client_secret, refresh_token)
Read the calendar: 120 events with an attached file (180 files), 2.4 s (the guard gives up after 20 s)
```

The Google Calendar API has to be enabled in the Google Cloud project of that
client. While it is not, the token is kept and the last lines are:

```
The calendar could not be read: the Calendar API is not enabled in the Google Cloud project of the OAuth client (accessNotConfigured): <Google's message, with the address where it is enabled>
Once that is mended, try again with: python3 scripts/google_calendar_token.py --check
```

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
the folder however its name is stored. Upper and lower case do not tell a path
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
kept yet, only the count is said. A scan that finds a full walk due starts it as a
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
one. A document that could not be read is listed by `--status`, with why —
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
| not on GitHub (a local path, another host) | where the sending repository lives |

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
counts. A machine with no `areas.txt` prints `NOT CHECKED` and passes.

Every line printed without being asked — a clean scan, a rebuild, `--summary`,
`doctor.sh` and so bootstrap — counts areas and documents and names none: it
lands in whatever reads the output — an agent's conversation, a CI log — and
an area's name or a document's path says what the area holds. A refusal names
the area, for the operator to act on; `--status`, typed by the operator, names
everything.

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
- A session that reads inside an area (a `Read` / `Grep` / `Glob` target, an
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
  place back (`cd /b && grep -r x .` walks `/b`). A folder that
  `grep --exclude-dir` keeps out of the walk is not read.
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
  agent's repository holds for it at `HEAD`. Such a script looks over where it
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
  in code, also reads everything under the folder it starts in (`~/a` for
  `~/a/*/*.md`). A pattern globbed from the home folder in code
  (`Path.home().glob("*/a.md")`) is such a glob.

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
  `install` / `ln`, `sed -i`, `dd of=`, the archive `tar` makes, adds to or changes (`-c`, `-r`, `-u`, `-A`,
  `--delete`, with or without a dash: `cf`, `czf`; its `-f` / `--file`) and the one `zip` names first (every call of
  it but `-T` and `-sf`), the folder `tar -x` and `unzip` open an archive into (`tar -t`, `unzip -l` read), the file an option names as output: `--output`,
  `--output-file`, `--log-file` and the like for any program, and the short ones of a
  program that means so, `curl -o`, `wget -O`, `sort -o`, a compiler's `-o`; the file a
  download is named after its URL in, the folder the command stands in or `--output-dir` /
  `-P`: `curl -O`, `wget` with no `-O`, and that folder itself where the server names it,
  `curl -J`, `wget --content-disposition`, a recursive fetch), whatever
  stands before the command:
  a variable, and every program that runs the next words, read past its options
  as a send is (`sudo -u USER`, `timeout 5`, `nice -n 10`, `ionice`, `stdbuf`,
  `script <file>`, `xargs`, …). A command line handed on (`eval`, `trap`, `env -S`, `script -c`, `watch`, the
  command after `find -exec` or `fd -x`) is read as one standing alone, and the words an
  `echo` or a `printf` pipes into `xargs` are words of the command it runs.
  So is a command line code of another language hands to a shell: the ones
  Python's calls that run a command run (`os.system("…")`, `shell=True`,
  `["sh", "-c", "…"]`), and every whole string of Node, Ruby, Perl, PHP or
  AppleScript code that calls a shell (`execSync`, `system`, backticks,
  `do shell script`).
  A relative name is a file of the folder the
  command stands in when it reaches that word: `cd`, `pushd` / `popd` move it
  and a `( … )` subshell gives the place back, so `cd /a && echo x > out`
  writes `/a/out`. A variable the command line set to a literal before
  (`D=/a/b; echo x > $D/out`) is written out, and so are its braces
  (`{orders,x}.txt` is both names). Where neither can be read
  (`cd $X`, a value that comes from a substitution), the name is judged as it
  was written, from where the command stood. A shell's `-c` string, and a heredoc fed to a
  shell, is read as a command line of its own. Python code written into the
  command (`python3 -c`, a heredoc or a here-string fed to it) is read as a
  syntax tree, and counts only the parts that reach a call that writes (an
  `open` in a writing mode, `Path.write_text` and the other methods of a path
  that write it, the destination of a rename) or a call the guard does not
  know (`shutil.copy`, a library's `save`), following a name
  back to the values it was given: a path handed to `os.path.relpath`, a
  string's or a set's methods (`isdigit`, `isdisjoint`, `union`), `print` or an `open` that reads is text. A call that runs a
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
  (`cat`, `head`, `tail`, `ls`,
  `otool`, `readlink`, `realpath`, `stat`), a git subcommand that writes none
  (`rev-parse`, `rev-list`, `cat-file`, `ls-files`, `ls-tree`, `merge-base`,
  `for-each-ref`, `show-ref`) and `diff`, `log`, `show` or `status` with every
  word written out and no `--output`. What the command gave back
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
  name of a type or a function (`type(x).__name__`). Python that does not parse, that hands on other than by calling it a
  function the guard does not know, or a method of a value that is neither
  pure nor data (`key=shutil.copy`, `starmap(shutil.copy, …)`,
  `key=p.write_text`), and every other interpreter's code (`node -e`, `ruby -e`), counts
  every path it names, since code that reads a file cannot be told apart from
  code that writes it. An attribute of a value that is only compared
  (`parts.scheme in ("http", "https")`), written into an f-string, used as a
  subscript or handed by position to `print`, `str`, `repr`, `int`, `float`,
  `len`, `bool` or `format` (where the code gives none of these names a value of
  its own, takes no `import *` and names no `globals`, `vars`, `locals`, `eval` or `exec`) goes no further, so it is not handed on. What is taken out of it, by
  a subscript, a loop's name or a method call on it, has to end the same way:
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
  is a path only where a folder of its first name is there to hold a file. A heredoc fed to anything else is text, not commands. A path glued onto the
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
  and never in the folder of another area. An `_exempt`
  repository commits and pushes wherever it sends. A commit there is
  compared with no area, `guard.scope corpus` or not (`corpus-scan.py
  --checked` prints `_exempt`), and so is a push to a private remote whose
  clone is that repository and no line of `destinations.txt` places: it lands
  where the clone lives (see `corpus-scan.py`'s table of destinations). A push to a
  remote a line places (`repo:<owner>/<name> outside`) is compared at that
  remote once `guard.scope corpus` lets the hook run. To have every commit
  compared as well, keep the repository out of `_exempt`.
- On every machine, areas or not, a `Bash` command that switches the guards off
  or around is refused: `--no-verify`, `git commit -n`, the skip variables (set by a command, in front of a program,
  in `env` or `export`, in the code of a shell, or made without writing its value: `printf -v`, `read`, `mapfile`, `for`,
  `export NAME`, `declare -x NAME`, a name a variable completes (`"GUARD_$X=1"`), the text `xargs` hands to `env` or a
  shell, a text that spells a send after the setting (`alias p='GUARD_X=1 git push'`, `ssh host '…'`, `eval "$(echo …)"`,
  a pipe into a shell), code that puts it in its own environment (`os.environ[…]`, `process.env.X`, `$ENV{X}`), code
  a command hands the variable to (`GUARD_X=1 python3 push.py`, `env GUARD_X=1 bash push.sh`: a send the code runs is read with
  the variable in front of it, and code of another language that spells a send is refused; `make push GUARD_X=1` hands it
  to the recipes of the makefile `make` reads, which are read the same way); not
  spelled in a sentence a command only carries: a commit message, a pull request's text, an `echo`),
  `git -c core.hooksPath=…`, a variable that swaps the git or the program it connects with
  (`PATH`, `GIT_SSH_COMMAND`, `GIT_SSH`, `GIT_SSH_VARIANT`, `GIT_EXEC_PATH`, `GIT_PROXY_COMMAND`, `GIT_SSL_NO_VERIFY`,
  `GIT_SSL_CAINFO`, `GIT_SSL_CAPATH`, and every `*_PROXY` and `*_proxy`) given to a `git push`, `fetch`, `pull`, `ls-remote`,
  `clone`, `remote update`, `submodule update` or `submodule sync` (in front of it, in `env`, or set before it by `export`,
  `declare`, `printf -v`, `read` and the others above; one in front of another command, `PATH=x make; git push`, is that
  command's; taking one away with `unset`, `env -u` or `env -i` passes; `GIT_SSH_COMMAND` and the `core.sshCommand` of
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
  by `cp`, `mv`, `ln`, `install`, `rsync`, `ditto`, `dd of=` or `tee`, whatever it holds (a copy taken from one passes), and
  any write of ssh's own config file in the operator's `.ssh` folder. Not read: a variable's name the command does not
  spell (`eval`, `export "$n"=…`), code of a language other than Python, a shell and `make` that is given a swapping variable
  from outside, and the files `Include` brings into ssh's config; a variable set inside a subshell counts for the push after it, setting `core.hooksPath` / `guard.scope` /
  `guard.exemptPrefix`, widening the trust in a repository's own hooks
  (`guard.localHooks` / `guard.hookOwners`, set or given to one call with `git -c`), clearing the marks, creating the off switch, removing
  the installed hooks, or sending from a repository the git hooks do not reach (a `git commit`, `git push` or `gh` call that
  `docker run`, `docker exec`, `docker compose run` or `podman` runs in a container is one, with or without a variable). No yes of the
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
    do `-C`, `--git-dir`, `--work-tree`, `GIT_DIR` and `GIT_WORK_TREE`;
  - every address (what a clone is taken from, where a push, fetch, pull or `ls-remote` goes, the
    URL given to `git remote add` / `set-url`) is a path in a new folder, and a remote called by
    its name is one the command set;
  - the config file named is `/dev/null` or lies in a new folder, and the command neither sets
    (`git config`, `git -c`) any key but those of `user`, `commit`, `tag`, `advice`, `gc` and
    `protocol` and `init.defaultBranch` (not `init.templateDir`, which brings in hooks) nor writes `insteadOf`, `pushurl` or a `[url]`, `[include]` or `[remote]`
    section;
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
  script the guard cannot read, what `cp` or another program puts into a new folder, and what a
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
  copied over or removed, count as the full path does. A link a command makes and then goes
  through in the same line is not followed.
  A command line that Python code runs (code written into the command or handed to it in a
  file: `subprocess`, `os.system`, `os.exec*`, `os.spawn*`, with the variables an `env=` mapping
  sets) is held to the same. So is a call that runs a command (or one made by name: `exec`,
  `getattr`, `__import__`) whose arguments hold git and a skip however the code builds them (`" ".join`,
  `+`, an f-string, a name given such strings), and git run while the code sets a skip variable for
  the whole program (`os.environ[…]`, `os.putenv`). Another language's code is not read for the
  commands it runs: code that names git together with `--no-verify`, `core.hooksPath`, `GIT_CONFIG_…`
  or `HUSKY` is held as it stands.
  Writing `guard.scope corpus` into the own config of a repository inside an agent's own folder
  passes: it is what the hooks read there anyway (`git config guard.scope corpus` in that
  folder, or `git -C <folder> config ...`; a command that moves with `cd` is judged as any other).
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
  and `env -C DIR cmd` as `( cd DIR; cmd )`.
  Taking a repository's own `core.hooksPath` away (`--unset` in the repository's config) is not
  refused at all: it puts the repository back under the machine's hooks. The same unset in the
  global or system config, or in a file named with `--file`, is refused like any other change.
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
  operator's password manager (`op`, `~/.password-store/`), `~/Library/Keychains/` and
  `/etc/kcpassword`. A service's login, token, key or secret (the rest above, and the platform's
  `secrets/`) is the guard's tab's. A command that only looks (`gh auth status`,
  `gh auth token`, `security find-generic-password`, `ssh-keygen -l`) passes. The command is read
  past what runs it (`sudo`, `env`, `xargs`), inside `bash -c`, `eval`, a command substitution
  and a heredoc fed to a shell, and in a shell script it runs from a file and the command lines
  Python code runs. So are the command lines a command hands on as text: `su -c`, `ssh <host> <command>`
  (the other machine runs it), `tmux send-keys`, `expect`'s `spawn` and osascript's `do shell script`;
  and the programs that run what follows their own words (`direnv exec`, `arch`, `script`, `op run --`,
  `launchctl asuser`). Taking away, moving away or opening up (`rm`, `trash`, `mv`, `chmod`) a file that
  keeps one, or a folder that holds one, is refused too. A shell function the command defines is read
  where it is defined, and its body once more behind each call of it with the call's words in place
  (`$1`, `$@`, `$*`, a loop over them), whatever the function is called. Not filled: a function a script
  file or a sourced file defines, and the calls past the 200th body of one command. What the operator types is not
  judged: the hook sees an agent's calls only.
- An unquoted `$( … )`, backtick or process substitution stands among its command's words: what
  follows its `)` belongs to the same call (`git -C $(pwd) push`, `X=$(pwd)/x git push`). A line
  where a command goes on past one is read a second time with the substitution kept in its word
  (`substitution_words.py`), beside the reading that cuts at its brackets, so that either one may
  refuse it.
- A commit or a push under a `HOME` or `XDG_CONFIG_HOME` the command moves (`HOME=… git push`,
  `export HOME=…`, `unset HOME`, `env -i`, `env -u HOME`, the same before a shell or a script that
  commits or pushes) is refused as a switch of the guards, unless it runs in a folder the command
  makes with `mktemp -d` (`config_home.py`). git reads the operator's settings from there: under
  another one the guard's hooks are not armed, and the push may be rewritten by settings the command
  writes just before it, which the guard cannot read ahead. Setting one to what it already is
  (`HOME="$HOME"`) moves nothing.
- On every machine, a `git` commit or push and a sending `gh` call are judged where they run:
  the command is followed through `cd`, `pushd` / `popd`, a subshell and `git -C`, with a
  variable set to a literal earlier in the command (`W=/a/b; cd $W`) or in the session's
  environment (`$HOME`) written out. A folder still only known as the command runs
  (`cd $W` with `W` set elsewhere, `git -C "$(…)"`) is refused, with the reason asking for the
  folder written out: the guard cannot tell which repository's hooks and areas the send meets.
  So is a push whose remote or URL is still a variable or a substitution at that point
  (`git push "$URL" main`, a loop's `$remote`): the reason asks for it written out.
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
  handed has not written it. The report on one that holds a listed word names the word and its line, as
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
  session for the same places; a scan that was cut off before the call's own files were all held is
  told at every call it happens in, with its numbers. The files a scan did not reach are kept for the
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
  (`~/.claude*/projects/**/*.jsonl`), through Edit / Write or the shell: what the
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
  copy, whose destination is judged as above. Fed on the standard input (`< orders.txt`) it is read.
- **The guard's clone is written only by the guard's own deployment.** The clone a machine runs the guard from
  (the folder over where `~/.git-hooks/scripts` leads; a worktree of it is a folder of its own) is written by no
  agent, marked or not: not by Edit / Write, a redirection, `cp`, `rm`, code that opens a file for writing, a
  table's cache or a `__pycache__` file named as a path. A program of the guard's own that a command runs from
  the clone (`cd <clone> && bash scripts/doctor.sh`, `python3 <clone>/scanners/corpus/corpus-scan.py`) is the
  guard at work: what its code writes as it runs is not counted, as long as the file holds what the clone's
  `origin/develop` holds at the same path (git hashes the file and reads the blob), or what the clone's HEAD holds
  while HEAD is in the history of `origin/develop`: a merge the startup check has fetched and `guard-update.sh` has
  not yet deployed leaves the clone behind, and the tools that run the hook (`may-read`) must go on meanwhile. A file
  changed by hand there, or committed in the clone beyond `origin/develop`, is read as any other code). What the
  command line itself writes into the clone, a redirection of that
  program's output included, is still refused. A name holding a variable set to `$(mktemp …)` is a new
  temporary file or folder, not a file of the clone (`2> "$tmp"` after `tmp=$(mktemp)`), and so is a name
  made under such a folder that does not leave it by `..`, unless the command names `TMPDIR` (one that
  `mktemp` makes where the command stands, from a template with no `/`, is a file of that folder); any other
  variable whose value the command does not show is read from where the command stands, as everywhere. A plain word (a
  number, an option) handed to a script whose use of its words cannot be read is not taken for a file of the
  clone.
  A git that runs in the clone, wherever it is told to run (`-C`, `--git-dir`, `--work-tree`, `GIT_DIR`,
  `GIT_WORK_TREE`, `cd`), is judged from closed tables of subcommands: a subcommand in none of them (an
  alias, `fast-import`, one git adds later) is refused, since the guard does not know what it changes, and so
  is any but a reading one given a setting for the call (`-c`, `--config-env`), which may change where it
  writes. It is refused when it changes what the guard runs from or what the deployment reads: the working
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
  writes. Every other ref is made and removed (`branch <name>`, `branch -D <merged branch>`,
  `tag <name> <commit>`, `tag -d`, `update-ref` on another ref, `fetch origin pull/5/head:refs/remotes/pr/5`),
  and `push`, `worktree add -b` / `remove`, `gc`, `prune`, `repack`, `notes`, `reflog` and `maintenance run`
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
  another remote), and a fetch with `--refmap` or `--upload-pack`. A commit never pushed would otherwise count
  as published, and the words of an area in it would be cleared. A fetch or pull of origin, and every other
  ref, pass. So does one of the URL the repository has for origin, however it is spelled (`https://`, `ssh://`,
  `git@host:`, a host name of ssh's settings, read with `ssh -G`), with no `-c` but an empty `credential.helper`.
- **A transcript holds what its session read.** Every session's transcript sits under the
  same folders, wherever the session worked, and holds the words of each file it read. A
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
    `guard.hookOwners`), and a service's sign-in. A refusal tells the session to ask that tab by a
    ticket: open it with `tabs ticket new` and hand it over with `tabs ticket pass <id> 番人`.
  - *A tier set aside or closed* (`tier-archive.sh`, `tabs tier-close`, `tabs tier-reopen`) is no such
    change: a session runs it whether or not the operator has typed there, and it takes no grant for the
    tier's `boundary.txt` it moves. The guard still judges a move made by hand (`mv` of a tier) by the key of
    `areas.txt`. Each move the script makes is recorded in `archive-moves.jsonl` with its evidence.

  **The guard's tab** is a session whose work folder (`GUARD_WORK_FOLDER`) is a line of
  `guard-owners.txt` (one folder per line, `~` and `#` comments allowed) and that is no child tab
  (`AGENT_CHILD=1`). Its calls of the second kind pass: it writes the guard's settings and lines as their
  owner. A child of the guard's tab is no owner and asks its parent's tab by a ticket like any other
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
  `orders.txt`, `guard-owners.txt` and `agent-off` are never granted: an agent that wrote those on
  its own would grant itself, order its own sends, or switch the guard off. They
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
  it only reads: a `Read`, `Glob`, `Grep`, `LS` or `NotebookRead`, or a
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
  be mended. A machine with no `areas.txt` and no `boundary.txt` has no areas.
- **The operator's switch** is one file: while `$GUARD_CONFIG_DIR/agent-off`
  exists, the entry guard passes every call. Installing or updating the guard
  leaves it alone, so a guard switched off stays off until the file is
  removed; `doctor.sh` reports it.
  A commit in a repository with no remote is let through there: it stays in the
  repository and has nowhere to go. So is a push of one that resolves to no URL
  and names no more than a plain remote, unless something may give it one first
  (a setting that names a URL or a path, a call in the same command that may add
  a remote, or a program on the command line that the guard cannot answer for);
  a push to a URL or a path is still refused. A script file the line runs is
  read for its git calls only: another program it runs before the push is not
  judged.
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
  script that runs another is followed a few steps. A Python file differs in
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
  installed package, a file over 512 KiB and one that is not text. What a Python
  call runs beside its own code is read as its file is: the modules it imports,
  or is told to run with `-m`, from the folder of its script (the folder it
  stands in, for code on the command line), from the folders of `PYTHONPATH` and
  from those the code adds to `sys.path` as written strings, and what Python's
  startup variables make it run. In such a variable `$PWD`, `$(pwd)` and
  `` `pwd` `` stand for the folder the call stands in; where the shell may move
  between the assignment and the call, the call is refused. It is refused too
  where the same command writes such a file or puts files where one would be
  looked for (a recursive copy, a move, a glob, an unpacked archive), and where
  one cannot be read (a file that is not text, a file over 512 KiB, one that is compiled only, or more files
  than any call can judge in time, about 1,370). A package too large to read in one call is read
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
  with `cp`, `mv` or `install` from a source the line can name (a file on the
  disk, or one the command writes). A file written under one spelling is the file
  run under another, in whatever case or Unicode form (`Fix.py` and `fix.py`). The file is read as the disk holds it and,
  as a second reading, with what the command writes there added, since a write
  may fail and the old file then runs; nothing a command adds takes away what
  the disk's reading is refused for. Code the command line holds or writes is
  no file the guard has read before it runs, so a file only the operator writes
  handed to it is refused as before. A shell given its code on standard input (a heredoc, a
  here-string, or a pipe from `cat`, `echo` or `printf`) is read as that code.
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
    `ARGV`, `$ARGV`, `$argv`) and spells a call that writes or runs a program.

  A script that only reads the word, or writes somewhere else, passes. What
  stays outside: a script in another language, a word passed on through an
  environment variable or a file, and a path the script builds from the word.
  The commands in the branches of a `case`, a `for` or an `if` are read as the
  commands they are, in the folder the command stands in there.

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
  write the hook or the folders it asks about; any other command of the hook
  (`child add`) and a hook changed by hand still count as writing the clone. The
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
  - **A child that mends a tool** has places that all publish outside every area (a public
    repository, or one `destinations.txt` declares outside). It is the one child that does not
    inherit what its parent read, since no session that read an area could write such a place;
    the task text is judged as for a session that has read nothing. `child check` and
    `child add` print `area` or `tool`.

  `area-guard.py marks SESSION` prints the areas a session is held to. An agent does not run
  `child add` itself, nor write the register under the guard's state folder.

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
  (`subprocess.run(["claude", ...])`, `os.system`) and in a script the command runs. The refusal does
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
- **A link to a settings file, or to a `.claude*` folder that holds one, is refused, wherever the link is made.**
  `ln` (symbolic or hard), `cp -s` and `cp -l` (`--symbolic-link`, `--link`; `cp -rs` of a folder), and in Python
  code `os.symlink`, `os.link`, `Path.symlink_to` and `hardlink_to`, from a command line, a function it defines,
  a script it runs or a heredoc. The link's own place is not asked, a temporary place included: a write through it,
  in the same command or a later one, reaches the settings, and the line is judged before the link is there. What
  the link leads to decides: a link to a settings file in a temporary place, to `history.json`, or to a folder that
  holds no settings file passes. A symbolic link's relative name is read from the folder the link is made in, as
  the system leads it. A link made by an earlier command is followed by the write through it, as before.
- **A settings file named below a word the command does not spell, after a `..`, is refused.** `cp x
  "${T}/../settings.json"` with `T` set to something the line cannot read (`T=$(mktemp -d "$HOME/.claude/x.XXXXXX")`):
  the `..` goes when the path is made even, and the folder it comes to is not told, so it may be a `.claude` folder.
  Any other name passes.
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
  name (above), which need no line.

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
  it. A machine with no `areas.txt` has no boundary, so nothing is refused there.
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

#### What an agent sends out

git and `gh` are not the only ways out: a tool can upload to a service (an MCP
tool, the Artifact tools) and a command can post over the network. The same
hook finds those sends (`agent-hooks/claude-code/outgoing.py`, which reads
Claude Code's calls) and has each judged the way a push is judged, whatever the
session read (`scanners/destinations/send-scan.py`, which any other entry point can call:
`send-scan.py --dest NAME --text FILE`, or `--where NAME`):

- **What is scanned**: every string of the tool call and the contents of the
  local files it uploads (Claude Code's WebFetch and WebSearch included: the
  URL, the prompt and the query reach the service; so are its RemoteTrigger,
  DesignSync, SendToProject and PushNotification, the last judged only where a
  line names it. A DesignSync upload is read from the folder the call is typed
  in, so a plan that names another `localDir`, an upload whose `localPath` is
  not a file there and encoded contents are refused); for `curl` / `wget`, the
  body and the files it sends
  (`-d`, `--data*`, `--json`, `-F`, `-T`, `--post-*`, or `-X POST|PUT|PATCH`),
  including what they read from standard input (`@-`, `-T -`) when it comes
  from `< file`, a here-string or a heredoc. A body only known when the command runs —
  a `$(…)` or backtick substitution, a variable this machine's shell fills in, standard
  input from a pipe, a heredoc whose delimiter is not quoted and that holds a `$`, a
  backtick or a backslash the shell takes out, a file named by a pattern the shell expands
  (`*`, `?`, `[ab]`, `{a,b}`), a file the command line writes or that is not there yet, the
  files `find -exec` is handed, or what the shell writes to `/dev/tcp/<host>/<port>` —
  cannot be scanned and is
  refused when it goes to a declared destination; write it to a file and send the file
  instead. A relative file name, in `curl` and in every command below, is looked for in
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
  `cd $(…)`, `cd -`, `popd`) or not there yet, a relative name cannot be scanned. A file of code run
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
  `-e`) is read like one standing alone.
  Other network commands are read the same way: `scp` / `rsync` (the local
  files copied to a remote host, a host in brackets (`[host]:path`) read as the host; a folder
  counts as a file that cannot be scanned), `ssh` / `nc` (the remote command and standard input), `mail` /
  `mailx` / `sendmail` (subject, body and attachments, named `mail:<domain>`),
  HTTPie (`http` / `https` / `xh`: request items and uploaded files),
  `websocat` / `wscat` (standard input and the message given to send),
  `aws s3` / `gcloud storage` / `gsutil` / `rclone` (local sources copied to
  `s3:<bucket>`, `gs:<bucket>` or `rclone:<remote>`). `socat` and `sftp` to
  another host are refused, since what they send is only known as they run.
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
  judged by the machine's own `host:<host>` line. Naming such a path marks an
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
  The text of an Office document or a PDF is taken out of it first. A file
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
  and `order`, or `block order`.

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
  before an area's own. Two checks hold it: area-guard.py, which reads the
  command line before it runs (see below), and the pre-push hook, which sees what
  the command line did not show.

  A host written as a number is also read as the address it is, and so is a
  `host:` line written as one (an IPv6 address may stand in brackets). This
  reading only blocks: an address whose first line is `block` is blocked
  however it is spelled, and nothing is placed in an area by it. A root on
  another machine is still matched as it is written.

  **A destination no line names is undeclared and passes, unscanned**: the
  guard stops what it knows leaves an area, and a build machine or an internal
  service is not stopped for being unlisted. What publishes to the internet or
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
writes inside neither (a place it writes lies inside every area it has read),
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
  names its address, bound for the loopback host. A script file's own calls,
  and a raw socket (`nc`, `/dev/tcp`), which names no path, are not seen.
  Neither is a browser tool's page, nor an MCP server on the port: those are
  named by the page's host and by the tool.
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
client confirmed; `GUARD_TAB_BINDINGS` names another file):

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

A reading call and a tool that drafts (its name says `draft`) need no order.
A command (`curl` and the like) is matched against a shown call only when
everything it sends is written in the command itself: a body in `-d '...'`, or
in a heredoc whose delimiter is quoted (`<<'EOF'`). A body it reads from a
file, a pipe, a config or a variable is refused, since the shown call does not
hold it. What a send there carries reaches people only
after the operator has read it (the shown call, or the draft the operator
sends), so it gets the word list and not the private-document scan: a client's
text the operator has read may go to the company's chat, and a handle or a name
the agent wrote without knowing is still stopped. A destination whose sends the
operator does not read first takes no `order`, and keeps the scan.

Claude Code writes the transcript behind the conversation. The guard checks
that the transcript holds the message the call belongs to (the call's
`prompt_id`) and refuses until it does; the same call passes on a later try.
What an order has let through is kept beside the session's marks
(`~/.cache/area-guard/<session>.orders/`), since the transcript does not hold
a call until it has run.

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
  machine of the company is not scanned whole again. What a push sends is decided in
  one place, `scanners/destinations/dest-known.py`: which commits go out, whether the push
  rewrites history, and of a rewrite what the destination already holds. No
  check reads the history on its own. A rewritten history (a force push, or
  a whole history sent again) gets a new hash for every commit, colleagues'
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
  The question is put once per ref of a rewrite, and only for a rewrite (a
  whole history sent again counts as one): `dest-known.py kin` writes, for each
  commit of the range a remote of the boundary holds under another hash, the
  lines the original adds into a file, and every check of that ref reads the
  file named in `GUARD_DEST_KIN` and asks nothing more. A push that is no
  rewrite does not put the question through it. The document scan leaves out
  of such a commit a line the original adds too (path not compared; only the
  lines the original added, read in one `git log --no-walk` call), and the
  `clean (...)` line says how many it left out. The deep word audit leaves out
  the same: those lines, the commit's text and its author and committer, which
  are the original's whatever the cut did to the tree. A line the cut made new
  is still compared and scanned. A `GUARD_DEST_KIN` that cannot be read leaves
  out nothing and says so; a question that fails refuses the push.
  Only a destination GitHub answers is private has remotes of its boundary: a
  public one is outside every boundary whatever a `repo:` line says, and one
  whose visibility is unknown is taken the same way, so nothing a private
  remote holds is left out of a push to it, for the identity check either.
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
  pushes to protected branches of a pull-request host (GitHub, including
  ssh host aliases) are refused. A remote without pull requests — a plain
  ssh host holding a rail's history — has no review flow to bypass, so a
  direct push there is allowed. Pinned in `tests/git-hooks/hooks.bats`.
- PRs opened through `scripts/pr-create.sh` have their title and body
  scanned before `gh pr create` runs.
- **Nothing the `gh` CLI sends leaves unscanned** while the PATH shim is
  installed: the argument vector, any file passed as a body, notes,
  template or request payload, and a payload piped in on stdin are all
  scanned first. Read-only subcommands (`view`, `list`, `status`, a plain
  `GET` through `api`, …) pass through untouched, because those
  legitimately name accounts and repositories. An unrecognised subcommand
  is scanned rather than assumed harmless, and an unresolvable scanner
  refuses the command. The word list is the one of the repository the call
  sends to (see *Word list*), not of the folder it is typed in. Pinned in
  `tests/gh-shim/gh-guard.bats`.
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
  Findings that will not be rewritten (history, PR text) can be accepted as
  known: `scripts/weekly-audit.sh --accept <repo>...` records each
  repository as it stands in `~/.config/guard-dispatcher/known/<repo>.known`
  (the ref tips, HEAD's commit, the time, and the matching lines of branch
  names, tags, metadata and releases). From then on only what appears later is
  red — a new commit carrying a known word included. A hit in a tracked file is
  known when its line stood in the same file at the recorded commit, or the
  file is unchanged since; a record that names no commit scans the files whole
  (`anon-audit-deep.sh --known FILE` / `--record-known FILE`).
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

- The calling side of `tabs remote-run` (*A command run for another machine*)
  is read from the command line a tab types. A program that calls it with a
  name it puts together (the repository template's `heavy_run.py --where`) is
  not read, so a session that has read inside a boundary can still hand the
  words of a command to another machine that way. What the command reads
  there is judged by the receiving machine as for any other call.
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
  words/            the word lists: anon-scan, anon-pattern, anon-audit-deep
                    (11-source audit), anon-fix (history scrub), anon-sync-truth
  corpus/           text copied out of a private document: corpus-scan
  destinations/     where a send goes: send-scan (a payload bound for a declared
                    destination, or for another session), dest-known (what a
                    push sends)
  _internal/        setup-lib.sh, the logging the shell scripts share
_common/            guard_places.py: where every setting, mark and cache sits
                    (read by the hooks, the scanners and the scripts);
                    guard_registration.py: whether a Claude Code settings file
                    registers the guard's entry hook (read by doctor.sh and the entry guard)
configs/            anon-words.example.txt, the format of a word list
skills/             the plugin's skills (guard-settings), listed by
                    .claude-plugin/ (plugin.json and marketplace.json)
scripts/            setting up and checking a machine: bootstrap-machine.sh,
                    install.sh, doctor.sh, pr-create.sh, tier-archive.sh,
                    weekly-audit.sh, install-weekly-audit.sh, self-test.sh
                    (whether a checkout's entry guard still judges calls),
                    hook-verdicts.sh and new-stops.sh (what a change of the
                    entry guard would stop)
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
    [--with <regex>] [--days 14] [--records unmarked|<folder or file of records>...] [--count-only] [--show]
```

It exports both versions with `git archive` (the copies are removed at the end), reads the Bash calls made within
the last `--days` from the conversation records, keeps each distinct command once, takes in those a `--match`
pattern finds (and `--with` too, when given), and has `hook-verdicts.sh`'s judge run the area-guard.py of each
version on them under a trial session id of its own. Nothing is run. It prints two lines, what was read
(`records N / commands N / matched N`) and the pairs of verdicts (`pass->stop=3 pass->pass=40`), then one line for
each command whose verdict changed: its number, the verdict before and after, and the kind of the reason. It
prints neither a command nor a reason, which may carry a word of a boundary; `--show` adds the first 80
characters of each changed command, for records that hold none.

Before it judges, it writes one line to the standard error, `matched N of M commands in R records; judging takes
about T min`, so a wide pattern shows its size first. `--count-only` writes that line and stops with exit code 0,
without exporting a version or judging a command; narrow the patterns until the time is short, then run the count.

`--records unmarked`, the default, reads the records of every session whose mark file names no area (a session with
no mark file counts), found by the names and times of the entries of the folders of records, so the record of a
marked session is never opened; give folders or files of records instead where the reader may
read them. The `--match` and `--with` patterns of a pull request, written in its description, let a reviewer on
another machine repeat the count with the one command.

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
