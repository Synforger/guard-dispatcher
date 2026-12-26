#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: what a script asks to write, handoff folders, and text held to an area's word list.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats, area-guard-switch-off.bats, area-guard-writes.bats.

load ../../_internal/helpers
load _internal/area-guard

# --- a script asks before it writes where its arguments say ----------------------

# may_write <session> <path>... — ask the guard as a script would, from HOME.
may_write() { run bash -c 'cd "$1" && shift && python3 "$@"' _ "${H}" "${HOOK}" may-write "$@"; }

@test "area-guard may-write: a session with no marks may write anywhere" {
    may_write s1 "${COMPANY_REPO}/notes.md" "${CASE_REPO}/a.md" "${PERSONAL}/a.md"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "area-guard may-write: the answer is the one an Edit of the path gets" {
    read_case
    local target
    for target in "${CASE_REPO}/a.md" "${NOTES}/journal/a.md" "${H}/scratch/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "refused: ${target}"; return 1; }
        write_to "${target}"; passed
    done
    for target in "${COMPANY_REPO}/journal/a.md" "${PERSONAL}/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 1 ] || { echo "allowed: ${target}"; return 1; }
        [[ "${output}" == *"has read inside client"*"cannot write ${target}"* ]]
        write_to "${target}"; denied
    done
}

@test "area-guard may-write: one refused path refuses the call and names only that path" {
    read_case
    may_write s1 "${CASE_REPO}/a.md" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 1 ]
    [ "$(printf '%s\n' "${output}" | wc -l | tr -d ' ')" = "1" ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/a.md"* ]]
}

@test "area-guard may-write: a relative path resolves where the script runs, not where the session stands" {
    read_case
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${COMPANY_REPO}" "${HOOK}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/journal/a.md"* ]]
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${CASE_REPO}" "${HOOK}"
    [ "${status}" -eq 0 ]
}

@test "area-guard may-write: it only answers (no mark is added, another session is not judged by these marks)" {
    read_case
    local before; before="$(cat "${AREA_GUARD_STATE}/s1.json")"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    may_write s2 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    may_write s2 "${CASE}/received/memo.md"; [ "${status}" -eq 0 ]
    [ "$(cat "${AREA_GUARD_STATE}/s1.json")" = "${before}" ]
    [ ! -e "${AREA_GUARD_STATE}/s2.json" ]
}

@test "area-guard may-write: with the operator's switch off, or with no areas, every path may be written" {
    read_case
    touch "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    rm "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
}

@test "area-guard may-write: a call that names no session or no path is a usage error, not a yes" {
    local args
    for args in "may-write" "may-write s1" "can-write s1 ${COMPANY_REPO}/a.md"; do
        run hook_entry "${HOOK}" ${args}
        [ "${status}" -eq 2 ] || { echo "status ${status}: ${args}"; return 1; }
        [[ "${output}" == *"usage:"* ]]
    done
    run python3 "${HOOK}" may-write "" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 2 ]
}

# --- a handoff folder: the notes a marked session leaves for the next one -----------------------

BETA_TEXT="the beta fixture lists eleven sensors along the north wall"

# handoff_setup — a sibling client (beta) with a document of its own, a team folder inside the acme
# client that is a git repository with a journal, and handoff.txt naming that journal through $TEAM.
# The session then reads both clients: it may write nowhere inside either.
handoff_setup() {
    TEAM_REPO="${CASE}/team"
    JOURNAL="${TEAM_REPO}/journal"
    mkdir -p "${H}/org/clients/beta" "${JOURNAL}"
    printf '%s\n' "${BETA_TEXT}" > "${H}/org/clients/beta/plan.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git init -q "${TEAM_REPO}"
    printf 'rules\n' > "${TEAM_REPO}/rules.md"
    git -C "${TEAM_REPO}" add rules.md
    git -C "${TEAM_REPO}" -c user.name=t -c user.email=t@example.invalid commit -qm init
    printf '%s\n' '~/org/clients/$TEAM/team/journal' > "${GUARD_CONFIG_DIR}/handoff.txt"
    export TEAM=acme GUARD_CORPUS_MAX_AGE=0
    read_case
    agent Read file_path "${H}/org/clients/beta/plan.md"
    passed
}

@test "area-guard handoff: a session marked by two clients writes its own words into its handoff folder" {
    handoff_setup
    write_to "${TEAM_REPO}/rules.md"; denied
    write_text "${JOURNAL}/2026-10-19/session-01.md" "I read the sibling client's notes by mistake; the next session redoes the fix."
    passed
}

@test "area-guard handoff: a copy of another client's document is refused there, and an Edit is judged the same" {
    handoff_setup
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    [[ "${output}" == *"handoff folder"* ]]
    local event
    event="$(jq -n --arg p "${JOURNAL}/s.md" --arg n "notes: ${BETA_TEXT}" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Edit", tool_input: {file_path: $p, old_string: "a", new_string: $n},
          cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
    denied
}

@test "area-guard handoff: a copy is still refused when two areas each hold a root of the other" {
    handoff_setup
    # a folder of the company's inside the client: neither area is around the other now
    printf 'company ~/org/clients/acme/from-tabs\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    write_text "${JOURNAL}/s.md" "my own words"; passed
}

