#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: the sessions, areas and destinations.
# The fixtures are in _internal/area-guard.bash, shared with area-guard-handoff.bats, area-guard-switch-off.bats, area-guard-writes.bats.

load ../../_internal/helpers
load _internal/area-guard

# --- an unmarked session is never refused -----------------------------------

@test "area-guard: an unmarked session writes and commits anywhere, silently" {
    write_to "${PERSONAL}/a.py"; passed
    bash_in "${PERSONAL}" "git commit -m x"; passed
}

# --- a session that read a client's folder ----------------------------------

@test "area-guard: a client reader cannot write a personal repository" {
    read_case
    write_to "${PERSONAL}/a.py"; denied
    agent Edit file_path "${PERSONAL}/b.py"; denied
}

@test "area-guard: a line that lets an area's repositories hold others is no area here, and changes no mark" {
    mkdir -p "${H}/org/hub"
    printf 'hub ~/org/hub\n_carries hub company client\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    write_to "${PERSONAL}/a.py"; passed
    read_case
    write_to "${PERSONAL}/a.py"; denied
    write_to "${CASE}/received/note.md"; passed
}

# A hub gathers what the company and its clients hold. Its repository has no remote, and a
# `_carries` line says whose text it may hold: the sessions that read them write it.
hub_repo() {
    HUB="${H}/org/hub"
    mkdir -p "${HUB}"
    git init -q "${HUB}"
    printf 'hub ~/org/hub\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    [ -z "${1:-}" ] || printf '_carries hub %s\n' "$1" >> "${GUARD_CONFIG_DIR}/areas.txt"
}

@test "area-guard: a session that read the areas a repository may hold writes and commits it" {
    hub_repo "company client"
    read_case
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    agent Read file_path "${HUB}/journal.md"; passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '["client","company","hub"]' ]
    write_to "${HUB}/journal.md"; passed
    bash_in "${H}" "echo x > ${HUB}/a.md"; passed
    bash_in "${HUB}" "git commit -qm notes"; passed
    # one that read the client and never opened the hub
    read_case s2
    write_to "${HUB}/journal.md" s2; passed
    # one that read only the company: its text is carried too
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s3
    write_to "${HUB}/journal.md" s3; passed
}

@test "area-guard: a repository holds only the areas its line names, and nothing once it has a remote" {
    hub_repo "company"
    read_case
    write_to "${HUB}/journal.md"; denied
    bash_in "${H}" "echo x > ${HUB}/a.md"; denied
    bash_in "${HUB}" "git commit -qm notes"; denied
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; passed
    # with a remote, what is written there can leave: it holds nothing of the others
    git -C "${HUB}" remote add origin git@github.com:o/r.git
    write_to "${HUB}/journal.md" s2; denied
}

@test "area-guard: with no such line, a repository is written only by a session inside every mark" {
    hub_repo
    read_case
    write_to "${HUB}/journal.md"; denied
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; denied
    agent Read file_path "${HUB}/journal.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; passed
}

@test "area-guard: a name written as a glob holds every area it matches" {
    hub_repo "company cl*"
    read_case
    write_to "${HUB}/journal.md"; passed
}

@test "area-guard: what a repository may hold does not let a session send it anywhere" {
    hub_repo "company client"
    read_case
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/c.py"; denied
    bash_in "${HUB}" "git push git@github.com:me/public-tool.git main"; denied
}

@test "area-guard: a client reader cannot write a company repository" {
    read_case
    write_to "${COMPANY_REPO}/c.py"; denied
}

@test "area-guard: a client reader writes inside the client and the exempt notes" {
    read_case
    write_to "${CASE_REPO}/ok.py"; passed
    write_to "${NOTES}/journal/x.md"; passed
}

@test "area-guard: a client reader writes files outside any repository" {
    read_case
    write_to "${H}/scratch/n.txt"; passed
}

@test "area-guard: a client reader cannot commit or push outside" {
    read_case
    bash_in "${PERSONAL}" "git commit -m x"; denied
    bash_in "${H}" "git -C ${PERSONAL} push"; denied
    bash_in "${H}" "cd ${PERSONAL} && git push origin x"; denied
}

@test "area-guard: a client reader commits inside the client" {
    read_case
    bash_in "${CASE_REPO}" "git commit -m x"; passed
}

@test "area-guard: a sending gh call is refused, a reading one passes" {
    read_case
    bash_in "${PERSONAL}" "gh pr create --fill"; denied
    bash_in "${PERSONAL}" "gh api -X POST repos/o/r/issues"; denied
    bash_in "${PERSONAL}" "gh pr view 3"; passed
    bash_in "${PERSONAL}" "gh api repos/o/r"; passed
}

# --- the destination decides, not the folder the command is typed in --------

@test "area-guard: gh from inside the client to a public repository is refused" {
    read_case
    seed_visibility someone/public-tool public
    bash_in "${CASE_REPO}" "gh pr create -R someone/public-tool --fill"; denied
    bash_in "${CASE_REPO}" "gh api -XPOST repos/someone/public-tool/issues -f body=x"; denied
}

@test "area-guard: a push from the client repository to a public remote is refused" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    bash_in "${CASE_REPO}" "git push origin main"; denied
}

@test "area-guard: sends to the client's own private repository pass" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    bash_in "${CASE_REPO}" "git push"; passed
    bash_in "${CASE_REPO}" "gh pr create --fill"; passed
}

# --- a private repository created under an owner the session's own boundary declares ---

