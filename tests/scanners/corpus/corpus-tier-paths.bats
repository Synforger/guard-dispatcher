#!/usr/bin/env bats
# A commit that lists paths of the repository it is made in (the shape of a session's auto-index:
# one JSON line holding the paths the session's commits touched) is not a copy of another area's
# text because that area's documents name the same folders.
#
# Everything is made up under $BATS_TEST_TMPDIR: an agent's repository holding two areas'
# folders (the tier `alpha` and the tier `bravo`), and a deck of `bravo` that names pages of the
# tier `alpha`, as a summary of one area names the places of another.

load ../../_internal/helpers

HEAD_OF_PAGES="projects/aurora/subprojects/birch/pages"
OPEN_PAGE="${HEAD_OF_PAGES}/ses_0a1b2c3d4e5f"
CLOSED_PAGE="${HEAD_OF_PAGES}/ses_9f8e7d6c5b4a"
NEVER_HELD_PAGE="${HEAD_OF_PAGES}/ses_ffffffffffff"
DECK_SENTENCE="the fitting room keeps the working pages of the winter run"

setup() {
    setup_words
    export GUARD_CORPUS_MAX_AGE=0
    # The fixture repository must never find the repository this suite runs in.
    export GIT_CEILING_DIRECTORIES="${BATS_TEST_TMPDIR}"
    WORK="${BATS_TEST_TMPDIR}/work"
    REPO="${WORK}/agent"
    ALPHA="${REPO}/projects/aurora/subprojects/birch"
    BRAVO="${REPO}/projects/cobalt"
    mkdir -p "${ALPHA}/pages/ses_0a1b2c3d4e5f" "${ALPHA}/pages/ses_9f8e7d6c5b4a" \
        "${ALPHA}/journal/2026-12-03" "${BRAVO}/received" "${GUARD_CONFIG_DIR}"
    printf 'memo\n' > "${ALPHA}/pages/ses_0a1b2c3d4e5f/memo.md"
    printf 'memo\n' > "${ALPHA}/pages/ses_9f8e7d6c5b4a/memo.md"
    printf 'plan\n' > "${ALPHA}/plan.md"
    git init -q "${REPO}"
    git -C "${REPO}" config user.email "${ALLOWED_EMAIL}"
    git -C "${REPO}" config user.name "Fixture"
    git -C "${REPO}" config commit.gpgsign false
    git -C "${REPO}" config guard.scope corpus
    git -C "${REPO}" add -A
    git -C "${REPO}" -c core.hooksPath=/dev/null commit -q -m "pages of the tier"
    # A tab closed: its page is gone from the tree and stays in the history.
    git -C "${REPO}" rm -q -r "projects/aurora/subprojects/birch/pages/ses_9f8e7d6c5b4a"
    git -C "${REPO}" -c core.hooksPath=/dev/null commit -q -m "close a tab"
}

# write_areas <with-repo-area|without-repo-area> — the areas.txt of the fixture; the repository is an area of
# its own when asked (the destination's own areas decide which paths are its own places).
write_areas() {
    {
        [ "$1" = "with-repo-area" ] && printf 'home %s\n' "${REPO}"
        printf 'alpha %s\nbravo %s\n' "${ALPHA}" "${BRAVO}"
    } > "${GUARD_CONFIG_DIR}/areas.txt"
}

# bravo_names_pages — a deck of the other area that says something of its own and names pages of
# the tier alpha.
bravo_names_pages() {
    mk_pdf "${BRAVO}/received/summary.pdf" \
        "${DECK_SENTENCE}. They are listed under ${OPEN_PAGE}/ and ${HEAD_OF_PAGES}/ses_1111222233334444/"
}

# stage_index <path>... — stage a session's auto-index (the record extract-artifact-index writes:
# one JSON line, the paths in a list) naming the given paths of the repository.
stage_index() {
    local file="${ALPHA}/journal/2026-12-03/session-01-auto-index.jsonl"
    python3 -I - "${file}" "$@" <<'PY'
import json, sys
record = {"session": "2026-12-03-01", "touched_files_agent": sys.argv[2:], "prs_today": []}
open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(record, ensure_ascii=False) + "\n")
PY
    git -C "${REPO}" add -f "${file}"
}

commit_hook() {
    cd "${REPO}" || return 1
    run_pre_commit
}

@test "tier paths: an index naming pages is clean while no other area's document names them" {
    write_areas with-repo-area
    stage_index "${OPEN_PAGE}/memo.md" "${CLOSED_PAGE}/memo.md"
    commit_hook
    [ "$status" -eq 0 ]
}

@test "tier paths: pages of the tree are the repository's own places, even when a deck of another area names them" {
    write_areas with-repo-area
    bravo_names_pages
    stage_index "${OPEN_PAGE}/memo.md"
    commit_hook
    [ "$status" -eq 0 ]
}

