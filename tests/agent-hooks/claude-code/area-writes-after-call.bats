#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (the mark) + area_marks.py + area_after.py + handed.py (the
# entry after a call) — text the code of a command writes into an area's folders is held to that
# area's word list once the call has run, since no line the guard reads before the call holds it.
#
# A throwaway HOME holds a company area (`org/`, with its own word list), a work folder inside it,
# and a tool folder outside it with a script that builds a settings file from the agent's notes.
# The notes hold the made-up word, the script holds none. A client area (`org/clients/acme`) lies inside
# the company's folder, for the session that does not read inside it.

load ../../_internal/helpers
load _internal/area-writes-after-call

# The time a look is given when it has to hold the first batch of files (SCAN_BATCH_FILES, 100 files, in
# area_after.py) and then run out of time (`cut_off_after`). Measured at load 21 on 8 cores: a batch of 100 files took
# 1.0 s and the hook's start and walk 0.8 s, 1.8 s together. The limit is that 1.8 s times 2.2, rounded to the 4 s
# that is the hook's own default.
LOOK_LIMIT_S=4

setup() { after_call_setup; }

@test "after-call: a script that builds a file in the area's folder from notes with a word of its list is reported" {
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    reported
    [[ "${output}" == *"${H}/org/team/settings.txt"* ]]
    [[ "${output}" == *"company.txt"* ]]
    # the word itself is not printed, nor the file's text
    [[ "${output}" != *"${SENTINEL}"* ]]
    # the file stays where it is
    grep -q "${SENTINEL}" "${H}/org/team/settings.txt"
}

@test "after-call: a file of the platform's settings in the area's folder is not held to its list" {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    mkdir -p "${H}/platform/config/deck"
    printf 'company ~/org ~/platform/config/deck\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    command="python3 build.py ${H}/platform/config/deck/books.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    passed
    # The same script into the area's own folder is reported as before.
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}"
    ran "${command}"
    after
    reported
}

@test "after-call: a script that names the area's folder in its own code is reported the same way" {
    before "python3 build-to-org.py"
    passed
    ran "python3 build-to-org.py"
    after
    reported
    [[ "${output}" == *"settings.txt"* ]]
}

@test "after-call: code that writes where it does not say is read against the area that holds the work folder" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    export DEST="${H}/org/team/from-env.txt"
    before "python3 build-from-env.py"
    passed
    ran "python3 build-from-env.py"
    after
    reported
    [[ "${output}" == *"from-env.txt"* ]]
}

@test "after-call: a file with no word of the list is not reported" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    passed
}

@test "after-call: a file written outside every area is not looked at" {
    command="python3 build.py ${H}/out/settings.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    passed
    # code that writes where it does not say, from a work folder in no area, is not looked at either
    export GUARD_WORK_FOLDER="${H}/out"
    export DEST="${H}/out/from-env.txt"
    before "python3 build-from-env.py" toolu_2
    passed
    ran "python3 build-from-env.py"
    after toolu_2
    passed
}

@test "after-call: a call that runs no code leaves no mark, and the area's folders are not looked at after it" {
    printf 'settings %s\n' "${SENTINEL}" > "${H}/org/team/earlier.txt"
    before "cat notes-clean.txt; ls ${H}/org"
    passed
    [ ! -e "${H}/state/area-writes/marks" ] || [ -z "$(ls "${H}/state/area-writes/marks")" ]
    after
    passed
    # a script that only reads leaves none either
    before "python3 -c 'print(open(\"notes-clean.txt\").read())'" toolu_2
    passed
    [ -z "$(ls "${H}/state/area-writes/marks" 2>/dev/null)" ]
    after toolu_2
    passed
}

@test "after-call: a change of a file is reported once" {
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}"
    ran "${command}"
    after
    reported
    # the next call runs the same code again and changes nothing: the same file is not told twice
    before "${command}" toolu_2
    after toolu_2
    passed
    # the mark is taken by the call it was left for
    after
    passed
}

@test "after-call: a file the call did not change is not reported" {
    printf 'settings %s\n' "${SENTINEL}" > "${H}/org/team/earlier.txt"
    # a file's change time cannot be set back: the file is older than the call by the time it ends
    sleep 0.3
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after toolu_1 100
    passed
}

