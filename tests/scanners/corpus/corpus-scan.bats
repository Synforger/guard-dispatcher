#!/usr/bin/env bats
# scanners/corpus/corpus-scan: where a repository lives and where it is pushed.
# The fixtures are in _internal/corpus-scan.bash, shared with corpus-scan-content.bats, corpus-scan-tables.bats.

load ../../_internal/helpers
load _internal/corpus-scan

# --- an _exempt repository is compared with no area ---------------------------

@test "corpus: a commit into an _exempt repository is compared with no area, a push to a declared remote is; one in no area is compared with all" {
    printf '%s\n' "${CLIENT_TEXT}" > "${BATS_TEST_TMPDIR}/carried.txt"
    mk_repo_at "${BATS_TEST_TMPDIR}/private/notes"
    git config guard.scope corpus
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --checked --text "${BATS_TEST_TMPDIR}/carried.txt" --repo . --commit
    [ "$output" = "_exempt" ]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/carried.txt" --repo . --commit
    [ "$status" -eq 0 ]                                 # guard.scope corpus does not reach inside _exempt
    git remote add origin git@github.com:someone/notes.git
    seed_visibility someone/notes private
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --checked --text "${BATS_TEST_TMPDIR}/carried.txt" --dest "$(git remote get-url origin)"
    [ "$output" = "_exempt" ]                           # an undeclared private remote lands where its clone lives
    printf 'repo:someone/notes outside\n' >> "${GUARD_CONFIG_DIR}/destinations.txt"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --checked --text "${BATS_TEST_TMPDIR}/carried.txt" --dest "$(git remote get-url origin)"
    [[ "$output" == *"client,company" ]]                # a declared remote is judged where it is
    mk_repo_at "${BATS_TEST_TMPDIR}/notes"
    git config guard.scope corpus
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --checked --text "${BATS_TEST_TMPDIR}/carried.txt" --repo . --commit
    [ "$output" = "client,company" ]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/carried.txt" --repo . --commit
    [ "$status" -ne 0 ]
}

# --- a personal repo is outside every area -------------------------------------