@test "area-guard handoff: the rest of the repository, a session without the variable, and .. stay refused" {
    handoff_setup
    write_text "${TEAM_REPO}/rules.md" "my own words"; denied
    write_text "${TEAM_REPO}/plans/next.md" "my own words"; denied
    [[ "${output}" != *"handoff.txt names"* ]]
    unset TEAM
    write_text "${JOURNAL}/s.md" "my own words"; denied
    # the refusal names the variable the session lacks, so a renamed one does not go unseen
    [[ "${output}" == *'handoff.txt names $TEAM, which this session does not have'* ]]
    export TEAM=../clients/acme
    write_text "${JOURNAL}/s.md" "my own words"; denied
}

@test "area-guard handoff: a commit passes when every change lies in the handoff folder and passes the scan" {
    handoff_setup
    mkdir -p "${JOURNAL}/2026-10-19"
    printf 'my own words about the session\n' > "${JOURNAL}/2026-10-19/session-01.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; passed
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"
    denied
    [[ "${output}" == *"passes only as a handoff"* ]]
    git -C "${TEAM_REPO}" checkout -q rules.md
    printf 'notes: %s\n' "${BETA_TEXT}" > "${JOURNAL}/2026-10-19/session-02.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; denied
}

@test "area-guard handoff: only what the commit takes is read, not what it leaves in the working tree" {
    handoff_setup
    mkdir -p "${JOURNAL}/d" "${TEAM_REPO}/_scratch"
    printf 'my own words\n' > "${JOURNAL}/d/s.md"
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    printf 'log\n' > "${TEAM_REPO}/_scratch/x.log"
    bash_in "${TEAM_REPO}" "git add journal/d && git commit -m journal"; passed
    git -C "${TEAM_REPO}" add journal/d
    bash_in "${TEAM_REPO}" "git commit -m journal"; passed
    bash_in "${TEAM_REPO}" "git commit -m journal -- journal/d"; passed
    # what the commit takes outside the folder: -a, an add of everything or of a path outside, a path named
    for command in "git commit -a -m journal" "git add -A && git commit -m journal" \
                   "git add _scratch && git commit -m journal" "git commit -m journal -- rules.md"; do
        bash_in "${TEAM_REPO}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # a command that does not say what it takes counts every change, as does anything staged outside
    bash_in "${TEAM_REPO}" "cd . && git add journal/d && git commit -m journal"; denied
    git -C "${TEAM_REPO}" add rules.md
    bash_in "${TEAM_REPO}" "git commit -m journal"; denied
}

@test "area-guard handoff: may-write counts the handoff folder as writable and says its text is scanned" {
    handoff_setup
    may_write s1 "${JOURNAL}/a.md"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"is in a handoff folder"* ]]
    may_write s1 "${TEAM_REPO}/rules.md"; [ "${status}" -eq 1 ]
}

# --- what is written into an area is held to that area's word list ------------------------------
# An area that keeps a word list of its own beside the operator's (`company.txt`) holds what an
# agent writes into its folders to it, as a send to that area is: by an Edit or a Write, and by a
# command that writes there (a redirection, sed -i, a program's code).

area_words() {
    mkdir -p "${H}/.config/anon-words"
    printf 'handlename\n' > "${H}/.config/anon-words/master.txt"
    printf 'handlename\n' > "${H}/.config/anon-words/company.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
}

@test "area-guard: a word of an area's own list is not written into its folders, however it is written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"HandleName research\"\n"}')"
    denied
    [[ "${output}" == *"company.txt"* && "${output}" == *"HandleName"* ]]
    call Edit "$(jq -n --arg f "${CASE}/received/memo.md" '{file_path: $f, old_string: "client", new_string: "handlename client"}')"
    denied
    local command
    for command in "printf 'by handlename\n' > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY'; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: what holds no listed word, what goes elsewhere, and an area with no list of its own are written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"research\"\n"}')"
    passed
    call Write "$(jq -n --arg f "${PERSONAL}/a.md" '{file_path: $f, content: "handlename\n"}')"
    passed
    bash_in "${H}" "grep -c handlename ${COMPANY_REPO}/notes.md"
    [ "${status}" -eq 0 ] && [[ "${output}" != *'"deny"'* ]]
    rm "${H}/.config/anon-words/company.txt"
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    passed
}

@test "area-guard: a folder the line goes to is put where it writes, as pwd writes it" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    local command
    for command in "cd ${H}/tmp/agents-handlename && pwd > ${COMPANY_REPO}/where.txt" \
                   "cd ${H}/tmp/agents-handlename && env > ${COMPANY_REPO}/where.txt"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    bash_in "${H}" "cd ${H}/tmp && pwd > ${COMPANY_REPO}/where.txt"
    passed
}

@test "area-guard: the commands after the last write into the area, a copy's folders and the files a program writes the content of are not read for its words" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cd ${COMPANY_REPO} && sed -n 1,10p ${H}/tmp/agents-handlename/x.md > memo.md" \
                   "cat ${H}/tmp/agents-handlename/x.md | sed s/a/b/ > ${COMPANY_REPO}/m.toml" \
                   "head -n 3 ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/inside/' ${COMPANY_REPO}/notes.md && handlename-build --out ${H}/tmp/agents-handlename/y.pptx" \
                   "printf 'clean\n' > ${COMPANY_REPO}/m.toml; echo handlename" \
                   "cp ${H}/tmp/agents-handlename/y.toml ${COMPANY_REPO}/m.toml" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("clean")\nPY\nhandlename-build'; do
        bash_in "${H}" "${command}"
        [ "${status}" -eq 0 ] && [[ "${output}" != *"word list"* && "${output}" != *"readers must not"* ]] \
            || { echo "held: ${command} -> ${output}"; return 1; }
    done
}