@test "after-call: a file the command names narrows the look to its folder and all below it, and not to the whole area" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    passed
    # the script's file is clean; a dirty file stands beside it, one in a folder below it, one elsewhere in the area
    ran "${command}; mkdir -p ${H}/org/team/sub ${H}/org/other
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/beside.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/other/elsewhere.txt"
    after
    reported
    [[ "${output}" == *"org/team/beside.txt"* ]]
    [[ "${output}" == *"org/team/sub/below.txt"* ]]
    [[ "${output}" != *"elsewhere.txt"* ]]
}

@test "after-call: a folder the command names is looked at in full" {
    mkdir -p "${H}/org/team/sub"
    before "python3 -c 'import pathlib; pathlib.Path(\"${H}/org/team/sub\").mkdir(exist_ok=True)'"
    passed
    ran "printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt"
    after
    reported
    [[ "${output}" == *"org/team/sub/below.txt"* ]]
}

@test "after-call: code that writes where it does not say narrows the look to the work folder" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    export DEST="${H}/org/team/from-env.txt"
    before "python3 build-from-env.py"
    passed
    ran "python3 build-from-env.py; mkdir -p ${H}/org/team/sub ${H}/org/other
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/other/elsewhere.txt"
    after
    reported
    [[ "${output}" == *"org/team/sub/below.txt"* ]]
    [[ "${output}" != *"elsewhere.txt"* ]]
}

@test "after-call: a look that runs out of time with nothing found is a note that says what was not looked at, not an error" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    GUARD_AREA_WALK_LIMIT_S=0 after
    noted
    [[ "${output}" == *"cut off"* ]]
    [[ "${output}" == *"company.txt"* ]]
    [[ "${output}" == *"Files looked at: 0; of the 0 files that changed there 0 were held"* ]]
    [[ "${output}" == *"the rest were not looked at"* ]]
    [[ "${output}" == *"Not looked at in full:\n  ${H}/org/team"* ]]
    [[ "${output}" == *"a note, not a finding"* ]]
    [[ "${output}" != *"${SENTINEL}"* ]]
    # with time enough the same call is clean
    before "${command}" toolu_2
    ran "${command}"
    after toolu_2
    passed
}

@test "after-call: a file in an area the session may not read, inside the area it works in, is not named" {
    with_client
    export GUARD_WORK_FOLDER="${H}/org"
    export DEST="${H}/org/team/from-env.txt"
    before "python3 build-from-env.py"
    passed
    # another hand writes into the client's folder during the call
    ran "python3 build-from-env.py; printf 'x %s\n' '${SENTINEL}' > ${H}/org/clients/acme/secret-plan.txt"
    after
    reported
    [[ "${output}" == *"org/team/from-env.txt"* ]]
    [[ "${output}" != *"secret-plan"* ]]
    [[ "${output}" != *"acme"* ]]
    [[ "${output}" != *"client.txt"* ]]
}

@test "after-call: the client's folder is not looked at, and a file named there is not told, when it is all that changed" {
    with_client
    export GUARD_WORK_FOLDER="${H}/org"
    export DEST="${H}/org/clients/acme/from-env.txt"
    before "python3 build-from-env.py"
    ran "python3 build-from-env.py"
    after
    passed
}

@test "after-call: a client's folder whose line is spelled in another case than the disk is not looked at either" {
    mkdir -p "${H}/org/clients/acme"
    printf 'client ~/org/Clients/ACME\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/client.txt"
    export GUARD_WORK_FOLDER="${H}/org"
    export DEST="${H}/org/clients/acme/from-env.txt"
    before "python3 build-from-env.py"
    passed
    ran "python3 build-from-env.py"
    after
    passed
}

@test "after-call: a file moved in with its old time, copied with it, or set back to it is reported" {
    printf 'prepared: %s\n' "${SENTINEL}" > "${TOOL}/prepared.txt"
    touch -t 202001010000 "${TOOL}/prepared.txt"
    cp -p "${TOOL}/prepared.txt" "${TOOL}/prepared2.txt"
    for script in move copy2 utime; do
        before "python3 ${script}.py" "toolu_${script}"
        passed
        ran "python3 ${script}.py"
        after "toolu_${script}"
        reported
    done
}

