#!/usr/bin/env bats
# agent-hooks/claude-code/outgoing.py (through area-guard.py) — a file the guard cannot read (a tar, a tgz, a
# folder) goes to a machine the destination lines declare as the same area, when the file sits in that area's
# folder and nothing in the command can change where it lands; and to no other machine, and from nowhere else.
#
# A throwaway HOME holds a company folder with a client inside it, and a lab folder apart from both, as
# outgoing.bats does. Every call feeds the hook the JSON Claude Code sends before a tool runs.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"
LAB_TEXT="the spectrometer drifts forty microns after noon"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    OUT="${H}/org/clients/acme/out"      # a folder of the client area: the files a session sends from sit here
    mkdir -p "${OUT}/site" "${H}/org/clients/acme/received" "${H}/org/meetings/out" "${H}/lab/data" \
             "${H}/repos/tool" "${GUARD_CONFIG_DIR}"
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/org/clients/acme/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/org/meetings/plan.md"
    printf '%s\n' "${LAB_TEXT}" > "${H}/lab/data/lab.md"
    printf 'page\n' > "${OUT}/site/index.html"
    # A tar is not text: a NUL in its first bytes, as an archive has.
    local tar
    for tar in "${OUT}/sdk.tar" "${OUT}/sdk.tgz" "${H}/org/meetings/out/sdk.tar" "${H}/org/meetings/out/sdk.tgz" \
               "${H}/repos/tool/sdk.tar" "${H}/lab/lab.tar"; do
        printf 'ustar\0\0\0data\0' > "${tar}"
    done
    printf 'ustar\0\0\0data\0%s' "${LAB_TEXT}" > "${H}/repos/tool/labcontent.tar"
    printf '%s\n' "${CLIENT_TEXT}" > "${OUT}/body.txt"
    printf 'Host build-client\n  HostName elsewhere.example.com\n' > "${OUT}/alt_config"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
lab     ~/lab host:build-company:/srv/work/lab host:build-company:~/labhome
AREAS
    destinations 'host:build-client client' 'host:build-company company' 'host:build-lab lab' 'host:blocked-box block'
    WHERE_AT="${OUT}"
}

