#!/usr/bin/env bats
# agent-hooks/claude-code/call_records.py + area_after.py — the check after a call that left a mark names a file that
# another session's call changed in the area, with a word that says so, and does not count a file that was gone when it
# came to be read as one that could not be read.
#
# Every session's calls are recorded when they have run, with the session's work folder (GUARD_WORK_FOLDER). A file that
# is named, whose change time is in no call of this session, falls in a call of another session, and lies in that
# session's work folder, which is the area's folder or lies in it, is named with the word `changed while another session
# working in this area ran a call`: nothing is left out for it. A session that works above the area's folder (the agents'
# root) writes anywhere in it, and its calls add nothing. The fixtures are in _internal/area-writes-after-call.bash.

load ../../_internal/helpers
load _internal/area-writes-after-call

setup() { after_call_setup; }

# marked_call [id] — a call of s1 that writes a file with no word into the area, and the check after it: what it says is
# in `output`.
marked_call() {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}" "${1:-toolu_1}"
    ran "${command}"
    GUARD_CALL_SLACK_S=0 after "${1:-toolu_1}" 100
}

# other_call <work folder> — a call of session s2, whose work folder is the one given, writes a library file that holds a
# word into the area's folder, and the check after it has run.
other_call() {
    before "echo building" toolu_other
    mkdir -p "${H}/org/team/lib"
    printf 'module: %s\n' "${SENTINEL}" > "${H}/org/team/lib/mod.py"
    SESSION=s2 GUARD_WORK_FOLDER="$1" GUARD_CALL_SLACK_S=0 after toolu_other 1000
    passed
}

@test "after-call: a file another session's call wrote in its work folder is reported, with the word that another session ran a call" {
    marked_call toolu_0
    passed
    other_call "${H}/org"
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py: 1 place hold a word of company.txt (changed while another session working in this area ran a call)"* ]]
    # neither the session nor its folder is named. The home's path is taken out first: the files are named by
    # their whole path, which holds six random characters of bats' own, and two of them may spell the session.
    [[ "${output//"${H}"/}" != *"s2"* ]]
}

@test "after-call: the same file, when the other session's work folder does not hold it, is reported without the word" {
    marked_call toolu_0
    passed
    other_call "${H}/out"
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
    [[ "${output}" != *"another session"* ]]
}

@test "after-call: a file another session's call wrote is reported without the word when that session works above the area's folder" {
    marked_call toolu_0
    passed
    other_call "${H}"
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
    [[ "${output}" != *"another session"* ]]
}

@test "after-call: a file a command this session left running wrote between two calls, away from every call of another, is reported without the word" {
    marked_call toolu_0
    passed
    before "echo building" toolu_other
    SESSION=s2 GUARD_WORK_FOLDER="${H}/org" GUARD_CALL_SLACK_S=0 after toolu_other 100
    passed
    sleep 0.5
    mkdir -p "${H}/org/team/lib"
    printf 'module: %s\n' "${SENTINEL}" > "${H}/org/team/lib/mod.py"
    sleep 0.3
    marked_call toolu_1
    reported
    [[ "${output}" == *"lib/mod.py"* ]]
    [[ "${output}" != *"another session"* ]]
}

@test "after-call: a file this session's own marked call wrote is reported without the word though another session's call ran at the same time" {
    marked_call toolu_0
    passed
    command="python3 build-to-org.py"
    before "${command}" toolu_1
    ran "${command}"
    # a call of another session that overlaps the call, in a work folder that holds the file. Each hook starts 0.6 s
    # after its call, and each call takes longer than the two starts together: the file's change time is in both
    # windows, which is what the test tells apart, however slow the machine
    SESSION=s2 GUARD_WORK_FOLDER="${H}/org" HOOK_START_DELAY_S=0.6 GUARD_CALL_SLACK_S=0 after toolu_other 3000
    HOOK_START_DELAY_S=0.6 GUARD_CALL_SLACK_S=0 after toolu_1 3000
    reported
    [[ "${output}" == *"org/team/settings.txt"* ]]
    [[ "${output}" != *"another session"* ]]
}

# stand_in_perl <file> — a `perl` on PATH that removes the file as the scan starts to read its list, and hands the call to the
# real one: a file that was there when the list was made and is gone when it comes to be read.
stand_in_perl() {
    mkdir -p "${H}/vanish"
    cat > "${H}/vanish/perl" <<'SH'
#!/bin/sh
case "$*" in
    *scan_files.pl*--stdin0*) rm -rf "${VANISH}" ;;
esac
exec "${REAL_PERL}" "$@"
SH
    chmod +x "${H}/vanish/perl"
}

@test "after-call: a file that is gone when the scan comes to read it is not told as one that could not be read" {
    marked_call toolu_0
    passed
    stand_in_perl
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}" toolu_1
    ran "${command}; mkdir -p ${H}/org/team/gone; printf 'x: %s\n' '${SENTINEL}' > ${H}/org/team/gone/a.txt"
    VANISH="${H}/org/team/gone" REAL_PERL="$(command -v perl)" PATH="${H}/vanish:${PATH}" GUARD_CALL_SLACK_S=0 \
        after toolu_1 100
    passed
}

# stand_in_bash — a `bash` on PATH that turns each file of ${VANISH} into a folder as the word-list scan starts, and
# hands the call to the real one: every file the scan was given is no file when it comes to look at one, and is still there.
stand_in_bash() {
    mkdir -p "${H}/vanish"
    cat > "${H}/vanish/bash" <<'SH'
#!/bin/sh
case "$1" in
    */anon-scan.sh) for file in ${VANISH}; do rm -f "${file}" && mkdir "${file}"; done ;;
esac
exec "${REAL_BASH}" "$@"
SH
    chmod +x "${H}/vanish/bash"
}

@test "after-call: a file that is no file when the scan comes to it is not told as one that could not be read" {
    marked_call toolu_0
    passed
    stand_in_bash
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}" toolu_1
    ran "${command}; printf 'x: %s\n' '${SENTINEL}' > ${H}/org/team/swapped.txt"
    VANISH="${H}/org/team/settings.txt ${H}/org/team/swapped.txt" REAL_BASH="$(command -v bash)" PATH="${H}/vanish:${PATH}" GUARD_CALL_SLACK_S=0 \
        after toolu_1 100
    passed
}

@test "after-call: a file that cannot be read is still told as one that could not be read" {
    marked_call toolu_0
    passed
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}" toolu_1
    ran "${command}; printf 'x: %s\n' '${SENTINEL}' > ${H}/org/team/locked.txt; chmod 000 ${H}/org/team/locked.txt"
    GUARD_CALL_SLACK_S=0 after toolu_1 100
    reported
    [[ "${output}" == *"locked.txt: could not be read"* ]]
}
