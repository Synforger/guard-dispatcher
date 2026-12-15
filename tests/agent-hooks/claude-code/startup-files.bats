#!/usr/bin/env bats
# agent-hooks/claude-code/calls/startup_files.py and given_variables.py through area-guard.py: the file BASH_ENV or ENV names is code the shell
# runs as it starts, so it is read as the file a shell is handed (calls.read) -- by the readers of what a command
# writes, of Claude Code's settings, of a session it starts and of where it sends.
# The fixtures are in _internal/area-guard.bash, shared with the other area-guard test files.

load ../../_internal/helpers
load _internal/area-guard

# startup <file> <variable> — each way a line names a startup file for a shell it starts, one per line.
startup() {
    local file="$1" name="$2" shell="${3:-bash}"
    printf '%s\n' \
        "${name}=${file} ${shell} -c true" \
        "${name}=${file} ${shell} ${H}/scratch/plain.sh" \
        "env ${name}=${file} ${shell} -c true" \
        "env -i ${name}=${file} ${shell} -c true" \
        "export ${name}=${file}; ${shell} -c true" \
        "declare -x ${name}=${file}; ${shell} -c true" \
        "${name}=${file}; export ${name}; ${shell} -c true" \
        "${shell} -c '${name}=${file} ${shell} -c true'" \
        "${name}=${file} ${shell} -c 'true'"
}

# refused_with <what the file holds> <denial> <variable> [shell] — each way of naming the file (startup) is refused.
refused_with() {
    printf '%s\n' "$1" > "${H}/scratch/e.sh"
    local command
    while IFS= read -r command; do
        bash_in "${H}" "${command}"
        denied "$2" || { echo "not refused: ${command}: ${output}"; return 1; }
    done < <(startup "${H}/scratch/e.sh" "$3" "${4:-bash}")
}

# scratch — the folder the startup files and the plain script are kept in, and a home with a settings folder.
scratch() {
    mkdir -p "${H}/scratch" "${H}/.claude"
    printf 'echo plain\n' > "${H}/scratch/plain.sh"
}

@test "startup files: a file BASH_ENV names that writes outside the boundary is read, and refused" {
    scratch
    read_case
    refused_with "echo x > ${PERSONAL}/a.txt" "" BASH_ENV bash
    refused_with "echo x > ${PERSONAL}/a.txt" "" BASH_ENV sh
}

@test "startup files: a file ENV names that writes outside the boundary is read, and refused, whichever shell starts" {
    scratch
    read_case
    refused_with "echo x > ${PERSONAL}/a.txt" "" ENV sh
    refused_with "echo x > ${PERSONAL}/a.txt" "" ENV bash
}

@test "startup files: a file BASH_ENV or ENV names that writes Claude Code's settings is read, and refused" {
    scratch
    refused_with "echo '{}' > ${H}/.claude/settings.json" "Claude Code's settings" BASH_ENV
    refused_with "echo '{}' > ${H}/.claude/settings.json" "Claude Code's settings" ENV sh
}

@test "startup files: a file BASH_ENV or ENV names that starts Claude Code is read, and refused" {
    scratch
    refused_with "claude -p hello" "does not start Claude Code" BASH_ENV
    refused_with "claude -p hello" "does not start Claude Code" ENV sh
}

# passes <file> <variable> [count] — the first <count> ways of naming the file pass.
passes() {
    local command
    while IFS= read -r command; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done < <(startup "$1" "$2" bash | head -n "${3:-9}")
}

@test "startup files: a file BASH_ENV names that only prints passes, named in every way" {
    scratch
    printf 'echo hello\n' > "${H}/scratch/e.sh"
    passes "${H}/scratch/e.sh" BASH_ENV
}

@test "startup files: a file ENV names that only prints passes, named in every way" {
    scratch
    printf 'echo hello\n' > "${H}/scratch/e.sh"
    passes "${H}/scratch/e.sh" ENV
}

@test "startup files: /dev/null and an empty file hold no code, whichever variable names them" {
    scratch
    : > "${H}/scratch/empty.sh"
    local file variable
    for file in "${H}/scratch/empty.sh" /dev/null; do
        for variable in BASH_ENV ENV; do
            passes "${file}" "${variable}" 5
        done
    done
}

@test "startup files: a name the line does not spell, or a file the guard reads no text of, is refused for a call that starts a shell" {
    scratch
    local command
    printf 'a\0b\n' > "${H}/scratch/binary"
    for command in 'BASH_ENV=$STARTUP bash -c true' 'BASH_ENV="$(mktemp)" bash -c true' 'export ENV=$STARTUP; sh -c true' \
                   'env BASH_ENV=`mktemp` bash -c true' 'BASH_ENV+=$STARTUP bash -c true' 'BASH_ENV=$STARTUP sh -c ls' \
                   "BASH_ENV=${H}/scratch/binary bash -c true" "env -i ENV=${H}/scratch/binary sh -c true"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
    # a call that starts no shell, one that only reads, and a file that is not there (a shell runs none) pass
    for command in 'BASH_ENV=$STARTUP ls' 'BASH_ENV=$STARTUP cat /dev/null' "BASH_ENV=${H}/scratch/gone.sh bash -c true"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "startup files: a line that names no startup file, or starts no shell, is not read as one" {
    scratch
    printf 'echo x > %s/a.txt\n' "${PERSONAL}" > "${H}/scratch/e.sh"
    local command
    for command in "echo BASH_ENV=${H}/scratch/e.sh" "NODE_ENV=${H}/scratch/e.sh bash -c true" "bash -c true" \
                   "MY_ENV=${H}/scratch/e.sh bash -c true"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}