@test "corpus: a client sentence copied into a personal repo is caught" {
    mk_repo other
    commit_line "expected: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a company sentence copied into a personal repo is caught" {
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: text inside an Office document is read, not its compressed bytes" {
    mk_office "${CLIENT}/received/deck.pptx" "第七頁は仮縫いの台帳を示している"
    mk_repo other
    commit_line "資料どおり: 第七頁は仮縫いの台帳を示している"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a commit message is scanned too" {
    mk_repo other
    printf 'ok\n' > ok.txt
    git add ok.txt
    commit_bypassing_hooks "port ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"message"* ]]
}

@test "corpus: a full-width re-typing is folded and still caught" {
    mk_repo other
    commit_line "ｔｈｅ ｃａｌｉｂｒａｔｉｏｎ ｔａｂｌｅ ｒｅａｄｓ ｓｅｖｅｎｔｅｅｎ ａｔ ｄａｗｎ"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a re-typing in other case is folded and still caught" {
    mk_repo other
    commit_line "THE CALIBRATION TABLE READS SEVENTEEN AT DAWN"
    scan_last
    [ "$status" -eq 1 ]
    commit_line "The Calibration Table Reads Seventeen At Dawn"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: 14 copied characters of Japanese are caught, 13 pass" {
    mk_repo other
    commit_line "メモ: 三段目は夜明けに読み直すこと"
    scan_last
    [ "$status" -eq 1 ]
    commit_line "メモ: 三段目は夜明けに読み直すこ"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a run of 13 characters that two different sentences share passes, 14 are caught" {
    printf '%s\n' "この表の見出しを揃えてから棚卸しの結果を台帳へ書き戻す" >> "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "各列の見出しを揃えてから棚卸し、次へ進む"      # の見出しを揃えてから棚卸し: 13
    scan_last
    [ "$status" -eq 0 ]
    commit_line "各列の見出しを揃えてから棚卸しの数を数える"    # の見出しを揃えてから棚卸しの: 14
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: 14 characters count as Japanese from two thirds: nine of Japanese around English pass, ten are caught" {
    printf '%s\n' "Drive 接続の状態を見る手順" >> "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "rive 接続の状態を見る手"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "ive 接続の状態を見る手順"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: tables built at another Japanese run length are not reused once the length changes" {
    mk_repo other
    export GUARD_CORPUS_RUN=12
    commit_line "資料どおり: ${CLIENT_JA}"
    scan_last
    [ "$status" -eq 1 ]
    unset GUARD_CORPUS_RUN
    commit_line "もう一度: ${CLIENT_JA}"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: tables built at another run length of other text are not reused once the length changes" {
    mk_repo other
    export GUARD_CORPUS_LATIN_RUN=30
    commit_line "from the notes: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    unset GUARD_CORPUS_LATIN_RUN
    commit_line "once more: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
}

# store_state <folder> — what a store holds that a scan or a build would change: its tables, its index
# and its summary, as a checksum list.
store_state() {
    (cd "$1" && find . -type f \( -name '*.bin' -o -name 'index.json' -o -name 'summary.json' \) -exec cksum {} + | sort)
}

@test "corpus: a version built before it is deployed leaves the running one's store alone, and both judge at once" {
    export GUARD_CORPUS_MAX_AGE=86400       # no scan walks again: one that finds no tables fitting would build them
    mk_repo other
    export GUARD_CORPUS_RUN=12              # the version that is running
    commit_line "資料どおり: ${CLIENT_JA}"
    scan_last
    [ "$status" -eq 1 ]
    running="$(prints_dir)"
    unset GUARD_CORPUS_RUN                  # the version about to be deployed
    arriving="$(prints_dir)"
    [ "${running}" != "${arriving}" ]
    [ ! -e "${arriving}" ]
    state="$(store_state "${running}")"
    run python3 "${SCAN}" --refresh
    [ "$status" -eq 0 ]
    [ -f "${arriving}/summary.json" ]
    [ "$(store_state "${running}")" = "${state}" ]
    arrived="$(store_state "${arriving}")"
    # The running version judges against its own store, and the one built beside it is not touched.
    export GUARD_CORPUS_RUN=12
    commit_line "もう一度: ${CLIENT_JA}"
    scan_last
    [ "$status" -eq 1 ]
    [ "$(store_state "${arriving}")" = "${arrived}" ]
    state="$(store_state "${running}")"
    # The deployed version judges against the store built beforehand, and the old one is not touched.
    unset GUARD_CORPUS_RUN
    commit_line "三度目: ${CLIENT_JA}"
    scan_last
    [ "$status" -eq 1 ]
    [ "$(store_state "${running}")" = "${state}" ]
}

@test "corpus: a full build drops the stores of other keys untouched for a week, and nothing else" {
    mk_repo other
    cache="${GUARD_CORPUS_CACHE}"
    old="${cache}/prints-4-12-40-2-3" recent="${cache}/prints-4-13-40-2-3" other="${cache}/prints-notes"
    mkdir -p "${old}/docs" "${recent}/docs" "${other}" "${cache}/docs"
    printf '{}' > "${old}/summary.json"
    printf '{}' > "${recent}/summary.json"
    printf '{}' > "${other}/summary.json"
    printf 'x' > "${cache}/docs/older-layout.bin"
    printf '[]' > "${cache}/read-rates.json"
    # Set by python: `date -v` is BSD's and `date -d` GNU's, and the suite runs on both.
    age() { python3 -c 'import os, sys, time; t = time.time() - int(sys.argv[2]) * 86400; os.utime(sys.argv[1], (t, t))' "$1" "$2"; }
    age "${old}/summary.json" 8
    age "${recent}/summary.json" 2
    age "${other}/summary.json" 8
    run python3 "${SCAN}" --refresh
    [ "$status" -eq 0 ]
    [ ! -e "${old}" ]
    [ -e "${recent}/summary.json" ]
    # A folder whose name is no key's is not a store, however old.
    [ -e "${other}/summary.json" ]
    [ -e "$(prints_dir)/summary.json" ]
    [ -e "${cache}/docs/older-layout.bin" ]
    [ -e "${cache}/read-rates.json" ]
}

@test "corpus: fourteen copied characters of kana and signs around a word or two pass, five that say what it is about are caught" {
    printf '%s\n' "そのうえで、環境を作り直してから、もう一度やり直す" "台帳は直していません (= 確認済み)" >> "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "のうえで、環境を作り直してか"      # 環境作直: four
    scan_last
    [ "$status" -eq 0 ]
    commit_line "帳は直していません (= 確"      # 帳直確: three
    scan_last
    [ "$status" -eq 0 ]
    commit_line "環境を作り直してから、もう一"      # 環境作直一: five
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: common English shorter than 40 characters passes" {
    mk_repo other
    commit_line "the calibration table reads seventeen"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a clean scan counts the areas it compared with and names none" {
    mk_repo other
    commit_line "nothing from any document"
    scan_last
    [ "$status" -eq 0 ]
    [[ "$output" == *"built in "*"s: 2 documents in 2 areas"* ]]
    [[ "$output" == *"clean (3 lines against 2 areas)"* ]]
    [[ "$output" != *company* ]]
    [[ "$output" != *client* ]]
}

@test "corpus: an identifier of the client's shape is caught, a longer number is not" {
    mk_repo other
    commit_line "sample qx1234 again"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"shape"* ]]
    commit_line "order QX12345 is a different thing"
    scan_last
    [ "$status" -eq 0 ]
}