# A repository that does not exist yet has no clone to say where it sits, so a creation is read by its owner:
# the `repo:` line that fits `<owner>/<name>` names the boundary it is created in.
declare_owners() {
    printf 'repo:acme-co/* client\nrepo:corp/* company\nrepo:ext/* outside\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

@test "area-guard: a client reader creates a private repository under an owner the client declares" {
    declare_owners
    read_case
    bash_in "${H}" "env -u GH_TOKEN gh repo create acme-co/x --private"; passed
    bash_in "${H}" "gh api -X POST orgs/acme-co/repos -f name=x -F private=true"; passed
    bash_in "${CASE_REPO}" "gh repo create acme-co/x --private"; passed
}

@test "area-guard: a company reader creates a private repository under an owner the company declares" {
    declare_owners
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    bash_in "${H}" "env -u GH_TOKEN gh repo create corp/x --private"; passed
}

@test "area-guard: a creation that is not private, or that cannot be read as private, stays a send outside" {
    declare_owners
    read_case
    local command
    for command in "gh repo create acme-co/x --public" \
                   "gh repo create acme-co/x" \
                   "gh repo create acme-co/x --private --private=false --public" \
                   "gh repo create acme-co/x --private --public" \
                   "gh api -X POST orgs/acme-co/repos -f name=x -f 'visibility[]=public'" \
                   "gh api -X POST orgs/acme-co/repos -f name=x -F private=true -F private=false" \
                   "gh api -X POST orgs/acme-co/repos -f name=x" \
                   "gh api -X POST orgs/acme-co/repos --input body.json" \
                   "gh api -X POST orgs/acme-co/repos -f name=x -F private=true --hostname ghe.example.com" \
                   "GH_HOST=ghe.example.com gh repo create acme-co/x --private"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a creation after a line that sets what decides the gh host, or that cannot be followed, stays a send outside" {
    declare_owners
    read_case
    local command
    for command in 'export "GH_HO"ST=ghe.example.com && gh repo create acme-co/x --private' \
                   "GH_CONFIG_DIR=${H}/gh gh repo create acme-co/x --private" \
                   "HOME=${H}/other gh repo create acme-co/x --private" \
                   "XDG_CONFIG_HOME=${H}/other gh repo create acme-co/x --private" \
                   "env GH_HOST=ghe.example.com gh repo create acme-co/x --private" \
                   'eval "${setup}" && gh repo create acme-co/x --private' \
                   "source ./env.sh && gh repo create acme-co/x --private"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
    bash_in "${H}" "env -u GH_TOKEN gh repo create acme-co/x --private"; passed
}

# The ways the shell's own commands assign a variable, with VAR for it: a creation after one stays a send outside.
builtin_assignments() {
    printf '%s\n' 'printf -v VAR /tmp/h' 'read VAR <<< /tmp/h' 'read -r -p x VAR <<< /tmp/h' 'read -a VAR <<< /tmp/h' \
        'mapfile -t VAR < /dev/null' 'readarray VAR < /dev/null' 'getopts a VAR -a' 'for VAR in /tmp/h; do :; done' \
        'select VAR in /tmp/h; do break; done <<< 1' 'let VAR=1' '(( VAR = 1 ))' '(( VAR++ ))' 'echo $(( VAR = 1 ))' \
        ': ${VAR:=/tmp/h}' 'unset VAR' 'exec {VAR}>/dev/null' 'wait -p VAR' 'coproc VAR { :; }' 'declare -n ref=VAR'
}

# stays_outside <variable> [form...] — a creation after each way of assigning the variable (all of them, or those named)
# is refused.
stays_outside() {
    local variable="$1" template command
    shift
    while IFS= read -r template; do
        [ "$#" -eq 0 ] || [[ " $* " == *" ${template%% *} "* ]] || continue
        command="${template//VAR/${variable}}; gh repo create acme-co/x --private"
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done < <(builtin_assignments)
}

@test "area-guard: a creation after a shell builtin that assigns HOME stays a send outside" {
    declare_owners
    read_case
    stays_outside HOME
}

@test "area-guard: a creation after a shell builtin that assigns GH_HOST stays a send outside" {
    declare_owners
    read_case
    stays_outside GH_HOST
}

@test "area-guard: a creation after a shell builtin that assigns the folder of gh's settings stays a send outside" {
    declare_owners
    read_case
    stays_outside GH_CONFIG_DIR printf read for mapfile getopts
    stays_outside XDG_CONFIG_HOME printf read for mapfile getopts
}

@test "area-guard: a creation after a line that may write a variable unseen stays a send outside" {
    declare_owners
    read_case
    local command
    for command in "shopt -s expand_aliases; alias r='read HOME'; gh repo create acme-co/x --private" \
                   'enable -f /tmp/h.so r; gh repo create acme-co/x --private' \
                   'declare -i n; n=HOME=3; gh repo create acme-co/x --private' \
                   '"de"clare -ri n; n=HOME=3; gh repo create acme-co/x --private' \
                   'x=abc; : "${x:HOME=1}"; gh repo create acme-co/x --private'; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a creation after a builtin that assigns a variable deciding nothing passes as before" {
    declare_owners
    read_case
    local command
    for command in 'printf -v other /tmp/h; gh repo create acme-co/x --private' 'read other <<< x; gh repo create acme-co/x --private' \
                   'for i in a; do :; done; gh repo create acme-co/x --private' '(( n == 1 )); gh repo create acme-co/x --private'; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a creation under an owner another boundary, no boundary or nothing declares stays a send outside" {
    declare_owners
    read_case
    local command
    for command in "gh repo create corp/x --private" \
                   "gh repo create ext/x --private" \
                   "gh repo create nowhere/x --private" \
                   "gh repo create x --private" \
                   "gh api -X POST orgs/corp/repos -f name=x -F private=true" \
                   "gh api -X POST orgs/nowhere/repos -f name=x -F private=true"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a company reader does not create a repository under an owner the client declares" {
    declare_owners
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    bash_in "${H}" "gh repo create acme-co/x --private"; denied
    bash_in "${H}" "gh api -X POST orgs/acme-co/repos -f name=x -F private=true"; denied
}

# --- a team's permission on a repository is judged by that repository ---------

@test "area-guard: a team's permission on a boundary's private repository is judged by that repository, from any folder" {
    declare_owners
    seed_visibility acme-co/pipeline private
    read_case
    local command
    for command in "gh api -X PUT orgs/acme-co/teams/dev/repos/acme-co/pipeline -f permission=push" \
                   "gh api --method DELETE /orgs/acme-co/teams/dev/repos/acme-co/pipeline" \
                   "gh api -X PUT teams/1234/repos/acme-co/pipeline -f permission=pull"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a team's permission on a public or undeclared repository stays a send outside" {
    declare_owners
    seed_visibility acme-co/site public
    seed_visibility someone/tool private
    read_case
    local command
    for command in "gh api -X PUT orgs/acme-co/teams/dev/repos/acme-co/site -f permission=push" \
                   "gh api -X PUT orgs/acme-co/teams/dev/repos/someone/tool -f permission=push" \
                   "gh api -X PUT orgs/acme-co/teams/dev/memberships/someone -f role=member"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

# --- a script is read with the words its call hands it -----------------------

# init_script <line...> — a script of the personal repository, run by the calls below.
init_script() { printf '%s\n' "$@" > "${PERSONAL}/init.sh"; }

# The shape of a setup script: a flag that shifts, a folder taken from $1, a `~` written out, then git there.
setup_script() {
    init_script 'set -euo pipefail' \
        'if [ "${1:-}" = "--force" ]; then' '    FORCE=1' '    shift' 'fi' \
        'DIR="${1:-}"' 'if [ -z "$DIR" ]; then exit 2; fi' 'DIR="${DIR/#\~/$HOME}"' \
        'cat > "$DIR/list" <<'"'"'END'"'"'' '$1 stays text' 'END' \
        'cd "$DIR"' 'git init -q' 'git add -A' 'git commit -qm init'
}

@test "area-guard: a script that takes its folder from \$1 is read in the folder the call writes out" {
    setup_script
    bash_in "${PERSONAL}" "bash init.sh ${H}/scratch/new"; passed
    bash_in "${PERSONAL}" "bash init.sh"
    denied || { echo "passed with no argument"; return 1; }
}

# A script whose shift sits inside a block is also read with the words taken away, where it stands: called from
# outside the client, a session that read it is held by that reading too.
@test "area-guard: a script is judged in every folder its words may take it to" {
    setup_script
    read_case
    bash_in "${CASE_REPO}" "bash ${PERSONAL}/init.sh ${CASE_REPO}/new"; passed
    local command
    for command in "bash ${PERSONAL}/init.sh ${PERSONAL}" "bash ${PERSONAL}/init.sh --force ${PERSONAL}" \
                   "bash ${PERSONAL}/init.sh ${PERSONAL} ${CASE_REPO}"; do
        bash_in "${CASE_REPO}" "${command}"
        denied || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

# A `shift` behind nothing but names being set surely runs, and once: what is left is the words behind it alone.
@test "area-guard: a shift behind the names a script sets takes its words away, and one that may not run keeps them" {
    # bash drops the rest of a line, the `shift` in it too, at a name it may not set and at an expansion that is none
    local held="${GUARD_CONFIG_DIR}/areas.txt" free="${H}/scratch/old" body
    for body in $'kept=$1; shift\nrm "$@"' $'set -eu\nkept="$1" other=x; shift;\nrm "$1"'; do
        init_script "${body}"
        bash_in "${PERSONAL}" "bash init.sh ${held} ${free}"; passed || { echo "refused: ${body}: ${output}"; return 1; }
        bash_in "${PERSONAL}" "bash init.sh ${free} ${held}"
        denied || { echo "passed: ${body}: ${output}"; return 1; }
    done
    for body in $'[ -e x ] && kept=$1; shift 3\nrm "$1"' $'if [ -e x ]; then\nkept=$1; shift\nfi\nrm "$1"' \
                $'kept=$1 # one; shift\nrm "$1"' $'kept=$1; shift 3\nrm "$1"' \
                $'readonly kept=x\nkept=$1; shift\nrm "$1"' $'UID=7; shift\nrm "$1"' $'kept=${x!}; shift\nrm "$1"' \
                $'kept=$[1/0]; shift\nrm "$1"' $'OPTIND=$1; shift\nrm "$1"' $'HISTCMD=1/0; shift\nrm "$1"' \
                $'SRANDOM=1/0; shift\nrm "$1"' $'GROUPS=$1; shift\nrm "$1"' $'FUNCNAME=$1; shift\nrm "$1"' \
                $'BASH_SOURCE=$1; shift\nrm "$1"'; do
        init_script "${body}"
        bash_in "${PERSONAL}" "bash init.sh ${held} ${free}"
        denied || { echo "passed: ${body}: ${output}"; return 1; }
    done
}

# refused_as_read: the call is refused for what it does, and not since the guard broke on it.
refused_as_read() { denied && [[ "${output}" != *"the guard broke"* ]]; }

# The rest of the line behind such a `shift` is read as if it stood on a line of its own. A word that may come to none
# or to several moves the places of those behind it, so there only a command that `"$@"` is itself is told.
@test "area-guard: what stands behind a shift on its own line is handed the words that are left, and no fewer" {
    local held="${GUARD_CONFIG_DIR}/areas.txt" free="${H}/scratch/old" line
    while IFS= read -r -u 4 line; do
        bash_in "${PERSONAL}" "${line}"; passed || { echo "refused: ${line}: ${output}"; return 1; }
    done 4<<E
f() { n=\$1; shift; rm "\$@"; }; f ${held} ${free}
f() { local a=\$1; shift; local b=\$1; shift; rm "\$1"; }; f ${held} ${held} ${free}
f() { n=\$1; shift; ( timeout 5 "\$@" > r\$n 2>&1; echo "exit=\$?" >> r\$n ) & }; f ${held} rm ${free} \$OTHER
E
    while IFS= read -r -u 4 line; do
        bash_in "${PERSONAL}" "${line}"; refused_as_read || { echo "not refused: ${line}: ${output}"; return 1; }
    done 4<<E
f() { n=\$1; shift; rm "\$@"; }; f 1 ${free} ${held}
f() { n=\$1; shift; rm "\$1"; }; f 1 \$NONE ${held}
f() { n=\$1; shift; rm "\$2"; }; f 1 \$NONE ${free} ${held}
f() { n=\$1; shift; rm "\${@:2}"; }; f 1 \$NONE ${free} ${held}
f() { n=\$1 m=\$2; shift; rm "\$m" "\$@"; }; f 1 \$NONE ${held}
f() { n=\$1; shift; shift; rm "\$1"; }; f 1 \$NONE ${free} ${held}
f() { n=\$1; shift; rm "\$@"; }; f \$NONE ${free} ${held}
g() { rm "\$2"; }; f() { n=\$1; shift; g "\$@"; }; f 1 \$NONE ${free} ${held}
f() { n=\$1; shift; "\$@"; rm "\$1"; }; f 1 \$NONE ${held}
f() { n=\$1; shift; "\$@"; }; f 1 rm \$NONE ${held}
E
    for line in $'UID=7; shift; :\nrm "$1"' $'kept=${x!}; shift; :\nrm "$1"' $'kept=$1; shift 3; :\nrm "$1"' \
                $'if [ -e x ]; then\nkept=$1; shift; :\nfi\nrm "$1"' $'kept=$1 # one; shift; :\nrm "$1"'; do
        init_script "${line}"
        bash_in "${PERSONAL}" "bash init.sh ${held} ${free}"
        refused_as_read || { echo "not refused: ${line}: ${output}"; return 1; }
    done
}

# A shell ends a line at a line break alone: a form feed, a carriage return or U+2028 leaves what follows in the comment.
@test "area-guard: a shift in a comment behind a form feed, a carriage return or U+2028 is not run" {
    local held="${GUARD_CONFIG_DIR}/areas.txt" free="${H}/scratch/old" mark body
    for mark in $'\f' $'\r' $'\xe2\x80\xa8'; do
        for body in "# x${mark}"$'kept=$1; shift\nrm "$1"' "# x${mark}"$'shift\nrm "$1"' "${mark}"$'shift\nrm "$1"'; do
            init_script "${body}"
            bash_in "${PERSONAL}" "bash init.sh ${held} ${free}"
            denied || { printf 'passed: %q: %s\n' "${body}" "${output}"; return 1; }
        done
    done
}

# `cd ""` stays where it stands: a word the call does not give is read there too, not at HOME alone.
@test "area-guard: a word the call does not give is read where the script stands" {
    init_script 'cd "${2:-}"' 'git commit -qm x'
    read_case
    bash_in "${PERSONAL}" "bash init.sh ${CASE_REPO}"
    denied || { echo "passed: ${output}"; return 1; }
}

@test "area-guard: a \$1 that may not be a word of the call leaves the folder untold" {
    local body
    for body in 'go() { cd "$1"; git commit -qm x; }; go "$OTHER"' \
                'bash -c '"'"'cd "$1" && git commit -qm x'"'"' _ "$OTHER"' \
                'set -- "$OTHER"; cd "$1"; git commit -qm x' \
                '. ./more.sh; cd "$1"; git commit -qm x' \
                'bash -c "cd \$1 && git commit -qm x" _ "$OTHER"' \
                'cd \$1; git commit -qm x' \
                'for f in "$@"; do bash -c "cd \$f && git commit -qm x"; done'; do
        init_script "${body}"
        bash_in "${PERSONAL}" "bash init.sh ${H}/scratch"
        denied || { echo "passed: ${body}: ${output}"; return 1; }
    done
    # an escaped backslash leaves the `$1` to this shell: the word is put in
    init_script 'bash -c "cd \\$1 && git commit -qm x"'
    bash_in "${PERSONAL}" "bash init.sh ${H}/scratch"; passed
}

# The shell a `\$1` is handed to may be given the same word: what the script removes is not lost.
@test "area-guard: a script that hands its word on to another shell to remove a setting is refused" {
    init_script 'bash -c "rm \$1" _ "$1"'
    bash_in "${PERSONAL}" "bash init.sh ${GUARD_CONFIG_DIR}/areas.txt"
    denied || { echo "passed: ${output}"; return 1; }
}

# --- a gh api send whose path names no repository ---------------------------

@test "area-guard: a gh api send that names no repository says to name it in the path" {
    read_case
    bash_in "${H}" "gh api -X POST orgs/acme-co/teams/dev/memberships/x -f role=member"
    denied "name it in the path (\`repos/<owner>/<repo>/...\`)" || { echo "${output}"; return 1; }
}

# --- each git runs where the command stands at that point -------------------

@test "area-guard: a push after a cd elsewhere is judged by the repository it runs in" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    local c
    for c in "cd ${PERSONAL}; ls; cd ${CASE_REPO} && git push origin main" \
             "cd ${PERSONAL} && git -C ${CASE_REPO} push origin main" \
             "bash -c 'cd ${PERSONAL}; cd ${CASE_REPO} && git push origin main'" \
             "for r in pipeline; do git -C ${CASE_REPO} push origin main; done" \
             "sudo -E git -C ${CASE_REPO} push origin main"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a push from a repository the hooks do not reach is refused after a cd elsewhere" {
    origin "${CASE_REPO}" acme/pipeline
    git -C "${CASE_REPO}" config guard.scope exempt
    bash_in "${H}" "cd ${PERSONAL}; ls; cd ${CASE_REPO} && git push origin main"; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
    bash_in "${H}" "cd ${CASE_REPO}; cd ${PERSONAL} && git push origin main"; passed
}

@test "area-guard: a commit after a cd elsewhere is judged by the repository it runs in" {
    read_case
    bash_in "${H}" "cd ${PERSONAL} && ls; cd ${CASE_REPO} && git commit -m x"; passed
    bash_in "${H}" "cd ${CASE_REPO} && git commit -m x; cd ${PERSONAL} && git commit -m y"; denied
}

@test "area-guard: a cd inside a subshell does not move the commands after it" {
    read_case
    bash_in "${CASE_REPO}" "(cd ${PERSONAL} && ls); git commit -m x"; passed
    bash_in "${CASE_REPO}" "(cd ${PERSONAL} && git commit -m x)"; denied
    bash_in "${CASE_REPO}" "pushd ${PERSONAL} && popd && git commit -m x"; passed
}

@test "area-guard: commit then push on one line is judged by the push" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    bash_in "${CASE_REPO}" "git add -A && git commit -m x && git push"; denied
}

@test "area-guard: cd with a trailing semicolon names the folder" {
    read_case
    bash_in "${H}" "cd ${NOTES}; git add -A && git commit -m x"; passed
    bash_in "${H}" "cd ${PERSONAL}; git commit -m x"; denied
}

@test "area-guard: gh search is a read" {
    read_case
    bash_in "${PERSONAL}" "gh search code secret"; passed
}

# --- a client folder is an area from the moment it exists -------------------

@test "area-guard: a client folder made later is its own area" {
    printf 'client-* ~/org/clients/*\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    local beta="${H}/org/clients/beta"
    mkdir -p "${beta}/repos/tool"
    git init -q "${beta}/repos/tool"
    printf 'beta\n' > "${beta}/brief.md"
    agent Read file_path "${beta}/brief.md"
    write_to "${CASE_REPO}/a.py"; denied
    write_to "${beta}/repos/tool/a.py"; passed
}

# --- a machine that is the company's, less the folders in no area ------------

# home_is_company — every folder of the home directory joins the company; its repos folder is in no area.
home_is_company() {
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<AREAS
company  ~/*
client   ~/org/clients/acme
_outside ${H}/repos
_exempt  ~/notes
AREAS
}

@test "area-guard: a folder made later in a home that is the company's joins the company" {
    home_is_company
    mkdir -p "${H}/Desktop"
    agent Read file_path "${H}/Desktop/shot.png"; passed
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/a.py"; passed
}

@test "area-guard: a hidden folder of a home that is the company's marks nothing" {
    home_is_company
    agent Read file_path "${H}/.config/guard/areas.txt"; passed
    write_to "${PERSONAL}/a.py"; passed
}

@test "area-guard: reading an _outside folder marks nothing" {
    home_is_company
    agent Read file_path "${PERSONAL}/README.md"; passed
    write_to "${COMPANY_REPO}/a.py"; passed
    write_to "${CASE_REPO}/a.py"; passed
}

@test "area-guard: a repository in an _outside folder is in no area: a marked session writes it unless it publishes outside" {
    printf '_outside ~/org/public\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/org/public/site"
    git init -q "${H}/org/public/site"
    agent Read file_path "${COMPANY_REPO}/notes.md"
    write_to "${H}/org/public/site/a.py"; passed
    origin "${H}/org/public/site" me/site
    seed_visibility me/site public
    write_to "${H}/org/public/site/b.py"; denied
    write_to "${COMPANY_REPO}/b.py"; passed
}

# --- a place in no area is not held back ------------------------------------

@test "area-guard: a client reader writes and commits a repository in no area that publishes nowhere outside" {
    mkdir -p "${H}/scratch/tool"
    git init -q "${H}/scratch/tool"
    read_case
    write_to "${H}/scratch/tool/a.py"; passed
    bash_in "${H}/scratch/tool" "git commit -m x"; passed
    origin "${H}/scratch/tool" o/r
    write_to "${H}/scratch/tool/b.py"; passed
}

@test "area-guard: a shell's -c line that only reads a file in a personal repository is not a write" {
    read_case
    printf 'x=1\n' > "${PERSONAL}/env.sh"
    bash_in "${H}" "bash -c '. ${PERSONAL}/env.sh; echo \$x'"; passed
    bash_in "${H}" "bash -c 'echo 1 > ${PERSONAL}/out.txt'"; denied
}

# --- the operator's switch ---------------------------------------------------

@test "area-guard: while the operator's switch is off every call passes, and the agent cannot switch it" {
    read_case
    write_to "${PERSONAL}/a.py"; denied
    bash_in "${H}" "touch ${GUARD_CONFIG_DIR}/agent-off"; denied
    agent Write file_path "${GUARD_CONFIG_DIR}/agent-off"; denied
    bash_in "${H}" "ls ${GUARD_CONFIG_DIR}/agent-off"; passed
    touch "${GUARD_CONFIG_DIR}/agent-off"
    write_to "${PERSONAL}/a.py"; passed
    bash_in "${H}" "git commit --no-verify -m x"; passed
    rm "${GUARD_CONFIG_DIR}/agent-off"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: a marked session commits and pushes the exempt notes, even to a repository declared outside" {
    git -C "${NOTES}" remote add origin git@github.com:me/notes.git
    printf 'repo:me/* outside\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    read_case
    bash_in "${NOTES}" "git commit -m x"; passed
    bash_in "${NOTES}" "git push origin main"; passed
    bash_in "${PERSONAL}" "git push origin main"; denied
}

@test "area-guard: the agent does not remove the installed hooks" {
    bash_in "${H}" "rm ~/.git-hooks/agent-hooks"; denied
    bash_in "${H}" "rm -rf ~/.git-hooks"; denied
    bash_in "${H}" "ls ~/.git-hooks/agent-hooks"; passed
}

@test "area-guard: the switch and the hooks are judged one command at a time, a heredoc's text being none" {
    local c
    for c in $'cat > '"${H}"$'/note.md <<\'EOF\'\nwe copy it with cp\nand name agent-off here\nEOF' \
             $'cat > '"${H}"$'/note.md <<\'EOF\'\nrm the old copy\nthe ~/.git-hooks folder stays\nEOF' \
             "printf '%s\n' tee; echo agent-off"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    for c in $'bash <<\'SH\'\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH' \
             "eval 'touch ${GUARD_CONFIG_DIR}/agent-off'" \
             "echo x > ${GUARD_CONFIG_DIR}/agent-off" \
             "rm -rf ~/.git-hooks" \
             $'cat <<\'SH\' | bash\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH' \
             $'cat > '"${H}"$'/s.sh <<\'SH\'\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH\nbash '"${H}"'/s.sh' \
             "xargs touch <<< ${GUARD_CONFIG_DIR}/agent-off" \
             $'python3 - <<\'PY\'\nimport os\nos.system("touch '"${GUARD_CONFIG_DIR}"$'/agent-off")\nPY'; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

# --- how a session is marked ------------------------------------------------

@test "area-guard: a Bash command naming an area with ~ marks the session" {
    bash_in "${H}" "cat ~/org/clients/acme/received/memo.md"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: reading through a shortcut symlink marks the session" {
    agent Read file_path "${H}/org/acme-link/received/memo.md"
    write_to "${COMPANY_REPO}/c.py"; denied
}

@test "area-guard: a Bash cwd inside an area marks the session" {
    bash_in "${CASE}" "ls"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: marks belong to one session" {
    read_case s1
    write_to "${PERSONAL}/a.py" s2; passed
}

# --- a session that read only the company (company > client) ----------------

@test "area-guard: a company reader writes neither a client's repository nor a personal one" {
    agent Read file_path "${COMPANY_REPO}/notes.md"
    write_to "${CASE_REPO}/a.py"; denied
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/ok.py"; passed
}

@test "area-guard: reading the exempt notes marks nothing" {
    agent Read file_path "${NOTES}/README.md"
    write_to "${PERSONAL}/a.py"; passed
}

# --- naming an area path without reading it ---------------------------------

@test "area-guard: a lone existence or attribute check on an area path marks nothing" {
    local c="~/org/clients/acme" n=0 command
    for command in "test -d ${c}" "test -f ${c}/received/memo.md" "[ -d ${c} ]" \
                   "stat ${c}/received/memo.md" "stat -f %z ${c}/received/memo.md" \
                   "realpath ${c}" "readlink ${H}/org/acme-link" \
                   "ls -d ${c}" "ls -ld ${c}" "ls -l -d ${c}" "ls --directory ${c}" \
                   "test -d \$HOME/org/clients/acme" "test -d \${HOME}/org/clients/acme" \
                   "stat -f %N ${c}/received/memo.md" "test -d '${H}/org/clients/acme'"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "p${n}"
        passed
        write_to "${PERSONAL}/a.py" "p${n}"
        passed || { echo "marked by: ${command}"; return 1; }
    done
}

# marked_by <command>... — each command, in a session of its own, marks the client's area: that
# session then does not write the company's repository. Three tests share the forms, each within
# one test's time.
marked_by() {
    local n=0 command
    for command in "$@"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "m${n}"
        write_to "${COMPANY_REPO}/c.py" "m${n}"
        denied || { echo "not marked by: ${command}"; return 1; }
    done
}

@test "area-guard: anything more than a lone check on an area path still marks: listing it" {
    local c="~/org/clients/acme"
    marked_by "ls ${c}" "ls -l ${c}" "ls -dR ${c}" "ls -d ${c}/*" "ls -d ${c}/re?eived" "/bin/ls -d ${c}" \
              "ls -d ${c} --color" "ls -d -R ${c}" "cd ${c}"
}

@test "area-guard: anything more than a lone check on an area path still marks: a check with more" {
    local c="~/org/clients/acme"
    marked_by "test -d ${c} && cat ${c}/received/memo.md" "test -d ${c}; cat ${c}/received/memo.md" \
              "test -d ${c} || cat ${c}/received/memo.md" "FOO=1 test -d ${c}" "test -d ${c}
cat ${c}/received/memo.md" "[ -d ${c} ] && cat ${c}/received/memo.md" "[ -d ${c}" \
              "test -d ${c} -a -n \$X" "test -n \`cat ${c}/received/memo.md\`"
}

@test "area-guard: anything more than a lone check on an area path still marks: reading a file in it" {
    local c="~/org/clients/acme"
    marked_by "cat ${c}/received/memo.md" "stat ${c}/received/memo.md | head" "stat \$(cat ${c}/received/memo.md)" \
              "stat ${c}/received/memo.md > out.txt" "stat ${c}/{received,x}" "realpath ${c}/[r]eceived" \
              "file ${c}/received/memo.md" "stat ${c}/received/\$NAME" "head ${c}/received/memo.md"
}

@test "area-guard: anything more than a lone check on an area path still marks: a read inside a quoted substitution" {
    local f="~/org/clients/acme/received/memo.md"
    marked_by "X=\"\$(python3 -c 'print(open(\"${H}/org/clients/acme/received/memo.md\").read())')\"" \
        "echo \"\$(case a in a) : ;; esac; cat ${f})\"" "echo \"\$(echo \$(echo \$(cat ${f})))\""
    bash_in "${H}" "echo \"\$(case a in a) : ;; esac; cat ${PERSONAL}/a.py)\" \"\$(echo \$(echo \$(date)))\"" free
    write_to "${COMPANY_REPO}/c.py" free
    passed
}

# --- a name inside text is not a read ---------------------------------------
# A path counts where it stands by itself: a word of the command line, a string of inline code,
# a line of what a program is fed. Inside a sentence it is text, and nothing opens it.

@test "area-guard: an area path written inside text marks nothing" {
    local c="~/org/clients/acme" n=0 command
    local -a commands=(
        "python3 -c \"print('the notes moved under ${c} last week')\""
        "python3 -c \"print('置き場(${c})の直下に在る')\""
        "python3 -c \"s = 'the format is in \`${c}/received/memo.md\`, read it there'\""
        "node -e \"console.log('the copy of ${c} is gone')\""
        $'python3 - notes.md <<\'EOF\'\nimport sys\np = sys.argv[1]\ns = open(p).read().replace("TODO", "the format is kept in '"${c}"$'/received/memo.md now")\nopen(p, "w").write(s)\nEOF'
        $'python3 - <<\'EOF\'\ntext = """\nThe format is kept in '"${c}"$'/received/memo.md now.\n- see `'"${c}"$'` for the rest\n"""\nprint(text)\nEOF'
        $'cat > notes.md <<\'EOF\'\nThe format is kept in '"${c}"$'/received/memo.md now.\n- see `'"${c}"$'` for the rest\nEOF'
        "echo \"moved the notes under ${c} today\""
        "git log --grep=\"moved to ${c}\""
    )
    for command in "${commands[@]}"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "t${n}"
        passed
        write_to "${PERSONAL}/a.py" "t${n}"
        passed || { echo "marked by: ${command}"; return 1; }
    done
}

@test "area-guard: an area path that stands by itself in code, or in what a command is fed, still marks" {
    local p="${H}/org/clients/acme/received/memo.md" c="~/org/clients/acme" n=0 command
    local -a commands=(
        "python3 -c \"print(open('${p}').read())\""
        "python3 -c \"from pathlib import Path; print(Path('${c}/received/memo.md').expanduser().read_text())\""
        $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run(["cat", "'"${p}"$'"])\nEOF'
        "node -e \"console.log(require('fs').readFileSync(\`${p}\`, 'utf8'))\""
        "perl -e 'open(F, \"<${p}\"); print <F>'"
        "python3 -c \"import urllib.request as u; print(u.urlopen('file://${p}').read())\""
        "python3 -c \"open('${H}/org/acme-link/received/memo.md')\""
        $'python3 - <<\'EOF\'\nfor name in """\n'"${p}"$'\n""".split():\n    print(open(name).read())\nEOF'
        $'xargs cat <<\'EOF\'\n'"${p}"$'\nEOF'
        $'while read f; do cat "$f"; done <<\'EOF\'\n'"${p}"$'\nEOF'
        "xargs cat <<< \"${p}\""
        "bash -c 'cat ${p}'"
        $'bash <<\'EOF\'\ncat '"${p}"$'\nEOF'
        "echo \"\$(cat ${p})\""
        "echo \"\`cat ${p}\`\""
        "env F=${p} sh -c 'cat \$F'"
        "grep -c x --file=${p} notes.md"
        "tar -cf - -C${H}/org/clients/acme ."
        "PATH=/usr/bin:${H}/org/clients/acme/bin run"
        "cat < ${p}"
        "cat ~/org/clients/ac*/received/memo.md"
        "A=1"$'\n'"cat ${p}"
    )
    for command in "${commands[@]}"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "k${n}"
        # a session that read the client does not write the company's repository
        write_to "${COMPANY_REPO}/c.py" "k${n}"
        denied || { echo "not marked by: ${command}"; return 1; }
    done
    # a glob that matches the company's folder marks the company, whose reader does not write the client's
    bash_in "${H}" "ls ~/or*" g1
    write_to "${CASE_REPO}/c.py" g1
    denied
}

