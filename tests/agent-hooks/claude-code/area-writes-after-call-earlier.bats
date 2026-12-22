#!/usr/bin/env bats
# agent-hooks/claude-code/call_changes.py + call_records.py + area_after.py — the check after a call that left a mark
# holds to the area's word list the files that call changed, and not the ones an earlier call that left no mark put in the
# same folder.
#
# A library unpacked into the area's folder by such a call (a wheel, a bottle) keeps the modification time of its archive,
# old or ahead of now, and has the change time of the call that unpacked it. The next call that writes another file looks
# back to the end of the last call the check looked after, to see what a command left running wrote after it, and that
# window holds the unpacking. A call that left no mark is recorded when it has run, and a file whose change time is in
# one of those calls is left out; one put there in the pause between two calls is told. The fixtures are in
# _internal/area-writes-after-call.bash.

load ../../_internal/helpers
load _internal/area-writes-after-call

setup() { after_call_setup; }

# left_in_the_pause <time> — a command left running put a library in the area's folder between two calls, no call
# at all: a module and a binary file that holds a run of text, both with the modification time `touch -t` takes.
left_in_the_pause() {
    mkdir -p "${H}/org/team/lib"
    printf 'module: %s\n' "${SENTINEL}" > "${H}/org/team/lib/mod.py"
    printf 'MZ\0\1 %s \0\2\n' "${SENTINEL}" > "${H}/org/team/lib/native.dat"
    touch -t "$1" "${H}/org/team/lib/mod.py" "${H}/org/team/lib/native.dat"
}

# unpacked <time> — a call that left no mark unpacks that library, and the check after it has run.
unpacked() {
    before "echo unpacking" toolu_unpacking
    left_in_the_pause "$1"
    GUARD_CALL_SLACK_S=0 after toolu_unpacking 1000
    passed
    unmarked toolu_unpacking
}

# an_idle_call — a call that leaves no mark, short, after a pause.
an_idle_call() {
    before "echo idle" toolu_idle
    GUARD_CALL_SLACK_S=0 after toolu_idle 100
    passed
}

# first_then_other <time> — a call the check looked after, the unpacking of a library, and then a call that writes
# another file and holds no word: what the check after it says is in `output`.
first_then_other() {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after toolu_1 100
    passed
    unpacked "$1"
    # a file's change time cannot be set back: the unpacking is older than the next call by the time it begins
    sleep 0.3
    before "${command}" toolu_2
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after toolu_2 100
}

@test "after-call: a library an earlier call unpacked with an old modification time is not held to the list by the next call" {
    first_then_other 202001010000
    passed
}

@test "after-call: a library an earlier call unpacked with a modification time ahead of now is not held to the list by the next call" {
    first_then_other 203512010000
    passed
}

@test "after-call: a file the call itself writes with a modification time ahead of now is reported" {
    cat > "${TOOL}/future.py" <<'PY'
import os
from pathlib import Path

dest = Path("~/org/team/future.txt").expanduser()
dest.write_text(Path("notes-dirty.txt").read_text())
os.utime(dest, (2000000000, 2000000000))
PY
    before "python3 future.py"
    passed
    ran "python3 future.py"
    # only the file's change time puts it in the call's window, and the hook starts a while after the call has ended
    # (here 0.5 s, more than the 100 ms the call took): the window's own slack covers that, and no earlier file is
    # here to be told by a wider one
    HOOK_START_DELAY_S=0.5 after toolu_1 100
    reported
    [[ "${output}" == *"org/team/future.txt"* ]]
}

@test "after-call: a library the call itself unpacks with an old modification time is reported, and the one an earlier call left is not" {
    cat > "${TOOL}/unpack.py" <<'PY'
import os
from pathlib import Path

dest = Path("~/org/team/lib/own.py").expanduser()
dest.parent.mkdir(exist_ok=True)
dest.write_text(Path("notes-dirty.txt").read_text())
os.utime(dest, (1577804400, 1577804400))
PY
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after toolu_1 100
    unpacked 202001010000
    sleep 0.3
    before "python3 unpack.py" toolu_2
    ran "python3 unpack.py"
    GUARD_CALL_SLACK_S=0 after toolu_2 100
    reported
    [[ "${output}" == *"lib/own.py"* ]]
    [[ "${output}" != *"lib/mod.py"* ]]
    [[ "${output}" != *"lib/native.dat"* ]]
}

# marked_call [id] — a call that writes a file with no word, and the check after it: what it says is in `output`.
marked_call() {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}" "${1:-toolu_1}"
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after "${1:-toolu_1}" 100
}

@test "after-call: a library a command left running put in the pause between two calls, with the old time of its archive, is reported" {
    marked_call toolu_0
    passed
    left_in_the_pause 202001010000
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
    [[ "${output}" == *"lib/native.dat"* ]]
}

@test "after-call: the same with a modification time ahead of now, and a call that left no mark between the pause and the look" {
    marked_call toolu_0
    passed
    left_in_the_pause 203512010000
    sleep 0.3
    an_idle_call
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
}

@test "after-call: a library a call that left no mark unpacked is left out, though a pause and a call that left no mark follow" {
    marked_call toolu_0
    passed
    unpacked 202001010000
    sleep 0.3
    an_idle_call
    marked_call toolu_1
    passed
}

@test "after-call: a call whose duration is not given is not recorded, so the files it put in the folder are told by the next look" {
    marked_call toolu_0
    passed
    before "echo unpacking" toolu_unpacking
    left_in_the_pause 202001010000
    event="$(jq -n --arg s s1 '{session_id: $s, tool_name: "Bash", tool_input: {command: "x"}, tool_response: {},
        tool_use_id: "toolu_unpacking", cwd: "/", hook_event_name: "PostToolUse"}')"
    run python3 "${AFTER}" <<< "${event}"
    passed
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
}

@test "after-call: the calls recorded are kept to the number the variable gives, the last ones" {
    local n
    for n in 1 2 3 4 5 6 7 8; do
        before "echo ${n}" "toolu_${n}"
        GUARD_CALLS_KEPT=5 GUARD_CALL_SLACK_S=0 after "toolu_${n}" 100
    done
    [ "$(wc -l < "${H}/state/s1.calls")" -le 5 ]
    [ "$(wc -l < "${H}/state/s1.calls")" -ge 1 ]
}

@test "after-call: a look keeps the calls it has seen, for the window of another session's look can reach back past its own" {
    an_idle_call
    [ -s "${H}/state/s1.calls" ]
    sleep 0.3
    marked_call toolu_1
    passed
    [ "$(wc -l < "${H}/state/s1.calls")" -eq 2 ]
    # the call that left a mark is told from the one that left none
    [ "$(sed -n 1p "${H}/state/s1.calls" | awk '{print $3}')" = u ]
    [ "$(sed -n 2p "${H}/state/s1.calls" | awk '{print $3}')" = m ]
}