@test "tier paths: a page of a closed tab, held by the repository's history, is no other area's text" {
    write_areas with-repo-area
    bravo_names_pages
    stage_index "${OPEN_PAGE}/memo.md" "${CLOSED_PAGE}/memo.md"
    commit_hook
    [ "$status" -eq 0 ]
}

@test "tier paths: a repository that is no area's own takes the same pages as its own places" {
    write_areas without-repo-area
    bravo_names_pages
    stage_index "${OPEN_PAGE}/memo.md" "${CLOSED_PAGE}/memo.md"
    commit_hook
    [ "$status" -eq 0 ]
}

@test "tier paths: a tier whose name is written in Japanese is held by its names the same way" {
    local page="projects/aurora/subprojects/縫製室/pages/ses_5a5a5a5a5a5a"
    mkdir -p "${REPO}/${page}"
    printf 'memo\n' > "${REPO}/${page}/memo.md"
    git -C "${REPO}" add -A
    git -C "${REPO}" -c core.hooksPath=/dev/null commit -q -m "a tier named in Japanese"
    git -C "${REPO}" rm -q -r "${page}"
    git -C "${REPO}" -c core.hooksPath=/dev/null commit -q -m "close it"
    write_areas without-repo-area
    mk_office "${BRAVO}/received/summary.pptx" "${DECK_SENTENCE}. They are listed under ${page}/ and projects/aurora/subprojects/縫製室/pages/ses_1111222233334444/"
    stage_index "${page}/memo.md"
    commit_hook
    [ "$status" -eq 0 ]
}

@test "tier paths: a page the repository never held stays text that a deck of another area can match" {
    write_areas without-repo-area
    bravo_names_pages
    stage_index "${NEVER_HELD_PAGE}/memo.md"
    commit_hook
    [ "$status" -eq 1 ]
    [[ "$output" == *"bravo text"* ]]
}

@test "tier paths: a sentence of the deck copied beside the paths is still a hit" {
    write_areas without-repo-area
    bravo_names_pages
    stage_index "${OPEN_PAGE}/memo.md"
    printf '%s, so they say\n' "${DECK_SENTENCE}" >> "${ALPHA}/plan.md"
    git -C "${REPO}" add "${ALPHA}/plan.md"
    commit_hook
    [ "$status" -eq 1 ]
    [[ "$output" == *"bravo text"* ]]
}

# A sentence of a deck of another area, written after a path the repository holds, with no space between.
TAIL_SENTENCE="冬の試作では仮縫いの寸法を三回測り直してから型紙を起こし直すと決めたので裁断は来週の火曜に回すことにした"

# commit_line_after <areas form> <line added to alpha's plan.md> — commit it with that sentence in bravo's deck.
commit_line_after() {
    write_areas "$1"
    mk_office "${BRAVO}/received/notes.pptx" "${TAIL_SENTENCE}"
    printf '%s\n' "$2" >> "${ALPHA}/plan.md"
    git -C "${REPO}" add "${ALPHA}/plan.md"
    commit_hook
}

@test "tier paths: the sentence alone is a hit" {
    commit_line_after without-repo-area "${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: a fragment after a path the repository holds is still compared" {
    commit_line_after without-repo-area "./plan.md#${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: a query after a long path the repository holds is still compared" {
    commit_line_after without-repo-area "projects/aurora/subprojects/birch/plan.md?${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: a fragment after a closed page's path is still compared" {
    commit_line_after without-repo-area "${CLOSED_PAGE}/memo.md#${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: a fragment inside a Markdown link is still compared" {
    commit_line_after without-repo-area "[decided](./plan.md#${TAIL_SENTENCE})"
    [ "$status" -eq 1 ]
}

@test "tier paths: a fragment after a path of the destination's own area is still compared" {
    commit_line_after with-repo-area "./plan.md#${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: a fragment after a path the repository never held is a hit" {
    commit_line_after without-repo-area "./nothere.md#${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

@test "tier paths: the sentence a space away from a held path is a hit" {
    commit_line_after without-repo-area "./plan.md ${TAIL_SENTENCE}"
    [ "$status" -eq 1 ]
}

# scan_range — what a push of the newest commit sends, judged where the repository lives.
scan_range() {
    cd "${REPO}" || return 1
    git -c core.hooksPath=/dev/null commit -q -m "the session's index"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD
}

@test "tier paths: a push of the index is judged as the commit was" {
    write_areas without-repo-area
    bravo_names_pages
    stage_index "${OPEN_PAGE}/memo.md" "${CLOSED_PAGE}/memo.md"
    scan_range
    [ "$status" -eq 0 ]
}