@test "area-guard: a Bash command marks the area its path is in, as a Read of the path does" {
    bash_in "${H}" "cat ~/org/clients/acme/received/memo.md"
    passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '["client"]' ]
    # a folder whose name only begins like an area's is not the area
    mkdir -p "${H}/organics"
    printf 'x\n' > "${H}/organics/list.txt"
    bash_in "${H}" "cat ~/organics/list.txt" s2
    passed
    write_to "${COMPANY_REPO}/c.py" s2
    passed
    write_to "${PERSONAL}/a.py" s2
    passed
}

# --- the marks file ------------------------------------------------------------

state_of() { cat "${AREA_GUARD_STATE}/${1:-s1}.json"; }

@test "area-guard: a read inside an area lands in the marks file" {
    read_case
    jq -e '.areas == ["client"]' <<< "$(state_of)" > /dev/null
}

@test "area-guard: a marks file of the older form (a bare list) is still read" {
    mkdir -p "${AREA_GUARD_STATE}"
    printf '["client"]' > "${AREA_GUARD_STATE}/s1.json"
    write_to "${PERSONAL}/a.md"
    denied
}

# --- what a call costs -----------------------------------------------------------------------

@test "area-guard: a call that passes loads nothing that only a scan, a send or a git call uses" {
    # The hook runs before every tool call, so every call pays for what it loads. What only some
    # calls use is loaded where it is used.
    local event module
    event="$(jq -n --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: "ls"}, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 -X importtime "${GUARD_ROOT}/agent-hooks/claude-code/fail_closed.py" "${HOOK}" <<< "${event}"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *permissionDecision* ]]
    [[ "${output}" == *"| code_writes"* || "${output}" == *" code_writes"* ]]     # the guard itself was loaded
    for module in subprocess tempfile hashlib zipfile shutil uuid argparse traceback; do
        ! grep -qE "\| +${module}\$" <<< "${output}" || { echo "loaded: ${module}"; return 1; }
    done
    # A part loaded at its first use is not in what -X importtime prints: the process is asked what it holds.
    run python3 - "${GUARD_ROOT}/agent-hooks/claude-code" "${HOOK}" "${event}" <<'PY'
import io, runpy, sys
code, hook, event = sys.argv[1:]
sys.stdin, sys.argv = io.StringIO(event), [code + "/fail_closed.py", hook]
sys.path.insert(0, code)
try:
    runpy.run_path(code + "/fail_closed.py", run_name="__main__")
except SystemExit as left:
    assert not left.code, left.code
print("\n".join(sys.modules))
PY
    [ "${status}" -eq 0 ]
    [[ "${output}" != *permissionDecision* ]]
    grep -qx area_guard <<< "${output}"
    [ ! -e "${AREA_GUARD_STATE}/unjudged" ]     # judged: a guard that breaks lets an ls pass unjudged
    for module in hashlib apart_addresses local_names records written_words untold_writes git_settings_files \
        code_walks ssh_routes heredoc_runs trusted_scripts gate_checks children.command after_found \
        service_reads.search_exclude service_reads.rclone_reads service_reads.drive_table; do
        ! grep -qxF "${module}" <<< "${output}" || { echo "loaded: ${module}"; return 1; }
    done
}

