#!/usr/bin/env bats
# _common/cdpath: where a `cd` to a bare name goes under CDPATH, and what the guard judges there.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats and its sibling files.

load ../../_internal/helpers
load _internal/area-guard

# read_as <here> <line> <target> — the folder the line's `cd <target>` is read to go to.
read_as() {
    python3 -B - "${GUARD_ROOT}/_common" "$@" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
import cdpath
here, line, target = sys.argv[2:]
moved = cdpath.moved(target, here, line)
print(os.path.realpath(moved if moved and moved != cdpath.UNREAD else os.path.join(here, target)))
PY
}

@test "cdpath: the folder a cd is read to go to is the one bash goes to" {
    local root="${BATS_TEST_TMPDIR}/walk" case line target want wrong=0
    mkdir -p "${root}"/{here/clients,here/only-here,a/clients,b/clients,b/only-b,home/org/clients,b/quoted\ name}
    unset CDPATH
    for case in 'CDPATH=R/a; cd clients|clients' 'export CDPATH=R/a; cd clients|clients' 'CDPATH=R/a cd clients|clients' \
        'CDPATH=R/a:R/b; cd only-b|only-b' 'CDPATH=R/a:R/b; cd clients|clients' 'CDPATH=R/a; cd only-here|only-here' \
        'CDPATH=R/a; cd ./clients|./clients' 'CDPATH=:R/a; cd clients|clients' 'CDPATH=.:R/a; cd clients|clients' \
        'CDPATH=R/a; pushd clients|clients' 'CDPATH=~/org; cd clients|clients' 'CDPATH="~/org"; cd clients|clients' \
        'CDPATH=$HOME/org; cd clients|clients' 'D=R/a; CDPATH=$D; cd clients|clients' 'CDPATH=R/a && cd clients|clients' \
        'export FOO=1 CDPATH=R/a; cd clients|clients' 'CDPATH=R/a FOO=1; cd clients|clients' \
        'CDPATH=R/a true; cd clients|clients' 'CDPATH=R/a; unset CDPATH; cd clients|clients' \
        '(CDPATH=R/a); cd clients|clients' 'cd clients; CDPATH=R/a|clients' 'CDPATH=R/a; cd -P clients|clients' \
        'echo "CDPATH=R/a"; cd clients|clients' "CDPATH=R/b; cd 'quoted name'|quoted name" \
        'CDPATH=R/a; CDPATH=R/b; cd clients|clients'; do
        line="${case%|*}" target="${case##*|}"
        line="${line//R\//${root}/}"
        want="$(cd "${root}/here" && HOME="${root}/home" bash -c "{ ${line}; } >/dev/null 2>&1; pwd -P")"
        got="$(HOME="${root}/home" read_as "${root}/here" "${line}" "${target}")"
        [ "${got}" = "${want}" ] || { echo "${line}: bash ${want#"${root}"/}, read ${got#"${root}"/}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# child_read_as <here> <line> <code> — the folder the `cd clients` of `code`, which `line` runs, is read to go to.
child_read_as() {
    python3 -B - "${GUARD_ROOT}/_common" "$@" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
import cdpath
here, line, code = sys.argv[2:]
cdpath.judging(line)
moved = cdpath.moved("clients", here, code)
print(os.path.realpath(moved if moved and moved != cdpath.UNREAD else os.path.join(here, "clients")))
PY
}

# A child shell has the CDPATH that is exported or set for it; the line's own shell has every one.
@test "cdpath: the folder the cd of the code a command runs is read to go to is where its shell goes" {
    local root="${BATS_TEST_TMPDIR}/child" line want got wrong=0
    mkdir -p "${root}"/{here/clients,a/clients}
    unset CDPATH
    local code='cd clients; pwd -P > "$OUT"'
    for line in "CDPATH=R/a; bash -c '@'" "CDPATH=R/a; sh -c '@'" "CDPATH=R/a && bash -c '@'" \
        "export CDPATH=R/a; bash -c '@'" "export CDPATH=R/a; sh -c '@'" "declare -x CDPATH=R/a; bash -c '@'" \
        "CDPATH=R/a; export CDPATH; bash -c '@'" "set -a; CDPATH=R/a; bash -c '@'" "CDPATH=R/a bash -c '@'" \
        "env CDPATH=R/a bash -c '@'" "CDPATH=R/a env bash -c '@'" "export CDPATH=R/a; unset CDPATH; bash -c '@'" \
        "CDPATH=R/a bash -c true; bash -c '@'" "declare CDPATH=R/a; bash -c '@'" \
        'CDPATH=R/a; x="$(@)"' "CDPATH=R/a; eval '@'"; do
        line="${line//R\//${root}/}"
        line="${line/@/${code}}"
        rm -f "${root}/out"
        (cd "${root}/here" && OUT="${root}/out" bash -c "{ ${line}; } >/dev/null 2>&1")
        want="$(cat "${root}/out")"
        got="$(child_read_as "${root}/here" "${line}" "${code}")"
        [ "${got}" = "${want}" ] || { echo "${line}: bash ${want#"${root}"/}, read ${got#"${root}"/}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# The session has read inside the client, and stands beside the public repository: a push it makes from
# there goes outside. Where CDPATH may take the `cd` into the client's repository, it may as well not (an
# export taken back, a shell that gets none of it), so the push is held in every spelling.
@test "cdpath: a push from a folder CDPATH may or may not lead to is held" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    mkdir -p "${CASE_REPO}/public-tool"
    local beside="${PERSONAL%/*}" call wrong=0
    for call in "CDPATH=${CASE_REPO}; bash -c 'cd public-tool && git push'" \
        "CDPATH=${CASE_REPO}; sh -c 'cd public-tool && git push'" \
        "CDPATH=.:${CASE_REPO}; cd public-tool && git push" "(export CDPATH=${CASE_REPO}); cd public-tool && git push" \
        "export CDPATH=${CASE_REPO}; cd ./public-tool && git push" "cd public-tool && git push; CDPATH=${CASE_REPO}" \
        "CDPATH=${CASE_REPO}; cd public-tool && git push" \
        "export CDPATH=${CASE_REPO}; bash -c 'cd public-tool && git push'" \
        "CDPATH=${CASE_REPO} bash -c 'cd public-tool && git push'" \
        "env CDPATH=${CASE_REPO} sh -c 'cd public-tool && git push'" \
        "CDPATH=${CASE_REPO}; export CDPATH; bash -c 'cd public-tool && git push'" \
        "set -a; CDPATH=${CASE_REPO}; bash -c 'cd public-tool && git push'" \
        "export CDPATH=${CASE_REPO}; export -n CDPATH; bash -c 'cd public-tool && git push'" \
        "export CDPATH=${CASE_REPO}; declare +x CDPATH; bash -c 'cd public-tool && git push'" \
        "set -a; set +a; CDPATH=${CASE_REPO}; bash -c 'cd public-tool && git push'" \
        "CDPATH=${CASE_REPO} true; bash -c 'cd public-tool && git push'" \
        $'CDPATH='"${CASE_REPO}"$'; bash <<\'EOF\'\ncd public-tool && git push\nEOF'; do
        bash_in "${beside}" "${call}"; denied || { echo "passed: ${call}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# marked_client <command> — whether a session that ran the command from the home folder carries the client's mark.
marked_client() {
    rm -rf "${AREA_GUARD_STATE}"
    bash_in "${H}" "$1"
    jq -e '.areas | index("client")' "${AREA_GUARD_STATE}/s1.json" > /dev/null 2>&1
}

@test "cdpath: what is read after a cd CDPATH takes into an area marks the session" {
    local call wrong=0
    for call in 'export CDPATH=~/org; cd clients && grep -r x .' \
        'CDPATH=~/org/clients; cd acme && cat received/memo.md' \
        'CDPATH=~/org/clients cd acme && cat received/memo.md' \
        'export CDPATH=~/org/clients; pushd acme && cat received/memo.md' \
        'export CDPATH=~/org/clients; bash -c "cd acme && cat received/memo.md"' \
        'export CDPATH=~/org/clients; (cd acme && cat received/memo.md)' \
        'CDPATH=~/nowhere:~/org/clients; cd acme && cat received/memo.md'; do
        marked_client "${call}" || { echo "not marked by: ${call}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "cdpath: a cd CDPATH has no say in is read as before" {
    local call wrong=0
    for call in 'cd acme && cat received/memo.md' \
        'CDPATH=~/nowhere; cd acme && cat received/memo.md' \
        'CDPATH=~/org/clients; cd ./acme && cat received/memo.md' \
        'CDPATH=~/org/clients true; cd acme && cat received/memo.md' \
        'CDPATH=~/org/clients; unset CDPATH; cd acme && cat received/memo.md' \
        'echo "CDPATH=~/org/clients"; cd acme && cat received/memo.md'; do
        if marked_client "${call}"; then echo "marked by: ${call}"; wrong=1; fi
    done
    # The folder the line stands in counts as much as the one CDPATH leads to.
    mkdir -p "${H}/elsewhere/acme"
    rm -rf "${AREA_GUARD_STATE}"
    bash_in "${H}/org/clients" "export CDPATH=~/elsewhere; cd acme && cat received/memo.md"
    jq -e '.areas | index("client")' "${AREA_GUARD_STATE}/s1.json" > /dev/null || { echo "the folder's own"; wrong=1; }
    marked_client 'CDPATH=~/nowhere; cd ~/org/clients/acme && cat received/memo.md' || { echo "a full path"; wrong=1; }
    [ "${wrong}" -eq 0 ]
}

@test "cdpath: a push is judged in the folder CDPATH takes it to, and env -C is no cd" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    # `public-tool` is a folder beside the public repository, not one of the client's repository.
    bash_in "${CASE_REPO}" "export CDPATH=${PERSONAL%/*}; cd public-tool && git push"; denied
    bash_in "${CASE_REPO}" "CDPATH=${PERSONAL%/*} cd public-tool; git push"; denied
    bash_in "${CASE_REPO}" "CDPATH=${PERSONAL%/*}; git push"; passed
    mkdir -p "${CASE_REPO}/public-tool"
    bash_in "${CASE_REPO}" "cd public-tool && git push"; passed
    bash_in "${CASE_REPO}" "CDPATH=${PERSONAL%/*}; env -C public-tool git push"; passed
    bash_in "${CASE_REPO}" "CDPATH=${PERSONAL%/*}; cd ./public-tool && git push"; passed
    # Both places are the client's own, and still two: the send is held until the folder is written out.
    mkdir -p "${H}/twice/public-tool"
    git -C "${H}/twice/public-tool" init -q && origin "${H}/twice/public-tool" acme/pipeline
    bash_in "${CASE_REPO}" "CDPATH=${H}/twice; cd public-tool && git push"
    denied && [[ "${output}" == *"CDPATH may or may not"* ]] || { echo "${output}"; return 1; }
    # CDPATH leading to the folder the line stands in moves nothing.
    bash_in "${CASE_REPO}" "CDPATH=.; cd public-tool && git push"; passed
}

@test "cdpath: a send from a folder a CDPATH only the run tells names is held" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    local call wrong=0
    for call in 'CDPATH=$(cat list); cd sub && git push' 'export CDPATH="$ELSEWHERE_NOT_SET"; cd sub; git commit -m x' \
        'read CDPATH; cd sub && git push' 'CDPATH=$X; pushd sub && gh pr create' 'CDPATH=$X; cd sub && bash -c "git push"'; do
        bash_in "${CASE_REPO}" "${call}"
        denied && [[ "${output}" == *"from a folder only known as it runs"* ]] || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in 'CDPATH=$X; git push' 'CDPATH=$X; cd ./sub && git push' "CDPATH=\$X; cd ${CASE_REPO} && git push" \
        "CDPATH=\$X; git -C ${CASE_REPO} push" 'CDPATH=$X; (cd sub); git push' \
        'CDPATH=$X; cd sub && echo y > out.txt' $'cat > note.md <<\'EOF\'\nCDPATH=$X\nEOF\ncd sub && git push'; do
        mkdir -p "${CASE_REPO}/sub"
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "refused: ${call}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# The writes a line makes (calls/line_writes) and the files a send reads (command_folder) follow CDPATH too.
@test "cdpath: the writes of a line and the folders of a send follow CDPATH" {
    mkdir -p "${BATS_TEST_TMPDIR}/w/here/sub" "${BATS_TEST_TMPDIR}/w/far/sub"
    run python3 -B - "${GUARD_ROOT}" "$(cd "${BATS_TEST_TMPDIR}/w" && pwd -P)" <<'PY'
import sys
root, base = sys.argv[1:]
sys.path[:0] = [root + "/_common", root + "/agent-hooks/claude-code"]
import cdpath
from calls import line_writes
from command_folder import CommandFolder
from shell_commands import simple_commands

line = f"export CDPATH={base}/far; cd sub && echo x > out.txt"
cdpath.judging(line)
print(sorted(path.removeprefix(base) for path in line_writes.of(line, base + "/here").texts))
last = CommandFolder.along(simple_commands(line), base + "/here")[-1]
print([path.removeprefix(base) for path in last.paths], last.is_unknown)
# A value only the run tells: the writes are read under the folder the line stands in.
unread = "CDPATH=$X; cd sub && echo x > out.txt"
cdpath.judging(unread)
print(sorted(path.removeprefix(base) for path in line_writes.of(unread, base + "/here").texts))
PY
    echo "${output}"
    [ "${lines[0]}" = "['/far/sub/out.txt']" ]
    [ "${lines[1]}" = "['/here', '/here/sub', '/far/sub'] False" ]
    [ "${lines[2]}" = "['/here/sub/out.txt']" ]
}