# --- where the repo lives decides what it may carry ------------------------------

@test "corpus: a company repo may carry company text but not client text" {
    mk_repo_at "${WORK}/repos/internal"
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a client repo may carry its own text, not the company's around it" {
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: text the company's templates also hold is no area's, so a client repo may carry it" {
    mkdir -p "${BATS_TEST_TMPDIR}/templates"
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/templates/README.md"
    printf '%s\n' "${BATS_TEST_TMPDIR}/templates" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a template repository's tracked files in hidden folders are public too" {
    mkdir -p "${BATS_TEST_TMPDIR}/templates/starter/.notes"
    git -C "${BATS_TEST_TMPDIR}/templates/starter" init -q
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/templates/starter/.notes/README.md"
    git -C "${BATS_TEST_TMPDIR}/templates/starter" add .notes/README.md
    printf '%s\n' "${BATS_TEST_TMPDIR}/templates" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a hidden folder outside a repository, or untracked in one, stays out of what is public" {
    mkdir -p "${BATS_TEST_TMPDIR}/templates/.loose" "${BATS_TEST_TMPDIR}/templates/starter/.scratch"
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/templates/.loose/README.md"
    git -C "${BATS_TEST_TMPDIR}/templates/starter" init -q
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/templates/starter/.scratch/README.md"
    printf '%s\n' "${BATS_TEST_TMPDIR}/templates" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a repository declared outside is outside every area, even private and cloned inside" {
    seed_visibility acme/pipeline private
    printf 'repo:acme/* outside\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${CLIENT_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"declared outside every area"* ]]
}