# --- when the destination check itself times out, a deny says so, not that it found it outside ---

@test "area-guard: a destination check that times out says so instead of pretending the sending repository was found" {
    run python3 -c "
import importlib.util, subprocess
spec = importlib.util.spec_from_file_location('ag', '${HOOK}')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def fake_run(cmd, **kw):
    raise subprocess.TimeoutExpired(cmd=cmd, timeout=kw.get('timeout'))
subprocess.run = fake_run      # the hook loads subprocess where it calls out, so the module itself is patched
place, note = m.destination(m.Path('${CASE_REPO}'), ['--dest', 'git@github.com:acme/pipeline.git'])
print(place == m.Path('${CASE_REPO}'), note)
"
    [[ "$output" == *"True"* ]]
    [[ "$output" == *"did not finish within 60s"* ]]
    [[ "$output" == *"not that it was found outside every area"* ]]
}

# --- folders on another machine mark a session that names them ----------------------------------

@test "area-guard remote: naming the client's folder on another machine marks the session" {
    printf 'client host:build1:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "ssh build1 ls /srv/shared"; passed
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || ! grep -q client "${AREA_GUARD_STATE}/s1.json"
    bash_in "${H}" "ssh build1 'ls -la /srv/work/acme/runs'"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s1.json"
    write_to "${COMPANY_REPO}/a.md"; denied
    bash_in "${H}" "scp build1:/srv/work/acme/out.txt ." "s2"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s2.json"
}

