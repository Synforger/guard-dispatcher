#!/usr/bin/env bats
# scripts/doctor.sh --machine: every repository of the machine, and which ones the guard does not
# check, shown to a session only for the areas it reads. And the plain run's line for a tier's
# boundary.txt that is not read.
#
# A throwaway HOME holds a client area with three repositories and an exempt folder of notes whose
# remote is a bare repository beside it, with no line in destinations.txt.

load ../_internal/helpers

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/acme" "${H}/notes" "${H}/.git-hooks"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset AGENT_PLATFORM_ROOT GUARD_WORK_FOLDER GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'client ~/org/acme\n_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    for repo in own-hooks opted-out checked; do
        git init -q "${H}/org/acme/${repo}"
    done
    git -C "${H}/org/acme/own-hooks" config core.hooksPath .husky
    git -C "${H}/org/acme/opted-out" config guard.scope exempt
    git init -q "${H}/notes"
    git init -q --bare "${H}/notes/backup.git"
    git -C "${H}/notes" remote add backup "${H}/notes/backup.git"
    DOCTOR="${GUARD_ROOT}/scripts/doctor.sh"
}

# A platform whose one agent holds the tiers: only a folder of tiers named `tiers` is read for boundaries.
platform_with() {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    AGENT="${AGENT_PLATFORM_ROOT}/agents/one"
    mkdir -p "${AGENT}"
    local file
    for file in "$@"; do
        mkdir -p "$(dirname "${AGENT}/${file}")"
        printf 'client\n' > "${AGENT}/${file}"
    done
}

# A tier's folder may be named after a client, so the line names the agent's folder, the old name and a count only.
@test "doctor: counts the boundary.txt under an old name of the folders of tiers, naming no tier" {
    platform_with projects/acme-co/boundary.txt projects/acme-two/boundary.txt tiers/acme-three/subprojects/b/boundary.txt
    run bash "${DOCTOR}"
    [[ "$output" == *"~/platform/agents/one: 2 boundary.txt under projects/ are not read, so their tiers stand outside every boundary: move them under tiers/"* ]]
    [[ "$output" == *"~/platform/agents/one: 1 boundary.txt under subprojects/ is not read, so its tier stands outside every boundary: move it under tiers/"* ]]
    [[ "$output" == *"find ~/platform/agents/one -name boundary.txt -path '*/projects/*'"* ]]
    [[ "$output" != *"acme-"* ]]
}

@test "doctor: counts the boundary.txt under an old name inside a tier set aside in _archive/" {
    platform_with tiers/_archive/gone/projects/a/boundary.txt tiers/x/tiers/_archive/gone/subprojects/b/boundary.txt
    run bash "${DOCTOR}"
    [[ "$output" == *"~/platform/agents/one: 1 boundary.txt under projects/ is not read"* ]]
    [[ "$output" == *"~/platform/agents/one: 1 boundary.txt under subprojects/ is not read"* ]]
}

@test "doctor: says nothing of a boundary.txt under tiers/" {
    platform_with tiers/x/boundary.txt tiers/x/tiers/y/boundary.txt
    run bash "${DOCTOR}"
    [[ "$output" == *"global hooks dispatcher status"* ]]
    [[ "$output" != *"under tiers/"* ]]
}

@test "doctor: says nothing of tiers where there is no boundary.txt" {
    platform_with
    run bash "${DOCTOR}"
    [[ "$output" == *"global hooks dispatcher status"* ]]
    [[ "$output" != *"under tiers/"* ]]
}

@test "doctor --machine: names each repository the guard does not check, and why" {
    run bash "${DOCTOR}" --machine
    [ "$status" -eq 0 ]
    [[ "$output" == *"${H}/org/acme/own-hooks core.hooksPath .husky runs its own hooks, not the guard's"* ]]
    [[ "$output" == *"${H}/org/acme/opted-out guard.scope exempt"* ]]
    [[ "$output" == *"${H}/notes a push to backup is compared with no area"* ]]
    [[ "$output" != *"acme/checked"* ]]
    [[ "$output" == *"doctor: 3 repository(ies) outside the guard's checks, 0 kept outside on purpose"* ]]
}

