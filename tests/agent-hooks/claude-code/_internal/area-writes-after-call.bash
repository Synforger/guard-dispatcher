# The fixtures of the tests of the check after a call that left a mark (area-writes-after-call*.bats): a throwaway HOME with a
# company area, a tool folder with the scripts the calls run, and the helpers that play the entry guard before a call and the
# check after it. A test file's own `setup` calls after_call_setup.

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
AFTER="${GUARD_ROOT}/agent-hooks/claude-code/handed.py"

after_call_setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    mkdir -p "${H}/org/team" "${H}/out" "${TOOL}" "${GUARD_CONFIG_DIR}" "${H}/.config/anon-words"
    export HOME="${H}"
    # a throwaway folder under no repository: git reads nothing above the tests' folder
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/company.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'notes: %s\n' "${SENTINEL}" > "${TOOL}/notes-dirty.txt"
    printf 'notes: nothing to hide\n' > "${TOOL}/notes-clean.txt"
    cat > "${TOOL}/build.py" <<'PY'
import sys
from pathlib import Path

notes = Path(sys.argv[2]).read_text()
Path(sys.argv[1]).write_text("settings\n" + notes)
PY
    cat > "${TOOL}/build-to-org.py" <<'PY'
from pathlib import Path

notes = Path("notes-dirty.txt").read_text()
Path("~/org/team/settings.txt").expanduser().write_text("settings\n" + notes)
PY
    cat > "${TOOL}/build-from-env.py" <<'PY'
import os
from pathlib import Path

notes = Path("notes-dirty.txt").read_text()
Path(os.environ["DEST"]).write_text("settings\n" + notes)
PY
    cp "${TOOL}/build-to-org.py" "${TOOL}/buildmod.py"
    cat > "${TOOL}/helper.py" <<'PY'
from pathlib import Path


def write():
    Path("~/org/team/helped.txt").expanduser().write_text(Path("notes-dirty.txt").read_text())


class Writer:
    def save(self, where):
        Path(where).expanduser().write_text(Path("notes-dirty.txt").read_text())
PY
    printf 'import helper\nhelper.write()\n' > "${TOOL}/usehelper.py"
    printf 'from helper import Writer\nWriter().save("~/org/team/saved.txt")\n' > "${TOOL}/usesaver.py"
    cat > "${TOOL}/oslevel.py" <<'PY'
import os

fd = os.open(os.environ["DEST"], os.O_WRONLY | os.O_CREAT)
os.write(fd, open("notes-dirty.txt", "rb").read())
os.close(fd)
PY
    cat > "${TOOL}/build-sub.py" <<'PY'
import sys
from pathlib import Path

sub = Path(sys.argv[1]).parent / "sub"
sub.mkdir(exist_ok=True)
(sub / "page.txt").write_text(Path("notes-dirty.txt").read_text())
Path(sys.argv[1]).write_text("clean\n")
PY
    cat > "${TOOL}/move.py" <<'PY'
import os

os.rename("prepared.txt", os.path.expanduser("~/org/team/moved.txt"))
PY
    cat > "${TOOL}/copy2.py" <<'PY'
import os
import shutil

shutil.copy2("prepared2.txt", os.path.expanduser("~/org/team/copied.txt"))
PY
    cat > "${TOOL}/utime.py" <<'PY'
import os
from pathlib import Path

dest = Path("~/org/team/old-time.txt").expanduser()
dest.write_text(Path("notes-dirty.txt").read_text())
os.utime(dest, (1577804400, 1577804400))
PY
}

# a client area inside the company's folder, which a session working in the company's folder does not read
with_client() {
    mkdir -p "${H}/org/clients/acme"
    printf 'client ~/org/clients/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/client.txt"
}

# before <command> [call id] — the entry guard on a Bash call, before it runs (in the session SESSION, s1 if unset).
before() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${CWD:-${TOOL}}" --arg id "${2:-toolu_1}" --arg s "${SESSION:-s1}" \
        '{session_id: $s, tool_name: "Bash", tool_input: {command: $c}, cwd: $d,
          tool_use_id: $id, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
# after [call id] [duration ms] — the check after the call that has run. HOOK_START_DELAY_S holds the hook back
# that many seconds after the call, as a loaded machine does: the call's files are then older than the call's
# duration says by that much.
after() {
    local event
    event="$(jq -n --arg id "${1:-toolu_1}" --argjson d "${2:-1000}" --arg s "${SESSION:-s1}" \
        '{session_id: $s, tool_name: "Bash", tool_input: {command: "x"}, tool_response: {},
          tool_use_id: $id, cwd: "/", hook_event_name: "PostToolUse", duration_ms: $d}')"
    sleep "${HOOK_START_DELAY_S:-0}"
    run python3 "${AFTER}" <<< "${event}"
}
# cut_off_after [call id] [duration ms] — `after`, where only the first scan of the look finishes and each later
# one outlasts any limit, so that the look is cut off on a machine of any speed. A stand-in `bash` on PATH does it
# and hands the first scan and every other call to the real one; `${H}/slow/stalled` says a scan was held up.
# FIRST_SCAN_DELAY_S makes the first scan take that many seconds more, as a loaded machine does.
cut_off_after() {
    mkdir -p "${H}/slow"
    cat > "${H}/slow/bash" <<'SH'
#!/bin/sh
case "$1" in
    */anon-scan.sh)
        if [ -e "${0%/*}/scanned" ]; then
            : > "${0%/*}/stalled"
            exec sleep 600
        fi
        : > "${0%/*}/scanned"
        sleep "${FIRST_SCAN_DELAY_S:-0}"
        ;;
esac
exec "${REAL_BASH}" "$@"
SH
    chmod +x "${H}/slow/bash"
    rm -f "${H}/slow/scanned" "${H}/slow/stalled"
    REAL_BASH="$(command -v bash)" PATH="${H}/slow:${PATH}" after "$@"
}
# tool_after <tool> <file> [event] — the check after a file tool's call that wrote the file (PostToolUse
# unless the event is given), as Claude Code hands it: a notebook tool names its file `notebook_path`.
tool_after() {
    local event key=file_path
    [ "$1" = NotebookEdit ] && key=notebook_path
    event="$(jq -n --arg t "$1" --arg k "${key}" --arg f "$2" --arg e "${3:-PostToolUse}" --arg s "${SESSION:-s1}" \
        '{session_id: $s, tool_name: $t, tool_input: {($k): $f}, tool_response: {},
          tool_use_id: "toolu_tool", cwd: "/", hook_event_name: $e, duration_ms: 100}')"
    run python3 "${AFTER}" <<< "${event}"
}
# ran <command> — what the call does: the command, in the tool folder.
ran() { (cd "${TOOL}" && eval "$1"); }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
reported() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"decision": "block"'* ]]; }
# noted — told beside the call's result, and not as an error.
noted() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"hookEventName": "PostToolUse", "additionalContext"'* ]] \
        && [[ "${output}" != *'"decision"'* ]]
}
# marked <call id> — whether the entry guard left a mark for the call; unmarked <call id> — that it left none.
# (A `! marked` that fails stops a test only as its last line.)
marked() { [ -e "${H}/state/area-writes/marks/s1_$1" ]; }
unmarked() { [ ! -e "${H}/state/area-writes/marks/s1_$1" ]; }
