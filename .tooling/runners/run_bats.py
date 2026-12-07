"""Run bats files in parallel, each under a time limit per test, and name the slowest 10 tests.

Called by a Taskfile task and by CI. The files are named on the command line, or taken from what select_tests.py
printed:

  python3 .tooling/runners/run_bats.py --limit <seconds> [--jobs N] [bats flags] <files or folders>
  python3 .tooling/runners/select_tests.py | python3 .tooling/runners/run_bats.py --limit <seconds> --selection -
  TEST_SHARD=2/3 python3 .tooling/runners/run_bats.py --limit <seconds> ...      (or --shard 2/3)
  python3 .tooling/runners/run_bats.py --limit <seconds> --write-seconds .tooling/repo/test-seconds.txt tests/

The limit is the repository's value. Flags of bats that take no value (such as `--no-tempdir-cleanup`) go to every
bats process. Each file runs in its own bats process, `--jobs` of them at a time (the
number of CPUs without it); the files `alone` in `.tooling/repo/test-select.txt` run one by one after the others.
A test that ran past the limit while the machine was busy runs again, its file by itself; only a test that runs past
the limit again is red. Every run prints the kind of the selection, the files run and not run, the seconds and the
slowest tests (in pytest's `--durations` form).
With a shard `k/N` the files (after the selection) are split into N shards of about the same weight, and only the k-th
runs: a CI job each. A file weighs its seconds in `.tooling/repo/test-seconds.txt`, or the count of its tests when that
file does not name it (shards.py). `--write-seconds <file>` writes each file's seconds of the run into that file, beside
the lines of the files that did not run; a repository runs it on its own machine and commits the file.
Exit codes: 0 green, 1 red, 2 a command line, selection, shard or seconds file this cannot use, 69 `bats` or
`timeout` (`gtimeout` on a Mac) is not installed.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

import bats_file  # noqa: E402
import select_rules  # noqa: E402
import shards  # noqa: E402

SELECT_FILE = ".tooling/repo/test-select.txt"
SECONDS_FILE = ".tooling/repo/test-seconds.txt"
SHARD_VARIABLE = "TEST_SHARD"
TEST_LINE = re.compile(r"^\s*@test\b", re.MULTILINE)
SLOWEST_COUNT = 10
EXIT_RED = 1
EXIT_USAGE = 2
EXIT_ENVIRONMENT = 69
TIMEOUT_PROGRAMS = ("timeout", "gtimeout")


def missing_program() -> str | None:
    """What this runner needs and the machine lacks, as one line, or None."""
    if shutil.which("bats") is None:
        return "bats is not installed (brew install bats-core)"
    if not any(shutil.which(program) for program in TIMEOUT_PROGRAMS):
        return "timeout is not installed, so bats cannot stop a test at the limit (brew install coreutils)"
    return None


def expand(paths: list[str]) -> list[str]:
    """The bats files named, a folder standing for the files under it."""
    files: list[str] = []
    for path in paths:
        folder = Path(path)
        files += sorted(str(found) for found in folder.rglob("*.bats")) if folder.is_dir() else [path]
    return files


def read_alone_globs(root: Path) -> tuple[str, ...]:
    """The globs of the files that run by themselves; none when the repository declares none."""
    declaration = root / SELECT_FILE
    if not declaration.is_file():
        return ()
    return select_rules.parse_declaration(declaration.read_text(encoding="utf-8"), SELECT_FILE)[0].alone


def repo_path(path: str, root: Path) -> str:
    """The path as the seconds file names it: from the repository's root when it lies inside it."""
    absolute = Path(path).absolute()
    return absolute.relative_to(root.absolute()).as_posix() if absolute.is_relative_to(root.absolute()) else path


def read_seconds(path: Path, source: str) -> dict[str, float]:
    """The seconds a weights file names; none when there is no such file."""
    return shards.parse_seconds(path.read_text(encoding="utf-8"), source) if path.is_file() else {}


def count_tests(path: str) -> int:
    """The count of the `@test` lines of a bats file, 0 when it cannot be read."""
    try:
        return len(TEST_LINE.findall(Path(path).read_text(encoding="utf-8", errors="replace")))
    except OSError:
        return 0


def take_shard(files: list[str], shard: shards.Shard, root: Path) -> list[str]:
    """The files of one shard, printing the share of the run it holds."""
    seconds = read_seconds(root / SECONDS_FILE, SECONDS_FILE)
    weights = {path: seconds.get(repo_path(path, root), float(count_tests(path))) for path in files}
    taken = shards.split(weights, shard.count)[shard.index - 1]
    print(f"bats: shard={shard.label()} runs {len(taken)} of {len(files)} files, weight "
          f"{sum(weights[path] for path in taken):.1f} of {sum(weights.values()):.1f}", flush=True)
    return taken


def write_seconds(target: Path, previous: dict[str, float], results: list[bats_file.FileResult], root: Path) -> None:
    """Write each file's seconds of this run over the previous lines, dropping lines of files no longer there."""
    seconds = {path: value for path, value in previous.items() if (root / path).is_file()}
    seconds.update({repo_path(result.path, root): result.seconds for result in results})
    target.write_text(shards.format_seconds(seconds), encoding="utf-8")
    print(f"bats: wrote the seconds of {len(results)} files to {target}")