@test "doctor --machine: a session sees the lines of the areas it reads, and only a count of the rest" {
    mkdir -p "${H}/elsewhere"
    export GUARD_WORK_FOLDER="${H}/elsewhere"
    run bash "${DOCTOR}" --machine
    [ "$status" -eq 0 ]
    [[ "$output" != *"org/acme"* ]]
    [[ "$output" == *"(2 more in areas this session does not read)"* ]]
    [[ "$output" == *"${H}/notes a push to backup is compared with no area"* ]]
    export GUARD_WORK_FOLDER="${H}/org/acme"
    run bash "${DOCTOR}" --machine
    [[ "$output" == *"acme/opted-out guard.scope exempt"* ]]
    [[ "$output" != *"more in areas"* ]]
}

@test "doctor --machine: a repository its owner keeps outside with a reason is said as kept, and not counted" {
    mkdir -p "${H}/.config/guard-dispatcher"
    printf '%s\n' "${H}/org/acme/opted-out  # a private record that holds no scan at all" \
        "${H}/org/acme/own-hooks" > "${H}/.config/guard-dispatcher/unchecked-kept.txt"
    run bash "${DOCTOR}" --machine --save
    [ "$status" -eq 0 ]
    [[ "$output" == *"kept on purpose: ${H}/org/acme/opted-out guard.scope exempt; kept: a private record that holds no scan at all"* ]]
    # a line without a reason keeps nothing
    [[ "$output" == *"${H}/org/acme/own-hooks core.hooksPath .husky runs its own hooks"* ]]
    [[ "$output" == *"doctor: 2 repository(ies) outside the guard's checks, 1 kept outside on purpose"* ]]
    kept="${H}/.local/state/guard-dispatcher/unchecked-repos.txt"
    [ "$(grep -c '^outside' "${kept}")" -eq 2 ]
    [ "$(grep -c '^kept' "${kept}")" -eq 1 ]
}

@test "doctor --machine --save: keeps the list, with each repository's area, for the startup screens" {
    run bash "${DOCTOR}" --machine --save
    [ "$status" -eq 0 ]
    kept="${H}/.local/state/guard-dispatcher/unchecked-repos.txt"
    [ "$(head -1 "${kept}" | cut -c1-10)" = "# written " ]
    grep -q "^outside	client	${H}/org/acme/opted-out	guard.scope exempt$" "${kept}"
    grep -q "^outside	_exempt	${H}/notes	a push to backup is compared with no area$" "${kept}"
    [ "$(grep -c '^outside' "${kept}")" -eq 3 ]
    # once every repository is checked again, the kept list says so too
    git -C "${H}/org/acme/own-hooks" config --unset core.hooksPath
    git -C "${H}/org/acme/opted-out" config --unset guard.scope
    git -C "${H}/notes" remote remove backup
    run bash "${DOCTOR}" --machine --save
    [ "$status" -eq 0 ]
    [ "$(grep -c '^outside' "${kept}")" -eq 0 ]
    [ ! -e "${kept}.new" ]
}

@test "doctor: local-names.txt is held to what this machine serves now" {
    mkdir -p "${H}/bin"
    cat > "${H}/bin/tailscale" <<'SH'
#!/bin/sh
case "$1" in
    serve) echo '{"TCP":{"443":{"HTTPS":true}},"Web":{"box.example.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8766"}}}}}' ;;
    *) echo '{"Self":{"DNSName":"box.example.ts.net.","TailscaleIPs":["192.0.2.7","2001:db8::7"]}}' ;;
esac
SH
    chmod +x "${H}/bin/tailscale"
    export PATH="${H}/bin:${PATH}"

    # no file while names are served: each served name reaches a blocked endpoint unblocked
    run bash "${DOCTOR}" "${H}/notes"
    [ "$status" -eq 1 ]
    [[ "$output" == *"local-names.txt: 4 name(s) served with no line (443 -> 8766)"* ]]

    local names="${GUARD_CONFIG_DIR}/local-names.txt"
    printf '%s 443 8766\n' box.example.ts.net box 3221225991 2001:db8:0::7 > "${names}"
    run bash "${DOCTOR}" "${H}/notes"
    [[ "$output" == *"local-names.txt says what this machine serves"* ]]

    printf 'box.example.ts.net 9443 8080\n' >> "${names}"
    run bash "${DOCTOR}" "${H}/notes"
    [ "$status" -eq 1 ]
    [[ "$output" == *"local-names.txt: 1 line(s) no longer served (9443 -> 8080)"* ]]

    printf 'box.example.ts.net 443 8766\n' > "${names}"
    run bash "${DOCTOR}" "${H}/notes"
    [ "$status" -eq 1 ]
    [[ "$output" == *"local-names.txt: 3 name(s) served with no line (443 -> 8766)"* ]]

    printf 'box.example.ts.net https 8766\n' > "${names}"
    run bash "${DOCTOR}" "${H}/notes"
    [ "$status" -eq 1 ]
    [[ "$output" == *"local-names.txt:1 is not"* ]]
}