@test "area-guard: a word the writing command itself puts into the area is refused, a path-like one too" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    printf 'clean\n' > "${H}/tmp/agents-handlename/y.md"
    local command
    for command in "head -n 3 ${H}/tmp/agents-handlename/x.md ${H}/tmp/agents-handlename/y.md > ${COMPANY_REPO}/f" \
                   "tail -v ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "wc -l ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "handlename-build --out ${H}/tmp/y.pptx && sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   "cd ${COMPANY_REPO} && printf 'handlename\n' > m.toml" \
                   $'echo ok; python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY' \
                   "echo /handlename > ${COMPANY_REPO}/f" \
                   "echo ~/handlename > ${COMPANY_REPO}/f" \
                   "printf '%s' ./handlename > ${COMPANY_REPO}/f" \
                   "echo --x=/handlename/y > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

# a tool that lands a pull request: its script names a word of the area (a launchd label), and it writes only
# files a new temporary folder holds (the workflows it reads from the forge), the way a folder in the area
# would not be written
listening_script() {
    local body="$1"
    mkdir -p "${H}/tmp"
    cat > "${H}/tmp/land.sh" <<SH
label="handlename"
listening() {
    local paths folder path file
    local -a files=()
    paths="\$(gh api repos -q '.[]')" || return
    folder="\$(mktemp -d)"
    while IFS= read -r path; do
        [ -n "\${path}" ] || continue
${body}
        files+=("\${file}")
    done <<< "\${paths}"
    rm -rf "\${folder}"
}
listening
SH
}

@test "area-guard: a script that writes files into a new temporary folder is not held to the area's words, whatever names the file" {
    area_words
    local body
    for body in '        file="${folder}/${#files[@]}.yml"; gh api "${path}" > "${file}" || rm -f "${file}"' \
                '        file="${folder}/${#path}.yml"; gh api "${path}" > "${file}"' \
                '        file="${folder}/${#files[*]}.yml"; gh api "${path}" > "${file}"' \
                '        file="${folder}/${name}.yml"; gh api "${path}" > "${file}"' \
                '        file="${folder}/a.yml"; gh api "${path}" > "${file}"'; do
        listening_script "${body}"
        bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
        passed || { echo "refused: ${body}: ${output}"; return 1; }
    done
}

@test "area-guard: a script that writes where no new temporary folder lies, or where the environment's TMPDIR puts it in the area, is held to the area's words" {
    area_words
    local body
    for body in '        file="${path}.yml"; gh api "${path}" > "${file}"' \
                '        file="${#files[@]}.yml"; gh api "${path}" > "${file}"'; do
        listening_script "${body}"
        bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
        denied || { echo "passed: ${body}"; return 1; }
    done
    listening_script '        file="${folder}/${#files[@]}.yml"; gh api "${path}" > "${file}"'
    sed -i.bak 's|folder="$(mktemp -d)"|folder=.|' "${H}/tmp/land.sh"
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    denied
    listening_script '        file="${folder}/${#files[@]}.yml"; gh api "${path}" > "${file}"'
    mkdir -p "${COMPANY_REPO}/t"
    TMPDIR="${COMPANY_REPO}/t" bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    denied
}

# a script that names a word of the area and, in a function, sets the file it touches beside a second name on one
# `local` line (`local mark=… said`); $1 is the script's lines before the function, $2 the value of the mark
marking_script() {
    mkdir -p "${H}/tmp"
    cat > "${H}/tmp/land.sh" <<SH
label="handlename"
$1
place() {
    local mark="$2" said
    touch "\${mark}"
}
place
SH
}

@test "area-guard: a script that sets a variable from the home beside a second name on one local line writes where the variable says" {
    area_words
    local root='ROOT="${HOME}/platform"'
    marking_script ':' '${HOME}/platform/state/x'
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    passed || { echo "refused: ${output}"; return 1; }
    marking_script "${root}" '${ROOT}/state/x'
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: a script that sets a variable to a relative name beside a second name on one local line is held to the area's words" {
    area_words
    marking_script ':' 'sub/x'
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    denied || { echo "passed"; return 1; }
    [[ "${output}" == *"${COMPANY_REPO}/sub/x"* ]]
}

# the script of a tool that lands a pull request, as it places its mark: the platform's root from the environment or
# a default, a function that stops with a message holding an apostrophe, the mark's name from the root, and the file
# touched in a function beside a second name on a `local` line
landing_script() {
    mkdir -p "${H}/tmp"
    cat > "${H}/tmp/land.sh" <<'SH'
# AGENT_PLATFORM_ROOT: the platform's root (a word of this comment is no setting of it)
label="handlename"
PLATFORM_ROOT="${AGENT_PLATFORM_ROOT:-${HOME}/platform}"
RERUN_MARK_FILE="state/x"
stop() { echo "stopped — $1" >&2; exit 1; }
[ -n "${PLATFORM_ROOT}" ] || stop "no root ($(id -u)) for #${pr}: name the platform's folder
  or set its root"
place_rerun_mark() {
    local mark="${PLATFORM_ROOT}/${RERUN_MARK_FILE}" said
    if ! said="$(mkdir -p "$(dirname "${mark}")" 2>&1 && touch "${mark}" 2>&1)"; then
        echo "not placed: ${said}"
    fi
}
place_rerun_mark
SH
}