@test "after-call: what the background wrote after a marked call is seen by the next one, though the files left for the operator were judged in between" {
    # files are left for the operator, so the check after every call reads when it began
    printf '%s\n' 'file:~/out/* company' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    after
    passed
    # a command of that call left running writes a word beside its file, and an Edit of another file follows
    printf 'late %s\n' "${SENTINEL}" > "${H}/org/team/late.txt"
    # the Edit is a call that left no mark, and a file whose change time is in such a call is left out. Its window
    # is its duration (100 ms) and, with the default slack, 0.25 s more: wider than this sleep, so whether the file
    # fell in it was told by how soon the hook came to record the call. With no slack the window is shorter than
    # the sleep by 0.2 s on a machine of any speed.
    sleep 0.3
    GUARD_CALL_SLACK_S=0 tool_after Edit "${TOOL}/notes-clean.txt"
    passed
    sleep 0.3
    before "${command}" toolu_2
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after toolu_2 100
    reported
    [[ "${output}" == *"org/team/late.txt"* ]]
}

@test "after-call: a module run by its name, and a file handed on by xargs or find, are code that writes where it does not say" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    for command in "python3 -m buildmod" "echo build-to-org.py | xargs python3" \
                   "find . -name build-to-org.py -exec python3 {} +"; do
        rm -f "${H}/org/team/settings.txt"
        before "${command}"
        passed
        ran "${command}"
        after
        reported
        [[ "${output}" == *"org/team/settings.txt"* ]]
    done
}

@test "after-call: a path made of a shell variable is a destination the line does not say" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    command="D=${H}/org/team; python3 build.py \$D/v.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    reported
    [[ "${output}" == *"org/team/v.txt"* ]]
}

@test "after-call: code that writes through a module of the folder, or through a file descriptor, is code that writes where it does not say" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    export DEST="${H}/org/team/oslevel.txt"
    for command in "python3 usehelper.py" "python3 usesaver.py" "python3 oslevel.py"; do
        before "${command}"
        passed
        ran "${command}"
        after
        reported
    done
}

@test "after-call: code that uses the standard library alone and names where it writes is looked at there only" {
    export GUARD_WORK_FOLDER="${H}/org"
    before "python3 build-to-org.py"
    passed
    mkdir -p "${H}/org/other"
    ran "python3 build-to-org.py; printf 'x %s\n' '${SENTINEL}' > ${H}/org/other/elsewhere.txt"
    after
    reported
    [[ "${output}" == *"org/team/settings.txt"* ]]
    [[ "${output}" != *"elsewhere.txt"* ]]
}

@test "after-call: code that writes below the folder of the file it is handed is looked at there" {
    command="python3 build-sub.py ${H}/org/team/settings.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    reported
    [[ "${output}" == *"org/team/sub/page.txt"* ]]
}

@test "after-call: a copy of a file with a word of the list into the area is reported, and only the folder it names is looked at" {
    mkdir -p "${H}/org/team/sub"
    for command in "cat notes-dirty.txt > ${H}/org/team/s.txt" "cp notes-dirty.txt ${H}/org/team/s.txt" \
                   "cat notes-dirty.txt | tee ${H}/org/team/s.txt"; do
        rm -f "${H}/org/team/s.txt"
        before "${command}"
        passed
        ran "${command}; printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt"
        after
        reported
        [[ "${output}" == *"org/team/s.txt"* ]]
        [[ "${output}" != *"below.txt"* ]]
        rm -f "${H}/org/team/sub/below.txt"
    done
}

@test "after-call: the notice says that files changed during the call, and does not say that its code wrote them" {
    before "python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    ran "python3 build.py ${H}/org/team/settings.txt notes-dirty.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/by-another-hand.txt"
    after
    reported
    [[ "${output}" == *"during this call files changed in"* ]]
    [[ "${output}" == *"another hand"* ]]
    [[ "${output}" == *"by-another-hand.txt"* ]]
    [[ "${output}" != *"code this call ran wrote"* ]]
}

# many_files <folder> <count> — set `command` to code that writes that many small clean files into the folder.
many_files() {
    cat > "${TOOL}/gen.py" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
for n in range(int(sys.argv[2])):
    if n % 200 == 0:
        folder = root / f"d{n // 200}"
        folder.mkdir(parents=True, exist_ok=True)
    (folder / f"f{n}.txt").write_text("a clean line of text\n" * 20)
PY
    mkdir -p "$1"
    command="python3 gen.py $1 $2"
}
# many_beside <file> <count> — set `command` to code that writes that many small clean files beside <file>, and the
# notes with a word of the list into <file> itself, as the last thing it does.
many_beside() {
    cat > "${TOOL}/gen-beside.py" <<'PY'
import sys
from pathlib import Path

target = Path(sys.argv[1])
for n in range(int(sys.argv[2])):
    (target.parent / f"extra{n}.txt").write_text("a clean line of text\n" * 20)
target.write_text(Path("notes-dirty.txt").read_text())
PY
    mkdir -p "$(dirname "$1")"
    command="python3 gen-beside.py $1 $2"
}