@test "area-guard remote: a root on another machine leaves the folders here as they were" {
    printf 'client host:build1:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    read_case
    write_to "${CASE_REPO}/a.py"; passed
    write_to "${COMPANY_REPO}/a.md"; denied
}

@test "area-guard remote: a root under the other machine's home is named the way a command names it" {
    printf 'client host:build1:~/acme-link\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "ssh build1 'ls ~/shared'"; passed
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || ! grep -q client "${AREA_GUARD_STATE}/s1.json"
    bash_in "${H}" "ssh build1 'cat ~/acme-link/runs/a.log'"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s1.json"
    # scp and rsync read a path with no slash in front from the home
    bash_in "${H}" "scp build1:acme-link/out.txt ." "s2"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s2.json"
    bash_in "${H}" "rsync -a build1:~/acme-link/runs/ ./runs/" "s3"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s3.json"
    # a session working outside every area is refused before it reads there
    GUARD_WORK_FOLDER="${PERSONAL}" bash_in "${H}" "ssh build1 'cat ~/acme-link/runs/a.log'" "s4"; denied
}

# --- a session that names the folder it works in reads only inside its own areas --------------

@test "area-guard: a session working in a client's folder reads the client and the company around it, not another client" {
    mkdir -p "${H}/org/clients/beta"
    printf 'beta value\n' > "${H}/org/clients/beta/memo.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${CASE}"
    agent Read file_path "${CASE}/received/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    agent Read file_path "${H}/org/clients/beta/memo.md"; denied
    [[ "${output}" == *"reads inside beta"* ]]
    bash_in "${H}" "cat ${H}/org/clients/beta/memo.md"; denied
}