@test "corpus: an exempt repo is never scanned" {
    mk_repo_at "${BATS_TEST_TMPDIR}/private/state"
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

# --- the destination decides, not the folder ---------------------------------------

@test "corpus: a push URL into a root on another machine lands in that root's area, whatever its form" {
    printf 'company %s host:nas1:/mnt/company\nclient  %s host:build1:~/acme\n' "${WORK}" "${CLIENT}" \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo_at "${BATS_TEST_TMPDIR}/elsewhere/tool"
    local url work client
    work="$(cd -P "${WORK}" && pwd)" client="$(cd -P "${CLIENT}" && pwd)"
    for url in nas1:/mnt/company/sdk.git me@nas1:/mnt/company/sdk.git ssh://me@nas1:2222/mnt/company/sdk.git; do
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --where --dest "${url}"
        [ "$output" = "${work}" ] || { echo "${url} -> ${output}"; return 1; }
    done
    for url in build1:acme/x.git ssh://build1/~/acme/x.git build1:~/acme/x.git; do
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --where --dest "${url}"
        [ "$output" = "${client}" ] || { echo "${url} -> ${output}"; return 1; }
    done
    for url in nas1:/srv/other.git build1:/srv/acme/x.git "${BATS_TEST_TMPDIR}/bare.git"; do
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --where --dest "${url}"
        [ "$output" = "$(pwd -P)" ] || { echo "${url} -> ${output}"; return 1; }   # in no root: the sender
    done
}

@test "corpus: a client's history pushed to the company's machine is judged as sent into the company" {
    printf 'company %s host:nas1:/mnt/company\nclient  %s\n' "${WORK}" "${CLIENT}" > "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo_at "${CLIENT}/repos/pipeline"
    base="$(git rev-parse HEAD)"
    commit_line "${CLIENT_TEXT}"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "nas1:/mnt/company/pipeline.git" "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -ne 0 ]
    [[ "$output" == *"client text"* ]]
    run_pre_push_to "${BATS_TEST_TMPDIR}/bare.git" "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]                                  # a folder of no area: where the client's repo lives
}

# push_new_to <remote> — pre-push of the current branch as a new branch on a configured remote.
push_new_to() {
    local url head
    url="$(git remote get-url --push "$1")"
    head="$(git rev-parse HEAD)"
    run bash -c "printf '%s\n' \"\$1\" | bash '${GUARD_ROOT}/git-hooks/pre-push' \"\$2\" \"\$3\"" _ \
        "refs/heads/develop ${head} refs/heads/develop ${ZERO_SHA}" "$1" "${url}"
}

@test "corpus: a new remote checked against the same areas as one that holds the history takes it unscanned" {
    seed_visibility acme/sdk private
    mk_clone_at "${WORK}/repos/sdk" acme/sdk
    commit_line "${CLIENT_TEXT}"                        # an old commit the company's repository holds
    git update-ref refs/remotes/origin/develop HEAD
    git init -q --bare "${WORK}/machines/nas.git"
    git remote add nas "${WORK}/machines/nas.git"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --checked --dest "${WORK}/machines/nas.git"
    [ "$output" = "client" ]
    push_new_to nas
    [ "$status" -eq 0 ]                                 # it crosses no boundary it has not crossed
    commit_line "again: ${CLIENT_TEXT}"
    push_new_to nas
    [ "$status" -ne 0 ]                                 # what no remote holds is scanned as before
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a push to a URL with no remote's name leaves out what a remote checked the same way holds" {
    seed_visibility acme/sdk private
    mk_clone_at "${WORK}/repos/sdk" acme/sdk
    commit_line "${CLIENT_TEXT}"
    git update-ref refs/remotes/origin/develop HEAD
    git init -q --bare "${WORK}/machines/nas.git"
    head="$(git rev-parse HEAD)"
    run bash -c "printf '%s\n' \"\$1\" | bash '${GUARD_ROOT}/git-hooks/pre-push' \"\$2\" \"\$2\"" _ \
        "refs/heads/develop ${head} refs/heads/develop ${ZERO_SHA}" "${WORK}/machines/nas.git"
    [ "$status" -eq 0 ]
}

@test "corpus: a branch brought up to date with develop does not carry develop's commits again" {
    seed_visibility acme/sdk private
    mk_clone_at "${WORK}/repos/sdk" acme/sdk
    local old merged
    old="$(git rev-parse HEAD)"
    git update-ref refs/remotes/origin/feature/x "${old}"
    git checkout -q -b develop
    commit_line "${CLIENT_TEXT}"                        # on the remote's develop already
    git update-ref refs/remotes/origin/develop HEAD
    git checkout -q -b feature/x "${old}"
    git -c core.hooksPath=/dev/null merge -q --no-ff --no-edit develop
    merged="$(git rev-parse HEAD)"
    run_pre_push_to "git@github.com:acme/sdk.git" "refs/heads/feature/x ${merged} refs/heads/feature/x ${old}"
    [ "$status" -eq 0 ]
    commit_line "again: ${CLIENT_TEXT}"
    run_pre_push_to "git@github.com:acme/sdk.git" "refs/heads/feature/x $(git rev-parse HEAD) refs/heads/feature/x ${old}"
    [ "$status" -ne 0 ]                                 # what the remote does not hold is scanned
    [[ "$output" == *"client text"* ]]
}

@test "corpus: what only a remote checked against other areas holds is scanned on a new remote" {
    seed_visibility acme/sdk private
    seed_visibility acme/sdk-mirror public
    mk_clone_at "${WORK}/repos/sdk" acme/sdk
    git remote add mirror git@github.com:acme/sdk-mirror.git
    commit_line "${CLIENT_TEXT}"
    git update-ref refs/remotes/mirror/develop HEAD     # held by a public mirror, not by origin
    git init -q --bare "${WORK}/machines/nas.git"
    git remote add nas "${WORK}/machines/nas.git"
    push_new_to nas
    [ "$status" -ne 0 ]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a public destination is outside every area, wherever its clone lives" {
    seed_visibility acme/pipeline public
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    base="$(git rev-parse HEAD)"
    commit_line "${CLIENT_TEXT}"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "git@github.com:acme/pipeline.git" "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -ne 0 ]
    [[ "$output" == *"is public on GitHub"* ]]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a public company repo inside the company folder may not carry company text" {
    seed_visibility acme/sdk public
    mk_clone_at "${WORK}/repos/sdk" acme/sdk
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/sdk.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a private destination cloned inside the client may carry client text" {
    seed_visibility acme/pipeline private
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${CLIENT_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 0 ]
}

@test "corpus: a private destination with no clone on this machine is outside every area" {
    seed_visibility acme/elsewhere private
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${CLIENT_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/elsewhere.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"no clone on this machine"* ]]
}

