#!/usr/bin/env bats
# agent-hooks/claude-code/call_changes.py + area_after.py — the check after a call that left a mark holds to the area's word
# list the files that call changed, and not the ones an earlier call left in the same folder.
#
# A library unpacked into the area's folder by a call that left no mark (a wheel, a bottle) keeps the modification time of its
# archive, old or ahead of now, and the change time of the call that unpacked it. The next call that writes another file looks
# back to the end of the last call the check looked after, to see what a command left running wrote after it, and that window
# holds the unpacking. The fixtures are in _internal/area-writes-after-call.bash.

load ../../_internal/helpers
load _internal/area-writes-after-call

setup() { after_call_setup; }

# unpacked <time> — a call that left no mark has unpacked a library into the area's folder: a module and a native
# library that holds a run of text, both with the modification time `touch -t` takes.
unpacked() {
    mkdir -p "${H}/org/team/lib"
    printf 'module: %s\n' "${SENTINEL}" > "${H}/org/team/lib/mod.py"
    printf 'MZ\0\1 %s \0\2\n' "${SENTINEL}" > "${H}/org/team/lib/native.so"
    touch -t "$1" "${H}/org/team/lib/mod.py" "${H}/org/team/lib/native.so"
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
    GUARD_CALL_SLACK_S=0 after toolu_1 100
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
    [[ "${output}" != *"lib/native.so"* ]]
}