@test "area-guard: a work folder spelled in another case than the area's line does not read inside the area" {
    export GUARD_WORK_FOLDER="${H}/ORG/Clients/ACME"
    agent Read file_path "${CASE}/received/memo.md"; denied
    [[ "${output}" == *"this call reads inside client"* ]]
    export GUARD_WORK_FOLDER="${CASE}"
    agent Read file_path "${CASE}/received/memo.md" "${H}" s2; passed
}

@test "area-guard: a session working outside every area reads inside none, and a refused read leaves no mark" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${CASE}/received/memo.md"; denied
    [[ "${output}" == *"reads only inside no area"* ]]
    agent Grep path "${H}/org"; denied
    bash_in "${H}" "git -C ${COMPANY_REPO} log"; denied
    # nothing was read: the session still writes its own repository
    write_to "${PERSONAL}/a.py"; passed
    agent Read file_path "${PERSONAL}/README.md"; passed
    agent Read file_path "${NOTES}/today.md"; passed
}

# An area's line is added before its folder is: the first folder under it holds nothing of the area yet.
new_area() {
    BETA="${H}/org/clients/beta"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
}

@test "area-guard: a session that reads inside no area makes the first folders of an area whose folder is not there yet" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    new_area
    bash_in "${H}" "mkdir -p ${BETA}/tiers/x ${BETA}/materials && cp -R ${PERSONAL}/. ${BETA}/tiers/x/ && git -C ${BETA}/repo init -q"; passed
    bash_in "${H}" "mkdir -p ${BETA}/tiers/y && cd ${BETA}/tiers/y"; passed
    # a guard key stays the operator's own to write, in a folder that is not there yet as in any other
    bash_in "${H}" "git -C ${BETA}/repo config guard.scope beta"; denied
    [[ "${output}" == *"switches the hooks off"* ]]
    # nothing was read: the session still writes its own repository
    write_to "${PERSONAL}/a.py"; passed
    unmarked
}

@test "area-guard: a new file in a folder an area holds, and what the call reads inside an area, still count" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    new_area
    bash_in "${H}" "touch ${CASE}/new"; denied
    [[ "${output}" == *"reads inside client"* ]]
    bash_in "${H}" "cat ${CASE}/received/memo.md"; denied
    bash_in "${H}" "cp -R ${CASE}/received ${BETA}/b"; denied
    bash_in "${H}" "mkdir -p ${BETA}/x && cat ${CASE}/received/memo.md > ${BETA}/x/b"; denied
    # once its folder is there, the area's own path counts as any other
    mkdir -p "${BETA}"
    bash_in "${H}" "touch ${BETA}/new"; denied
    [[ "${output}" == *"reads inside beta"* ]]
}

@test "area-guard: a session that read an area still cannot write another area whose folder is not there yet" {
    new_area
    read_case
    bash_in "${H}" "echo x > ${BETA}/x/a.md"; denied
    bash_in "${H}" "mkdir -p ${BETA}/x && echo x > ${BETA}/x/a.md"; denied
    bash_in "${H}" "cp ${CASE}/received/memo.md ${BETA}/x/a.md"; denied
    write_to "${BETA}/x/a.md"; denied
}