@test "corpus: a destination GitHub cannot be asked about is treated as public" {
    mk_clone_at "${CLIENT}/repos/pipeline" acme/unasked
    commit_line "${CLIENT_TEXT}"
    FAIL_DIR="${BATS_TEST_TMPDIR}/nogh"; mkdir -p "${FAIL_DIR}"
    printf '#!/bin/sh\nexit 1\n' > "${FAIL_DIR}/gh"; chmod +x "${FAIL_DIR}/gh"
    https_proxy=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 PATH="${FAIL_DIR}:${PATH}" \
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/unasked.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"is unknown on GitHub"* ]]
}

@test "corpus: a token in the environment that cannot see the repo does not hide gh's own accounts" {
    mk_clone_at "${CLIENT}/repos/pipeline" acme/scoped
    commit_line "${CLIENT_TEXT}"
    # gh answers 404 while GH_TOKEN is set (a token scoped to other repos) and
    # "private" from its own account store once it is not.
    FAKE_DIR="${BATS_TEST_TMPDIR}/scopedgh"; mkdir -p "${FAKE_DIR}"
    printf '#!/bin/sh\n[ -n "$GH_TOKEN" ] && exit 1\necho true\n' > "${FAKE_DIR}/gh"; chmod +x "${FAKE_DIR}/gh"
    GH_TOKEN=scoped https_proxy=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 PATH="${FAKE_DIR}:${PATH}" \
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/scoped.git
    [ "$status" -eq 0 ]
}

@test "corpus: --where names the clone of a private destination, OUTSIDE for a public one" {
    seed_visibility acme/pipeline private
    seed_visibility acme/sdk public
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --where --dest git@github-work:acme/pipeline.git
    [ "$status" -eq 0 ]
    [[ "$output" == *"clients/acme/repos/pipeline" ]]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --where --dest https://github.com/acme/sdk
    [[ "$output" == *"OUTSIDE" ]]
}

# gh_shim — put gh-guard in front of a fake gh that only records that it ran.
gh_shim() {
    SHIM_DIR="${BATS_TEST_TMPDIR}/shim"; REAL_DIR="${BATS_TEST_TMPDIR}/real"
    mkdir -p "${SHIM_DIR}" "${REAL_DIR}"
    ln -sf "${GUARD_ROOT}/gh-shim/gh-guard.sh" "${SHIM_DIR}/gh"
    printf '#!/usr/bin/env bash\ntouch "%s/ran"\n' "${BATS_TEST_TMPDIR}" > "${REAL_DIR}/gh"
    chmod +x "${REAL_DIR}/gh"
    GH_PATH="${SHIM_DIR}:${REAL_DIR}:${PATH}"
}

@test "gh-guard: client text sent from inside the client folder to a public repo is refused" {
    seed_visibility someone/public-tool public
    gh_shim
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "see: ${CLIENT_TEXT}"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
}

@test "gh-guard: a scan that breaks refuses the call as not judged, not as private text" {
    seed_visibility someone/public-tool public
    gh_shim
    mk_repo other
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "nothing private here"
    [ "$status" -eq 0 ]
    rm -f "${BATS_TEST_TMPDIR}/ran"
    export GUARD_CORPUS_MAX_AGE=3600
    echo '[' > "$(prints_dir)/docs/index.json"
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "still nothing private"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
    [[ "$output" == *"could not judge this command"* ]]
    [[ "$output" != *"carries text from a private area"* ]]
}