@test "doctor: a machine with no local-names.txt that serves nothing, or has no tailscale, is told nothing" {
    mkdir -p "${H}/bin"
    cat > "${H}/bin/tailscale" <<'SH'
#!/bin/sh
case "$1" in
    serve) echo '{}' ;;
    *) echo '{"Self":{"DNSName":"box.example.ts.net.","TailscaleIPs":["192.0.2.7"]}}' ;;
esac
SH
    chmod +x "${H}/bin/tailscale"
    run env PATH="${H}/bin:${PATH}" bash "${DOCTOR}" "${H}/notes"
    [[ "$output" != *"local-names.txt"* ]]

    printf '#!/bin/sh\nexit 1\n' > "${H}/bin/tailscale"
    run env PATH="${H}/bin:${PATH}" bash "${DOCTOR}" "${H}/notes"
    [[ "$output" != *"local-names.txt"* ]]
}

# An agent with a git repository whose tools hold one script, committed.
agent_with_tool() {
    platform_with
    mkdir -p "${AGENT}/.tooling/tests"
    printf '#!/bin/bash\necho one\n' > "${AGENT}/.tooling/tests/test-one.sh"
    git init -q "${AGENT}"
    git -C "${AGENT}" -c core.hooksPath=/dev/null add .tooling
    git -C "${AGENT}" -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
        -c commit.gpgsign=false commit -qm tools
    TRUSTED="${GUARD_CONFIG_DIR}/trusted-scripts.txt"
}

@test "doctor: a line of trusted-scripts.txt that no agent's HEAD holds is told, and a line it holds is not" {
    agent_with_tool
    local held; held="$(git -C "${AGENT}" cat-file blob HEAD:.tooling/tests/test-one.sh | shasum -a 256 | cut -d' ' -f1)"
    printf '%s  test-one.sh  # held\n' "${held}" > "${TRUSTED}"
    run bash "${DOCTOR}"
    [[ "$output" != *"trusted-scripts.txt"* ]]

    # the agent commits the script again: the line no longer holds
    printf 'echo two\n' >> "${AGENT}/.tooling/tests/test-one.sh"
    git -C "${AGENT}" -c core.hooksPath=/dev/null add .tooling
    git -C "${AGENT}" -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
        -c commit.gpgsign=false commit -qm again
    run bash "${DOCTOR}"
    [[ "$output" == *"trusted-scripts.txt:1: test-one.sh (${held:0:12}) is held by no agent's HEAD (one/.tooling/tests/test-one.sh is "* ]]
    [[ "$output" == *"the script is read by the guard until the line is renewed"* ]]
    # told, and no finding of its own
    [ -z "$(grep 'trusted-scripts.txt:1' <<< "${output}" | grep '✗')" ]

    # a name no agent holds
    printf '%s  gone.sh\n' "${held}" > "${TRUSTED}"
    run bash "${DOCTOR}"
    [[ "$output" == *"trusted-scripts.txt:1: gone.sh (${held:0:12}) is held by no agent's HEAD (no agent holds a file of that name)"* ]]
}

@test "doctor: a machine with no trusted-scripts.txt, or a guard on its own, is told nothing of it" {
    agent_with_tool
    run bash "${DOCTOR}"
    [[ "$output" != *"trusted-scripts.txt"* ]]
    unset AGENT_PLATFORM_ROOT
    printf '%064d  test-one.sh\n' 0 > "${GUARD_CONFIG_DIR}/trusted-scripts.txt"
    run bash "${DOCTOR}"
    [[ "$output" != *"trusted-scripts.txt"* ]]
}
