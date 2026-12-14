#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: what a program that runs another program runs is read as the command typed by itself:
# the command behind a package runner or `su -c`, and the command `fd -x` runs on what it finds (as `find -exec` runs it).
# Each call of the hook takes a quarter of a second or more and a test has a limit of seconds, so the long tables are split over tests.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats, area-guard-writes.bats, area-guard-handoff.bats, area-guard-switch-off.bats.

load ../../_internal/helpers
load _internal/area-guard

# What runs after a runner's subcommand, as the program of a package, or as the line of `su -c` is read
# as the command typed by itself. Each call of the hook takes a quarter of a second or more, a test has a
# limit of seconds, and the tables are long: so each table is split over tests that take a part of it.

# runner_case — the folder an area holds, a script that reads it, and a session that works in a personal repository.
runner_case() {
    mkdir -p "${H}/data/held"
    printf 'held ~/data/held\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'print(open("%s").read())\n' "${H}/data/held/notes.md" > "${PERSONAL}/reads.py"
    export GUARD_WORK_FOLDER="${PERSONAL}"
}

# runs_as_typed <what stands before a command>... — a walk of the held folder behind each is refused, and a walk
# of the session's own folder behind each passes.
runs_as_typed() {
    local before wrong=0 walk="grep -r someword ${H}/data" own="grep -r someword ${PERSONAL}"
    for before in "$@"; do
        bash_in "${PERSONAL}" "${before} ${walk}"
        denied || { echo "passed: ${before} grep"; wrong=1; }
        bash_in "${PERSONAL}" "${before} ${own}"
        passed || { echo "refused: ${before} grep of its own folder: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# commands_are <denied|passed> <command>... — each command is refused, or each passes.
commands_are() {
    local verdict="$1" c wrong=0
    shift
    for c in "$@"; do
        bash_in "${PERSONAL}" "${c}"
        "${verdict}" || { echo "not ${verdict}: ${c}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "area-guard: a command a package runner runs is read as typed: uv, npm, npx and pnpm" {
    runner_case
    runs_as_typed "uv run" "uv run --with x -qp 3.12" "uv --directory ${H} run" "npm exec --" "npm x" "npx -y" "npx -p pkg"
}

@test "area-guard: a command a package runner runs is read as typed: pnpm, yarn, bunx, uvx and pnpx" {
    runner_case
    runs_as_typed "pnpm exec" "pnpm -C ${H} dlx" "yarn dlx" "bunx" "uvx --from pkg" "pnpx"
}

@test "area-guard: a command a package runner runs is read as typed: mise, poetry, pipx, bundle, op and direnv" {
    runner_case
    runs_as_typed "mise exec node@20 --" "mise x" "poetry run" "pipx run" "bundle exec" "op run --env-file f --" "direnv exec ${H} uv run"
}

@test "area-guard: a command su or the -c of a runner runs is read as typed" {
    runner_case
    local walk="grep -r someword ${H}/data"
    commands_are denied "su me -c '${walk}'" "su - me -lc '${walk}'" "npm exec -c '${walk}'" "npx -c '${walk}'" \
        "mise x node@20 -c '${walk}'" "uv run python3 reads.py" "uv run reads.py" "uv run -- reads.py"
}

# another subcommand, and a command run in a container, stay the program's own
@test "area-guard: another subcommand of a runner, and a command run in a container, stay the program's own" {
    runner_case
    local walk="grep -r someword ${H}/data" own="grep -r someword ${PERSONAL}"
    commands_are passed "su me -c '${own}'" "npm run build" "uv sync" "op item get x" "docker exec box ${walk}" \
        "uv run" "npx" "su me"
}

# What `fd -x` runs is read as what `find -exec` runs: each command gets the same answer under both. Each command is
# asked of six spellings, so the commands are split over tests.

# fd_case — the folder an area holds, a folder to walk, and a file of the session's own repository.
fd_case() {
    mkdir -p "${H}/data/held" "${H}/walk"
    printf 'held ~/data/held\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'x\n' > "${PERSONAL}/a.txt"
    read_case
}

# fd_judged_as_find <command>... — each command run by fd, in each of fd's spellings, is answered as find runs it.
fd_judged_as_find() {
    local run wrong=0 one other c
    for run in "$@"; do
        bash_in "${PERSONAL}" "find ${H}/walk -exec ${run} {} \\;"; one="${status}:${output:+said}"
        for c in "fd . ${H}/walk -x ${run}" "fd . ${H}/walk -X ${run}" "fd . ${H}/walk --exec ${run}" \
                 "fd . ${H}/walk --exec-batch ${run}" "fd -H . ${H}/walk -x ${run} {} \\;"; do
            bash_in "${PERSONAL}" "${c}"
            other="${status}:${output:+said}"
            [ "${other}" = "${one}" ] || { echo "find ${one}, not ${other}: ${c}"; wrong=1; }
        done
    done
    [ "${wrong}" -eq 0 ]
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: git push" {
    fd_case
    fd_judged_as_find "git -C ${PERSONAL} push"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: touch" {
    fd_case
    fd_judged_as_find "touch ${PERSONAL}/b.txt"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: sed" {
    fd_case
    fd_judged_as_find "sed -i s/a/b/ ${PERSONAL}/a.txt"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: rm" {
    fd_case
    fd_judged_as_find "rm"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: gh and git commit" {
    fd_case
    fd_judged_as_find "gh auth login" "git commit --no-verify -m x"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: a write in an area" {
    fd_case
    fd_judged_as_find "touch ${CASE}/received/b.txt"
}

@test "area-guard: a command fd runs on what it finds is judged as one find runs: echo" {
    fd_case
    fd_judged_as_find "echo"
}

@test "area-guard: a command fd runs on what it finds is refused where the command it runs is" {
    fd_case
    local c wrong=0
    for c in "fd . ${H}/walk -x sh -c 'git -C ${PERSONAL} push'" "fd -Hx touch ${PERSONAL}/b.txt" \
             "fd . ${H}/walk --exec=touch ${PERSONAL}/b.txt" "fd . ${PERSONAL} -x rm" \
             "fd . ${PERSONAL} -X sudo rm"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}
