# Shared fixtures for the guard-dispatcher test suite.
#
# Every test gets a throwaway git repo under $BATS_TEST_TMPDIR and a
# sentinel-only word list, so no real operator data is ever touched and
# the suite runs identically on any machine.

GUARD_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# What the session running the tests was handed (the folder its launcher works in, the
# destination a push of it fetched, the platform root it runs under) is not the fixtures': a test
# sets them itself.
unset GUARD_WORK_FOLDER GUARD_DEST_KNOWN AGENT_PLATFORM_ROOT

# The fixture remotes are GitHub addresses no test can reach. A push that rewrites history, or
# carries an author unknown here, fetches its destination; over ssh that waits on GitHub and can
# hang the suite. git reaches local paths only, so such a fetch fails at once, as an unreachable
# destination does, and a test that wants a destination gives a local one.
export GIT_ALLOW_PROTOCOL=file

# A test that sets GUARD_CORPUS_MAX_AGE=0 means "every scan walks, and judges by the walk": it waits for the
# walk a due scan starts, which a scan does not do by default. A test of the default unsets this.
export GUARD_CORPUS_DUE_WALK_WAIT=60

# A test that hangs fails on its own instead of holding the whole suite: bats stops any test that
# runs longer than this. The value is three times the slowest test of an ordinary run (5.4 s,
# rounded up); a run may set its own in the environment.
BATS_TEST_TIMEOUT="${BATS_TEST_TIMEOUT:-17}"

# Write how long the test that just ran took, for tests/setup_suite.bash to name the slowest ones
# after the last test. A test file that defines its own teardown calls this from it.
record_test_duration() {
    [ -n "${BATS_TEST_START_TIME:-}" ] || return 0   # a bats that does not keep the start time
    local now_ms
    get_mills_since_epoch now_ms
    local elapsed_ms=$((now_ms - BATS_TEST_START_TIME))
    mkdir -p "${BATS_RUN_TMPDIR}/durations"
    printf '%d.%03d %s::%s\n' $((elapsed_ms / 1000)) $((elapsed_ms % 1000)) \
        "${BATS_TEST_FILENAME#"${GUARD_ROOT}/"}" "${BATS_TEST_DESCRIPTION}" \
        > "${BATS_RUN_TMPDIR}/durations/${BATS_SUITE_TEST_NUMBER}"
}

teardown() { record_test_duration; }

# The sentinel the fixture word list flags. Deliberately gibberish so it
# can never collide with legitimate repo content.
SENTINEL="XLEAKX7q3z"

ALLOWED_EMAIL="synforger@users.noreply.github.com"
SYNFORGER_URL="git@github.com:Synforger/fixture-repo.git"
OTHER_URL="git@github.com:someone-else/fixture-repo.git"

setup_words() {
    export ANON_WORDS_FILE="${BATS_TEST_TMPDIR}/words.txt"
    printf '%s\n' "${SENTINEL}" > "${ANON_WORDS_FILE}"
    # The corpus scan reads the machine's private areas by default; a test must
    # never depend on (or build fingerprints of) the operator's real documents.
    export GUARD_CONFIG_DIR="${BATS_TEST_TMPDIR}/guard-config"
    export GUARD_CORPUS_CACHE="${BATS_TEST_TMPDIR}/guard-cache"
    # The corpus scan asks GitHub whether a destination is public. The fixture
    # remotes are answered from the cache so no test depends on the network.
    seed_visibility synforger/fixture-repo private
    seed_visibility someone-else/fixture-repo private
}

# seed_visibility <owner/repo> <public|private> — answer the corpus scan's
# visibility question for one repo without asking GitHub.
seed_visibility() {
    local known="${GUARD_CORPUS_CACHE}/visibility.json"
    mkdir -p "${GUARD_CORPUS_CACHE}"
    [ -s "${known}" ] || printf '{}' > "${known}"
    jq -c --arg slug "$1" --arg seen "$2" '.[$slug] = [$seen, now]' "${known}" > "${known}.new" && mv "${known}.new" "${known}"
}

# mk_repo <kind> — create a fixture repo and cd into it.
#   kind: synforger | other | no-remote
mk_repo() {
    local kind="$1"
    local dir="${BATS_TEST_TMPDIR}/repo-${kind}-${RANDOM}"
    git init -q "${dir}"
    cd "${dir}" || return 1
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    case "${kind}" in
        synforger) git remote add origin "${SYNFORGER_URL}" ;;
        other)     git remote add origin "${OTHER_URL}" ;;
        no-remote) : ;;
    esac
    echo "seed" > seed.txt
    git add seed.txt
    git -c core.hooksPath=/dev/null commit -q -m "seed"
}

# commit_bypassing_hooks <msg> — commit whatever is staged without any hooks
# (fixtures need to create "bad" history that the hooks would block).
commit_bypassing_hooks() {
    git -c core.hooksPath=/dev/null commit -q -m "$1"
}

# publish_hooks [branch] — commit the repository's .githooks and let a branch of origin carry them,
# as a fetch of a pushed branch would (the dispatcher runs a trusted owner's hook only then).
publish_hooks() {
    git add .githooks
    commit_bypassing_hooks "hooks"
    git update-ref "refs/remotes/origin/${1:-develop}" HEAD
}