# now_ms — the time in milliseconds.
now_ms() { python3 -c 'import time; print(int(time.time() * 1000))'; }

@test "after-call: a call that writes thousands of files is held to a time limit, and told how many were looked at" {
    many_files "${H}/org/team/gen" 2000
    before "${command}"
    ran "${command}"
    local start end
    start="$(now_ms)"
    GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after toolu_1 3000
    end="$(now_ms)"
    noted
    # the second scan never ends by itself: the limit ends it, and it and the hook's start come to under twice that
    [ "$((end - start))" -lt "$((LOOK_LIMIT_S * 2000))" ]
    [[ "${output}" =~ of\ the\ 2000\ files\ that\ changed\ there\ ([0-9]+)\ were\ held ]]
    [ "${BASH_REMATCH[1]}" -gt 0 ] && [ "${BASH_REMATCH[1]}" -lt 2000 ]
    [[ "${output}" == *"the rest were not looked at"* ]]
    [[ "${output}" == *"Files looked at: 2000;"* ]]
    [[ "${output}" == *"Not looked at in full:\n  ${H}/org/team/gen/d"* ]]
    [[ "${output}" != *"${SENTINEL}"* ]]
}

@test "after-call: a look that is cut off at a place is told once to a session, and a word found there every time" {
    local command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    for id in toolu_1 toolu_2 toolu_3; do
        before "${command}" "${id}"
        ran "${command}"
        GUARD_AREA_WALK_LIMIT_S=0 after "${id}"
        if [ "${id}" = toolu_1 ]; then
            noted
            [[ "${output}" == *"cut off"* ]]
        else
            passed
        fi
    done
    # a cut-off look at another place, and one in another session, are told again
    before "python3 build.py ${H}/org/team/other/settings.txt notes-clean.txt" toolu_4
    mkdir -p "${H}/org/team/other"
    ran "python3 build.py ${H}/org/team/other/settings.txt notes-clean.txt"
    GUARD_AREA_WALK_LIMIT_S=0 after toolu_4
    noted
    [[ "${output}" == *"cut off"* ]]
    SESSION=s2 before "${command}" toolu_5
    ran "${command}"
    SESSION=s2 GUARD_AREA_WALK_LIMIT_S=0 after toolu_5
    noted
    [[ "${output}" == *"cut off"* ]]
    # a word found in a look that is not cut off is told, with no cut-off in it, whatever was told before
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}" toolu_6
    ran "${command}"
    after toolu_6
    reported
    [[ "${output}" == *"settings.txt"* ]]
    [[ "${output}" != *"cut off"* ]]
}

@test "after-call: the file a command names is held to the list first, though the code wrote hundreds of clean files beside it" {
    many_beside "${H}/org/team/gen/settings.txt" 600
    before "${command}"
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after
    # a word was found, so the call is held to it, cut off or not
    reported
    [[ "${output}" != *"additionalContext"* ]]
    [[ "${output}" == *"gen/settings.txt"* ]]
    [[ "${output}" == *"the rest were not looked at"* ]]
    [[ "${output}" != *"${SENTINEL}"* ]]
}

@test "after-call: a scan that is cut off is told at each call of a session in the same place, with its numbers" {
    many_files "${H}/org/team/gen" 600
    for id in toolu_1 toolu_2; do
        before "${command}" "${id}"
        ran "${command}"
        GUARD_AREA_CHECK_LIMIT_S=1 cut_off_after "${id}"
        noted
        [[ "${output}" =~ of\ the\ ([0-9]+)\ files\ that\ changed\ there\ ([0-9]+)\ were\ held ]]
        [ "${BASH_REMATCH[2]}" -lt "${BASH_REMATCH[1]}" ]
        [[ "${output}" == *"the rest were not looked at"* ]]
    done
}

