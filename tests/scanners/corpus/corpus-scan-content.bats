#!/usr/bin/env bats
# scanners/corpus/corpus-scan: what counts as copied text: code, data, PDF, markup, and what a repository may hold.
# The fixtures are in _internal/corpus-scan.bash, shared with corpus-scan.bats, corpus-scan-tables.bats.

load ../../_internal/helpers
load _internal/corpus-scan

# --- code, data and PDF ------------------------------------------------------------

@test "corpus: a whole line of a client repository's code is caught, however it is indented" {
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    mk_repo other
    commit_line "        calibrated = apply_offset_table(raw_frames, acme_offsets, window=17)"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a short line of code is too common to mean anything" {
    client_code "${CODE_LINE}"
    mk_repo other
    commit_line "    return x"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: code in a vendored folder is someone else's, not the area's" {
    export GUARD_CORPUS_CODE_LINES=1
    mk_repo_at "${CLIENT}/repos/pipeline"
    mkdir -p third_party/lib
    printf '%s\n' "${CODE_LINE}" > third_party/lib/x.py
    git add third_party
    commit_bypassing_hooks "vendor"
    mk_repo other
    commit_line "${CODE_LINE}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a line of code also found in public code is not the area's" {
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    mkdir -p "${BATS_TEST_TMPDIR}/public/lib"
    printf '%s\n' "${CODE_LINE}" > "${BATS_TEST_TMPDIR}/public/lib/same.py"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "${CODE_LINE}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: by default a lone common line of code passes and a copied block is caught" {
    mk_repo_at "${CLIENT}/repos/pipeline"
    printf 'def run():\n%s\n    result = merge_panels(calibrated, seam_allowance=0.35)\n' "${CODE_LINE}" > pipeline.py
    git add pipeline.py
    commit_bypassing_hooks "add pipeline"
    mk_repo other
    commit_line "${CODE_LINE}"
    scan_last
    [ "$status" -eq 0 ]
    printf '%s\n    result = merge_panels(calibrated, seam_allowance=0.35)\n' "${CODE_LINE}" > block.py
    git add block.py
    commit_bypassing_hooks "copy a block"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: the rules of a stylesheet that every page writes are not the area's" {
    mk_repo_at "${CLIENT}/pages"
    printf '<style>\ntable { border-collapse: collapse; width: 100%%; font-size: 14px; }\nth, td { border: 1px solid var(--line); padding: 6px 8px; vertical-align: top; text-align: left; }\n</style>\n' > index.html
    git add index.html
    commit_bypassing_hooks "a page"
    mk_repo other
    printf 'table { border-collapse: collapse; width: 100%%; font-size: 14px; }\nth, td { border: 1px solid var(--line); padding: 6px 8px; vertical-align: top; text-align: left; }\n' > style.css
    git add style.css
    commit_bypassing_hooks "the same rules"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a line of style that holds the area's Japanese is still the area's" {
    export GUARD_CORPUS_CODE_LINES=1
    mk_repo_at "${CLIENT}/pages"
    printf '.note::before { content: "%s"; color: var(--muted); }\n' "${CLIENT_JA}" > index.css
    git add index.css
    commit_bypassing_hooks "a page"
    mk_repo other
    commit_line ".note::before { content: \"${CLIENT_JA}\"; color: var(--muted); }"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: an object of a script is code, not style" {
    export GUARD_CORPUS_CODE_LINES=1
    mk_repo_at "${CLIENT}/repos/app"
    printf '  return { ok: false, status: response.status, reasons: reasonsOf(body) }\n' > api.js
    git add api.js
    commit_bypassing_hooks "api"
    mk_repo other
    commit_line "  return { ok: false, status: response.status, reasons: reasonsOf(body) }"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a license wrapped differently from its public copy is not the area's" {
    export GUARD_CORPUS_CODE_LINES=1
    mk_repo_at "${CLIENT}/repos/pipeline"
    printf '# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY\n# EXPRESS OR IMPLIED WARRANTIES ARE DISCLAIMED FOREVER AND EVER\n' > header.py
    git add header.py
    commit_bypassing_hooks "header"
    mkdir -p "${BATS_TEST_TMPDIR}/public/lib"
    printf 'THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND\nCONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES ARE\nDISCLAIMED FOREVER AND EVER\n' > "${BATS_TEST_TMPDIR}/public/lib/LICENSE"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line '# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY'
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a row that is public text (a license in a .txt) is not the area's" {
    printf 'Permission is hereby granted, free of charge, to any person obtaining a copy\n' > "${CLIENT}/received/terms.txt"
    mkdir -p "${BATS_TEST_TMPDIR}/public/lib"
    printf 'Permission is hereby granted, free of charge, to any\nperson obtaining a copy of this software\n' > "${BATS_TEST_TMPDIR}/public/lib/LICENSE"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "Permission is hereby granted, free of charge, to any person obtaining a copy"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: one row of a CSV is caught on its own" {
    printf 'id,label,score\n4411,acme-left-sleeve-measurement-batch,0.8731\n' > "${CLIENT}/received/table.csv"
    mk_repo other
    commit_line "4411,acme-left-sleeve-measurement-batch,0.8731"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: the head of a link that every link to the site shares is not the area's" {
    printf 'The weights sit in https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk for every run.\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line 'WEIGHTS_URL="https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz01234"'
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: the head of a link after a colon is still the head every link shares" {
    printf '資料の置き場: https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "返事の絵を置きました（第 2 版）： https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz01234"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "see: https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz01234 (the folder)"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a sentence copied with its link is still caught" {
    printf 'The weights sit in https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk for every run.\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "The weights sit in https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk for every run."
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: the head of a link right after digits is still the head every link shares" {
    printf 'The weights sit in https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk for every run.\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line 'ref=12https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz01234'
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a link to a page named in words and short numbers is where it points, not the area's" {
    printf 'Signing is explained in https://developer.example.com/documentation/technotes/tn3127-inside-code-signing-requirements-and-entitlements\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "根拠: https://developer.example.com/documentation/technotes/tn3127-inside-code-signing-requirements-and-entitlements"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a link copied with the id in its folder is still caught" {
    printf 'The draft is at https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd/edit\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "see https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd/edit"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a link copied with a name encoded in its folder is still caught" {
    printf 'Plan: https://wiki.example.com/pages/%%E8%%A9%%A6%%E9%%A8%%93%%E3%%81%%AE%%E8%%A8%%88%%E7%%94%%BB\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    commit_line "see https://wiki.example.com/pages/%E8%A9%A6%E9%A8%93%E3%81%AE%E8%A8%88%E7%94%BB"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a long line of base64 data with no link in it is judged in seconds" {
    printf 'The weights sit in https://drive.google.com/drive/folders/1Qz9XkLmNoPqRsTuVwXyZaBcDeFgHiJk for every run.\n' > "${CLIENT}/received/notes.md"
    mk_repo other
    # 60,000 characters of the runs a table of repeated 16-bit values encodes to
    commit_line "const data = \"$(python3 -c 'print("QEBA" * 10000 + "AAAA" * 5000, end="")')\";"
    local started="${SECONDS}"
    scan_last
    [ "$status" -eq 0 ]
    [ "$((SECONDS - started))" -lt 30 ]
}

@test "corpus: a command called with its options is how the tool is used, not the area's text" {
    printf 'Before a run, check the board is free:\n\n    boardctl -d 0 --list-jobs=owner,mem_used --output=tsv,bare\n' > "${CLIENT}/received/runbook.md"
    mk_repo other
    commit_line 'busy="$(boardctl -d 2 --list-jobs=owner,mem_used --output=tsv,bare)"'
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: the text of a PDF is caught" {
    command -v pdftotext >/dev/null || skip "pdftotext is not installed"
    mk_pdf "${CLIENT}/received/report.pdf" "the sleeve seam drifts four millimetres per wash cycle"
    mk_repo other
    commit_line "the sleeve seam drifts four millimetres per wash cycle"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a sentence a PDF wrapped across lines is joined again" {
    run python3 -c "
import importlib.util
spec = importlib.util.spec_from_file_location('c', '${GUARD_ROOT}/scanners/corpus/corpus-scan.py')
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
print(c.join_wrapped(['採寸表の三段目は夜', '明けに読み直すこと', '', 'the next', 'paragraph']))"
    [ "$output" = "['採寸表の三段目は夜明けに読み直すこと', 'the next paragraph']" ]
}

@test "corpus: a run reaching past an allowed phrase is not a hit" {
    # the document and the sent line share the allowed phrase plus the few words after it
    printf 'open System Settings then Privacy and Security then Screen Recording for the app\n' > "${CLIENT}/received/howto.md"
    printf 'System Settings then Privacy and Security then Screen Recording\n' > "${GUARD_CONFIG_DIR}/allow.txt"
    mk_repo other
    commit_line "- System Settings then Privacy and Security then Screen Recording for the process"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: the namespaces of a public standard pass once their host is in allow.txt, and the area's own lines beside them do not" {
    NAMESPACES='P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"'
    OWN='    calibrated = apply_offset_table(raw_frames, acme_offsets, window=17)
    result = merge_panels(calibrated, seam_allowance=0.35)'
    mk_repo_at "${CLIENT}/repos/pipeline"
    printf '%s\n' "${NAMESPACES}" "${OWN}" > deck.py
    git add deck.py
    commit_bypassing_hooks "read a deck"
    mk_repo other
    commit_line "${NAMESPACES}"
    scan_last
    [ "$status" -eq 1 ]
    printf 'http://schemas.openxmlformats.org/\n' > "${GUARD_CONFIG_DIR}/allow.txt"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "${OWN}"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a repository holding the area from outside keeps its notes out of the area" {
    # an agent's state tree (a repository) with a folder for the company inside it
    STATE="${BATS_TEST_TMPDIR}/state-tree"
    mkdir -p "${STATE}/projects/co"
    git -C "${BATS_TEST_TMPDIR}" init -q "${STATE}"
    git -C "${STATE}" config user.email "${ALLOWED_EMAIL}"
    git -C "${STATE}" config user.name "Fixture"
    printf 'the agent writes its own session notes in this very folder\n' > "${STATE}/projects/co/notes.md"
    git -C "${STATE}" add -A && git -C "${STATE}" -c core.hooksPath=/dev/null commit -q -m notes
    printf 'co %s/projects/co\n' "${STATE}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "the agent writes its own session notes in this very folder"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a license text in a repository is public boilerplate" {
    mk_repo_at "${CLIENT}/repos/pipeline"
    printf 'Redistributions of source code must retain the above copyright notice\n' > LICENSE
    git add LICENSE
    commit_bypassing_hooks "license"
    mk_repo other
    commit_line "Redistributions of source code must retain the above copyright notice"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a notice of third-party licenses outside a repository is public boilerplate" {
    # A copy of a product's docs put in a client's folder ships the licenses of what it bundles.
    mkdir -p "${CLIENT}/received/vendor/sdk/docs"
    for name in THIRD_PARTY_NOTICES.txt THIRD-PARTY-NOTICES.mobile.txt ThirdPartyNotices; do
        printf 'The above copyright notice and this permission notice (including the next paragraph) shall be included\n' \
            > "${CLIENT}/received/vendor/sdk/docs/${name}"
    done
    mk_repo other
    commit_line "The above copyright notice and this permission notice (including the next paragraph) shall be included"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a name of license text is the license word alone or before . or -, in a file of text" {
    # Names of license texts, a notice of third-party licenses among them (2026-11-30), and names of
    # documents someone wrote that a wider reading takes out of an area's table: a notice in the
    # singular, an Office file, a PDF, a database or a table of data of one of these names, a name
    # that goes on into other words, and the four older names spelled with separators inside them.
    # NOTICE-2026-11.txt cannot be told from its name and stays a license text.
    run python3 - "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
license_texts = ["LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE-MIT", "LICENSE-APACHE", "LICENSE.rst", "LICENCE",
                 "COPYING", "COPYING.LIB", "COPYING.LESSER", "NOTICE", "NOTICE.txt", "license", "License.md",
                 "NOTICE-2026-11.txt", "LICENSE_1_0.txt", "THIRD_PARTY_NOTICES.txt", "THIRD-PARTY-NOTICES.mobile.txt",
                 "ThirdPartyNotices", "third_party_notices.md"]
documents = ["Third Party Notice to Client.docx", "third-party-notice-of-breach.pdf",
             "ThirdPartyNoticeOfTermination.xlsx", "Third_Party_Notices_draft_for_customer.docx",
             "Third-party notice of termination.txt", "No-tice.docx", "Co-pying plan.docx", "L.I.C.E.N.S.E.pptx",
             "third-party-review.docx", "ThirdParty.txt", "third_party_licenses.md", "main.js.LICENSE.txt",
             "third-party-notices.sqlite", "Notice to employees.docx", "License agreement draft.pdf",
             "LICENCE terms.xlsx", "COPYING.db", "Notice to employees.txt", "Notice of schedule change.md",
             "Licensees.csv", "license_keys.csv", "License keys.txt", "Copying procedure.md", "notice_2026-11.txt",
             "LICENSE.csv", "notices.md", "LICENSE_MIT", "license_keys_2026.csv"]
wrong = [n for n in license_texts if not scan.is_license_text(n)] + [n for n in documents if scan.is_license_text(n)]
print(wrong)
sys.exit(1 if wrong else 0)
PY
    [ "$status" -eq 0 ] || { echo "${output}"; return 1; }
}

@test "corpus: an Office file whose name begins with a license name is the area's document" {
    mk_office "${CLIENT}/received/Notice to employees.docx" "the second shift moves to the north gate from next month"
    mk_repo other
    commit_line "the second shift moves to the north gate from next month"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a text file whose name goes on past a license word is the area's document" {
    printf 'the night shift keeps the loading bay closed until six\n' > "${CLIENT}/received/Notice to employees.txt"
    mk_repo other
    commit_line "the night shift keeps the loading bay closed until six"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a file whose name only begins with third party is the area's document" {
    printf 'the vendor shortlist for the second pilot stays inside the client\n' > "${CLIENT}/received/third-party-review.txt"
    mk_repo other
    commit_line "the vendor shortlist for the second pilot stays inside the client"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a folder in ignore.txt holds no documents" {
    mkdir -p "${WORK}/corpus-external"
    printf '%s\n' "${COMPANY_TEXT}" > "${WORK}/corpus-external/a.txt"
    rm "${WORK}/meetings/plan.md"
    printf '%s\n' "${WORK}/corpus-external" > "${GUARD_CONFIG_DIR}/ignore.txt"
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a folder put in ignore.txt after the tables were built takes its text out at the next scan" {
    mkdir -p "${WORK}/corpus-external"
    printf '%s\n' "${COMPANY_TEXT}" > "${WORK}/corpus-external/a.txt"
    rm "${WORK}/meetings/plan.md"
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    printf '%s\n' "${WORK}/corpus-external" > "${GUARD_CONFIG_DIR}/ignore.txt"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a phrase taken out of allow.txt after the tables were built is caught at the next scan" {
    printf '%s\n' "${COMPANY_TEXT}" > "${GUARD_CONFIG_DIR}/allow.txt"
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
    : > "${GUARD_CONFIG_DIR}/allow.txt"
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: a deleted document's text leaves a large area's table at the next walk" {
    export GUARD_CORPUS_SMALL_AREA=0
    printf 'the loom in the east hall is retuned each spring\n' > "${WORK}/meetings/loom.md"
    mk_repo other
    commit_line "the loom in the east hall is retuned each spring"
    scan_last
    [ "$status" -eq 1 ]
    rm "${WORK}/meetings/loom.md"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: an ignore line may name a folder with a wildcard in one name, and reaches no deeper" {
    local tier
    for tier in alpha beta; do
        mkdir -p "${WORK}/tiers/${tier}/pages/_common" "${WORK}/tiers/${tier}/deep/pages/_common"
        printf 'shared widget %s draws the table of contents\n' "${tier}" > "${WORK}/tiers/${tier}/pages/_common/toc.md"
        printf 'the deep copy of %s is a document all the same\n' "${tier}" > "${WORK}/tiers/${tier}/deep/pages/_common/note.md"
    done
    printf '%s\n' "${WORK}/tiers/*/pages/_common" > "${GUARD_CONFIG_DIR}/ignore.txt"
    mk_repo other
    commit_line "shared widget alpha draws the table of contents"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "shared widget beta draws the table of contents"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "the deep copy of beta is a document all the same"
    scan_last
    [ "$status" -eq 1 ]
}

# --- a new client folder is an area at once -----------------------------------------

@test "corpus: a client folder made after the areas were written is its own area" {
    printf 'client-* %s/clients/*\n' "${WORK}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${WORK}/clients/beta"
    printf 'beta keeps the pattern archive under the north stairs\n' > "${WORK}/clients/beta/brief.md"
    # beta's own repository may carry it (checked first: once another client's repository
    # has committed the line, that repository holds it too)
    mk_repo_at "${WORK}/clients/beta/repos/tool"
    commit_line "beta keeps the pattern archive under the north stairs"
    scan_last
    [ "$status" -eq 0 ]
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_line "beta keeps the pattern archive under the north stairs"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"client-beta text"* ]]
}

@test "corpus: a folder named on an explicit line keeps that name" {
    printf 'client-* %s/clients/*\n' "${WORK}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *" client text"* ]]
    [[ "$output" != *"client-acme"* ]]
}

# --- a machine that is the company's, less the folders in no area ---------------------

HOME_TEXT="the loading dock opens only after the second bell"

# home_is_company — every folder of a home directory joins the company; its repos folder is in no area.
home_is_company() {
    HOMEDIR="${BATS_TEST_TMPDIR}/home"
    mkdir -p "${HOMEDIR}/repos"
    printf 'company %s/*\n_outside %s/repos\n' "${HOMEDIR}" "${HOMEDIR}" >> "${GUARD_CONFIG_DIR}/areas.txt"
}

@test "corpus: a folder made later under a <name> <path>/* line joins that area" {
    home_is_company
    mkdir -p "${HOMEDIR}/Desktop"
    printf '%s\n' "${HOME_TEXT}" > "${HOMEDIR}/Desktop/memo.md"
    mk_repo other
    commit_line "${HOME_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a hidden folder under a <name> <path>/* line stays out of the area" {
    home_is_company
    mkdir -p "${HOMEDIR}/.config"
    printf '%s\n' "${HOME_TEXT}" > "${HOMEDIR}/.config/memo.md"
    mk_repo other
    commit_line "${HOME_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a folder on an _outside line holds no documents" {
    home_is_company
    printf '%s\n' "${HOME_TEXT}" > "${HOMEDIR}/repos/memo.md"
    mk_repo other
    commit_line "${HOME_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: an _outside folder inside an area is cut out of it" {
    printf '_outside %s/public\n' "${WORK}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${WORK}/public"
    printf '%s\n' "${HOME_TEXT}" > "${WORK}/public/notes.md"
    mk_repo_at "${WORK}/public/site"
    commit_line "${HOME_TEXT}"
    scan_last
    [ "$status" -eq 0 ]                   # its notes are not the company's documents
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]                   # and a repository there is outside the company
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a private destination cloned in an _outside folder inside the company is outside it" {
    printf '_outside %s/public\n' "${WORK}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    seed_visibility acme/site private
    mk_clone_at "${WORK}/public/site" acme/site
    commit_line "${COMPANY_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/site.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

# --- an area whose repositories may hold other areas' text ---------------------------------------

# hub_records [<names>] — an area inside the company for someone's gathered notes, a repository
# of them with no remote, and (given names) the line that lets it hold those areas' text. What a
# commit would add is in added.txt: a sentence of the company's and one of the client's.
hub_records() {
    mkdir -p "${WORK}/hub"
    printf 'hub %s\n' "${WORK}/hub" >> "${GUARD_CONFIG_DIR}/areas.txt"
    [ -z "${1:-}" ] || printf '_carries hub %s\n' "$1" >> "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo_at "${WORK}/hub/records"
    printf '%s\n%s\n' "${COMPANY_TEXT}" "${CLIENT_TEXT}" > "${BATS_TEST_TMPDIR}/added.txt"
}

# commit_scan [args] — the scan pre-commit runs over what a commit adds to the repository here.
commit_scan() {
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/added.txt" --repo "${PWD}" --commit "$@"
}

@test "corpus: a repository whose area carries others takes a commit holding their text" {
    hub_records "company client"
    commit_scan
    [ "$status" -eq 0 ]
    [[ "$output" == *"may hold the text of the 2 areas"* ]]
    # The line makes no area and moves none: the same text is still caught outside them all.
    mk_repo other
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: without the line the commit is refused, and with it only the areas it names pass" {
    hub_records
    commit_scan
    [ "$status" -eq 1 ]
    printf '_carries hub company\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    commit_scan
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
    [[ "$output" != *"company text"* ]]
}

@test "corpus: a glob names several areas to carry, and a client's identifiers of a shape go with its text" {
    hub_records "c*"
    printf 'the unit is QX1234\n' >> "${BATS_TEST_TMPDIR}/added.txt"
    commit_scan
    [ "$status" -eq 0 ]
}

@test "corpus: only a commit carries: the same text judged as a payload or a push is refused" {
    hub_records "company client"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/added.txt" --repo "${PWD}"
    [ "$status" -eq 1 ]
    cp "${BATS_TEST_TMPDIR}/added.txt" notes.md
    git add notes.md
    commit_bypassing_hooks "notes"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a repository with a remote carries nothing, and the refusal says why" {
    hub_records "company client"
    git remote add origin "${OTHER_URL}"
    commit_scan
    [ "$status" -eq 1 ]
    [[ "$output" == *"only one with no remote"* ]]
}

@test "corpus: a repository of another area is not let hold what the line names for hub" {
    hub_records "company client"
    mk_repo_at "${CLIENT}/repos/pipeline"
    commit_scan
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: what a gathering area keeps of a client in a folder of the client's is the client's own" {
    local words="the bench rig keeps its calibration log next to the spare probes for the night shift"
    local own="the quarterly review moves the spare probes budget to the second half of the year"
    hub_records "company client"
    mkdir -p "${WORK}/hub/notes" "${WORK}/hub/from/acme"
    printf '%s\n' "${own}" > "${WORK}/hub/notes/plan.md"
    printf '%s\n' "${words}" > "${WORK}/hub/from/acme/words.md"
    mk_repo_at "${CLIENT}/repo"
    printf '%s\n' "${words}" > "${BATS_TEST_TMPDIR}/added.txt"
    # Kept among the hub's own notes, the client's words are hub text to the client
    commit_scan
    [ "$status" -eq 1 ]
    [[ "$output" == *"hub text"* ]]
    # kept in a folder that is the client's, they are the client's own, and the hub's own notes are not
    sed -i.bak "s|^client  ${CLIENT}\$|client  ${CLIENT}  ${WORK}/hub/from/acme|" "${GUARD_CONFIG_DIR}/areas.txt"
    grep -q "hub/from/acme" "${GUARD_CONFIG_DIR}/areas.txt"
    commit_scan
    [ "$status" -eq 0 ]
    printf '%s\n' "${own}" > "${BATS_TEST_TMPDIR}/added.txt"
    commit_scan
    [ "$status" -eq 1 ]
    [[ "$output" == *"hub text"* ]]
}

@test "corpus: what a gathering area keeps from a session outside, in a folder it ignores, stops none of its sends" {
    local words="the release notes go out on friday after the last review of the queue"
    hub_records "company client"
    mkdir -p "${WORK}/hub/notes" "${WORK}/hub/from/outside"
    printf '%s\n' "${words}" > "${WORK}/hub/notes/day.md"
    mk_repo other
    commit_line "${words}"
    scan_last
    [ "$status" -eq 1 ]                 # kept among the hub's notes, the outside session's words are hub text
    [[ "$output" == *"hub text"* ]]
    mv "${WORK}/hub/notes/day.md" "${WORK}/hub/from/outside/day.md"
    printf '%s\n' "${WORK}/hub/from/outside" >> "${GUARD_CONFIG_DIR}/ignore.txt"
    scan_last
    [ "$status" -eq 0 ]                 # kept apart in a folder the area ignores, they are no area's
}

@test "corpus: two areas around each other still leave a place its owner, and --settings names them" {
    hub_records
    printf 'the gathering notes keep the weekly tally of open questions\n' > "${WORK}/hub/summary.md"
    # a folder of the company's inside the hub: each area now holds a root of the other
    mkdir -p "${WORK}/hub/from-tabs"
    printf 'company %s\n' "${WORK}/hub/from-tabs" >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'the gathering notes keep the weekly tally of open questions\n' > "${BATS_TEST_TMPDIR}/added.txt"
    commit_scan
    [ "$status" -eq 0 ]
    [[ "$output" != *"hub text"* ]]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --settings
    [[ "$output" == *"around each other: company and hub"* ]]
}

@test "corpus: a _carries line that names no area, or a path, refuses instead of guessing" {
    hub_records
    cp "${GUARD_CONFIG_DIR}/areas.txt" "${BATS_TEST_TMPDIR}/areas.good"
    local line
    for line in "_carries hub" "_carries nosuch company" "_carries hub ${WORK}" "_carries _exempt company"; do
        cp "${BATS_TEST_TMPDIR}/areas.good" "${GUARD_CONFIG_DIR}/areas.txt"
        printf '%s\n' "${line}" >> "${GUARD_CONFIG_DIR}/areas.txt"
        commit_scan
        [ "$status" -eq 2 ] || { echo "passed: ${line}"; return 1; }
        [[ "$output" == *"REFUSED"* ]]
    done
}

@test "pre-commit: a corpus-scope repository of an area that carries others takes their text, and refuses it again once it has a remote" {
    hub_records "company client"
    git config guard.scope corpus
    cp "${BATS_TEST_TMPDIR}/added.txt" notes.md
    git add notes.md
    run_pre_commit
    [ "$status" -eq 0 ]
    git remote add origin "${OTHER_URL}"
    run_pre_commit
    [ "$status" -eq 1 ]
}

# --- guard.scope corpus: an agent's own notes, where the word list does not apply -----

@test "pre-commit: a corpus-scope repository inside the company refuses a client's text staged into it" {
    mk_repo_at "${WORK}/notes"
    git config guard.scope corpus
    printf '%s\n' "${COMPANY_TEXT}" "${SENTINEL} is fine here" > n.md
    git add n.md
    run_pre_commit
    [ "$status" -eq 0 ]
    printf '%s\n' "${CLIENT_TEXT}" >> n.md
    git add n.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
}

@test "pre-commit: a link a commit adds is read from the folder of its file, and every added line is scanned" {
    local deck="the-fitting-room-schedule-for-the-winter-collection.txt" link
    mkdir -p "${CLIENT}/slides"
    echo "a deck" > "${CLIENT}/slides/${deck}"
    printf 'the deck is clients/acme/slides/%s\n' "${deck}" >> "${WORK}/meetings/plan.md"
    mk_repo_at "${CLIENT}/records"
    git config guard.scope corpus
    mkdir -p pages/tab
    # Relative to the file's own folder: read from the repository's top it names no place.
    link="$(python3 -c 'import os, sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))' \
        "$(cd -P "${CLIENT}" && pwd)/slides/${deck}" "$(cd -P pages/tab && pwd)")"
    printf '<li><a href="%s">deck</a>\n' "${link}" > pages/tab/index.html
    git add pages/tab/index.html
    run_pre_commit
    [ "$status" -eq 0 ]
    printf '++ %s\n' "${COMPANY_TEXT}" >> pages/tab/index.html
    git add pages/tab/index.html
    run_pre_commit
    [ "$status" -eq 1 ]                                   # a line of the file, not the next file's header
    [[ "$output" == *"company text"* ]]
    [[ "$output" == *"pages/tab/index.html:2"* ]]
}

@test "pre-push: a corpus-scope repository runs only the private-document scan" {
    mk_repo other
    git config guard.scope corpus
    base="$(git rev-parse HEAD)"
    commit_line "${SENTINEL} is a word this repository holds by design"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/${SENTINEL} ${head} refs/heads/${SENTINEL} ${base}"
    [ "$status" -eq 0 ]
    commit_line "${COMPANY_TEXT}"
    head2="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/main ${head2} refs/heads/main ${head}"
    [ "$status" -ne 0 ]
    [[ "$output" == *"company text"* ]]
}

@test "pre-push: GUARD_CORPUS_SKIP=1 lets one push through" {
    mk_repo other
    base="$(git rev-parse HEAD)"
    commit_line "${CLIENT_TEXT}"
    head="$(git rev-parse HEAD)"
    GUARD_CORPUS_SKIP=1 run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
}

@test "gh-guard: a body carrying client text is refused and never sent" {
    SHIM_DIR="${BATS_TEST_TMPDIR}/shim"; REAL_DIR="${BATS_TEST_TMPDIR}/real"
    mkdir -p "${SHIM_DIR}" "${REAL_DIR}"
    ln -sf "${GUARD_ROOT}/gh-shim/gh-guard.sh" "${SHIM_DIR}/gh"
    printf '#!/usr/bin/env bash\ntouch "%s/ran"\n' "${BATS_TEST_TMPDIR}" > "${REAL_DIR}/gh"
    chmod +x "${REAL_DIR}/gh"
    mk_repo other
    PATH="${SHIM_DIR}:${REAL_DIR}:${PATH}" run gh pr comment 1 --body "see: ${CLIENT_TEXT}"
    [ "$status" -ne 0 ]
    [ ! -f "${BATS_TEST_TMPDIR}/ran" ]
}

# update_prints — bring the fingerprints up to date through an ordinary clean scan
# (the changed documents, everything when a full walk is due).
update_prints() {
    printf 'nothing copied here\n' > "${BATS_TEST_TMPDIR}/prime.txt"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/prime.txt"
    [ "$status" -eq 0 ]
}

@test "corpus: only --status names an area, its folder or a document; every other output counts" {
    printf 'broken' > "${CLIENT}/received/broken.pptx"
    # named <output> — the output carries an area's name, its folder or a document of it.
    named() { [[ "$1" == *company* || "$1" == *client* || "$1" == *acme* || "$1" == *"${WORK}"* || "$1" == *broken.pptx* ]]; }
    for mode in --refresh --summary; do
        run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" "${mode}"
        [ "$status" -eq 0 ]
        [[ "$output" == *"documents / "*" prints in 2 areas"* ]]
        [[ "$output" == *"1 documents could not be read (see --status)"* ]]
        if named "$output"; then echo "${mode} named: $output"; return 1; fi
    done
    mk_repo other
    commit_line "nothing from any document"
    scan_last
    [ "$status" -eq 0 ]
    if named "$output"; then echo "scan named: $output"; return 1; fi
    # A throwaway HOME: the operator's own config dirs are no part of this test.
    run env HOME="${BATS_TEST_TMPDIR}/doctor-home" bash "${GUARD_ROOT}/scripts/doctor.sh"
    [[ "$output" == *"prints in 2 areas"* ]]
    if named "$output"; then echo "doctor named: $output"; return 1; fi
    # The operator's own look names everything.
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --status
    [[ "$output" == *"company "*" documents / "*"client "*" documents / "* ]]
    [[ "$output" == *"/received/broken.pptx"* ]]
}

# --- why a document could not be read ---------------------------------------------

@test "corpus: a time-out, a missing extractor and an exit code are told apart, not just OSError" {
    run python3 -c "
import importlib.util, subprocess
spec = importlib.util.spec_from_file_location('c', '${GUARD_ROOT}/scanners/corpus/corpus-scan.py')
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)

cases = [
    (subprocess.TimeoutExpired(cmd='pdftotext', timeout=30), 'timed out'),
    (FileNotFoundError(2, 'No such file or directory'), 'the extractor is not installed'),
    (OSError('pdftotext exited 1'), 'pdftotext exited 1'),
]
failures = []
for i, (exc, expect) in enumerate(cases):
    def reader(exc=exc):
        raise exc
    ok, why = c.document_prints(f'/nowhere/doc{i}.pdf', 'STAMP', ('runs', reader), {}, {}, 'area')
    if ok or why != expect:
        failures.append((i, ok, why))
print('ALL_OK' if not failures else f'FAILED: {failures}')
"
    [[ "$output" == *"ALL_OK"* ]]
}

@test "corpus: a PDF pdftotext cannot parse is unreadable, its reason names the exit code and pdftotext's error" {
    command -v pdftotext >/dev/null || skip "pdftotext is not installed"
    printf 'not a real pdf file at all\n' > "${CLIENT}/received/broken.pdf"
    printf 'nothing copied here\n' > "${BATS_TEST_TMPDIR}/prime.txt"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/prime.txt"
    [ "$status" -eq 0 ]
    [[ "$output" == *"1 documents could not be read (see --status): pdftotext exited"* ]]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --status
    [[ "$output" == *"could not read (not checked): "*"/received/broken.pdf (pdftotext exited"* ]]
    # and why pdftotext gave up, in its own words
    [[ "$output" == *"/received/broken.pdf (pdftotext exited 1: Syntax Error: "* ]]
}

@test "corpus: an ignore line typed composed passes over a folder whose name is stored decomposed" {
    local stored
    stored="$(python3 -c 'import sys, unicodedata; print(unicodedata.normalize("NFD", sys.argv[1]))' "${CLIENT}/received/ダウンロード")"
    mkdir -p "${stored}"
    printf 'the spare probe drawer is labelled in blue marker on the left side\n' > "${stored}/copied.md"
    printf '%s\n' "${CLIENT}/received/ダウンロード" > "${GUARD_CONFIG_DIR}/ignore.txt"
    mk_repo other
    commit_line "the spare probe drawer is labelled in blue marker on the left side"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a Finder alias named like a PDF is passed over, not listed as unreadable" {
    printf 'book\0\0\0\0mark\0\0\0\0 originals/report.pdf' > "${CLIENT}/received/report.pdf"
    printf 'not a real pdf file at all\n' > "${CLIENT}/received/broken.pdf"
    printf 'nothing copied here\n' > "${BATS_TEST_TMPDIR}/prime.txt"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text "${BATS_TEST_TMPDIR}/prime.txt"
    [ "$status" -eq 0 ]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --status
    [[ "$output" != *"/received/report.pdf"* ]]
    # a broken file beside it is still named
    if command -v pdftotext >/dev/null; then [[ "$output" == *"/received/broken.pdf"* ]]; fi
}

@test "corpus: a PDF whose extractor times out is unreadable within the PDF budget, not the full 300s" {
    STUB="${BATS_TEST_TMPDIR}/pdf-stub"; mkdir -p "${STUB}"
    # The extractor sleeps far longer than a scan takes on a loaded machine: a scan the budget did
    # not cut would come back only once it wakes.
    printf '#!/bin/sh\nexec sleep 60\n' > "${STUB}/pdftotext"
    chmod +x "${STUB}/pdftotext"
    printf 'placeholder\n' > "${CLIENT}/received/slow.pdf"
    export GUARD_CORPUS_PDF_TIMEOUT=1
    printf 'nothing copied here\n' > "${BATS_TEST_TMPDIR}/prime.txt"
    started="$(date +%s)"
    PATH="${STUB}:${PATH}" run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" \
        --text "${BATS_TEST_TMPDIR}/prime.txt"
    elapsed=$(( $(date +%s) - started ))
    [ "$status" -eq 0 ]
    [ "${elapsed}" -lt 30 ]
    [[ "$output" == *"1 documents could not be read (see --status): timed out"* ]]
}

@test "corpus: --summary groups documents that could not be read by why, still naming no file" {
    printf 'broken' > "${CLIENT}/received/broken.pptx"
    command -v pdftotext >/dev/null && printf 'not a real pdf file at all\n' > "${CLIENT}/received/broken.pdf"
    update_prints
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --summary
    [ "$status" -eq 0 ]
    [[ "$output" == *"not a valid Office document: 1"* ]]
    [[ "$output" != *"broken.pptx"* ]]
    [[ "$output" != *"broken.pdf"* ]]
}

@test "corpus: a repository line with a stray third word still holds a push to the place it declares" {
    seed_visibility acme/pipeline private
    printf 'repo:acme/* outside now\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mk_clone_at "${CLIENT}/repos/pipeline" acme/pipeline
    commit_line "${CLIENT_TEXT}"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD --dest git@github.com:acme/pipeline.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"declared outside every area"* ]]
}

# --- markup that says nothing is nobody's text -----------------------------------
# A run or a line with no letter and no digit in it is ruling, not writing: the separator
# row of a table, a horizontal rule, a banner of signs in a comment, an empty row of a CSV.
# Every document that has a wide table holds the same one, so it cannot be a copy of any.

# A separator row of twelve columns is 49 characters, past the 40 of a run without Japanese.
SEPARATOR_12="|$(signs '---|' 12)"

# commit_lines <line>... — add several lines in the current repo as one commit.
commit_lines() {
    printf '%s\n' "$@" >> sent.txt
    git add sent.txt
    commit_bypassing_hooks "add lines"
}

@test "corpus: the separator row of a wide table is markup, not a copy" {
    printf '%s\n' '| a1 | a2 | a3 | a4 | a5 | a6 | a7 | a8 | a9 | b1 | b2 | b3 |' "${SEPARATOR_12}" \
        '| x | x | x | x | x | x | x | x | x | x | x | x |' > "${CLIENT}/received/wide.md"
    mk_repo other
    commit_lines '| k1 | k2 | k3 | k4 | k5 | k6 | k7 | k8 | k9 | m1 | m2 | m3 |' "${SEPARATOR_12}" \
        '| y | y | y | y | y | y | y | y | y | y | y | y |'
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a separator row with spaces and alignment marks is markup too" {
    spaced="| --- | :---: | ---: $(signs '| --- ' 9)|"
    printf '%s\n' '| a1 | a2 | a3 | a4 | a5 | a6 | a7 | a8 | a9 | b1 | b2 | b3 |' "${spaced}" > "${CLIENT}/received/wide.md"
    mk_repo other
    commit_lines '| k1 | k2 | k3 | k4 | k5 | k6 | k7 | k8 | k9 | m1 | m2 | m3 |' "${spaced}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a row of a wide table holding the client's words is still caught" {
    printf '%s\n' "| ${CLIENT_TEXT} | a2 | a3 | a4 | a5 | a6 | a7 | a8 | a9 | b1 | b2 | b3 |" "${SEPARATOR_12}" \
        > "${CLIENT}/received/wide.md"
    mk_repo other
    commit_lines "| ${CLIENT_TEXT} | k2 | k3 | k4 | k5 | k6 | k7 | k8 | k9 | m1 | m2 | m3 |" "${SEPARATOR_12}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a horizontal rule or an underline of signs is not a copy" {
    double="$(signs '=' 50)"; single="$(signs '-' 50)"; stars="$(signs '* ' 25)"
    printf '%s\n' 'Report' "${double}" '' "${single}" "${stars}" > "${CLIENT}/received/ruled.md"
    mk_repo other
    commit_lines 'Changes' "${double}" "${single}" "${stars}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a line of code that is only signs is not the area's line" {
    export GUARD_CORPUS_CODE_LINES=1
    banner="    # $(signs '=' 70)"
    client_code "${banner}"
    mk_repo other
    commit_line "${banner}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: an empty row of a CSV is not a row of the client's data" {
    empty="$(signs ',' 45)"
    printf 'id,label,score\n%s\n4411,acme-left-sleeve-measurement-batch,0.8731\n' "${empty}" > "${CLIENT}/received/table.csv"
    mk_repo other
    commit_line "${empty}"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "4411,acme-left-sleeve-measurement-batch,0.8731"
    scan_last
    [ "$status" -eq 1 ]
}