@test "gh-guard: an api call naming a public repo is judged by that repo" {
    seed_visibility someone/public-tool public
    gh_shim
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    PATH="${GH_PATH}" run gh api -X POST repos/someone/public-tool/issues -f body="${CLIENT_TEXT}"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
}

@test "gh-guard: client text to the client's own private repo is sent" {
    seed_visibility acme/pipeline private
    gh_shim
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    cd "${BATS_TEST_TMPDIR}"
    PATH="${GH_PATH}" run gh pr create -R acme/pipeline --title t --body "see: ${CLIENT_TEXT}"
    [ "$status" -eq 0 ]
    [ -f "${BATS_TEST_TMPDIR}/ran" ]
}

@test "gh-guard: a gist is outside every area" {
    gh_shim
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    printf '%s\n' "${CLIENT_TEXT}" > note.txt
    PATH="${GH_PATH}" run gh gist create note.txt
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
}

# --- what is not specific to an area ---------------------------------------------

@test "corpus: a phrase in allow.txt passes" {
    printf '%s\n' "${CLIENT_TEXT}" > "${GUARD_CONFIG_DIR}/allow.txt"
    mk_repo other
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "gh-guard: the signature line of a pull request passes once it is in allow.txt, and private text beside it does not" {
    # an area's document that quotes the line every pull request ends with
    SIGNATURE='🤖 Generated with [Claude Code](https://claude.com/claude-code)'
    printf '%s\n' "${SIGNATURE}" > "${CLIENT}/received/pull-requests.md"
    seed_visibility someone/public-tool public
    gh_shim
    mk_repo other
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "Fix the label"$'\n\n'"${SIGNATURE}"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
    printf '%s\n' "${SIGNATURE}" > "${GUARD_CONFIG_DIR}/allow.txt"
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "see: ${CLIENT_TEXT}"$'\n\n'"${SIGNATURE}"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
    PATH="${GH_PATH}" run gh pr create -R someone/public-tool --title t --body "Fix the label"$'\n\n'"${SIGNATURE}"
    [ "$status" -eq 0 ]
    [ -f "${BATS_TEST_TMPDIR}/ran" ]
}

@test "corpus: text that also appears in public background text passes" {
    printf 'from a public readme: %s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/public/README.md"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a file a repository does not track is not its document" {
    mk_repo_at "${CLIENT}/repos/tool"
    printf 'a readme sentence that is only local scratch output here\n' > README.md
    mk_repo other
    commit_line "a readme sentence that is only local scratch output here"
    scan_last
    [ "$status" -eq 0 ]
}

# --- a document changed after the build is checked at once --------------------------

@test "corpus: a document Spotlight reports as changed is caught without a full rebuild" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    # Spotlight answers with physical paths (= /var/folders is /private/var/folders)
    SPOTLIGHT_REPORTS="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${CLIENT}/received/late.md")"
    export SPOTLIGHT_REPORTS
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
}

@test "corpus: a sentence taken out of a document is no longer the area's text once the change is seen" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/draft.md"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    # the draft is rewritten: the sentence leaves it
    printf 'the order is settled with the mill in the north by friday\n' > "${CLIENT}/received/draft.md"
    SPOTLIGHT_REPORTS="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${CLIENT}/received/draft.md")"
    export SPOTLIGHT_REPORTS
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    # what the draft says now is the area's text
    commit_line "the order is settled with the mill in the north by friday"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a rewritten document of a large area starts a walk the scan does not wait for" {
    export GUARD_CORPUS_MAX_AGE=3600 GUARD_CORPUS_SMALL_AREA=0
    spotlight_stub ""
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/draft.md"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    printf 'the order is settled with the mill in the north by friday\n' > "${CLIENT}/received/draft.md"
    SPOTLIGHT_REPORTS="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${CLIENT}/received/draft.md")"
    export SPOTLIGHT_REPORTS
    commit_line "nothing private either"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    [[ "$output" == *"a document of a large area was rewritten: its walk goes on apart from this scan"* ]]
    [[ "$output" != *"longer than 0s"* ]]
}

