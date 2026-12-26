#!/usr/bin/env bats
# Behavioural tests for the gh command guard.
#
# The shim shadows the real CLI on PATH, so these tests stand up two
# directories — one holding the shim, one holding a stand-in for the real
# binary that records whether it was reached. "Refused" therefore means the
# real CLI never ran, not merely that the exit code was non-zero.

load ../_internal/helpers

setup() {
    setup_words
    SHIM_DIR="${BATS_TEST_TMPDIR}/shim"
    REAL_DIR="${BATS_TEST_TMPDIR}/real"
    RAN_MARKER="${BATS_TEST_TMPDIR}/real-gh-ran"
    mkdir -p "${SHIM_DIR}" "${REAL_DIR}"
    ln -sf "${GUARD_ROOT}/gh-shim/gh-guard.sh" "${SHIM_DIR}/gh"
    cat > "${REAL_DIR}/gh" <<STUB
#!/usr/bin/env bash
printf '%s\n' "\$@" > "${RAN_MARKER}"
exit 0
STUB
    chmod +x "${REAL_DIR}/gh"
    export PATH="${SHIM_DIR}:${REAL_DIR}:${PATH}"
}

# Did the call reach the real CLI?
ran() { [ -f "${RAN_MARKER}" ]; }

# --- refusals -----------------------------------------------------------------

