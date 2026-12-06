# How this repository is verified

`task ci` is the full gate suite (see `CONTRIBUTING.md`). This repository's part of it, `ci:repo`, runs the
bats suite under `tests/`, one test per core and each under a time limit, and names the slowest 10 at the end.

The suite needs bats-core, GNU parallel and `jq`; on a Mac, `brew install bats-core parallel jq`. The tests
that read PDFs also need `pdftotext` (poppler) and are skipped without it.

## What `task ci` does not cover

- GitHub Actions runs the suite on Linux, where the cases that need macOS (the `xattr` command, a file system
  that treats two spellings of a name as one) are skipped and say so. Run `task ci` on a Mac when a change
  touches them.
- The tests run on throwaway repositories and word lists. Whether the installed guard of a machine is wired up
  is checked by `scripts/doctor.sh` on that machine.
- `task audit`, `task audit:deep` and `task publish:check` are run on demand.
