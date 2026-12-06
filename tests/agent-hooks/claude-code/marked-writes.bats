#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — a session that read inside one area is held to that area and
# the areas around it when it writes a folder that no git repository holds.
#
# A throwaway HOME holds a company with two clients (`a` and `b`), the operator's notes (_exempt) and
# a folder in no area. None of the folders written here has a `.git`. A session marks itself by reading
# a file of client b; each form of a write is judged in a session of its own for each place, so a form
# that is let through (a call naming a folder of another area marks the session) never leaves a mark
# behind for the next form.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CLIENT_A="${H}/org/clients/a"
    CLIENT_B="${H}/org/clients/b"
    OUTSIDE="${H}/scratch"
    NOTES="${H}/notes"
    mkdir -p "${CLIENT_A}/plain" "${CLIENT_B}/plain" "${H}/org/received" "${OUTSIDE}" "${NOTES}/plain"
    printf 'b text\n' > "${CLIENT_B}/memo.md"
    printf 'company text\n' > "${H}/org/received/memo.md"
    for dir in "${CLIENT_A}/plain" "${CLIENT_B}/plain" "${H}/org/received" "${OUTSIDE}" "${NOTES}/plain"; do
        printf 'old\n' > "${dir}/existing.txt"
    done

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}"
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
a       ~/org/clients/a
b       ~/org/clients/b
_exempt ~/notes
AREAS
}

# call <session> <tool> <tool_input json> — run the hook on one tool call from the home folder.
call() {
    local event
    event="$(jq -n --arg s "$1" --arg t "$2" --argjson i "$3" --arg c "${H}" \
        '{session_id: $s, tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

# mark <session> <file> — the session reads a file, which marks it with the area the file is in.
mark() {
    call "$1" Read "$(jq -n --arg f "$2" '{file_path: $f}')"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

# The forms of a write into a folder, one per way the guard reads a write.
FORMS=(cp redirect tee sed python Edit Write)

form_call() {
    local session="$1" form="$2" dir="$3" shell
    case "${form}" in
        cp)       shell="cp ${OUTSIDE}/existing.txt ${dir}/new.md" ;;
        redirect) shell="echo x > ${dir}/new.txt" ;;
        tee)      shell="echo x | tee ${dir}/new.txt" ;;
        sed)      shell="sed -i s/old/new/ ${dir}/existing.txt" ;;
        python)   shell="python3 -c \"open('${dir}/new.txt','w').write('x')\"" ;;
        Edit)     call "${session}" Edit "$(jq -n --arg f "${dir}/existing.txt" '{file_path: $f, old_string: "old", new_string: "new"}')"
                  return ;;
        Write)    call "${session}" Write "$(jq -n --arg f "${dir}/new.txt" '{file_path: $f, content: "x"}')"
                  return ;;
    esac
    call "${session}" Bash "$(jq -n --arg c "${shell}" '{command: $c}')"
}

# every_form <verdict> <read file or -> <dir> — every form, each in a session that read the file (or none).
every_form() {
    local verdict="$1" read_file="$2" dir="$3" form session wrong=()
    for form in "${FORMS[@]}"; do
        session="${form}-${verdict}-${dir//\//_}"
        [ "${read_file}" = - ] || mark "${session}" "${read_file}"
        form_call "${session}" "${form}" "${dir}"
        "${verdict}" || wrong+=("${form}")
    done
    [ "${#wrong[@]}" -eq 0 ] || { echo "not ${verdict} into ${dir#"${H}"/}: ${wrong[*]}"; return 1; }
}

@test "marked writes: a session that read client b cannot write a folder of client a that no repository holds" {
    every_form denied "${CLIENT_B}/memo.md" "${CLIENT_A}/plain"
}

@test "marked writes: ... but writes a folder of client b, the company around it not counting against it" {
    every_form passed "${CLIENT_B}/memo.md" "${CLIENT_B}/plain"
}

@test "marked writes: ... and a folder of the company around it that no client holds" {
    every_form passed "${CLIENT_B}/memo.md" "${H}/org/received"
}

@test "marked writes: ... and a folder in no area" {
    every_form passed "${CLIENT_B}/memo.md" "${OUTSIDE}"
}

@test "marked writes: ... and the exempt notes" {
    every_form passed "${CLIENT_B}/memo.md" "${NOTES}/plain"
}

@test "marked writes: a session that read only the company writes no client's folder, the client being inside it, not around it" {
    every_form denied "${H}/org/received/memo.md" "${CLIENT_A}/plain"
    every_form denied "${H}/org/received/memo.md" "${CLIENT_B}/plain"
}

@test "marked writes: a session that read nothing in an area writes client a's folder" {
    every_form passed - "${CLIENT_A}/plain"
}