@test "area-guard: a script that places a mark under a root from the environment or its default writes outside the area" {
    area_words
    landing_script
    unset AGENT_PLATFORM_ROOT
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    passed || { echo "refused: ${output}"; return 1; }
    AGENT_PLATFORM_ROOT="${H}/platform" bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: a script that places a mark under a root the environment puts in the area is held to the area's words" {
    area_words
    landing_script
    AGENT_PLATFORM_ROOT="${COMPANY_REPO}/platform" bash_in "${COMPANY_REPO}" "bash ${H}/tmp/land.sh"
    denied || { echo "passed"; return 1; }
    [[ "${output}" == *"${COMPANY_REPO}/platform/state/x"* ]]
}

@test "area-guard: a root the command line sets in front of the script, or before it, is not read as the environment's" {
    area_words
    landing_script
    unset AGENT_PLATFORM_ROOT
    local command
    for command in "AGENT_PLATFORM_ROOT=${COMPANY_REPO}/platform bash ${H}/tmp/land.sh" \
                   "export AGENT_PLATFORM_ROOT=${COMPANY_REPO}/platform; bash ${H}/tmp/land.sh" \
                   "env AGENT_PLATFORM_ROOT=${COMPANY_REPO}/platform bash ${H}/tmp/land.sh"; do
        bash_in "${COMPANY_REPO}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: a variable other than the platform's root is not read from the environment" {
    area_words
    mkdir -p "${H}/tmp"
    printf 'label="handlename"\ntouch "${ROOT}/x"\n' > "${H}/tmp/touch-other.sh"
    export ROOT="${H}/platform"
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/touch-other.sh"
    denied || { echo "passed: ${output}"; return 1; }
}

@test "area-guard: a root that a file the command sources or a string it evals may set is not read as the environment's" {
    area_words
    mkdir -p "${H}/tmp"
    printf 'label="handlename"\ntouch "${AGENT_PLATFORM_ROOT}/x"\n' > "${H}/tmp/touch-root.sh"
    printf 'AGENT_PLATFORM_ROOT="%s/inner"\n' "${COMPANY_REPO}" > "${COMPANY_REPO}/env.sh"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    bash_in "${COMPANY_REPO}" "bash ${H}/tmp/touch-root.sh"
    passed || { echo "refused: ${output}"; return 1; }
    local command
    for command in "source ./env.sh; bash ${H}/tmp/touch-root.sh" ". ./env.sh && bash ${H}/tmp/touch-root.sh" \
                   "eval \"\$(cat env.sh)\"; bash ${H}/tmp/touch-root.sh" \
                   "if [ -f env.sh ]; then . env.sh; fi; bash ${H}/tmp/touch-root.sh"; do
        bash_in "${COMPANY_REPO}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: the file a program reads is read for the area's words where its name can reach the area" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cat ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f 2>&1" \
                   "cat ${H}/tmp/agents-handlename/x.md 2> ${COMPANY_REPO}/err" \
                   "sed -n F ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word that reaches the area through an earlier command of the line is refused" {
    area_words
    local command
    for command in "X=handlename; echo \$X > ${COMPANY_REPO}/f" \
                   "export X=handlename && echo \"\$X\" >> ${COMPANY_REPO}/f" \
                   "printf handlename | tee ${COMPANY_REPO}/f" \
                   "echo handlename | cat > ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t; mv ${H}/tmp/t ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t && cp ${H}/tmp/t ${COMPANY_REPO}/" \
                   $'cat > '"${H}"$'/tmp/t <<EOF\nhandlename\nEOF\nmv '"${H}/tmp/t ${COMPANY_REPO}"$'/f' \
                   "cp ${H}/tmp/handlename.txt ${COMPANY_REPO}/"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word fed to a loop that writes into the area, or written after a command that acts later, is refused" {
    area_words
    local command
    for command in "while read l; do echo \"\$l\" >> ${COMPANY_REPO}/f; done <<< handlename" \
                   $'while read l; do echo "$l" >> '"${COMPANY_REPO}"$'/f; done <<EOF\nhandlename\nEOF' \
                   "tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f & echo handlename >> ${H}/tmp/t" \
                   "( cat ${H}/tmp/t > ${COMPANY_REPO}/f ) & echo handlename > ${H}/tmp/t" \
                   "(cat ${H}/tmp/t > ${COMPANY_REPO}/f)& echo handlename > ${H}/tmp/t" \
                   "exec 3>> ${COMPANY_REPO}/f; echo handlename >&3" \
                   "f() { cp ${H}/tmp/t ${COMPANY_REPO}/f; }; echo handlename > ${H}/tmp/t; f" \
                   "trap 'cp ${H}/tmp/t ${COMPANY_REPO}/f' EXIT; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word written after code the line hands on starts something that acts later is refused" {
    area_words
    mkdir -p "${H}/tmp"
    printf 'tail -f %s/tmp/t >> %s/f &\n' "${H}" "${COMPANY_REPO}" > "${H}/tmp/bg.sh"
    local command
    for command in "bash -c 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'exec 3>> ${COMPANY_REPO}/f'; echo handlename >&3" \
                   "bash ${H}/tmp/bg.sh; echo handlename > ${H}/tmp/t" \
                   $'bash <<\'SH\'\ntail -f '"${H}/tmp/t >> ${COMPANY_REPO}"$'/f &\nSH\necho handlename > '"${H}"'/tmp/t' \
                   "python3 -c \"import subprocess; subprocess.Popen(['cp', '${H}/tmp/t', '${COMPANY_REPO}/f'])\"; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

# A write the guard sees first, so that the line is read command by command up to the last write it
# sees: what comes after may write there to a name only the shell tells.
first_write() { printf "printf 'clean\\\\n' > %s/a.toml; " "${COMPANY_REPO}"; }

@test "area-guard: a word written after the last seen write to a name a variable holds is refused" {
    area_words
    local first command; first="$(first_write)"
    for command in "R=${COMPANY_REPO}; printf 'handlename' > \$R/b.toml" \
                   "R=${COMPANY_REPO}; printf 'handlename' > \${R}/b.toml" \
                   "A=${COMPANY_REPO}; R=\$A/sub; printf 'handlename' > \$R/b.toml" \
                   "A=${COMPANY_REPO}; R=\$A/sub; cd \$R && printf 'handlename' > b.toml" \
                   "cd ${H} && R=${COMPANY_REPO}; ( cd \"\$R\" && printf 'handlename' > b.toml )" \
                   "cd ${H} && R=${COMPANY_REPO%/*}; ( cd \$R && printf 'handlename' > ${COMPANY_REPO##*/}/b.toml )" \
                   "( cd \$R && printf 'handlename' > b.toml ); true && R=${H}/tmp" \
                   "cd \$(echo ${COMPANY_REPO}) && printf 'handlename' > b.toml"; do
        bash_in "${H}" "${first}${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word written after the last seen write to a name a loop or a substitution gives is refused" {
    area_words
    local first command; first="$(first_write)"
    for command in "for f in ${COMPANY_REPO}/b.toml; do printf 'handlename' > \"\$f\"; done" \
                   "for f in ${COMPANY_REPO}/notes.md; do sed -i '' 's/internal/handlename/' \$f; done" \
                   "for d in ${COMPANY_REPO}; do cd \$d; printf 'handlename' > b.toml; done" \
                   "printf 'handlename' > \"\$(echo ${COMPANY_REPO})/b.toml\"" \
                   "A=(${COMPANY_REPO}/b.toml); printf 'handlename' > \${A[0]}"; do
        bash_in "${H}" "${first}${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a line whose writes are all seen or placed outside the area is read to its last write" {
    area_words
    mkdir -p "${H}/tmp"
    local first command; first="$(first_write)"
    for command in "printf 'clean\n' > ${COMPANY_REPO}/b.toml; echo handlename" \
                   "T=${H}/tmp; printf 'clean\n' > \$T/t; echo handlename" \
                   "T=\"\$(mktemp -d)\"; printf 'clean\n' > \"\$T/t\"; echo handlename" \
                   "for n in a b; do printf 'clean\n' > ${H}/tmp/\$n; done 2>&1; echo handlename" \
                   "sed -i '' '\$d' ${COMPANY_REPO}/notes.md; echo handlename" \
                   "cd ${H}/tmp && printf 'clean\n' > t; echo handlename" \
                   "cd ${H} && T=${H}/tmp; ( cd \"\$T\" && printf 'clean\n' > t ); echo handlename"; do
        bash_in "${H}" "${first}${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

# A folder outside every area whose name holds a word of the area's list, as an agent's folder or a
# tool's does. Sets M. tool.py prints; keep.py writes its first argument into the file of its second.
marked_folder() {
    area_words
    M="${H}/tmp/agents-handlename"
    mkdir -p "${M}"
    printf 'clean\n' > "${M}/x.md"
    printf "print('ok')\n" > "${M}/tool.py"
    printf '%s\n' 'import pathlib, sys' 'pathlib.Path(sys.argv[2]).write_text(sys.argv[1])' > "${M}/keep.py"
    printf '%s\n' '#!/bin/bash' 'echo "$1" > "$2"' > "${M}/keep.sh"
    chmod +x "${M}/keep.sh"
    CLEAN="printf 'clean\\n' > ${COMPANY_REPO}/m.toml"
    EDIT="sed -i '' 's/internal/inside/' ${COMPANY_REPO}/notes.md"
}

@test "area-guard: the folder of a cd is no word written when no command read can write where it stands" {
    marked_folder
    local script="cat > ${H}/tmp/t.py <<'EOF'
import sys
sys.path.insert(0, '${COMPANY_REPO}/tests')
from parts import x
EOF"
    all_pass "cd ${M} && sed -i '' 's/a/b/' x.md; sed -n 1,20p ${COMPANY_REPO}/notes.md; ${script}
${EDIT}" \
             "cd ${M} && ${EDIT}" \
             "cd ${M} && ${CLEAN}" \
             "cd ${M} && cat > ${COMPANY_REPO}/m.toml <<'EOF'
clean
EOF" \
             "cd ${M}; cat x.md; grep -c x x.md; ${CLEAN}"
}

@test "area-guard: the folder of a cd is held when a command read can print where it stands" {
    marked_folder
    local f="${COMPANY_REPO}/m.toml"
    all_denied "cd ${M} && pwd > ${f}" \
               "cd ${M}; printf %s \"\$PWD\" > ${f}" \
               "cd ${M} && ls .. > ${f}" \
               "cd ${M} && python3 tool.py > ${f}" \
               "cd ${M} && git rev-parse --show-toplevel > ${f}" \
               "cd ${M}; cd ${H}/tmp; echo \"\$OLDPWD\" > ${f}" \
               "cd ${M}; echo \$_ > ${f}"
}

@test "area-guard: the folder of a cd is held when its output is carried, traced, or a sed script can run or name" {
    marked_folder
    local f="${COMPANY_REPO}/m.toml"
    all_denied "{ cd ${M}; cat x.md; } > ${f}" \
               "(cd ${M}; cat x.md) > ${f}" \
               "cd ${M} > ${f}" \
               "set -x; cd ${M} && cat x.md 2> ${f}" \
               "cd ${M} && echo ~+ > ${f}" \
               "cd ${M} && sed 'e pwd' x.md > ${f}" \
               "cd ${M} && sed -n F x.md > ${f}"
}

@test "area-guard: a path a command only reads or runs where it reaches no area is no word written" {
    marked_folder
    all_pass "ls ${M}; ${CLEAN}" \
             "test -f ${M}/x.md && ${CLEAN}" \
             "head -n 3 ${M}/x.md; ${EDIT}" \
             "git -C ${M} log --oneline -3; ${CLEAN}" \
             "python3 ${M}/tool.py; ${CLEAN}" \
             "R=${COMPANY_REPO}; printf 'clean\n' > \$R/m.toml; ls ${M}" \
             "R=${COMPANY_REPO}
sed -i '' 's/internal/inside/' \$R/notes.md
grep -c x ${M}/x.md"
}

@test "area-guard: a listed word that a command writes after a cd or a read of such a folder is held" {
    marked_folder
    local f="${COMPANY_REPO}/m.toml"
    all_denied "cd ${M} && sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
               "cd ${M} && cat > ${f} <<'EOF'
handlename
EOF" \
               "ls ${M}; X=handlename; echo \$X > ${f}" \
               "cd ${M} && printf handlename | tee ${f}" \
               "ls ${M}; echo handlename > ${H}/tmp/t && cp ${H}/tmp/t ${f}"
}

@test "area-guard: a path that a command writes, or a later one can carry into the area, is held" {
    marked_folder
    local f="${COMPANY_REPO}/m.toml"
    all_denied "ls -d ${M} > ${H}/tmp/o; cp ${H}/tmp/o ${f}" \
               "ls -d ${M} | tee ${f}" \
               "python3 ${M}/keep.py ${M}/x.md ${H}/tmp/o && cp ${H}/tmp/o ${f}" \
               "python3 ${M}/keep.py ${M}/x.md ${H}/tmp/o; ${EDIT}" \
               "some-gen --out ${M}/x.md && ${EDIT}" \
               "echo ${M}/x.md > ${H}/tmp/o; cp ${H}/tmp/o ${f}" \
               "ls -d ${M}; echo \$_ > ${f}" \
               "python3 ${M}/keep.py ${M}/keep.py ${H}/tmp/o && cp ${H}/tmp/o ${f}" \
               "bash ${M}/keep.sh ${M}/keep.sh ${H}/tmp/o && cp ${H}/tmp/o ${f}" \
               "${M}/keep.sh ${M}/keep.sh ${H}/tmp/o && cp ${H}/tmp/o ${f}" \
               "ls ${M}; echo \"\$BASH_EXECUTION_STRING\" > ${f}" \
               "cd ${M} && echo \"\$BASH_EXECUTION_STRING\" > ${f}"
}

@test "area-guard: a path that a substitution takes into what is written is held" {
    marked_folder
    local f="${COMPANY_REPO}/m.toml"
    all_denied "X=\$(ls -d ${M}); echo \$X > ${f}" \
               "echo \"\$(ls -d ${M})\" > ${f}" \
               "X=\`ls -d ${M}\`; echo \$X > ${f}" \
               "X=\$(true; ls -d ${M}; true); echo \$X > ${f}" \
               "cat <(ls -d ${M}) > ${f}" \
               "mapfile -t a < <(ls -d ${M}); echo \${a[0]} > ${f}"
}

@test "area-guard: a line no command of which is seen to write is read command by command, or whole where it runs what it does not show" {
    marked_folder
    local first="R=${COMPANY_REPO};"
    all_denied "${first} eval 'echo ok' > \$R/m.toml; ls ${M}" \
               "${first} printf 'clean\n' > \$R/m.toml & ls ${M}" \
               "${first} case x in x) echo handlename > \$R/m.toml;; esac" \
               "${first} echo \"\$(printf handlename)\" > \$R/m.toml" \
               "A=(handlename b); ${first} echo \${A[0]} > \$R/m.toml" \
               "${first} printf x > \$R/handlename.md"
}

@test "area-guard: a session that read inside an area runs Python that only looks a tool up outside, not one that writes there" {
    read_case
    mkdir -p "${PERSONAL}/bin"
    printf '%s\n' 'import subprocess' \
        "print(subprocess.run(['${PERSONAL}/bin/brew', '--prefix', 'llvm'], capture_output=True, text=True).stdout)" \
        > "${H}/look.py"
    printf '%s\n' 'import os, subprocess' \
        "env = dict(os.environ, PATH='${PERSONAL}/bin:' + os.environ['PATH'])" \
        "print(subprocess.run(['clang-format', '--version'], env=env, capture_output=True, text=True).returncode)" \
        > "${H}/path.py"
    local script
    for script in look path; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        passed || { echo "held: ${script}: ${output}"; return 1; }
    done
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', '${PERSONAL}/x'])" > "${H}/w1.py"
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', 'x'], cwd='${PERSONAL}')" > "${H}/w2.py"
    printf '%s\n' 'import os' "os.system('touch ${PERSONAL}/x')" > "${H}/w3.py"
    for script in w1 w2 w3; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        denied || { echo "not refused: ${script}"; return 1; }
    done
}

@test "area-guard: a session that read inside an area runs no script that writes outside it where its arguments say" {
    read_case
    printf '%s\n' 'import subprocess, sys' "subprocess.run(['touch', sys.argv[1]])" > "${H}/touch.py"
    printf '%s\n' 'import sys' "open(sys.argv[1], 'w').write('x')" > "${H}/open.py"
    printf '%s\n' '#!/bin/sh' 'touch "$1"' > "${H}/touch.sh"
    local c
    for c in "python3 ${H}/touch.py ${PERSONAL}/x" "python3 ${H}/open.py ${PERSONAL}/x" "sh ${H}/touch.sh ${PERSONAL}/x"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    for c in "python3 ${H}/touch.py ${CASE}/received/x" "sh ${H}/touch.sh ${CASE}/received/x" "python3 ${H}/touch.py ${H}/scratch.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an agent's own folder inside an area holds its own names" {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    mkdir -p "${H}/platform/agents/me/co"
    printf 'company ~/platform/agents/me/co\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    call Write "$(jq -n --arg f "${H}/platform/agents/me/co/journal.md" '{file_path: $f, content: "handlename wrote this\n"}')"
    passed
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    denied
}

@test "area-guard: the platform's settings inside an area hold the names of the agents' folders" {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local books="${H}/platform/config/deck/books"
    mkdir -p "${books}"
    printf 'company ~/platform/config/deck/books/company.txt\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'company ~/db.sqlite ~/platform/agents/handlename/tiers/co company\n' > "${books}/company.txt"
    local line='client ~/c.sqlite ~/platform/agents/handlename/tiers/co/tiers/client client'
    call Write "$(jq -n --arg f "${books}/company.txt" --arg c "${line}"$'\n' '{file_path: $f, content: $c}')"
    passed
    call Edit "$(jq -n --arg f "${books}/company.txt" --arg n "${line}" '{file_path: $f, old_string: "company company", new_string: ("company company\n" + $n)}')"
    passed
    bash_in "${H}" "printf '%s\\n' '${line}' >> ${books}/company.txt"
    passed
    # A file of the area outside the platform's settings is held to the list as before.
    call Write "$(jq -n --arg f "${COMPANY_REPO}/books.txt" --arg c "${line}" '{file_path: $f, content: $c}')"
    denied
}

# A call of the hook costs about 0.6 s at load 22 and 1.0 s at load 26 (8 cores) here, because the hook reads each
# script the command runs as code. The test limit is 17 s, so one test makes at most 5 calls (5 x 1.0 s = 5 s,
# a factor of 3 under the limit); the six tests below were one test of 25 calls, 14.2 s at load 22, which ran
# past the limit when the machine was busier.

# The scripts a command runs from the scratch folder of an agent, and the folder where its tab's scratchpad is.
# Sets S (the scratch folder) and SCRATCHPAD for the six tests below.
agent_folder_fixture() {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    S="${H}/platform/agents/handlename/_scratch"
    mkdir -p "${S}"
    printf "print('ok')\n" > "${S}/gen.py"
    printf 'echo ok\n' > "${S}/run.sh"
    printf '#!/bin/sh\necho ok\n' > "${S}/tool.sh"
    chmod +x "${S}/tool.sh"
    printf 'plain\n' > "${S}/a.txt"
    printf 'import os\nprint(os.getcwd())\n' > "${S}/where.py"
    SCRATCHPAD="/tmp/claude-$(id -u)/$(printf '%s' "${H}/platform/agents/handlename" | sed 's/[^A-Za-z0-9]/-/g')-projects-x/s1/scratchpad"
}

# every call of the list passes with no word said (passed) or is refused (denied)
all_pass() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

all_denied() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "area-guard: a script an agent's folder holds, run by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "python3 ${S}/gen.py > ${COMPANY_REPO}/out.txt" \
             "python3 ${S}/gen.py ${S}/a.txt > ${COMPANY_REPO}/out.txt" \
             "cd ${COMPANY_REPO} && bash ${S}/run.sh > out.txt" \
             "${S}/tool.sh > ${COMPANY_REPO}/o.txt" \
             "python3 ~/platform/agents/handlename/_scratch/gen.py > ${COMPANY_REPO}/o.txt"
}

@test "area-guard: a file an agent's folder holds, read or copied by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "cat ${S}/a.txt > ${COMPANY_REPO}/a.txt" \
             "cp ${S}/a.txt ${COMPANY_REPO}/a.txt" \
             "sort < ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
             "sort < ${SCRATCHPAD}/a.txt > ${COMPANY_REPO}/o.txt"
}

# the folder's name where the command may write it: printed, beside a path read, or in a heredoc
@test "area-guard: the name of an agent's folder that a command prints is refused" {
    agent_folder_fixture
    all_denied "echo ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "python3 ${S}/gen.py > ${COMPANY_REPO}/o.txt; echo ${S} >> ${COMPANY_REPO}/o.txt" \
               "wc -l ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "grep -H plain ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               $'cat > '"${COMPANY_REPO}"$'/o.txt <<\'EOF\'\n'"${S}"$'/a.txt\nEOF'
}

# the folder's name as a word, or copied as the folder itself
@test "area-guard: the name of an agent's folder that a command writes as a word or copies is refused" {
    agent_folder_fixture
    all_denied "python3 ${S}/gen.py handlename > ${COMPANY_REPO}/o.txt" \
               "printf handlename > ${COMPANY_REPO}/o.txt" \
               "cp -r ${H}/platform/agents/handlename ${COMPANY_REPO}/" \
               "cp -r ${H}/platform/agents/handlename/ ${COMPANY_REPO}/x"
}

# the folder a command stands in (it can print where it stands)
@test "area-guard: the name of an agent's folder that a command prints from the folder it stands in is refused" {
    agent_folder_fixture
    all_denied "cd ${H}/platform/agents/handlename && pwd > ${COMPANY_REPO}/f" \
               "cd ${S} && echo \$PWD > ${COMPANY_REPO}/f" \
               "cd ${S} && env > ${COMPANY_REPO}/f" \
               "cd ${S} && ls ../../.. > ${COMPANY_REPO}/f"
}

@test "area-guard: the name of an agent's folder that a script run from the folder it stands in prints is refused" {
    agent_folder_fixture
    all_denied "cd ${S} && python3 where.py > ${COMPANY_REPO}/f" \
               "cd ${S} && git rev-parse --show-toplevel > ${COMPANY_REPO}/f" \
               "cd ${S} && python3 gen.py > ${COMPANY_REPO}/o.txt"
}

# a variable the line sets to a path outside the area (a scratch folder), then writes through: the name that
# follows it is not known (`${TICKET}`, `${file}`), yet it lies under that folder, not in the folder the line stands in
@test "area-guard: a name made under a literal folder the line sets lies in that folder, whatever the rest of it says" {
    area_words
    mkdir -p "${H}/scratch"
    local command
    for command in "L=${H}/scratch/\${TICKET}.log; echo handlename > \"\$L\"" \
                   "D=${H}/scratch/x; mkdir -p \"\$D\"; for file in a b; do echo handlename > \"\$D/\${file}\"; done" \
                   "D=${H}/scratch; f=\"\$D/\${n}.yml\"; echo handlename > \"\$f\"" \
                   "D=~/scratch; echo handlename > \"\$D/\${n}\""; do
        bash_in "${COMPANY_REPO}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "area-guard: a value with no literal head, or one whose head lies in the area, is still read where the line stands" {
    area_words
    local command
    for command in "D=${COMPANY_REPO}/out; echo handlename > \"\$D/\${n}\"" \
                   "L=${COMPANY_REPO}/out/\${TICKET}.log; echo handlename > \"\$L\"" \
                   "D=out/\${n}; echo handlename > \"\$D\"" \
                   "D=\$(pwd)/x; echo handlename > \"\$D\"" \
                   "D=\${X}/x; echo handlename > \"\$D\""; do
        bash_in "${COMPANY_REPO}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

# the folder a value spells before its unread part may hold a boundary below it (the home holds the areas, the platform's
# root holds the agents' folders): a name made there may be in it, so the line is read where it stands, as written
@test "area-guard: a name made under a folder that holds an area, a guarded place or the agents' folder below it is read where the line stands" {
    area_words
    mkdir -p "${H}/platform/agents/one"
    local command
    for command in "D=~/\${X}; echo handlename > \"\$D/f\"" \
                   "D=${H}/\${X}/f; echo handlename > \"\$D\"" \
                   "D=${H}/org/clients/\${n}; echo handlename > \"\$D\"" \
                   "D=${H}/org/\${n}; echo handlename > \"\$D\""; do
        bash_in "${COMPANY_REPO}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
    export AGENT_PLATFORM_ROOT="${H}/platform"
    bash_in "${COMPANY_REPO}" "D=${H}/platform/\${X}/f; echo handlename > \"\$D\""
    denied
}

# the folder a value spells may be left again: by a `..` after the part not read, or by a link directly in it
@test "area-guard: a name made under a folder from which a .. after the unread part, or a link in the folder, leads into an area is read where the line stands" {
    area_words
    mkdir -p "${H}/scratch"
    ln -s "${COMPANY_REPO}" "${H}/scratch/link"
    local command
    for command in "D=${H}/scratch/\${X}/../../org; echo handlename > \"\$D/f\"" \
                   "D=${H}/scratch/\${X}; echo handlename > \"\$D/f\"" \
                   "D=${H}/scratch/\${X}; cd \"\$D\" && echo handlename > f" \
                   "D=${H}/scratch/link/\${X}; echo handlename > \"\$D\""; do
        bash_in "${COMPANY_REPO}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
    rm "${H}/scratch/link"
    bash_in "${COMPANY_REPO}" "D=${H}/scratch/\${X}; echo handlename > \"\$D/f\""
    passed
}