@test "after-call: a file a scan did not reach is looked at by the session's next marked call in the area" {
    many_files "${H}/org/team/gen" 600
    before "${command}" toolu_1
    # the oldest file of the call, which the newest-first scan reaches last
    ran "printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/gen/left-behind.txt; ${command}"
    GUARD_AREA_CHECK_LIMIT_S=1 cut_off_after toolu_1
    noted
    [[ "${output}" == *"the rest were not looked at"* ]]
    [[ "${output}" != *"left-behind.txt"* ]]
    # the next call writes one file, and has time to look at all that was left
    command="python3 gen.py ${H}/org/team/gen 1"
    before "${command}" toolu_2
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S=120 after toolu_2
    reported
    [[ "${output}" == *"gen/left-behind.txt"* ]]
    [[ "${output}" != *"the rest were not looked at"* ]]
    # and it is judged once: a third call does not tell it again
    before "${command}" toolu_3
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S=120 after toolu_3
    passed
}

@test "after-call: the files an earlier look left are held quietly, and time running out before them is not told" {
    many_files "${H}/org/team/gen" 600
    before "${command}" toolu_1
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S=1 cut_off_after toolu_1
    noted
    [[ "${output}" == *"the rest were not looked at"* ]]
    # a later call writes one clean file, held first in a batch with those left; the time left does not reach
    # all that was left
    sleep 1
    command="python3 gen.py ${H}/org/team/gen 1"
    before "${command}" toolu_2
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after toolu_2 300
    passed
    [ -e "${H}/slow/stalled" ]
}

@test "after-call: a file a scan did not reach that changes later is still looked at by a call that walks elsewhere" {
    many_files "${H}/org/team/gen" 600
    before "${command}" toolu_1
    # the oldest file of the call, which the newest-first scan reaches last
    ran "printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/gen/left-behind.txt; ${command}"
    GUARD_AREA_CHECK_LIMIT_S=1 cut_off_after toolu_1
    noted
    [[ "${output}" != *"left-behind.txt"* ]]
    # another hand moves its change time, and the next call writes into another folder of the area
    chmod 600 "${H}/org/team/gen/left-behind.txt"
    sleep 1
    many_files "${H}/org/team/other" 1
    before "${command}" toolu_2
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S=120 after toolu_2 300
    reported
    [[ "${output}" == *"gen/left-behind.txt"* ]]
}

# A script that speaks of the home folder and hands a method on, so the guard reads all of its code, with
# a sentence that names a path piece in a folder of the area.
tells() {
    cat > "${TOOL}/tell.py" <<PY
import os


class Stick:
    def bound(self):
        return 0


order = sorted([Stick()], key=Stick.bound)
home = os.path.expanduser("~")
$1
PY
    mkdir -p "${H}/org/team"
}

@test "after-call: a path inside a sentence Python code prints is no place it writes, though all of its code is read" {
    for line in 'print(f"no ledger under {home}: see org/team/ledger.toml.example")' \
                'import sys; print("see org/team/ledger.toml.example", file=sys.stderr)' \
                'import sys; sys.stderr.write("see org/team/ledger.toml.example\\n")' \
                'import sys; sys.exit("see org/team/ledger.toml.example")'; do
        tells "${line}"
        before "python3 tell.py"
        passed
        unmarked toolu_1
    done
}

@test "after-call: the same sentence kept, handed to a call, or printed beside a use of it still marks the folder" {
    local n=0
    for line in 'message = "see org/team/ledger.toml.example"' \
                'print(os.path.join(home, "see org/team/ledger.toml.example"))' \
                'print("see org/team/ledger.toml.example"); target = "org/team/ledger.toml.example"' \
                'with open("notes.txt", "w") as f: print("see org/team/ledger.toml.example", file=f)'; do
        n=$((n + 1))
        tells "${line}"
        before "python3 tell.py" "toolu_${n}"
        passed
        marked "toolu_${n}"
    done
}