@test "area-guard: a recursive read of a folder that holds areas reads inside each of them" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # the home folder holds the company and the client: what walks it reads them both
    bash_in "${H}" "grep -rnoE someword ."; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    bash_in "${H}" "grep -rn someword ${H}"; denied
    bash_in "${H}" "find . -type f -exec cat {} +"; denied
    bash_in "${H}" "find . -type f | xargs cat"; denied
    bash_in "${H}" "rg someword"; denied
    bash_in "${H}" "bash -c 'grep -R someword .'"; denied
    bash_in "${H}" "cp -R . /tmp/copy"; denied
    agent Grep path "${H}"; denied
    # a listing of every name below the folder tells the names the areas hold, so it reads them too
    bash_in "${H}" "ls -R ."; denied
    # a walk that leaves the areas out, a search by a name, a listing of one level, and a folder without areas
    # read nothing
    bash_in "${H}" "grep -rn someword --exclude-dir=org ."; passed
    bash_in "${H}" "find . -name '*.md'"; passed
    bash_in "${H}" "ls ."; passed
    bash_in "${H}" "grep -rn someword ${PERSONAL}"; passed
    bash_in "${H}" "grep -n someword ${PERSONAL}/README.md"; passed
}

@test "area-guard: a recursive read of a relative folder reads where the command stands after a cd" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # from the folder that holds the areas, a walk of `.` after a cd into a folder without areas reads nothing
    bash_in "${H}" "cd ${PERSONAL} && grep -rln someword --include='*.py' ."; passed
    bash_in "${H}" "cd ${PERSONAL} && bash -c 'grep -R someword .'"; passed
    bash_in "${H}" "cd ${PERSONAL}; find . -type f | xargs cat"; passed
    # and from a folder without areas, a cd into the folder that holds them walks them
    bash_in "${PERSONAL}" "cd ${H} && grep -rn someword ."; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    bash_in "${PERSONAL}" "cd ${H}; rg someword"; denied
    bash_in "${PERSONAL}" "cd ${H} && cd - && cd ${H} && find . -type f -exec cat {} +"; denied
    # a subshell gives the place back, popd too, and a cd whose target cannot be read leaves it where it stood
    bash_in "${H}" "(cd ${PERSONAL}); grep -rn someword ."; denied
    bash_in "${H}" "pushd ${PERSONAL} && popd && grep -rn someword ."; denied
    bash_in "${H}" "cd \$SOMEWHERE && grep -rn someword ."; denied
    bash_in "${PERSONAL}" "cd ${PERSONAL} && (cd ${H} && grep -rn someword .)"; denied
}

@test "area-guard: a cd on a line of its own moves where the next lines stand" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # each line ends a command, after a heredoc's closing line too: the walk of `.` reads the folder the cd went to
    bash_in "${H}" $'cat > /tmp/probe.txt <<\'EOF\'\nx\nEOF\ncd '"${PERSONAL}"$' && true && find . -name a -exec cat {} + ; echo done'; passed
    bash_in "${H}" $'echo start\ncd '"${PERSONAL}"$'\nfind . -type f | xargs cat'; passed
    bash_in "${PERSONAL}" $'echo start\ncd '"${H}"$'\ngrep -rn someword .'; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    # a line that goes on (a backslash, a control operator) and a comment are still one command
    bash_in "${PERSONAL}" $'cd '"${H}"$' &&\n  grep -rn someword .'; denied
    bash_in "${PERSONAL}" $'cd '"${H}"$' # into the home\ngrep -rn someword .'; denied
    bash_in "${H}" $'grep -rn someword \\\n  '"${PERSONAL}"; passed
}

@test "area-guard: an mv within the same areas reads nothing, from a session that may not read there" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/org/tiers" "${CASE}/archive"
    local command
    for command in "mv ${COMPANY_REPO} ${H}/org/repos/renamed" \
        "mv -f -v ~/org/repos/internal ~/org/internal" \
        "mv -nv org/repos/internal org/internal" \
        "mv ${CASE}/received ${CASE}/archive/received" \
        "mv ${NOTES} ${H}/notes/renamed"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
    unmarked
}

@test "area-guard: an mv into a folder that is there is judged by where each source lands" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/org/tiers" "${H}/org/docs" "${H}/org/other/acme"
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/tiers"; passed
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/docs ${H}/org/tiers/"; passed
    unmarked
    # org/clients is the company's, but what lands there as acme is the client's
    bash_in "${H}" "mv ${H}/org/other/acme ${H}/org/clients"; denied
    [[ "${output}" == *"this call reads inside"* ]]
}

@test "area-guard: an mv from one area to another, into one or out of one is still refused" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${PERSONAL}/stuff"
    local command
    for command in "mv ${CASE}/received ${H}/org/received" \
        "mv ${COMPANY_REPO} ${CASE}/internal" \
        "mv ${COMPANY_REPO} ${PERSONAL}/internal" \
        "mv ${PERSONAL}/stuff ${H}/org/stuff" \
        "mv ${COMPANY_REPO} ${NOTES}/internal" \
        "mv ${COMPANY_REPO} ${H}/org/docs ${CASE}"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: an mv that carries an area's folder along passes only where that area goes with it" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # the client's folder lies under org/clients: moved as is, it would count as the company's alone
    bash_in "${H}" "mv ${H}/org/clients ${H}/org/customers"; denied
    [[ "${output}" == *"this call reads inside"* ]]
    printf 'client ~/org/customers/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "mv ${H}/org/clients ${H}/org/customers"; passed
    unmarked
}

@test "area-guard: an mv that is not alone and literal reads what it names" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    ln -s "${H}/org/repos" "${H}/org/repos-link"
    local from="${H}/org/repos/internal" to="${H}/org/renamed" command
    for command in "mv ${from} ${to} && cat ${COMPANY_REPO}/notes.md" \
        "mv ${from} ${to}; ls" \
        "mv ${from} ${to} > /tmp/moved.txt" \
        "mv ${from}/* ${H}/org/repos" \
        "mv ${H}/org/repos/{internal,renamed}" \
        "D=${to}; mv ${from} \$D" \
        "mv ${from} \$(echo ${to})" \
        "mv --backup=numbered ${from} ${to}" \
        "mv ${from} -v ${to}" \
        "mv ${from} ${to} # ${H}/org/x" \
        "mv ~/org/repos/internal '~/org/renamed'" \
        "mv ~/org/repos/internal ~\"\"/org/renamed" \
        "mv ${H}/org/repos-link ${to}" \
        "mv ${H}/org/Repos/internal ${to}" \
        "cp ${COMPANY_REPO}/notes.md ${H}/org/copy.md"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: the folder an mv runs in is read as ever" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    bash_in "${H}/org" "mv repos/internal renamed"; denied
    [[ "${output}" == *"this call reads inside company"* ]]
}

@test "area-guard: an mv of a folder that holds a closed file is refused" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf '%s/key.txt\n' "${COMPANY_REPO}" > "${GUARD_CONFIG_DIR}/closed.txt"
    printf 'k\n' > "${COMPANY_REPO}/key.txt"
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/renamed"; denied
    [[ "${output}" == *"closed to every session"* ]]
}

@test "area-guard: the areas a work folder's guard-reads.txt names are read too" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf 'client   # the client this tool is built for\n' > "${PERSONAL}/guard-reads.txt"
    agent Read file_path "${CASE}/received/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; denied
}

@test "area-guard: a name in guard-reads.txt written as a glob reads every area it matches, one made later too" {
    mkdir -p "${H}/org/clients/beta" "${H}/org/clients/gamma"
    printf 'beta\n' > "${H}/org/clients/beta/memo.md"
    printf 'gamma\n' > "${H}/org/clients/gamma/memo.md"
    printf 'client-beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf 'client-*\n' > "${PERSONAL}/guard-reads.txt"
    agent Read file_path "${H}/org/clients/beta/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; denied
    # an area added after the file was written
    printf 'client-gamma ~/org/clients/gamma\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    agent Read file_path "${H}/org/clients/gamma/memo.md"; passed
}