@test "gh-guard: a flagged identifier in the arguments is refused and never sent" {
    run gh pr comment 1 --body "deferred to ${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a listed word public-names.txt names too is still refused: the list is for web lookups alone" {
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf '%s\n' "${SENTINEL}" > "${GUARD_CONFIG_DIR}/public-names.txt"
    run gh issue create --title news --body "news about ${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a flagged identifier in a body file is refused" {
    printf 'looks fine\nbut mentions %s\n' "${SENTINEL}" > "${BATS_TEST_TMPDIR}/body.md"
    run gh pr create --title "ok" --body-file "${BATS_TEST_TMPDIR}/body.md"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a payload read from stdin is scanned" {
    run bash -c "printf '%s\n' '${SENTINEL}' | gh pr create --title t --body-file -"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api call carrying a payload is scanned" {
    run gh api repos/owner/name/issues -f body="${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a gist file carrying a flagged identifier is refused" {
    printf 'notes\n%s\n' "${SENTINEL}" > "${BATS_TEST_TMPDIR}/notes.txt"
    run gh gist create "${BATS_TEST_TMPDIR}/notes.txt"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a gist read from stdin is scanned" {
    run bash -c "printf '%s\n' '${SENTINEL}' | gh gist create -"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: gh search only reads and is passed through" {
    run gh search commits --author "${SENTINEL}"
    [ "$status" -eq 0 ]
    ran
}

# An unrecognised subcommand must fail closed: the CLI gains commands faster
# than any allow-list of "sending" verbs can be maintained.
@test "gh-guard: an unknown subcommand is scanned, not waved through" {
    run gh frobnicate wibble --body "${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an unresolvable scanner refuses the command (fail-closed)" {
    GUARD_SCANNER_OVERRIDE="${BATS_TEST_TMPDIR}/no-such-scanner.sh" run gh pr comment 1 --body "harmless"
    [ "$status" -ne 0 ]
    ! ran
}

# --- pass-through -------------------------------------------------------------

@test "gh-guard: a clean send reaches the real CLI" {
    run gh pr comment 1 --body "nothing to see here"
    [ "$status" -eq 0 ]
    ran
}

# A caller reads the real CLI's stdout (`$(gh api ... )` into jq). The guard's
# own report of a clean scan went there too and broke a script that parsed the
# JSON a write returned, so the guard keeps stdout for the real CLI alone.
@test "gh-guard: a clean send leaves the real CLI's stdout untouched" {
    cat > "${REAL_DIR}/gh" <<'STUB'
#!/usr/bin/env bash
printf '{"id":1}\n'
STUB
    chmod +x "${REAL_DIR}/gh"
    out=$(gh api repos/owner/name/rulesets --method POST -f name=ordinary 2>/dev/null)
    [ "${out}" = '{"id":1}' ]
}

# Read-only calls legitimately name accounts and repositories. Blocking them
# would turn the guard into something to switch off.
@test "gh-guard: read-only subcommands are passed through unscanned" {
    run gh repo view "owner/${SENTINEL}"
    [ "$status" -eq 0 ]
    ran
}

# The path of a body file stays on this machine — only its contents are sent.
# Scanning the path refuses legitimate sends whenever the temp directory sits
# under a flagged word, which is exactly how this was found.
@test "gh-guard: the path of a body file is not itself scanned, only its contents" {
    mkdir -p "${BATS_TEST_TMPDIR}/${SENTINEL}-dir"
    printf 'perfectly ordinary text\n' > "${BATS_TEST_TMPDIR}/${SENTINEL}-dir/body.md"
    run gh pr create --title "ok" --body-file "${BATS_TEST_TMPDIR}/${SENTINEL}-dir/body.md"
    [ "$status" -eq 0 ]
    ran
}

@test "gh-guard: a plain GET api call is passed through unscanned" {
    run gh api "repos/owner/${SENTINEL}"
    [ "$status" -eq 0 ]
    ran
}

@test "gh-guard: GH_GUARD_SKIP=1 is a deliberate one-off bypass" {
    GH_GUARD_SKIP=1 run gh pr comment 1 --body "${SENTINEL}"
    [ "$status" -eq 0 ]
    ran
}

# --- the word list follows the repository the call sends to ---------------------------------------

# A company folder holding a clone of a company repository whose git settings name the company's word
# list (where the company's own name is a right word), a personal clone outside every area, and the
# operator's whole list (the company's name is flagged there).
words_by_destination() {
    unset ANON_WORDS_FILE
    export GUARD_CORPUS_MAX_AGE=0
    WORK="${BATS_TEST_TMPDIR}/work"
    COMPANY_CLONE="${WORK}/repos/tool"
    PERSONAL="${BATS_TEST_TMPDIR}/personal"
    mkdir -p "${WORK}" "${PERSONAL}" "${GUARD_CONFIG_DIR}"
    printf 'company %s\n' "${WORK}" > "${GUARD_CONFIG_DIR}/areas.txt"
    export ANON_TRUTH_PATH="${BATS_TEST_TMPDIR}/master.txt"
    printf '%s\nAcmeCorpX\n' "${SENTINEL}" > "${ANON_TRUTH_PATH}"
    printf '%s\n' "${SENTINEL}" > "${BATS_TEST_TMPDIR}/company-words.txt"
    git init -q "${COMPANY_CLONE}"
    git -C "${COMPANY_CLONE}" remote add origin git@github.com:acmecorpx/tool.git
    git -C "${COMPANY_CLONE}" config guard.wordlist "${BATS_TEST_TMPDIR}/company-words.txt"
    git init -q "${PERSONAL}"
    git -C "${PERSONAL}" remote add origin git@github.com:me/notes.git
    seed_visibility acmecorpx/tool private
    seed_visibility me/notes private
    seed_visibility me/elsewhere private
}

@test "gh-guard: a call naming a company repository with -R is scanned with that repository's list, from any folder" {
    words_by_destination
    cd "${BATS_TEST_TMPDIR}"
    run gh pr comment 13 -R acmecorpx/tool --body "a correction of the count"
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    cd "${PERSONAL}"
    run gh pr comment 13 --repo=acmecorpx/tool --body "AcmeCorpX tool, a correction"
    [ "$status" -eq 0 ]
    ran
    # its own list still flags what it flags
    run gh pr comment 13 -R acmecorpx/tool --body "deferred to ${SENTINEL}"
    [ "$status" -ne 0 ]
}

@test "gh-guard: a call typed in a company clone that names another repository is scanned with the whole list" {
    words_by_destination
    cd "${COMPANY_CLONE}"
    run gh pr comment 1 --body "AcmeCorpX tool, a correction"
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh pr comment 1 -R me/notes --body "AcmeCorpX tool, a correction"
    [ "$status" -ne 0 ]
    ! ran
    GH_REPO=me/elsewhere run gh issue create --title "AcmeCorpX" --body x
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a call naming a repository with no clone in an area is scanned with the whole list" {
    words_by_destination
    cd "${COMPANY_CLONE}"
    run gh api repos/me/elsewhere/issues -f body="AcmeCorpX"
    [ "$status" -ne 0 ]
    ! ran
    # a list the caller names is kept
    ANON_WORDS_FILE="${BATS_TEST_TMPDIR}/company-words.txt" run gh pr comment 1 -R me/notes --body "AcmeCorpX"
    [ "$status" -eq 0 ]
}

# --- a repository being created is scanned with the list of the boundary its owner is declared in ----

# words_by_destination, plus: the company's account declared in the destinations (`repo:<owner>/* company`)
# and the company's list kept where the lists of the boundaries are (`<boundary>.txt` beside master.txt).
# The company's own name is a right word in that list and flagged in the operator's whole list.
words_by_declared_owner() {
    words_by_destination
    cp "${BATS_TEST_TMPDIR}/company-words.txt" "${BATS_TEST_TMPDIR}/company.txt"
    printf 'repo:acmecorpx/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    cd "${PERSONAL}"
}

@test "gh-guard: the same company account is flagged for a repo create and let through for a pr create in its clone (the reading)" {
    words_by_destination
    cd "${COMPANY_CLONE}"
    run gh pr create --title t --body "AcmeCorpX tool"
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    # typed in a folder whose git settings name no list, the call has nothing to be told apart by
    cd "${PERSONAL}"
    run gh repo create acmecorpx/new --private
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: repo create under a declared owner is scanned with the list of that owner's boundary" {
    words_by_declared_owner
    run gh repo create acmecorpx/new --private
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh repo create acmecorpx/new --internal --description "AcmeCorpX tool"
    [ "$status" -eq 0 ]
    ran
}

@test "gh-guard: repo create under a declared owner still refuses what the boundary's own list flags" {
    words_by_declared_owner
    run gh repo create acmecorpx/new --private --description "deferred to ${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: repo create under an owner nothing declares is scanned with the whole list" {
    words_by_declared_owner
    run gh repo create other-org/new --private --description "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh repo create acmecorpx-two/new --private
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: repo create with no owner, or that is not private, is scanned with the whole list" {
    words_by_declared_owner
    run gh repo create new --private --description "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh repo create acmecorpx/new --public --description "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh repo create acmecorpx/new --description "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: repo create under a declared owner whose boundary has no list is scanned with the whole list" {
    words_by_declared_owner
    rm "${BATS_TEST_TMPDIR}/company.txt"
    run gh repo create acmecorpx/new --private --description "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api call that creates a repository is scanned with the list of its owner's boundary" {
    words_by_declared_owner
    run gh api -X POST orgs/acmecorpx/repos -f name=new -F private=true -f description="AcmeCorpX tool"
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh api --method POST /orgs/acmecorpx/repos -f name=new -f visibility=private
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh api -X POST orgs/acmecorpx/repos -f name=new -F private=true -f description="deferred to ${SENTINEL}"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api call that creates a repository for an undeclared owner, an account or a public one is scanned with the whole list" {
    words_by_declared_owner
    run gh api -X POST orgs/other-org/repos -f name=new -F private=true -f description="AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST user/repos -f name=new -F private=true -f description="AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=new -f description="AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: the owner of a created repository is read whichever way the options are spelled" {
    words_by_declared_owner
    run gh repo create -d "AcmeCorpX tool" --private acmecorpx/new
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh repo create ACMECORPX/New --private --description="AcmeCorpX tool" --license mit
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh api -XPOST orgs/acmecorpx/repos --field=name=new --raw-field=visibility=internal -fdescription="AcmeCorpX tool"
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    # two names, or a field the call reads from a file: nothing says where it goes
    run gh repo create acmecorpx/new other-org/new --private -d "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos --input "${BATS_TEST_TMPDIR}/body.json" -d "AcmeCorpX tool"
    [ "$status" -ne 0 ]
    ! ran
}

# --- a creation is read as private only when every flag and field says so; else the whole list ------

@test "gh-guard: repo create whose last --private is turned off by a later flag is scanned with the whole list" {
    words_by_declared_owner
    run gh repo create acmecorpx/x --private --private=false --public
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation that reads its body from a file is scanned with the whole list" {
    words_by_declared_owner
    printf '{}' > "${BATS_TEST_TMPDIR}/body.json"
    run gh api -X POST orgs/acmecorpx/repos --input "${BATS_TEST_TMPDIR}/body.json" -f name=x -F private=true
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos --input="${BATS_TEST_TMPDIR}/body.json" -f name=x -F private=true
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation whose visibility field says public is scanned with the whole list" {
    words_by_declared_owner
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -f visibility=public
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation with a field read from a file is scanned with the whole list" {
    words_by_declared_owner
    printf 'public' > "${BATS_TEST_TMPDIR}/vis.txt"
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -F visibility=@"${BATS_TEST_TMPDIR}/vis.txt"
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation on a host other than github.com is scanned with the whole list" {
    words_by_declared_owner
    run gh api --hostname ghe.example.com -X POST orgs/acmecorpx/repos -f name=x -F private=true
    [ "$status" -ne 0 ]
    ! ran
    run gh api --hostname=ghe.example.com -X POST orgs/acmecorpx/repos -f name=x -F private=true
    [ "$status" -ne 0 ]
    ! ran
    GH_HOST=ghe.example.com run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: repo create on a host other than github.com is scanned with the whole list" {
    words_by_declared_owner
    GH_HOST=ghe.example.com run gh repo create acmecorpx/x --private
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation with private or visibility or name given twice is scanned with the whole list" {
    words_by_declared_owner
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -F private=true
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=x -f visibility=private -f visibility=private
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=x -f name=y -F private=true
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation with private, visibility or name as an array or an object is scanned with the whole list" {
    words_by_declared_owner
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -f 'visibility[]=public'
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F 'private[x]=true'
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f 'name[]=x' -F private=true
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: an api creation whose private and visibility fields disagree is scanned with the whole list" {
    words_by_declared_owner
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=false -f visibility=private
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -f visibility=internal -f description="AcmeCorpX tool"
    [ "$status" -eq 0 ]
    ran
}

@test "gh-guard: grouped short flags that may hide a value are scanned with the whole list" {
    words_by_declared_owner
    # -r takes the next argument, so here `--private` is the name of a remote and nothing says it is private
    run gh repo create acmecorpx/x -cr --private
    [ "$status" -ne 0 ]
    ! ran
    run gh api -X POST orgs/acmecorpx/repos -f name=x -F private=true -iF visibility=public
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: a private creation that the last value of each flag says is private still takes its owner's list" {
    words_by_declared_owner
    run gh repo create acmecorpx/x --public=false --private
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh repo create acmecorpx/x --private=TRUE --internal=false --public=0
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh repo create acmecorpx/x --private=maybe
    [ "$status" -ne 0 ]
    ! ran
}

@test "gh-guard: github.com in any spelling is the host a creation is read on" {
    words_by_declared_owner
    GH_HOST=GitHub.COM run gh repo create acmecorpx/x --private
    [ "$status" -eq 0 ]
    ran
    rm -f "${RAN_MARKER}"
    run gh api --hostname=GITHUB.com -X POST orgs/acmecorpx/repos -f name=x -F private=true
    [ "$status" -eq 0 ]
    ran
}