@test "after-call: a redirection to a file mktemp made does not have the folder the command stands in walked" {
    cat > "${TOOL}/checks.sh" <<'SH'
# read what the checks say, for each file
checks_err="$(mktemp)"
while read -r line; do echo "${line} ${checks_err}"; done < /dev/null
trap 'rm -f "${checks_err}"' EXIT
verdict="$(ls 2>"${checks_err}" | cat)"
SH
    local n=0
    for command in 'E="$(mktemp)"; ls 2>"$E"' 'E=$(mktemp); ls > "${E}"' 'D="$(mktemp -d)"; ls > "$D/list"' \
                   'E="$(mktemp -t x)"; ls > "$E"' 'D="$(mktemp -dt x)"; ls > "$D/list"' \
                   'E="$(mktemp --tmpdir x.XXXXXX)"; ls > "$E"' 'E="$(mktemp --tmpdir=/tmp x.XXXXXX)"; ls > "$E"' \
                   'D="$(mktemp -dp /tmp x.XXXXXX)"; ls > "$D/list"' 'E="$(mktemp -p /tmp)"; ls > "$E"' \
                   'E="$(mktemp 2>/dev/null)"; ls > "$E"' "bash ${TOOL}/checks.sh"; do
        n=$((n + 1))
        CWD="${H}/org/team" before "${command}" "toolu_${n}"
        passed
        unmarked "toolu_${n}"
    done
}

@test "after-call: a redirection to a variable the guard cannot read still has the folder the command stands in walked" {
    local n=0
    for command in 'ls 2>"$E"' 'E="$(date +%s)"; ls > "$E"' 'E="$(mktemp)"; E="$(date +%s)"; ls > "$E"' \
                   'TMPDIR=.; E="$(mktemp)"; ls > "$E"' 'E="$(mktemp ./XXXXXX)"; ls > "$E"' \
                   'E="$(mktemp)"; read -r E < names; ls > "$E"' 'E="$(mktemp)"; while IFS= read -r E; do ls > "$E"; done < names' \
                   'E="$(mktemp)"; for E in a b; do ls > "$E"; done' 'E="$(mktemp)"; E+=.log; ls > "$E"' \
                   'D="$(mktemp -d)"; f="$D/x"; read f < names; ls > "$f"'; do
        n=$((n + 1))
        CWD="${H}/org/team" before "${command}" "toolu_${n}"
        passed
        marked "toolu_${n}"
    done
}

# A script that takes its words in a loop with `shift`, so the guard cannot read what it does with them,
# and writes only a file mktemp made (a tool that lands a pull request by its number).
takes_a_number() {
    cat > "${TOOL}/land.sh" <<'SH'
pr=""; how=""
while [ $# -gt 0 ]; do
    case "$1" in
        [0-9]*) pr="$1" ;;
        *) how="$1" ;;
    esac
    shift
done
checks_err="$(mktemp)"
trap 'rm -f "${checks_err}"' EXIT
verdict="$(ls "${pr}" 2>"${checks_err}" | cat)"
SH
}

@test "after-call: a number and an option handed to a script the guard cannot follow are no files it writes where the command stands" {
    takes_a_number
    CWD="${H}/org/team" before "bash ${TOOL}/land.sh 12 --squash"
    passed
    unmarked toolu_1
}

@test "after-call: a word that holds a slash, or names something there, handed to such a script still has its folder walked" {
    takes_a_number
    mkdir -p "${H}/org/team/out"
    touch "${H}/org/team/kept"
    local n=0
    for word in out/report.txt kept "--out=out/report.txt"; do
        n=$((n + 1))
        CWD="${H}/org/team" before "bash ${TOOL}/land.sh ${word}" "toolu_${n}"
        passed
        marked "toolu_${n}"
    done
}

@test "after-call: what mktemp makes in the area, from a template with no slash or a folder named to it, is looked at" {
    local n=0
    for command in 'T=$(mktemp x.XXXXXX); cat '"${TOOL}"'/notes-dirty.txt > "$T"' \
                   'T="$(mktemp -q x.XXXXXX)"; cat '"${TOOL}"'/notes-dirty.txt > "$T"' \
                   'D="$(mktemp -d x.XXXXXX)"; cp '"${TOOL}"'/notes-dirty.txt "$D/notes.txt"' \
                   'D="$(mktemp -d x.XXXXXX)"; cd "$D" && cat '"${TOOL}"'/notes-dirty.txt > notes.txt' \
                   'D="$(mktemp -d -p '"${H}"'/org/team)"; cp '"${TOOL}"'/notes-dirty.txt "$D/notes.txt"' \
                   'D="$(mktemp -d '"${H}"'/org/team/y.XXXXXX)"; cp '"${TOOL}"'/notes-dirty.txt "$D/notes.txt"'; do
        n=$((n + 1))
        CWD="${H}/org/team" before "${command}" "toolu_${n}"
        passed
        marked "toolu_${n}"
        (cd "${H}/org/team" && eval "${command}")
        after "toolu_${n}"
        reported || { echo "not reported: ${command}: ${output}"; return 1; }
        [[ "${output}" == *"${H}/org/team/"* ]]
    done
}

