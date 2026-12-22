# shellcheck shell=bash
# The fixtures the corpus-scan test files share: corpus-scan.bats, corpus-scan-content.bats, corpus-scan-tables.bats.
# Each of them loads this file after _internal/helpers.

# Behavioural tests for corpus-scan.py: text copied out of a private document
# must not leave the area the document lives in.
#
# Every test builds its own areas under $BATS_TEST_TMPDIR — a company, a client
# nested inside it, and a personal repo outside both — so no operator document
# is ever read. Sentences are made up and long enough to form 14-character runs.

# Japanese counts as copied from 14 characters (two thirds of them Japanese), any other text from 40
# (twelve characters of English are two common words).
CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"
CLIENT_JA="採寸表の三段目は夜明けに読み直すこと"

setup() {
    setup_words
    export GUARD_CORPUS_MAX_AGE=0          # always rebuild: documents change inside a test
    WORK="${BATS_TEST_TMPDIR}/work"
    CLIENT="${WORK}/clients/acme"
    mkdir -p "${CLIENT}/received" "${WORK}/meetings" "${GUARD_CONFIG_DIR}/patterns" \
        "${BATS_TEST_TMPDIR}/public"
    printf '# notes\n%s\n%s\n' "${CLIENT_TEXT}" "${CLIENT_JA}" > "${CLIENT}/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${WORK}/meetings/plan.md"
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<EOF
company ${WORK}
client  ${CLIENT}
_exempt ${BATS_TEST_TMPDIR}/private
EOF
    printf '(?<![A-Za-z0-9])QX\\d{4}(?![0-9])\n' > "${GUARD_CONFIG_DIR}/patterns/client.txt"
}

# commit_line <text> — add one line in the current repo and commit it past the hooks.
commit_line() {
    printf '%s\n' "$1" >> sent.txt
    git add sent.txt
    commit_bypassing_hooks "add a line"
}

# prints_dir — the folder the scanner keeps the prints, tables and summary of its current key in
# (prints-<key> under the cache). The key is asked of the scanner's own constants, under the
# environment the test has set now, so a test that changes GUARD_CORPUS_RUN gets the folder of that key.
prints_dir() {
    python3 -c '
import importlib.util, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.PRINTS)
' "${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
}

# scan_last — run the scanner over the newest commit of the current repo.
scan_last() {
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD
}

# mk_repo_at <dir> — a fixture repo at a chosen place (areas are decided by place).
mk_repo_at() {
    mkdir -p "$1"
    cd "$1" || return 1
    git init -q .
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    echo seed > seed.txt
    git add seed.txt
    commit_bypassing_hooks seed
}

# mk_clone_at <dir> <owner/repo> — a fixture repo at a place, with a GitHub origin.
mk_clone_at() {
    mk_repo_at "$1"
    git remote add origin "git@github.com:$2.git"
}

CODE_LINE='    calibrated = apply_offset_table(raw_frames, acme_offsets, window=17)'

# client_code <line> — commit a file holding <line> to a repository inside the client.
client_code() {
    mk_repo_at "${CLIENT}/repos/pipeline"
    printf 'def run():\n%s\n    return x\n' "$1" > pipeline.py
    git add pipeline.py
    commit_bypassing_hooks "add pipeline"
}

# spotlight_stub <reported-file> — mdutil says indexing is on; mdfind finds any probe
# asked by name and reports <reported-file> as changed.
spotlight_stub() {
    STUB="${BATS_TEST_TMPDIR}/spotlight"; mkdir -p "${STUB}"
    printf '#!/bin/sh\necho "/:"\necho "\tIndexing enabled."\n' > "${STUB}/mdutil"
    cat > "${STUB}/mdfind" <<SH
#!/bin/sh
[ "\$3" = "-name" ] && { echo "\$2/\$4"; exit 0; }
echo "\${SPOTLIGHT_REPORTS:-}" | grep . | grep "^\$2" || true
SH
    chmod +x "${STUB}/mdutil" "${STUB}/mdfind"
    export SPOTLIGHT_REPORTS="$1"
}

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"

teardown() {
    [ -n "${LOCK_PID:-}" ] && kill "${LOCK_PID}" 2>/dev/null
    record_test_duration
}

# signs <piece> <times> — <piece> repeated <times> times (the fixtures say how long they are).
signs() {
    local out="" i
    for ((i = 0; i < $2; i++)); do out+="$1"; done
    printf '%s' "${out}"
}
