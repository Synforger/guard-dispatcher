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
        "CDPATH=\$X; git -C ${CASE_REPO} push" 'CDPATH=$X; (cd sub); git push'; do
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
PY
    echo "${output}"
    [ "${lines[0]}" = "['/far/sub/out.txt']" ]
    [ "${lines[1]}" = "['/here', '/here/sub', '/far/sub'] False" ]
}