run_pre_commit() { run bash "${GUARD_ROOT}/git-hooks/pre-commit"; }
run_commit_msg() { run bash "${GUARD_ROOT}/git-hooks/commit-msg" "$@"; }

# run_pre_push <stdin-line...> — feed ref lines to the pre-push dispatcher.
run_pre_push() {
    local input=""
    local line
    for line in "$@"; do
        input="${input}${line}
"
    done
    run bash -c "printf '%s' \"\$1\" | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${SYNFORGER_URL}'" _ "${input}"
}

# run_pre_push_to <url> <stdin-line...> — the same, pushing to a given remote URL.
run_pre_push_to() {
    local url="$1" input="" line
    shift
    for line in "$@"; do
        input="${input}${line}
"
    done
    run bash -c "printf '%s' \"\$1\" | bash '${GUARD_ROOT}/git-hooks/pre-push' origin \"\$2\"" _ "${input}" "${url}"
}

ZERO_SHA="0000000000000000000000000000000000000000"

# mk_office <path> <text> — a minimal Office document: a zip whose only XML part
# carries <text>. Real .pptx/.docx files are zips, so a scanner that reads the
# raw bytes sees compressed data and never the words.
mk_office() {
    local path="$1" text="$2" work
    work="$(mktemp -d "${BATS_TEST_TMPDIR}/office.XXXXXX")" || return 1
    mkdir -p "${work}/ppt/slides"
    printf '<?xml version="1.0"?><p:sld><a:t>%s</a:t></p:sld>\n' "${text}" \
        > "${work}/ppt/slides/slide1.xml"
    ( cd "${work}" && zip -q -r "${path}" . )
    rm -rf "${work}"
}

# mk_pdf <path> <text> [flate] — a one-page PDF whose text layer holds <text> (ASCII). With
# flate the page stream is compressed, as in a real PDF, so its bytes do not show the text.
mk_pdf() {
    python3 - "$1" "$2" "${3:-}" <<'PY'
import sys, zlib
path, text, flate = sys.argv[1], sys.argv[2], sys.argv[3] == "flate"
stream = f"BT /F1 10 Tf 20 700 Td ({text}) Tj ET".encode()
filt = b""
if flate:
    stream, filt = zlib.compress(stream), b" /Filter /FlateDecode"
objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d%s >>\nstream\n" % (len(stream), filt) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
out, offsets = b"%PDF-1.4\n", []
for i, body in enumerate(objs, 1):
    offsets.append(len(out))
    out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
xref = len(out)
out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
open(path, "wb").write(out)
PY
}

# Install a fake `gh` on PATH. Every GitHub call is clean except the
# issue-comments endpoint, which echoes $STUB_SENTINEL — this proves the
# audit actually queries and scans repos/<r>/issues/comments.
setup_gh_stub() {
    local bindir="${BATS_TEST_TMPDIR}/stub-bin"
    mkdir -p "${bindir}"
    cat > "${bindir}/gh" <<'STUB'
#!/usr/bin/env bash
if [ "$1" = "auth" ] && [ "$2" = "status" ]; then exit 0; fi
if [ "$1" = "repo" ] && [ "$2" = "view" ]; then echo '{}'; exit 0; fi
if [ "$1" = "api" ]; then
    for arg in "$@"; do
        case "$arg" in
            */issues/comments*) printf '%s\n' "${STUB_SENTINEL}"; exit 0 ;;
            */pulls/comments*)  exit 0 ;;
            */issues*)          exit 0 ;;
            */releases*)        exit 0 ;;
            */actions/runs*)    exit 0 ;;
        esac
    done
    exit 0
fi
exit 0
STUB
    chmod +x "${bindir}/gh"
    export PATH="${bindir}:${PATH}"
}

# leak_in_history <name> — a commit that adds the sentinel and one that removes it again.
leak_in_history() {
    echo "text ${SENTINEL}" > "$1.txt" && git add "$1.txt" && commit_bypassing_hooks "feat: $1"
    git rm -q "$1.txt" && commit_bypassing_hooks "chore: drop $1"
}

# hook_entry <area-guard.py> [argument...] — the entry guard for a test that feeds it a call on stdin, run as the settings
# entry runs it: through the fail_closed.py beside it, which loads the guard as a module. A script run directly is
# compiled again at every start (the guard's 7,600 lines take about 50 ms); a module is compiled once and kept, so a
# call of the guard takes about 140 ms and not 190 ms. What the guard says and the status it ends with are the same: run
# directly, it too runs its own `main` through fail_closed.run. With an argument after the file (a subcommand: `marks`,
# `may-write`, ...) the guard is run as it is, for its subcommands are not the settings entry's. It is a function of its
# own and not a `python3` that takes the name over: `command -v python3` and a program put in the background
# (`python3 server.py &`, whose `$!` a test kills) would meet the function, not the program.
hook_entry() {
    if [ "$#" -eq 1 ] && [ -f "${1%/*}/fail_closed.py" ]; then
        python3 "${1%/*}/fail_closed.py" "$1"
    else
        python3 "$@"
    fi
}
