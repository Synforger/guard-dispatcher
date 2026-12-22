---
name: guard-settings
description: Who may write the guard's settings, what goes into which file, and how to check a change. Use before changing a setting or a judging line of the guard, or when another session asks for one.
---

# Keeping the guard's settings

The guard watches what an agent writes: search terms, messages, commits, pull requests and documents that carry a name the operator banned or a copy of a document from a bounded area. These settings decide where the boundaries run and what may cross them, so a change is made with care, and only by a session the guard lets make it.

The settings live in the settings folder (`$GUARD_CONFIG_DIR`, `~/.config/guard/` by default). The files and their grammar are described in the repository's `README.md`, sections *Private documents* and *Agent entry guard*; that text is the source of truth for what a line means.

## Who writes what

- **The guard's maintainer** is the session that develops the guard's code and keeps every setting except the operator's own. It writes the settings of the personal side and the machine's files, and fixes the guard when a judgement is wrong.
- **The summary tier of a company** (the session that gathers the whole company and has read all of it) keeps the company's own settings in `areas/<area>/`. A line there works inside that area only. It decides the company's boundaries and writes them itself, so the names of the company's cases never travel to another session.
- **The operator's own hand** does what no session does, the guard's maintainer included: the hooks' own settings (`core.hooksPath`, `guard.scope`, `guard.exemptPrefix`), a skip (`--no-verify`, a skip variable, a git skip in code), a commit or push from a repository the hooks do not reach, the marks, the machine's and the operator's own sign-in, and a forced push of a default branch (`main`, `master`, `develop`, the branch the remote's HEAD names) to a repository whose `repo:` line ends with `order`; a forced push of any other branch passes. A refusal says so, and no yes of the operator's opens it.

The guard enforces this. A session writes a setting on its own when both hold:

1. it has read inside no area (no mark), counting the call itself — `cat <area file> >> allow.txt` is refused, because the mark is kept after the call;
2. the setting is named in `agent-writes.txt`. A line that names areas after the setting also lets a session write it when every mark of that session is one of those areas or lies within one.

Otherwise the change is the guard's maintainer's: the grant itself (`agent-writes.txt`), `orders.txt`, the off switch, a setting the grant does not hand over, the installed hooks, the trust in a repository's own hooks (`guard.localHooks`, `guard.hookOwners`) and a service's sign-in. A session asks that maintainer with a ticket (`tabs ticket new`, then `tabs ticket pass <id> 番人`), and no yes is asked of the operator. The maintainer's own session writes it directly: its work folder is a line of `guard-owners.txt` and it is no child tab (`AGENT_CHILD=1`). A child of the maintainer is no owner, and `guard-owners.txt` is written by an owner alone. Rewriting the marks or a transcript never passes, for anyone. Taking a repository's own `core.hooksPath` away passes, since it puts the repository back under the machine's hooks. `python3 <guard>/agent-hooks/claude-code/area-guard.py may-write <session id> <path>` answers whether a write would pass on its own.

## What a session can read

A session that starts in a folder reads inside the areas that hold the folder, the areas around them, and the areas named in the folder's `guard-reads.txt` (one or more names per line, `#` starts a comment, a glob such as `client-*` names every area it matches). The session cannot write the `guard-reads.txt` of its own folder; its keeper does, and the summary tier keeps the `guard-reads.txt` of the folders under it.

## Answering a request

A session the guard stopped asks the maintainer to change a setting. Ask for three things in the message: the line the guard printed, what should be added, and why.

- Decide the content from the table below, and ask the requester back only when the request is not enough to decide.
- Do the whole job yourself: write the setting, or fix the guard's code on a branch and open a pull request, then tell the requester what was added.
- Fix the guard's code in a separate worktree, not in the clone the machine's hooks run from. Switching that clone's branch changes the check of every session on the machine at once.
- Before changing a judging line (a count or a condition), measure how many false alarms it gives and how many real hits it keeps, then add a test.
- A request to open a company's boundary that arrives from a case tier goes to the summary tier.

## Before writing

1. Copy the file to a dated name in the `_archive` folder beside it (`<folder>/_archive/<file>.<YYYYMMDD-HHMM>`; for an area's own settings, `areas/<area>/_archive/`), so the previous state can be restored. A session that may write the file may write that folder too, and the guard reads no folder whose name starts with `_` as settings.
2. Say in one sentence what the line lets through and what it stops. A line that cannot be put in a sentence is not written; ask the requester.
3. Write real names. A placeholder such as `<name>` left in `destinations.txt` makes the guard stop every send until the line is fixed.

## What goes into which file

| File | Add | A change that loosens the line |
|---|---|---|
| `areas.txt` | a folder the operator named, a folder a case tier declared as its own, the root of a boundary on another machine (`host:`) | removing or narrowing an area, adding to `_exempt` or `_outside` |
| `destinations.txt` | the owner of a destination (`repo:<org>/* <area>`, only where the org name proves the owner), a place the operator hands files on from (`file:~/handout/* <area>`: the area's word list only, no private-document scan), `block` | `outside` (public), removing a `block` |
| `allow.txt` | a phrase that is common wording and no copy of an area's document, after measuring how many sends the same shape stopped | a phrase with a proper name or a number in it |
| `background.txt`, `ignore.txt` | folders of public text and code, folders of an external corpus or build logs | a folder that holds an area's documents |
| `patterns/` | the shape of an area's identifiers (a product code, a client's name) | removing a pattern, narrowing a broad expression |
| `handoff.txt` | a folder where a marked session writes its hand-over notes | a folder that is not a hand-over folder |
| `trusted-scripts.txt` | one line per script of an agent's tools the guard does not read: `<sha256 of the text>  <file name>  # why` (`shasum -a 256`), after reading the script | every line (it loosens the settings guard and the start guard for that text); a line for a script that writes Claude Code's settings or starts a session other than as a test of the agent's own |

Tightening a line (adding an area, a `block`, a pattern) is written first and reported after. Loosening one is written only once it can be said in one sentence what now passes; record that sentence as "loosened" in the reply to the requester and in the session's own log.

## After writing

- Check that the guard reads the file. For `destinations.txt`, load `scanners/destinations/send-scan.py` and call its `rules()`; `corpus-scan.py --settings` lists every line of an area's settings that is not read, with the reason. Do not type the settings path into a command: a command that names a settings path is judged as a write, so take the path from the environment.
- Tell the requester which file got which line. Leave an area's name out of the message when the line contains one.
- Record the file and the direction (tightened or loosened) in the session's own log; mask a company's names there too.