def print_file(result: bats_file.FileResult, note: str, print_lock: threading.Lock) -> None:
    """Print one file's whole output under a header, so files that ran beside each other do not interleave."""
    with print_lock:
        print(f"===== {result.path} ({result.seconds:.1f}s){note} =====\n{result.output}", end="", flush=True)


def print_slowest(results: list[bats_file.FileResult]) -> None:
    """Print the slowest tests, slowest first."""
    cases = [(case.seconds, f"{result.path}::{case.name}") for result in results for case in result.tests]
    print(f"===== slowest {SLOWEST_COUNT} durations =====")
    for seconds, name in sorted(cases, reverse=True)[:SLOWEST_COUNT]:
        print(f"{seconds:.2f}s call {name}")


def run_all(files: list[str], alone: tuple[str, ...], jobs: int, environment: dict[str, str],
            bats_options: list[str]) -> tuple[list[bats_file.FileResult], int]:
    """Run the files, and the result of each and the count of files that ran again."""
    print_lock = threading.Lock()
    together = [path for path in files if not select_rules.matches_any(path, alone)]
    by_themselves = [path for path in files if select_rules.matches_any(path, alone)]

    def run_and_print(path: str) -> bats_file.FileResult:
        result = bats_file.run_file(path, environment, bats_options)
        print_file(result, "", print_lock)
        return result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(run_and_print, together))
    results += [run_and_print(path) for path in by_themselves]
    rerun_count = 0
    for index, result in enumerate(results):
        if result.only_timed_out():
            rerun_count += 1
            names = ", ".join(case.name for case in result.failed_tests())
            print(f"===== {result.path}: past the limit beside other files ({names}); again by itself =====",
                  flush=True)
            results[index] = bats_file.run_file(result.path, environment, bats_options)
            print_file(results[index], " again by itself", print_lock)
    return results, rerun_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False,
                                     usage="%(prog)s --limit SECONDS [--jobs N] [--selection FILE|-] [--shard K/N] "
                                           "[--write-seconds FILE] [bats options] [files or folders]")
    parser.add_argument("--limit", type=int, required=True, help="seconds one test may take")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="files run at a time [the CPU count]")
    parser.add_argument("--selection", help="the output of select_tests.py, from a file or `-` for the input")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's root [the current folder]")
    parser.add_argument("--shard", help=f"run only the k-th of N shards of the files, as `k/N` [${SHARD_VARIABLE}]")
    parser.add_argument("--write-seconds", type=Path, help="write each file's seconds of this run into this file")
    arguments, rest = parser.parse_known_args(argv)
    bats_options = [argument for argument in rest if argument.startswith("-")]
    paths = [argument for argument in rest if not argument.startswith("-")]
    if arguments.jobs < 1:
        parser.error("--jobs is one or more")
    if bool(arguments.selection) == bool(paths):
        parser.error("name the bats files or folders to run, or --selection, and not both")
    shard_text = arguments.shard if arguments.shard is not None else os.environ.get(SHARD_VARIABLE, "")
    try:
        shard = shards.parse_shard(shard_text) if shard_text.strip() else None
        previous_seconds = (read_seconds(arguments.write_seconds, str(arguments.write_seconds))
                            if arguments.write_seconds else {})
    except shards.ShardError as error:
        print(f"run_bats: {error}", file=sys.stderr)
        return EXIT_USAGE

    selection = None
    if arguments.selection:
        text = sys.stdin.read() if arguments.selection == "-" else Path(arguments.selection).read_text(encoding="utf-8")
        selection = select_rules.parse_report(text)
        if selection is None:
            print("run_bats: no `test-select:` line in the selection; the selector failed or printed nothing",
                  file=sys.stderr)
            return EXIT_USAGE
        print(selection.summary())
        for line in selection.detail_lines():
            print(line)
    files = list(selection.files) if selection else expand(paths)
    if not files and not selection:
        parser.error("no bats file under the paths named")
    if shard:
        try:
            files = take_shard(files, shard, arguments.root)
        except shards.ShardError as error:
            print(f"run_bats: {error}", file=sys.stderr)
            return EXIT_USAGE

    started = time.monotonic()
    results: list[bats_file.FileResult] = []
    rerun_count = 0
    if files:
        missing = missing_program()
        if missing:
            print(f"run_bats: {missing}", file=sys.stderr)
            return EXIT_ENVIRONMENT
        environment = {**os.environ, "BATS_TEST_TIMEOUT": str(arguments.limit)}
        results, rerun_count = run_all(files, read_alone_globs(arguments.root), arguments.jobs, environment,
                                       bats_options)
    print_slowest(results)
    red = [result for result in results if result.exit_code != 0]
    kind = selection.kind if selection else select_rules.KIND_ALL
    not_selected_count = selection.not_selected_count if selection else 0
    shard_field = f" shard={shard.label()}" if shard else ""
    print(f"bats: kind={kind}{shard_field} files={len(files)} not-selected={not_selected_count} red={len(red)} "
          f"again-by-itself={rerun_count} jobs={arguments.jobs} seconds={time.monotonic() - started:.1f}")
    for result in red:
        print(f"bats: red: {result.path}")
    if arguments.write_seconds:
        write_seconds(arguments.write_seconds, previous_seconds, results, arguments.root)
    return EXIT_RED if red else 0


if __name__ == "__main__":
    sys.exit(main())