# media_files <folder> <binary mebibytes> <text mebibytes> [form] [inside] — set `command` to code that writes
# into the folder a text file with a word of the list (the notes, `notes.txt`, written first, and left out
# when `inside` is 1), a text file of the given size that holds none (`log.txt`, left out when 0) and then a
# binary file of the given size, in this form:
#   `video`   an MP4 header, then random bytes: a form whose text cannot be read (`clip.mp4`)
#   `raw`     random bytes with no known header (`clip.dat`)
#   `tar`     a tar archive of one random file (`clip.tar.part`)
#   `sqlite`  a database of one random blob (`clip.db`)
#   `npy_num` a NumPy array of 8-byte floats, whose bytes are numbers (`clip.npy.part`)
#   `npy_str` a NumPy array of one byte string, which keeps its text as it is (`clip.npy.part`)
#   `hdf5`    the signature of an HDF5 file and random bytes (`clip.h5`)
# The scan passes a file named `*.tar` or `*.npy` by its name without reading it, so those two are named
# otherwise: it is the form that is tried here. With `inside` 1 the notes are put inside the archive, the
# database, the array of strings or the HDF5 file, as a file, a row or the end of the bytes. Random bytes do
# not shrink: the scan of them is as slow as it gets, and a file of zeros would be read in a fraction of the
# time. The folder is under the test's own folder, which bats removes.
media_files() {
    cat > "${TOOL}/media.py" <<'PY'
import io
import os
import sqlite3
import struct
import sys
import tarfile
from pathlib import Path


def npy(path, descr, shape, data):
    header = f"{{'descr': '{descr}', 'fortran_order': False, 'shape': {shape}, }}".encode()
    header += b" " * (-(10 + len(header) + 1) % 64) + b"\n"
    path.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header + data)


root = Path(sys.argv[1])
size, text_size, form, inside = int(sys.argv[2]) << 20, int(sys.argv[3]), sys.argv[4], sys.argv[5] == "1"
root.mkdir(parents=True, exist_ok=True)
notes = Path("notes-dirty.txt").read_text()
if not inside:
    (root / "notes.txt").write_text(notes)
if text_size:
    (root / "log.txt").write_text("a clean line of text\n" * (text_size * 52429))
if form == "video":
    (root / "clip.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + os.urandom(size))
elif form == "raw":
    (root / "clip.dat").write_bytes(os.urandom(size))
elif form == "tar":
    with tarfile.open(root / "clip.tar.part", "w") as archive:
        for name, data in (("clip.bin", os.urandom(size)), *((("notes.txt", notes.encode()),) if inside else ())):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
elif form == "npy_num":
    npy(root / "clip.npy.part", "<f8", f"({size // 8},)", os.urandom(size))
elif form == "npy_str":
    data = os.urandom(size) + (notes.encode() if inside else b"")
    npy(root / "clip.npy.part", f"|S{len(data)}", "(1,)", data)
elif form == "hdf5":
    (root / "clip.h5").write_bytes(b"\x89HDF\r\n\x1a\n" + os.urandom(size) + (notes.encode() if inside else b""))
elif form == "sqlite":
    base = sqlite3.connect(root / "clip.db")
    base.execute("create table t (v)")
    base.execute("insert into t values (?)", (os.urandom(size),))
    if inside:
        base.execute("insert into t values (?)", (notes,))
    base.commit()
    base.close()
PY
    command="python3 media.py $1 $2 $3 ${4:-video} ${5:-0}"
}

