#!/usr/bin/env bats
# agent-hooks/claude-code/calls/run_values.py — how much of a code that hands its runners round is read: the time it
# takes, and what is still read of a code that makes more runs than are put together. What one run is judged as is
# tested in area-guard-switch-off.bats.

load ../../_internal/helpers
load _internal/area-guard

# read_by <file of Python> — runs the file with the folders of the hook's modules on its path.
read_by() {
    run env PYTHONPATH="${GUARD_ROOT}/agent-hooks/claude-code:${GUARD_ROOT}/_common" python3 -B "$1"
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}

@test "run values: a name handed round twice as many functions takes about twice as long to read" {
    cat > "${BATS_TEST_TMPDIR}/grown.py" <<'PY'
import time

import code_git


def seconds(count):
    took = []
    for turn in range(3):
        code = f"import subprocess  # {turn}\n" + "".join(
            f"def f{n}(word):\n    return f{(n + 1) % count}(word)\n" for n in range(count)) \
            + "def go(word):\n    subprocess.run(word)\nlist(map(go, [['git', 'push']]))\n"
        began = time.process_time()
        runs = code_git.python_runs(code, None)
        took.append(time.process_time() - began)
        assert "git push" in [run.line for run in runs], runs
    return min(took)


once, twice = seconds(200), seconds(400)
print(once, twice)
assert twice < 3 * once
PY
    read_by "${BATS_TEST_TMPDIR}/grown.py"
}

@test "run values: a command behind more runs than are put together is judged as the same line typed" {
    local setting
    for setting in '"core.hooksPath", "/dev/null"' '"user.name", "t"'; do
        {
            echo 'import subprocess'
            for n in {1..2100}; do echo "list(map(subprocess.run, [['echo', 'n${n}']]))"; done
            echo "list(map(subprocess.run, [['git', 'config', ${setting}]]))"
        } > "${PERSONAL}/built.py"
        bash_in "${PERSONAL}" "python3 built.py"
        case "${setting}" in
            *hooksPath*) denied || { echo "not refused: ${output}"; return 1; } ;;
            *) passed || { echo "refused: ${output}"; return 1; } ;;
        esac
    done
}

# behind_many <runners beside os.system> <call of the code that hands WORD to each `go`> — built.py: 2100 harmless runs,
# each runner handed a harmless word, and then the call, refused with a setting that turns the hooks off.
behind_many() {
    local word n
    for word in 'git config core.hooksPath /dev/null' 'git status'; do
        {
            echo 'import os, subprocess'
            for n in {1..2100}; do echo "list(map(subprocess.run, [['echo', 'n${n}']]))"; done
            echo 'how = ['
            for ((n = 0; n < $1; n++)); do echo "    lambda w: subprocess.run(['tool${n}', w]),"; done
            echo '    os.system]'
            echo 'for go in how:'
            echo "    ${2//WORD/\"x\"}"
            echo "    ${2//WORD/\"${word}\"}"
        } > "${PERSONAL}/built.py"
        bash_in "${PERSONAL}" "python3 built.py"
        case "${word}" in
            *hooksPath*) denied || { echo "not refused, $1 runners, $2: ${output}"; return 1; } ;;
            *) passed || { echo "refused, $1 runners, $2: ${output}"; return 1; } ;;
        esac
    done
}

@test "run values: the one word a call hands on is read with a few runners, those read before too" {
    behind_many 5 'apply(go, WORD)'
}

@test "run values: the one word a call hands on is read with every runner, those read before too" {
    behind_many 40 'apply(go, WORD)'
}

@test "run values: the one word of a list a call hands on is read with every runner" {
    behind_many 40 'list(map(go, [WORD]))'
}

@test "run values: each word a call hands many runners is read, behind a call that hands as many" {
    cat > "${BATS_TEST_TMPDIR}/each.py" <<'PY'
import code_git

COUNT = 60
code = "import subprocess\nhow = [" + ", ".join(f"lambda w: subprocess.run(['tool{n}', *w])" for n in range(COUNT)) + "]\n"
for name in ("first", "last"):
    code += f"{name} = [" + ", ".join(f"['{name}{n}']" for n in range(COUNT)) + "]\n"
    code += f"for go in how:\n    list(map(go, {name}))\n"
lines = [run.line.split() for run in code_git.python_runs(code, None)]
words = {line[1] for line in lines if len(line) > 1}
for name in ("first", "last"):
    assert {f"{name}{n}" for n in range(COUNT)} <= words, words
PY
    read_by "${BATS_TEST_TMPDIR}/each.py"
}