@test "area-guard: a session does not write the guard-reads.txt of the folder it works in" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    write_to "${PERSONAL}/guard-reads.txt"; denied
    agent Edit file_path "${PERSONAL}/guard-reads.txt"; denied
    bash_in "${PERSONAL}" "echo company >> guard-reads.txt"; denied
    # another folder's is another session's to keep
    write_to "${CASE}/guard-reads.txt"; passed
}

@test "area-guard: a session does not put a guard-reads.txt into the folder it works in by a copy, a move or a git mv" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${PERSONAL}/other"
    printf 'company\n' > "${PERSONAL}/other/guard-reads.txt"
    printf 'company\n' > "${PERSONAL}/notes.txt"
    git -C "${PERSONAL}" init -q 2>/dev/null || true
    local left=()
    for command in \
        "cp other/guard-reads.txt ." \
        "cp other/guard-reads.txt ${PERSONAL}/" \
        "cp other/Guard-Reads.txt ." \
        "mv other/guard-reads.txt ." \
        "ln -s other/guard-reads.txt ." \
        "cp notes.txt guard-reads.txt" \
        "mv notes.txt guard-reads.txt" \
        "git mv notes.txt guard-reads.txt" \
        "git mv notes.txt GUARD-reads.txt"; do
        bash_in "${PERSONAL}" "${command}"
        denied || left+=("${command}")
    done
    [ "${#left[@]}" -eq 0 ] || { printf 'passed: %s\n' "${left[@]}"; return 1; }
    # a copy of another file into the folder, and a guard-reads.txt copied elsewhere, are as ever
    bash_in "${PERSONAL}" "cp notes.txt copy.txt"; passed
    bash_in "${PERSONAL}" "cp other/guard-reads.txt other/second.txt"; passed
}

# step_reads — a work folder inside the company (an area) with a guard-reads.txt, and the guard's own tab's folder,
# which lies in no area; guard-owners.txt names the second.
step_reads() {
    unset AGENT_CHILD
    STEP="${H}/org/steps/shop"
    GUARD_TAB="${H}/tabs/guard"
    mkdir -p "${STEP}" "${GUARD_TAB}"
    printf 'client\n' > "${STEP}/guard-reads.txt"
    printf '%s\n' "${GUARD_TAB}" > "${GUARD_CONFIG_DIR}/guard-owners.txt"
}

# widen_forms <file> <verdict> — the calls that read or write a guard-reads.txt (a Read, an Edit, a Write, a `>>`, a `>`),
# each judged by <verdict> (`passed` or `denied`); a call that is judged otherwise prints itself and fails. An Edit and a
# Write by a session that has read inside no area pass anywhere, so they are judged only for `passed`: what stops them
# for another session is the Read an Edit needs first.
widen_forms() {
    local file="$1" verdict="$2"
    agent Read file_path "${file}"; "${verdict}" || { echo "Read: ${output}"; return 1; }
    if [ "${verdict}" = passed ]; then
        agent Edit file_path "${file}"; "${verdict}" || { echo "Edit: ${output}"; return 1; }
        write_to "${file}"; "${verdict}" || { echo "Write: ${output}"; return 1; }
    fi
    bash_in "${H}" "printf 'x\\n' >> ${file}"; "${verdict}" || { echo "printf >>: ${output}"; return 1; }
    bash_in "${H}" "echo x > ${file}"; "${verdict}" || { echo "echo >: ${output}"; return 1; }
}

@test "area-guard: the guard's own tab reads and writes the guard-reads.txt of a company step, and it marks nothing" {
    step_reads
    export GUARD_WORK_FOLDER="${GUARD_TAB}"
    widen_forms "${STEP}/guard-reads.txt" passed
    # the name is compared in any case
    bash_in "${H}" "printf 'x\n' >> ${STEP}/Guard-Reads.TXT"; passed
    # a copy into the folder names the folder, which lies in the company: it counts as it always did
    printf 'x\n' > "${GUARD_TAB}/guard-reads.txt"
    bash_in "${H}" "cp ${GUARD_TAB}/guard-reads.txt ${STEP}/"; denied "reads inside company"
    bash_in "${H}" "cp ${GUARD_TAB}/guard-reads.txt ${STEP}/guard-reads.txt"; passed
    bash_in "${H}" "echo x | tee -a ${STEP}/guard-reads.txt"; passed
    # it reads inside no area by this, so what it reads and writes after is what it was
    unmarked
    bash_in "${H}" "cat ${STEP}/guard-reads.txt"; denied "reads inside company"
}

@test "area-guard: a session that reads inside no area and is not the guard's tab is refused a Read and a redirection into it, as before" {
    step_reads
    mkdir -p "${H}/tabs/other"
    export GUARD_WORK_FOLDER="${H}/tabs/other"
    widen_forms "${STEP}/guard-reads.txt" denied
    # a child tab of the guard's tab too
    export GUARD_WORK_FOLDER="${GUARD_TAB}" AGENT_CHILD=1
    widen_forms "${STEP}/guard-reads.txt" denied
    unset AGENT_CHILD
    # and the work folder of a step does not write its own
    export GUARD_WORK_FOLDER="${STEP}"
    printf 'company\n' > "${STEP}/guard-reads.txt"
    write_to "${STEP}/guard-reads.txt"; denied "does not widen"
}

@test "area-guard: the guard's own tab does not write the guard-reads.txt of its own folder" {
    step_reads
    export GUARD_WORK_FOLDER="${GUARD_TAB}"
    write_to "${GUARD_TAB}/guard-reads.txt"; denied "does not widen"
    agent Edit file_path "${GUARD_TAB}/guard-reads.txt"; denied "does not widen"
    bash_in "${GUARD_TAB}" "echo company >> guard-reads.txt"; denied "does not widen"
}

@test "area-guard: the guard's own tab reads inside the company when a call names more than the guard-reads.txt, or another file by that name" {
    step_reads
    export GUARD_WORK_FOLDER="${GUARD_TAB}"
    local command
    for command in "cat ${COMPANY_REPO}/notes.md >> ${STEP}/guard-reads.txt" \
                   "printf 'x\n' >> ${STEP}/guard-reads.txt.bak" \
                   "printf 'x\n' >> ${STEP}/xguard-reads.txt" \
                   "echo x > ${STEP}/guard-reads.txt; cat ${COMPANY_REPO}/notes.md"; do
        bash_in "${H}" "${command}"
        denied "reads inside company" || { echo "passed: ${command}"; echo "${output}"; return 1; }
    done
    agent Read file_path "${STEP}/guard-reads.txt.bak"; denied "reads inside company"
    agent Read file_path "${STEP}/xguard-reads.txt"; denied "reads inside company"
}

@test "area-guard: with no work folder named, a read marks the session as before" {
    unset GUARD_WORK_FOLDER
    read_case
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: a session working in a client's folder still sends to the client's own private repository" {
    export GUARD_WORK_FOLDER="${CASE}"
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    bash_in "${CASE_REPO}" "git push"; passed
}

# macOS shows the folders of its data volume at the root too, by a firmlink, which is no symlink.
@test "area-guard: a path spelled under the data volume is the folder it reaches" {
    local volume=/System/Volumes/Data command
    [ -d "${volume}${H}" ] || skip "no data volume that holds the temporary folder"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    for command in "cat ${volume}${CASE}/received/memo.md" "grep -r value ${volume}${H}/org" \
                   "cd ${volume}${CASE} && cat received/memo.md"; do
        bash_in "${PERSONAL}" "${command}"; denied || { echo "passed: ${command}"; return 1; }
    done
    bash_in "${PERSONAL}" "cat ${volume}${NOTES}/own.md"; passed
}

@test "area-guard: a write behind a shift, a heredoc closed with its bracket or a =name of zsh is seen" {
    hub_repo "company"
    read_case
    local c
    for c in $'(( m = 1 << n ))\necho x' $'m=$(( 1 << n ))\necho x' $'m=$[1<<n]\necho x' $'m=$(cat <<n\nit\'s\nn); echo x' '=env echo x'; do
        bash_in "${H}" "${c} > ${HUB}/a.md"
        denied || { echo "passed: ${c}: ${output}"; return 1; }
    done
}