@test "corpus: bringing the tables up to date says what took the time when it took long" {
    export GUARD_CORPUS_MAX_AGE=3600 GUARD_CORPUS_SLOW_SAY=0
    spotlight_stub ""
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    printf 'the order is settled with the mill in the north by friday\n' > "${CLIENT}/received/late.md"
    SPOTLIGHT_REPORTS="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${CLIENT}/received/late.md")"
    export SPOTLIGHT_REPORTS
    commit_line "nothing private either"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    [[ "$output" =~ "brought the tables up to date in "[0-9]+s": finding what changed "[0-9]+s", reading 1 document "[0-9]+s", merging "[0-9]+s ]]
}

# index_has <path> — the index (docs/index.json) still names <path> as a document. The index
# names real paths (macOS's temp folder sits behind a symlink); a deleted file's folder still
# resolves, so the path is resolved before the lookup.
index_has() {
    python3 -c "
import json, os, sys
with open('$(prints_dir)/docs/index.json') as fh:
    index = json.load(fh)
sys.exit(0 if os.path.realpath(sys.argv[1]) in index else 1)" "$1"
}

@test "corpus: a nested area's root folder among the changes is passed over, and the documents beside it are still caught" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    # Asked under the company's root, Spotlight also lists folders whose content moved: the
    # client's root folder is one when a file is made right inside it.
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/late.md"
    SPOTLIGHT_REPORTS="$(python3 -c 'import os,sys;print("\n".join(os.path.realpath(p) for p in sys.argv[1:]))' \
        "${CLIENT}" "${CLIENT}/late.md")"
    export SPOTLIGHT_REPORTS
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"Traceback"* ]]
    [[ "$output" != *"walking the private documents"* ]]
}

@test "corpus: a scan that breaks says it could not judge (exit 2), not that it found text" {
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    export GUARD_CORPUS_MAX_AGE=3600
    echo '[' > "$(prints_dir)/docs/index.json"
    commit_line "still nothing private"
    scan_last
    [ "$status" -eq 2 ]
    [[ "$output" == *"could not judge"* ]]
    [[ "$output" != *"Traceback"* ]]
    [ "$(printf '%s\n' "$output" | grep -c '^    ')" -eq 0 ]
}

@test "corpus: when Spotlight cannot answer, an edited document is caught without a full rebuild" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last               # first look: nothing built yet, a full walk either way
    [ "$status" -eq 0 ]
    [[ "$output" == *"walking the private documents"* ]]
    printf 'the dye lot for the spring run arrives on the ninth\n' >> "${CLIENT}/received/notes.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last               # Spotlight is down: the stat fallback finds the edit
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
}

@test "corpus: when Spotlight does not index an area, an edited document is still caught by the stat fallback" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf '#!/bin/sh\nexit 0\n' > "${STUB}/mdfind"   # finds nothing, not even a known document
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    printf 'the dye lot for the spring run arrives on the ninth\n' >> "${CLIENT}/received/notes.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
}

@test "corpus: when Spotlight cannot answer, a deleted document drops from the index and its text with it" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    run index_has "${CLIENT}/received/notes.md"
    [ "$status" -eq 0 ]
    rm "${CLIENT}/received/notes.md"
    commit_line "the file is gone now"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    run index_has "${CLIENT}/received/notes.md"
    [ "$status" -ne 0 ]
    # the area's text is what its folder holds now: the walk the deletion made due merged the
    # table anew, and the text the deleted document held is no longer the area's
    commit_line "expected: ${CLIENT_TEXT}"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: when Spotlight cannot answer, a new document and a new folder are caught without a full walk" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    # created since the last look: its folder's modification time moved, so only that folder is
    # listed again -- found at once, without walking everything
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
    # a folder that did not exist at the last look is walked whole
    mkdir -p "${CLIENT}/received/new-batch/inner"
    printf 'the loom in bay four is retuned every second tuesday\n' > "${CLIENT}/received/new-batch/inner/note.md"
    commit_line "the loom in bay four is retuned every second tuesday"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
}

# --- wiring -----------------------------------------------------------------------

@test "pre-push: a push carrying client text is blocked" {
    mk_repo other
    base="$(git rev-parse HEAD)"
    commit_line "${CLIENT_TEXT}"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -ne 0 ]
    [[ "$output" == *"private area"* ]]
}

