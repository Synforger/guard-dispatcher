#!/usr/bin/env bats
# scripts/count-relative-scripts.py: the Bash calls of conversation records that run a script by a
# relative name after a cd to a folder only known when the command runs, counted and printed.

load ../_internal/helpers

setup() {
    T="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    RECORDS="${T}/records"
    mkdir -p "${RECORDS}/sub"
    COUNTER="${GUARD_ROOT}/scripts/count-relative-scripts.py"
}

# record <file> <command>... — a conversation record with one Bash call for each command, and a line that is not a record.
record() {
    local file="$1" number=0 command
    shift
    : > "${file}"
    for command in "$@"; do
        number=$((number + 1))
        jq -nc --arg c "${command}" --arg id "${file##*/}-${number}" \
            '{message: {content: [{type: "tool_use", id: $id, name: "Bash", input: {command: $c}}]}}' >> "${file}"
    done
    printf 'not a record\n' >> "${file}"
}

@test "count-relative-scripts: a script run by a relative name after a cd to a folder not told is counted, as the guard refuses it" {
    record "${RECORDS}/a.jsonl" 'cd "$X" && ./run.sh' 'cd "$X" && bash run.sh' 'cd "$(git rev-parse --show-toplevel)" && ./run.sh' \
        'cd "$X" && python3 tool.py' 'cd "$X" && scripts/run.sh' 'cd "$X" && . ./go.sh' 'pushd "$X" && ./run.sh; popd'
    run python3 -I "${COUNTER}" "${RECORDS}"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"records: 1"* ]]
    [[ "${output}" == *"bash calls: 7"* ]]
    [[ "${output}" == *"matches: 7"* ]]
    [[ "${output}" == *'1x cd "$X" && scripts/run.sh'* ]]
}

@test "count-relative-scripts: a cd to a folder written out, a command that is no file of code and a script by an absolute name are not counted" {
    record "${RECORDS}/a.jsonl" 'cd "$X" && ls' 'cd sub && ./run.sh' 'cd "$X" && /bin/ls' 'cd "$X" && make test' \
        'cd "$X" && bash /abs/run.sh' 'cd "$X" && ~/bin/run.sh' "cd \"\$X\" && bash -c 'echo hi'" 'cd "$X" && python3 -m pytest' \
        './run.sh' 'cd "$X"' './run.sh; cd "$X"'
    run python3 -I "${COUNTER}" "${RECORDS}"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"bash calls: 11"* ]]
    [[ "${output}" == *"matches: 0"* ]]
}

@test "count-relative-scripts: the cd and the script may be on lines of their own, in a group or behind a wrapper; a heredoc's body is not a command" {
    record "${RECORDS}/a.jsonl" $'cd "$X"\n./run.sh' '(cd "$X" && ./run.sh)' 'cd "$X" || exit 1; sudo ./run.sh' \
        $'cd "$X" && cat <<EOF\n./run.sh\nEOF' $'cd "$X" && cat <<< word\n./run.sh'
    run python3 -I "${COUNTER}" "${RECORDS}"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"matches: 4"* ]]
    [[ "${output}" == *'1x cd "$X"\n./run.sh'* ]]
    [[ "${output}" == *'cat <<< word\n./run.sh'* ]]       # a here-string opens no body
    [[ "${output}" != *"cat <<EOF"* ]]
}

@test "count-relative-scripts: a repeated command is one line with its count, and a call a continued record repeats is counted once" {
    record "${RECORDS}/a.jsonl" 'cd "$X" && ./run.sh' 'cd "$Y" && ./run.sh'
    record "${RECORDS}/sub/b.jsonl" 'cd "$Y" && ./run.sh' 'cd "$Y" && ./run.sh'
    cp "${RECORDS}/a.jsonl" "${RECORDS}/sub/copy.jsonl"
    run python3 -I "${COUNTER}" "${RECORDS}"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"records: 3"* ]]
    [[ "${output}" == *"bash calls: 4"* ]]
    [[ "${output}" == *"matches: 4"* ]]
    [[ "${output}" == *'3x cd "$Y" && ./run.sh'* ]]
    [[ "${output}" == *'1x cd "$X" && ./run.sh'* ]]
}

@test "count-relative-scripts: it writes nothing, and a call without a folder to read prints the usage" {
    record "${RECORDS}/a.jsonl" 'cd "$X" && ./run.sh'
    before="$(find "${T}" -type f | sort | xargs cksum)"
    run python3 -I "${COUNTER}" "${RECORDS}"
    [ "${status}" -eq 0 ]
    [ "$(find "${T}" -type f | sort | xargs cksum)" = "${before}" ]
    run python3 -I "${COUNTER}"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"usage:"* ]]
}

@test "count-relative-scripts: one record named alone is read as a folder of one" {
    record "${RECORDS}/a.jsonl" 'cd "$X" && ./run.sh' 'ls'
    record "${RECORDS}/sub/b.jsonl" 'cd "$X" && bash other.sh'
    run python3 -I "${COUNTER}" "${RECORDS}/a.jsonl"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"records: 1"* ]]
    [[ "${output}" == *"bash calls: 2"* ]]
    [[ "${output}" == *"matches: 1"* ]]
    [[ "${output}" != *"other.sh"* ]]
}