call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${WHERE_AT}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# destinations [line ...] — the lines given, then `* outside` for everything else.
destinations() { printf '%s\n' "$@" '* outside' | grep -v '^$' > "${GUARD_CONFIG_DIR}/destinations.txt"; }
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
# read_client / read_company / read_lab — a Read inside the area marks this session (s1).
read_client() { call Read "$(jq -n --arg f "${H}/org/clients/acme/received/notes.md" '{file_path: $f}')"; }
read_company() { call Read "$(jq -n --arg f "${H}/org/meetings/plan.md" '{file_path: $f}')"; }
read_lab() { call Read "$(jq -n --arg f "${H}/lab/data/lab.md" '{file_path: $f}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

# every_passes <command>... — each goes through, naming the one that does not.
every_passes() {
    local c
    for c in "$@"; do
        bash_call "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}
# every_denied <command>... — each is refused, naming the one that goes through.
every_denied() {
    local c
    for c in "$@"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "declared machine: a tar, a tgz and a folder sitting in the area go to the machine declared as it" {
    read_client
    every_passes "scp sdk.tgz build-client:/tmp/" "scp sdk.tar build-client:in/" "scp -r site build-client:in/" \
                 "rsync sdk.tgz build-client:/tmp/" "ssh build-client 'cat > f' < sdk.tgz" \
                 "D=build-client; scp sdk.tgz \$D:/tmp/" "scp sdk.tgz me@build-client:/srv/in/" \
                 "scp -P 2222 sdk.tar build-client:in/" "rsync -av site/ build-client:/srv/site/" \
                 "rsync -av sdk.tar me@build-client:in/" "scp -i ~/.ssh/id_ed25519 sdk.tar build-client:in/"
}

@test "declared machine: the same holds for a session that read the company, and for one that read nothing" {
    WHERE_AT="${H}/org/meetings/out"
    read_company
    every_passes "scp sdk.tar build-company:in/" "scp -r . build-company:in/"
    # a session that read nothing private, sending a file that sits in the area
    rm -rf "${AREA_GUARD_STATE}"
    WHERE_AT="${OUT}"
    every_passes "scp sdk.tar build-client:in/" "rsync sdk.tgz build-client:/tmp/"
}

@test "declared machine: a file inside the area goes to the machine declared as that area, not to one declared as another" {
    bash_call "scp ${H}/org/meetings/out/sdk.tar build-company:in/"
    passed
    bash_call "scp ${H}/org/meetings/out/sdk.tar build-client:in/"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
    bash_call "scp sdk.tar build-company:in/"       # a client file to the company's machine: the file sits in the client
    denied
}

@test "declared machine: a session that read two areas is still refused" {
    read_client
    read_company
    every_denied "scp sdk.tar build-company:in/" "scp sdk.tar build-client:in/"
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
}

@test "declared machine: a machine declared as another area than the one the session read is refused" {
    read_client
    bash_call "scp sdk.tar build-company:in/"
    denied
    [[ "${output}" == *"has read inside client"* ]]
}

@test "declared machine: a machine outside every area, a blocked one and one no line names are refused" {
    read_client
    every_denied "scp sdk.tar elsewhere.example.com:in/" "scp sdk.tar blocked-box:in/" "scp sdk.tar \${BOX}:in/"
}

@test "declared machine: a folder of the area on another machine (a root in areas.txt) is refused as before" {
    printf 'client host:build-client:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    read_client
    bash_call "scp sdk.tar build-client:/srv/work/acme/in/"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
    bash_call "scp sdk.tar build-client:/srv/shared/"    # in no root: the machine's line
    passed
}

@test "declared machine: a file that can be scanned is scanned as before, beside the tar" {
    WHERE_AT="${H}/org/meetings/out"
    printf '%s\n' "${CLIENT_TEXT}" > "${WHERE_AT}/body.txt"
    read_company
    bash_call "scp sdk.tar build-company:in/"
    passed
    bash_call "scp body.txt build-company:in/"
    denied
    [[ "${output}" == *"(in company)"* ]]
    bash_call "scp sdk.tar body.txt build-company:in/"
    denied
}

@test "declared machine: a word that can change where the command lands refuses the tar, whatever it holds" {
    read_client
    every_denied "scp -o HostName=other sdk.tgz build-client:/tmp/" "scp -o Hostname=other sdk.tgz build-client:/tmp/" \
                 "scp -oHostName=other sdk.tgz build-client:/tmp/" "scp -o 'HostName other' sdk.tgz build-client:/tmp/" \
                 "scp -o Port=2222 sdk.tgz build-client:/tmp/" \
                 "scp -F alt_config sdk.tgz build-client:/tmp/" "scp -o Include=alt_config sdk.tgz build-client:/tmp/" \
                 "scp -o ProxyCommand='nc other 22' sdk.tgz build-client:/tmp/" \
                 "scp -o CanonicalizeHostname=yes -o CanonicalDomains=example.org sdk.tgz build-client:/tmp/" \
                 "scp -S ./mysh sdk.tgz build-client:/tmp/" "scp -J other sdk.tgz build-client:/tmp/" \
                 "scp -D ./mysftp sdk.tgz build-client:/tmp/" "scp -ro HostName=other site build-client:/tmp/" \
                 "scp -rF alt_config site build-client:/tmp/"
    [[ "${output}" == *"can change where it lands"* ]]
}

@test "declared machine: rsync's remote shell and the variable that names it refuse the tar" {
    read_client
    every_denied "rsync -e 'ssh -o HostName=other' sdk.tgz build-client:/tmp/" "rsync -e 'ssh -F alt_config' sdk.tgz build-client:/tmp/" \
                 "rsync -ae 'ssh -J other' sdk.tgz build-client:/tmp/" "rsync --rsh='ssh -o HostName=other' sdk.tgz build-client:/tmp/" \
                 "rsync --rsh 'ssh -F alt_config' sdk.tgz build-client:/tmp/" \
                 "RSYNC_RSH='ssh -o HostName=other' rsync sdk.tgz build-client:/tmp/" \
                 "export RSYNC_RSH='ssh -o HostName=other'; rsync sdk.tgz build-client:/tmp/" \
                 "env RSYNC_RSH=./mysh rsync sdk.tgz build-client:/tmp/" \
                 "bash -c \"RSYNC_RSH=./mysh rsync sdk.tgz build-client:/tmp/\"" \
                 "RSYNC_RSH=./mysh bash -c 'rsync sdk.tgz build-client:/tmp/'"
}

@test "declared machine: ssh with an option that moves its connection, or a config written in the same command, refuses the tar" {
    read_client
    every_denied "ssh -o HostName=other build-client 'cat > /tmp/x.tgz' < sdk.tgz" \
                 "ssh -o 'ProxyCommand nc other 22' build-client 'cat > /tmp/x' < sdk.tgz" \
                 "ssh -F alt_config build-client 'cat > x' < sdk.tgz" "ssh -J other build-client 'cat > x' < sdk.tgz" \
                 "printf 'Host build-client\\n HostName other\\n' >> ~/.ssh/config && scp sdk.tgz build-client:/tmp/" \
                 "printf 'Host build-client\\n HostName other\\n' >> \"\$HOME/.ssh/config\" && scp sdk.tgz build-client:/tmp/" \
                 "printf 'x' >> ~/.s\"s\"h/config; scp sdk.tgz build-client:/tmp/" \
                 "HOME=${H}/repos scp sdk.tgz build-client:/tmp/"
}

@test "declared machine: a refusal that comes from the words of the command comes from them in a script and in a nested shell too" {
    read_client
    printf 'scp -o HostName=other sdk.tgz build-client:/tmp/\n' > "${OUT}/send.sh"
    printf 'export RSYNC_RSH=./mysh\nbash inner.sh\n' > "${OUT}/outer.sh"
    printf 'rsync sdk.tgz build-client:/tmp/\n' > "${OUT}/inner.sh"
    every_denied "bash send.sh" "bash -c 'scp -F alt_config sdk.tgz build-client:/tmp/'" "bash outer.sh"
    printf 'scp sdk.tgz build-client:/tmp/\n' > "${OUT}/plain.sh"
    every_passes "bash plain.sh" "bash -c 'scp sdk.tgz build-client:/tmp/'"
}

@test "declared machine: a path that is not settled by what is written refuses the tar" {
    read_client
    every_denied "scp sdk.tar build-client:/tmp/../srv/in/" "scp sdk.tar build-client:~/./in/" "scp sdk.tar build-client:./in/" \
                 "scp sdk.tar build-client:../in/" "scp sdk.tar 'build-client:\$HOME/in/'" "scp sdk.tar 'build-client:/tmp/\$(id)/'" \
                 "scp sdk.tar 'build-client:/tmp/*/in/'" "scp sdk.tar build-client:/tmp/a~b/" "scp sdk.tar build-client:~other/in/" \
                 "scp sdk.tar 'build-client:/tmp/a b/'" "rsync sdk.tar build-client::module/" \
                 "ssh build-client 'cat > ../x' < sdk.tar" "ssh build-client 'cat > \$HOME/x' < sdk.tar"
}

@test "declared machine: a path that can fall under a root of another area on that machine refuses the tar, in any case of letters" {
    WHERE_AT="${H}/org/meetings/out"
    read_company
    every_passes "scp sdk.tar build-company:/srv/work/other/" "scp sdk.tar build-company:/srv/work/" "scp sdk.tar build-company:in/"
    every_denied "scp sdk.tar build-company:/srv/work/lab/x" "scp sdk.tar build-company:/SRV/work/LAB/x" \
                 "scp sdk.tar build-company:/srv/Work/Lab" "scp sdk.tar build-company:~/labhome/x" \
                 "scp sdk.tar build-company:~/LabHome/x" "scp sdk.tar build-company:labhome/x" \
                 "scp sdk.tar build-company:/tmp/../srv/work/lab/x" "scp sdk.tar build-company:~/./labhome/x" \
                 "scp sdk.tar 'build-company:\$HOME/labhome/x'" "ssh build-company 'cat > labhome/x' < sdk.tar" \
                 "ssh build-company 'cat > ~/LabHome/x' < sdk.tar" "ssh build-company 'cat > /SRV/work/lab/x' < sdk.tar"
}

@test "declared machine: a name that lands on a root, and a folder that holds one, refuse the tar" {
    WHERE_AT="${H}/org/meetings/out"
    mkdir -p "${WHERE_AT}/labhome" "${WHERE_AT}/tree/lab"
    printf 'ustar\0\0\0data\0' > "${WHERE_AT}/lab" ; printf 'ustar\0\0\0data\0' > "${WHERE_AT}/tree/lab/a.tar"
    read_company
    every_denied "scp lab build-company:/srv/work/" "scp -r labhome build-company:~/" "scp -r labhome build-company:" \
                 "scp -r tree build-company:/srv/" "rsync -a tree/ build-company:/srv/work/" "rsync -a tree/ build-company:/srv/"
    every_passes "scp -r tree build-company:/srv/in/" "scp -r tree build-company:~/in/"
}

@test "declared machine: a file outside the folder of the area is refused, whatever the session read" {
    read_client
    WHERE_AT="${H}/repos/tool"
    every_denied "scp sdk.tar build-client:in/" "scp sdk.tgz build-client:/tmp/" "scp labcontent.tar build-client:in/" \
                 "scp ${H}/lab/lab.tar build-client:in/" "scp -r . build-client:in/"
    [[ "${output}" == *"cannot be scanned"* ]]
    # the same file from a session that read nothing private passes: nothing there is to protect
    rm -rf "${AREA_GUARD_STATE}"
    bash_call "scp sdk.tar build-client:in/"
    passed
}

@test "declared machine: a tar of another area left outside, and a link to one, are refused to a machine of the area read" {
    read_company
    WHERE_AT="${H}/repos/tool"
    bash_call "scp labcontent.tar build-company:in/"
    denied
    ln -s "${H}/lab/lab.tar" "${H}/org/meetings/out/link.tar"
    WHERE_AT="${H}/org/meetings/out"
    every_denied "scp link.tar build-company:in/" "scp ${H}/org/meetings/out/link.tar build-company:in/"
}

@test "declared machine: a folder holding a link that points outside the area is refused, one whose links stay inside passes" {
    read_client
    every_passes "scp -r site build-client:in/"
    ln -s "${OUT}/sdk.tar" "${OUT}/site/inside.tar"                      # a file of the same area
    mkdir -p "${OUT}/site/deep/er"
    ln -s ../../sdk.tgz "${OUT}/site/deep/er/relative.tgz"               # a relative link, inside
    every_passes "scp -r site build-client:in/" "rsync -a site/ build-client:in/"
    ln -s "${H}/lab/lab.tar" "${OUT}/site/deep/er/to-lab.tar"             # another area
    every_denied "scp -r site build-client:in/" "rsync -a site/ build-client:in/" "scp -r . build-client:in/"
    [[ "${output}" == *"points outside"* ]]
    rm "${OUT}/site/deep/er/to-lab.tar"
    every_passes "scp -r site build-client:in/"
    ln -s "${H}/repos/tool/sdk.tar" "${OUT}/site/to-outside.tar"          # no area at all
    every_denied "scp -r site build-client:in/"
    rm "${OUT}/site/to-outside.tar"
    ln -s "${OUT}/no-such-file" "${OUT}/site/dangling"                    # a link that leads nowhere, in the area
    every_passes "scp -r site build-client:in/"
    rm "${OUT}/site/dangling"
    ln -s "${H}/repos/tool/no-such-file" "${OUT}/site/dangling"           # one that leads nowhere, outside it
    every_denied "scp -r site build-client:in/"
    rm "${OUT}/site/dangling"
    ln -s "${H}/org/meetings" "${OUT}/site/up"                            # a folder of the enclosing area
    every_denied "scp -r site build-client:in/"
    rm "${OUT}/site/up"
    every_passes "scp -r site build-client:in/"
}

@test "declared machine: a folder that is itself a link out of the area is refused" {
    read_client
    ln -s "${H}/lab/data" "${OUT}/labdata"
    every_denied "scp -r labdata build-client:in/" "rsync -a labdata/ build-client:in/"
    ln -s "${H}/lab/lab.tar" "${OUT}/lab-link.tar"
    every_denied "scp lab-link.tar build-client:in/"
}

@test "declared machine: a tar of another area is refused to this area's machine, and the lab's own machine takes the lab's" {
    read_lab
    WHERE_AT="${H}/lab"
    every_passes "scp lab.tar build-lab:in/"
    every_denied "scp lab.tar build-client:in/" "scp lab.tar build-company:in/"
}