@test "after-call: a binary file of a form whose text cannot be read, 8 MiB or more, is left out, so the text file the same call wrote is held to the list in time and the look is not cut off" {
    local n=0 form delay_s=1.2
    for form in video npy_num; do
        n=$((n + 1))
        media_files "${H}/org/team/${form}" 48 0 "${form}"
        before "${command}" "toolu_${n}"
        ran "${command}"
        # a clip held to the list would be a second scan, and the look would be cut off; the first scan, of the
        # text file, is held back for the first form, as a loaded machine does, and has the time to end
        FIRST_SCAN_DELAY_S="${delay_s}" GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after "toolu_${n}"
        delay_s=0
        reported || { echo "not reported: ${form}: ${output}"; return 1; }
        [[ "${output}" == *"${H}/org/team/${form}/notes.txt"* ]]
        [[ "${output}" != *"clip."* ]]
        [[ "${output}" != *"cut off"* ]]
        [[ "${output}" != *"${SENTINEL}"* ]]
    done
}

@test "after-call: a call that writes such a file and nothing else holding a word passes without a note that the look was cut off" {
    media_files "${H}/org/team/media" 48 0
    command="${command} && printf 'notes: nothing to hide\n' > ${H}/org/team/media/notes.txt"
    before "${command}"
    ran "${command}"
    GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after
    passed
}

@test "after-call: a large file of text is still held to the list, and so is a small binary file with a run of text in it" {
    media_files "${H}/org/team/media" 0 8
    # a text file that starts with the letters of a header (`ID3`, `BZh`) is not of that form
    command="${command} && rm ${H}/org/team/media/notes.txt && cat ${TOOL}/notes-dirty.txt >> ${H}/org/team/media/log.txt"
    command="${command} && { printf 'ID3\\n'; cat ${H}/org/team/media/log.txt; } > ${H}/org/team/media/tagged.txt && rm ${H}/org/team/media/log.txt"
    before "${command}"
    ran "${command}"
    # 8 MiB of text takes the scan some three seconds: the limit is set well above it
    GUARD_AREA_CHECK_LIMIT_S=60 after
    reported
    [[ "${output}" == *"${H}/org/team/media/tagged.txt"* ]]
    # a binary file below the limit is read by the runs of text in it, as before
    media_files "${H}/org/team/small" 0 0
    command="${command} && rm ${H}/org/team/small/notes.txt && { head -c 1048576 /dev/urandom; printf '\\0'; cat ${TOOL}/notes-dirty.txt; } > ${H}/org/team/small/clip.mp4"
    before "${command}" toolu_2
    ran "${command}"
    after toolu_2
    reported
    [[ "${output}" == *"${H}/org/team/small/clip.mp4"* ]]
}

@test "after-call: a tar archive, a database, an array of strings and an HDF5 file of 8 MiB or more, which keep their text as it is, are held to the list" {
    local n=0 form
    for form in tar sqlite npy_str hdf5; do
        n=$((n + 1))
        media_files "${H}/org/team/${form}" 9 0 "${form}" 1
        before "${command}" "toolu_${n}"
        ran "${command}"
        after "toolu_${n}"
        reported || { echo "not reported: ${form}: ${output}"; return 1; }
        [[ "${output}" == *"${H}/org/team/${form}/clip."* ]]
        [[ "${output}" != *"${SENTINEL}"* ]]
    done
}

# held_after_the_text <form>... — a call writes a large binary file of each form (one form at a time) and a text file
# that holds a word: the text is held to the list, and the file a scan of its own does not finish for is told as not
# looked at. The look is given LOOK_LIMIT_S for the scan of the text, and waits all of it for the second scan.
held_after_the_text() {
    local n=0 form
    for form in "$@"; do
        n=$((n + 1))
        media_files "${H}/org/team/${form}" 9 0 "${form}" 0
        before "${command}" "toolu_${n}"
        ran "${command}"
        GUARD_AREA_CHECK_LIMIT_S="${LOOK_LIMIT_S}" cut_off_after "toolu_${n}"
        reported || { echo "not reported: ${form}: ${output}"; return 1; }
        [[ "${output}" == *"${H}/org/team/${form}/notes.txt"* ]]
        # the file written last, which a scan takes first, is held after the text in a scan of its own, which does
        # not finish here: it is told as not looked at
        [[ "${output}" == *"cut off"* ]]
        [[ "${output}" =~ of\ the\ 2\ files\ that\ changed\ there\ 1\ were\ held ]]
    done
}

@test "after-call: a large archive or file of raw bytes of no known form is held to the list after the text files of the same call, which are looked at first" {
    held_after_the_text tar raw
}

@test "after-call: a large HDF5 file or array of strings of no known form is held to the list after the text files of the same call, which are looked at first" {
    held_after_the_text hdf5 npy_str
}