@test "pre-push: a rewritten history does not compare again the files its destination already holds" {
    mk_repo other
    dest="${BATS_TEST_TMPDIR}/dest.git"
    git init -q --bare "${dest}"
    # the destination has carried this file all along (it went there before the areas were set)
    printf '%s\n' "${CLIENT_TEXT}" > held.txt && git add held.txt
    commit_bypassing_hooks "add a file the destination holds"
    git -c core.hooksPath=/dev/null push -q "${dest}" HEAD:refs/heads/develop
    old="$(git rev-parse HEAD)"
    # a rewrite: same tree, a new message, a new hash; the old tip is not known here any more
    new="$(git commit-tree "HEAD^{tree}" -p HEAD~1 -m "add the file, reworded")"
    git update-ref refs/heads/develop "${new}"
    git reflog expire --expire=now --all && git gc -q --prune=now
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [[ "$output" != *"private area"* ]]
    # a file the destination does not hold is still compared
    printf 'notes\n%s\n' "${CLIENT_TEXT}" > fresh.txt && git add fresh.txt
    newer="$(git commit-tree "$(git write-tree)" -p "${new}" -m "add a fresh file")"
    run bash -c "printf '%s\n' 'refs/heads/develop ${newer} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -ne 0 ]
    [[ "$output" == *"private area"* ]]
    [[ "$output" == *"fresh.txt"* ]]
}

@test "pre-push: a rewritten history does not compare again the commit texts its destination already holds" {
    mk_repo other
    dest="${BATS_TEST_TMPDIR}/dest.git"
    git init -q --bare "${dest}"
    echo "theirs" > theirs.txt && git add theirs.txt
    commit_bypassing_hooks "notes: ${CLIENT_TEXT}"
    git -c core.hooksPath=/dev/null push -q "${dest}" HEAD:refs/heads/develop
    old="$(git rev-parse HEAD)"
    # the seed reworded: the commit above it comes back with a new hash and the same text
    seed="$(git commit-tree "HEAD~1^{tree}" -m "seed, reworded")"
    new="$(git commit-tree "HEAD^{tree}" -p "${seed}" -m "notes: ${CLIENT_TEXT}")"
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 0 ]
    [[ "$output" != *"private area"* ]]
    # a text the destination does not hold is still compared
    newer="$(git commit-tree "HEAD^{tree}" -p "${new}" -m "again: ${CLIENT_TEXT}")"
    run bash -c "printf '%s\n' 'refs/heads/develop ${newer} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -ne 0 ]
    [[ "$output" == *"private area"* ]]
    [[ "$output" == *"${newer:0:7} message"* ]]
}

# --- a repository's owner, declared --------------------------------------------------------

@test "corpus: a private repo of the company's organization cloned in the client takes the client's text and the company's" {
    seed_visibility acme/pipeline private
    printf 'repo:acme/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${CLIENT_TEXT}"
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~2..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 0 ]
}

@test "corpus: the declared owner lets in its own text only: another client's text is still refused" {
    mkdir -p "${WORK}/clients/beta"
    printf '%s\n' "the beta fixture lists eleven sensors along the north wall" > "${WORK}/clients/beta/plan.md"
    printf 'beta %s\n' "${WORK}/clients/beta" >> "${GUARD_CONFIG_DIR}/areas.txt"
    seed_visibility acme/pipeline private
    printf 'repo:acme/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "the beta fixture lists eleven sensors along the north wall"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"beta text"* ]]
}

@test "corpus: without the owner declared, company text into a client's repo is still refused" {
    seed_visibility acme/pipeline private
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a public repository is outside every area, whatever area a line declares for it" {
    seed_visibility acme/pipeline public
    printf 'repo:acme/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${WORK}/repos/pipeline" acme/pipeline
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a repository whose visibility has no answer keeps the area declared for it" {
    seed_visibility acme/pipeline unknown
    printf 'repo:acme/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_repo_at "${BATS_TEST_TMPDIR}/elsewhere/pipeline"
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 0 ]
}

@test "corpus: a declared area with no clone inside it is where the repository sits, as before" {
    seed_visibility acme/pipeline private
    printf 'repo:acme/* client\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${WORK}/repos/pipeline" acme/pipeline
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}
