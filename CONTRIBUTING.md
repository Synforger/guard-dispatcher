# Contributing

Issues welcome — bug reports, feature requests, and technical-debt notes go to the templates under `.github/ISSUE_TEMPLATE/`.

Pull requests should be based on an existing issue; trivial fixes (typos, small doc tweaks) may be sent directly. Merge decisions rest with the repo owner.

By contributing you agree that your contribution is licensed under the terms in `LICENSE`.

## Pull requests

- Branch from `develop` and open the pull request against `develop`. Do not name a branch so that its last part is `main` or `develop` (such as `fix/main`): the commit hook refuses to commit on it.
- The maintainer squash-merges an accepted pull request.

## How changes are verified

- Every quality gate (lint, tests, docs freshness, audits) lives in the repository and runs locally; `task ci` is the full set. On a public repository, GitHub Actions (`.github/workflows/ci.yml`) runs the same `task ci` on every pull request, and you can run that command yourself.
- When you add a test file, add one row for it to the contract table of its area, in a repository that declares tables in `.tooling/repo/test-areas.txt`.
- A license `task gen-notices` cannot list, such as a library bundled inside a package, goes in `.tooling/repo/notice-notes.txt`, one `<package> | <note>` per line.
- To keep sections written by hand in `THIRD_PARTY_NOTICES.md`, put a line `<!-- generated:start -->` and a line `<!-- generated:end -->` in it: `task gen-notices` then writes only its table between them. Without these lines it writes the whole file.
- The files listed in `.tooling/template/paths.base.txt` come from the template, [Synforger/personal-template](https://github.com/Synforger/personal-template). Change them there (in its `_core/` folder), not in a repository made from it.
- What is particular to checking this repository is written in [`docs/internals/verification.md`](docs/internals/verification.md).

### Running only the tests a change needs

A repository that hands the output of `.tooling/runners/select_tests.py` to its test command runs the tests a change needs, not all of them. The selector compares the work tree (staged, unstaged and new files included) with the merge-base of `origin/<base_branch>`, fetched first (the `base_branch` choice of the repository, `develop` without one). It prints one line, then the test files one on each line, and names the paths no declaration covers:

```
test-select: kind=<none|part|all> areas=<area names, separated by commas, or -> files=<number of test files>
```

`run_bats.py` prints it with ` parallel=<files at a time>`.

- `none`: no test needs to run (only documents changed). `part`: the tests of the areas named. `all`: every test.
- An area is a line of `.tooling/repo/test-areas.txt`, named by the path of its table. A change to a test file or under an area's folder runs that area. A change to a path that no area holds and no line of `.tooling/repo/test-select.txt` names runs every test, and the selection names the path: add a line for it.
- What decides a selection beyond the areas is declared in `.tooling/repo/test-select.txt` (its header explains each line): the paths whose change runs every test, the documents that run none, the test files that run by themselves or are never split, and the folders an area uses beyond its own. The tables, `test-areas.txt` and that file always run every test.
- Every test runs when the base branch cannot be fetched, and when `TEST_SELECT=all` is set. The shipped `ci.yml` sets it after a push to the base branch, so every merge is followed by a run of everything, unless the repository chooses `ci_push_select: diff` (below), and on a run started by hand or on a schedule, which has no change to select by.
- With `TEST_BASE=<commit>` the change is what differs from that commit, with no fetch, and every test runs when the commit is all zeros or is not in the clone. `select_tests.py` describes the rest.
- `task test:select` prints the selection without running a test. `.tooling/repo/test-select-command` is the one command that prints the line alone, without fetching, for a tool that wants the kind before a run.

`.tooling/runners/run_bats.py --selection -` runs the selected bats files, each in its own process, as many at a time as the machine has CPUs, or, where `$AGENT_PLATFORM_ROOT` names a platform folder, one at a time while its load line is narrow or stop and else what the CPUs leave after the other runs' claims. A file whose seconds in `.tooling/repo/test-seconds.txt` are over 30 (`--split-over`, 0 splits none) runs as groups of its tests, each in its own process beside the other files, unless it is declared `alone` or `whole`; its output names each group `<file> [k/n]`. Declare `whole` for a file whose tests share state. A test past its time limit while other files ran runs again, by itself in a split file and with its whole file otherwise, and only a test past the limit again is red. It prints the kind, the files run and not run, the seconds and the slowest tests. It exits 69 when `bats` or `timeout` is not installed, which is no red test. A stack that is not bats hands the list of `select_tests.py --files` to its own command, as the comment of `test:unit` in the `Taskfile.yml` shows.

`.tooling/runners/run_scripts.py --limit <seconds> <script>...` runs shell test scripts the same way: each under bash in its own process, as many at a time as the bats runner takes (`--jobs`, else the CPUs, the load line and the claims of other runs, which it claims in the same folder), and the scripts declared `alone` in `.tooling/repo/test-select.txt` one by one after the others. A script past the limit is stopped with what it started. After the first red script it starts no other and waits for the running ones. Each script's output is printed whole under its header, and the slowest are printed in pytest's `--durations` form. A script that shares a port or a fixed path with another is declared `alone`.

### Selecting the tests of a push

With `ci_push_select: diff` in `.tooling/repo/repo-choices.yaml` (`all` without the line, which is today's behaviour), the shipped `ci.yml` sets no `TEST_SELECT` after a push to the base branch and sets `TEST_BASE` to the push's `before` commit, so the push runs the tests its own changes need and every job of a split run reads the same change. A new branch and a `before` this clone does not hold run every test. Pull requests select as before. Any other value stops the job that reads the choices. A repository that chooses `diff` keeps a run of everything after a merge in its own merge tool, for example `TEST_SELECT=all task ci`.

### Splitting the tests over several CI jobs

With `ci_shards: <N>` in `.tooling/repo/repo-choices.yaml` (a whole number from 1 to 20, 1 without the line), the shipped `ci.yml` runs its gates as N jobs, named `gates (1/N)` to `gates (N/N)`, and each sets `TEST_SHARD=<k>/<N>` for `task ci`. With 1 it runs one job named `gates`, as before. A repository whose branch protection requires the check `gates` names the N checks instead when it raises the number.

- `run_bats.py` reads `TEST_SHARD` (or `--shard k/N`), splits the files it would run (after the selection, on a push every file) into N shards and runs only the k-th. A shard that cannot be read, or a k outside 1 to N, stops it with one line and exit 2. The checks that are no test run in every job.
- The split puts the heaviest file first into the lightest shard, so the same files and weights always split the same way. A file weighs its seconds in `.tooling/repo/test-seconds.txt`, or the count of its `@test` lines when that file does not name it. A file declared `alone` takes its place in a shard by its weight and runs by itself in that shard's job.
- `.tooling/repo/test-seconds.txt` has one `<path> <seconds>` line for each test file, the path from the repository's root; blank lines and `#` lines are skipped. Write it on your own machine with `python3 .tooling/runners/run_bats.py --limit <seconds> --write-seconds .tooling/repo/test-seconds.txt <your test folders>` and commit it: the run writes the seconds of each file it ran and keeps the lines of the files it did not run. Or write it from the logs of a CI run that ran every test: `python3 .tooling/runners/ci_seconds.py --run <run id> --write .tooling/repo/test-seconds.txt` takes each file's seconds from its job's log, leaving out the files a job named red. CI does not write it by itself.
- `run_scripts.py` (the shell test scripts) reads `TEST_SHARD` (or `--shard k/N`) the same way, splitting the scripts it is given by their seconds in the same file, or 1 each when it does not name them, and runs only the k-th. It runs `--jobs` scripts at a time by the rules of `run_bats.py` (the CPUs, the load line and the claims of other runs) and runs the scripts declared `alone` after the others, one by one; after the first red script it starts no other, and ends when the running ones do.
- A stack that is neither bats nor shell scripts and hands `select_tests.py --files` to its own command runs every selected test in each job; keep `ci_shards` at 1 there, or split that list in its own command by `TEST_SHARD`.
