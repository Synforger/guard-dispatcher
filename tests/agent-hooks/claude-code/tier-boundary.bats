#!/usr/bin/env bats
# A tier's boundary.txt: the boundaries declared in the folders of the agents' tiers, read beside the
# machine's areas.txt, and who may write those files.
#
# A throwaway platform root holds an agent with a company tier, a team's tier inside it and a shop's
# tier; the company also has a work folder outside the tiers. The same boundaries are written in the
# guard's settings and in the tiers, and one table of calls is judged under each.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/platform/agents/helper"
    CO="${AGENT}/tiers/co"
    LAB="${CO}/tiers/lab"
    SHOP="${AGENT}/tiers/shop"
    WORK="${H}/field/co"
    TOOL="${H}/checkouts/tool"
    PERSONAL="${H}/checkouts/public-tool"

    export HOME="${H}"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}" "${LAB}/repo" "${SHOP}" "${WORK}/minutes" "${TOOL}" "${PERSONAL}"
    local repo
    for repo in "${AGENT}" "${WORK}/minutes" "${LAB}/repo" "${PERSONAL}"; do git init -q "${repo}"; done
    git -C "${PERSONAL}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
    printf 'company\n' > "${CO}/notes.md"
    printf 'team\n' > "${LAB}/notes.md"
    printf 'shop\n' > "${SHOP}/notes.md"
    printf 'plan\n' > "${WORK}/plan.md"
    printf 'public\n' > "${PERSONAL}/readme.md"
    printf 'shop   # what the tool is built for\n' > "${TOOL}/guard-reads.txt"
    : > "${H}/nothing.txt"
    mkdir -p "${H}/hooks"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
}

# The boundaries as the guard's settings hold them: the machine's file, and the company's own.
in_the_settings() {
    printf 'co    %s ~/field/co\nshop  %s\n_exempt ~/notes\n' "${CO}" "${SHOP}" > "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${GUARD_CONFIG_DIR}/areas/co"
    printf 'lab %s\n_carries co lab\n' "${LAB}" > "${GUARD_CONFIG_DIR}/areas/co/areas.txt"
}

# The same boundaries, each declared in its tier.
in_the_tiers() {
    printf 'co ~/field/co\n_carries co lab\n' > "${CO}/boundary.txt"
    printf 'lab\n' > "${LAB}/boundary.txt"
    printf '# the shop\nshop\n' > "${SHOP}/boundary.txt"
}

tiers_alone() {
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    in_the_tiers
}

# call <session> <tool> <input json> — the hook on one tool call.
call() {
    local event
    event="$(jq -n --arg session "$1" --arg tool "$2" --argjson input "$3" --arg cwd "${H}" \
        '{session_id: $session, tool_name: $tool, tool_input: $input, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

reads() { call "$1" Read "$(jq -n --arg p "$2" '{file_path: $p}')"; }
writes() { call "$1" Write "$(jq -n --arg p "$2" --arg c "${3:-x}" '{file_path: $p, content: $c}')"; }
edits() { call "$1" Edit "$(jq -n --arg p "$2" --arg o "$3" --arg n "$4" '{file_path: $p, old_string: $o, new_string: $n}')"; }
runs() { call "$1" Bash "$(jq -n --arg c "$2" '{command: $c}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }

verdict() {
    if passed; then echo pass; elif denied; then echo deny; else echo "no verdict (${status}): ${output}"; fi
}

# checked <repository> — the areas a send from it is checked against.
checked() { python3 "${SCAN}" --checked --text "${H}/nothing.txt" --repo "$1" 2>&1; }

# The calls every way of writing the boundaries judges. samples <the company tier's folder>
samples() {
    local co="$1" lab="$1/tiers/lab"
    export GUARD_WORK_FOLDER="${WORK}"
    reads a1 "${co}/notes.md";          echo "the company reads its tier: $(verdict)"
    reads a2 "${PERSONAL}/readme.md";   echo "the company reads outside every boundary: $(verdict)"
    reads a3 "${SHOP}/notes.md";        echo "the company reads the shop: $(verdict)"
    reads a4 "${lab}/notes.md";         echo "the company reads the team inside it: $(verdict)"
    export GUARD_WORK_FOLDER="${co}"
    reads b1 "${WORK}/plan.md";         echo "the company's tier reads the work folder outside it: $(verdict)"
    export GUARD_WORK_FOLDER="${lab}"
    reads c1 "${lab}/notes.md";         echo "the team reads itself: $(verdict)"
    reads c1 "${co}/notes.md";          echo "the team reads the company around it: $(verdict)"
    reads c2 "${SHOP}/notes.md";        echo "the team reads the shop: $(verdict)"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads d1 "${co}/notes.md";          echo "a stranger reads the company: $(verdict)"
    reads d2 "${WORK}/plan.md";         echo "a stranger reads the company's work folder: $(verdict)"
    export GUARD_WORK_FOLDER="${TOOL}"
    reads e1 "${SHOP}/notes.md";        echo "guard-reads.txt reads the shop it names: $(verdict)"
    reads e2 "${co}/notes.md";          echo "guard-reads.txt reads a company it does not name: $(verdict)"
    unset GUARD_WORK_FOLDER
    reads f1 "${lab}/notes.md"
    writes f1 "${WORK}/minutes/m.md";   echo "the company's minutes carry the team's text: $(verdict)"
    writes f1 "${SHOP}/m.md";           echo "the team's text goes to the shop: $(verdict)"
    reads f2 "${WORK}/plan.md"
    writes f2 "${PERSONAL}/a.md";       echo "the company's text goes to a public repository: $(verdict)"
    echo "a send from the company's minutes is checked against: $(checked "${WORK}/minutes")"
    echo "a send from the team is checked against: $(checked "${lab}/repo")"
    echo "a send to a public repository is checked against: $(checked "${PERSONAL}")"
}

expected() {
    cat <<'TABLE'
the company reads its tier: pass
the company reads outside every boundary: pass
the company reads the shop: deny
the company reads the team inside it: deny
the company's tier reads the work folder outside it: pass
the team reads itself: pass
the team reads the company around it: pass
the team reads the shop: deny
a stranger reads the company: deny
a stranger reads the company's work folder: deny
guard-reads.txt reads the shop it names: pass
guard-reads.txt reads a company it does not name: deny
the company's minutes carry the team's text: pass
the team's text goes to the shop: deny
the company's text goes to a public repository: deny
a send from the company's minutes is checked against: lab,shop
a send from the team is checked against: co,shop
a send to a public repository is checked against: co,lab,shop
TABLE
}

same_as_expected() {
    diff <(expected) <(samples "$1")
}

# --- the boundaries are the same wherever they are written ---------------------

@test "tier-boundary: written in the guard's settings, the calls are judged so" {
    in_the_settings
    same_as_expected "${CO}"
}

@test "tier-boundary: written in the tiers alone, the calls are judged the same" {
    tiers_alone
    same_as_expected "${CO}"
}

@test "tier-boundary: written in both, the calls are judged the same" {
    in_the_settings
    in_the_tiers
    same_as_expected "${CO}"
}

@test "tier-boundary: a tier moved under a new one takes its boundary along" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads s1 "${CO}/notes.md"; denied       # judged once where it was, so the list of tiers is kept
    mkdir -p "${AGENT}/tiers/group/tiers"
    mv "${CO}" "${AGENT}/tiers/group/tiers/co"
    same_as_expected "${AGENT}/tiers/group/tiers/co"
}

@test "tier-boundary: a boundary.txt made after calls were judged is read by the next one" {
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads s1 "${SHOP}/notes.md"; passed
    sleep 1.1       # the list of tiers is trusted only for folders that have been still for a second
    reads s2 "${SHOP}/notes.md"; passed
    printf 'shop\n' > "${SHOP}/boundary.txt"
    reads s3 "${SHOP}/notes.md"; denied
    rm "${SHOP}/boundary.txt"
    reads s4 "${SHOP}/notes.md"; passed
}

@test "tier-boundary: a machine with no areas.txt has the boundaries the tiers declare" {
    in_the_tiers
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads s1 "${SHOP}/notes.md"; denied
}

@test "tier-boundary: a link is not followed, so what it leads to declares no boundary" {
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    local elsewhere="${H}/checkouts/elsewhere" folder
    for folder in "${elsewhere}/a-tier" "${elsewhere}/tiers-of-a-tier/x" "${elsewhere}/an-agent/tiers/y" \
                  "${elsewhere}/under-a-linked-tier/tiers/z"; do
        mkdir -p "${folder}"
        printf 'ghost ~/checkouts/public-tool\n' > "${folder}/boundary.txt"
    done
    mkdir -p "${AGENT}/tiers"
    ln -s "${elsewhere}/a-tier" "${AGENT}/tiers/linked"
    ln -s "${elsewhere}/under-a-linked-tier" "${AGENT}/tiers/linked-too"
    ln -s "${elsewhere}/tiers-of-a-tier" "${SHOP}/tiers"
    ln -s "${elsewhere}/an-agent" "${H}/platform/agents/linked-agent"
    export GUARD_WORK_FOLDER="${TOOL}"
    reads s1 "${PERSONAL}/readme.md"; passed
}

@test "tier-boundary: a path written inside the tier that a link leads out of it is not read" {
    tiers_alone
    printf 'minutes\n' > "${WORK}/minutes/m.md"
    printf 'shop docs\n' > "${SHOP}/boundary.txt"     # written while docs is not there yet
    ln -s "${WORK}/minutes" "${SHOP}/docs"
    export GUARD_WORK_FOLDER="${SHOP}"
    reads s1 "${WORK}/minutes/m.md"; denied          # still the company's
    run python3 "${SCAN}" --settings
    [[ "${output}" == *"docs is written inside the tier and a link leads out of it"* ]]
    # the same written in full, and by the sub-folders of a folder of the tier
    printf 'shop %s/docs\n' "${SHOP}" > "${SHOP}/boundary.txt"
    reads s2 "${WORK}/minutes/m.md"; denied
    mkdir -p "${SHOP}/more"
    ln -s "${WORK}/minutes" "${SHOP}/more/minutes"
    printf 'shop more/*\n' > "${SHOP}/boundary.txt"
    reads s3 "${WORK}/minutes/m.md"; denied
    # a link that stays in the tier is read, and a folder outside comes in by its own path
    mkdir -p "${SHOP}/real"
    ln -s "${SHOP}/real" "${SHOP}/alias"
    printf 'shop alias\n' > "${SHOP}/boundary.txt"
    run python3 "${SCAN}" --settings
    [[ "${output}" != *"alias"* ]]
    printf 'shop %s/minutes\n' "${WORK}" > "${SHOP}/boundary.txt"
    reads s4 "${WORK}/minutes/m.md"; passed
    # a path written outside that a link brings into the tier takes the machine's key all the same
    printf 'shop\n' > "${SHOP}/boundary.txt"
    ln -s "${SHOP}/real" "${H}/pointer"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/shop'
    writes s5 "${SHOP}/boundary.txt" "shop ~/pointer"; denied
}

@test "tier-boundary: a folder written in another case is the same folder, as in areas.txt" {
    tiers_alone
    printf 'minutes\n' > "${WORK}/minutes/m.md"
    # the team takes in a folder of the company's, which the company's line spells otherwise
    printf 'co ~/Field/CO\n_carries co lab\n' > "${CO}/boundary.txt"
    printf 'lab ~/field/co/Minutes ~/field/co/minutes\n' > "${LAB}/boundary.txt"
    run python3 "${SCAN}" --settings
    [[ "${output}" != *"is not a folder inside co"* ]]
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads s1 "${WORK}/minutes/m.md"; denied
    [[ "${output}" == *"reads inside lab"* ]]
    # a line of the settings in another case lies around the tiers inside it: theirs is the outer key
    printf '_exempt ~/notes\nco %s/Platform/agents/helper/tiers/CO\n' "${H}" > "${GUARD_CONFIG_DIR}/areas.txt"
    rm "${CO}/boundary.txt"
    printf 'lab\n' > "${LAB}/boundary.txt"
    grants 'areas/lab'
    writes s2 "${LAB}/boundary.txt" "lab"; denied
    grants 'areas/co'
    writes s3 "${LAB}/boundary.txt" "lab"; passed
}

@test "tier-boundary: a boundary.txt under projects/, subprojects/ or orgs/ is no tier's, read or written" {
    tiers_alone
    local old
    for old in "${AGENT}/projects/old" "${AGENT}/orgs/acme" "${AGENT}/orgs/acme/projects/old" "${SHOP}/subprojects/old" \
               "${CO}/projects/old" "${LAB}/subprojects/old"; do
        mkdir -p "${old}"
        printf 'ghost ~/checkouts/public-tool\n' > "${old}/boundary.txt"
    done
    export GUARD_WORK_FOLDER="${TOOL}"
    reads s1 "${PERSONAL}/readme.md"; passed
    export GUARD_WORK_FOLDER="${PERSONAL}"
    writes s2 "${AGENT}/projects/old/boundary.txt" "ghost"; passed
    writes s2 "${SHOP}/subprojects/old/boundary.txt" "ghost"; passed
    writes s2 "${SHOP}/boundary.txt" "shop"; denied     # the tiers' own are still kept
}

@test "tier-boundary: only folders of tiers are looked into" {
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    local not_a_tier
    for not_a_tier in "${AGENT}" "${AGENT}/tiers/_archive" "${SHOP}/journal" "${SHOP}/pages/p1" "${AGENT}/.git" \
                      "${AGENT}/notes/tiers/x"; do
        mkdir -p "${not_a_tier}"
        printf 'ghost ~/checkouts/public-tool\n' > "${not_a_tier}/boundary.txt"
    done
    export GUARD_WORK_FOLDER="${TOOL}"
    reads s1 "${PERSONAL}/readme.md"; passed
}

@test "tier-boundary: a tier set aside under _archive/ of its folder of tiers keeps its boundary" {
    tiers_alone
    mkdir -p "${CO}/tiers/_archive" "${AGENT}/tiers/_archive"
    mv "${LAB}" "${CO}/tiers/_archive/lab"
    mv "${SHOP}" "${AGENT}/tiers/_archive/shop"
    printf 'ghost ~/checkouts/public-tool\n' > "${AGENT}/tiers/_archive/shop/boundary.txt"
    export GUARD_WORK_FOLDER="${TOOL}"
    reads s1 "${PERSONAL}/readme.md"; denied                                # the archived tier's own boundary is read
    reads s1 "${CO}/tiers/_archive/lab/notes.md"; denied                    # and it is a boundary of its own, inside the company's
    writes s2 "${CO}/tiers/_archive/lab/boundary.txt" "lab"; denied         # its file is kept as the tiers' are
    run python3 "${SCAN}" --where "${CO}/tiers/_archive/lab/notes.md"
    [[ "${output}" == *"lab"* ]]
}

@test "tier-boundary: a folder set aside with _ other than _archive/ is no tier, and nothing below _archive/ is read twice" {
    tiers_alone
    mkdir -p "${AGENT}/tiers/_template-tier" "${CO}/tiers/_archive/_old" "${CO}/tiers/_archive/_archive/x" "${CO}/tiers/_archive/lab/tiers/_archive/deep"
    printf 'ghost ~/checkouts/public-tool\n' > "${AGENT}/tiers/_template-tier/boundary.txt"
    printf 'ghost ~/checkouts/public-tool\n' > "${CO}/tiers/_archive/_old/boundary.txt"
    printf 'ghost ~/checkouts/public-tool\n' > "${CO}/tiers/_archive/_archive/x/boundary.txt"
    export GUARD_WORK_FOLDER="${TOOL}"
    reads s1 "${PERSONAL}/readme.md"; passed
    printf 'deep\n' > "${CO}/tiers/_archive/lab/tiers/_archive/deep/boundary.txt"
    run python3 -I -c 'import sys; sys.path[:0]=[sys.argv[1], sys.argv[2]]; import tier_files; print("\n".join(str(f) for f in tier_files.files()))' \
        "${GUARD_ROOT}/_common" "${GUARD_ROOT}/scanners/corpus/_internal"
    [[ "${output}" == *"${CO}/tiers/_archive/lab/tiers/_archive/deep/boundary.txt"* ]]
    [[ "${output}" != *"_template-tier"* && "${output}" != *"/_old/"* && "${output}" != *"_archive/_archive"* ]]
}

@test "tier-boundary: a folder that brings an archived tier's boundary.txt into the agents' folder takes the machine's key" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/prepared/tiers/_archive/old"
    printf 'co ~/checkouts/public-tool\n' > "${H}/prepared/tiers/_archive/old/boundary.txt"
    runs s1 "mv ${H}/prepared ${AGENT}/tiers/prepared"; denied
    grants 'areas.txt'
    runs s1 "mv ${H}/prepared ${AGENT}/tiers/prepared"; passed
}

@test "tier-boundary: what a boundary.txt may not say is skipped and named, as in an area's own areas.txt" {
    tiers_alone
    printf 'co ~/field/co\n_carries co lab\n_carries co shop\n_carries co l*\n_exempt ~/checkouts\n_outside ~/x\n_shows co co\nsecond ~/checkouts/tool\n' \
        > "${CO}/boundary.txt"
    printf 'lab ~/checkouts/tool\n' > "${LAB}/boundary.txt"     # a folder outside the company
    run python3 "${SCAN}" --settings
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"_carries co shop"*"names areas within co only"* ]]
    [[ "${output}" == *"_carries co l*"*"without globs"* ]]
    [[ "${output}" == *"_exempt ~/checkouts"* ]]
    [[ "${output}" == *"_outside ~/x"* ]]
    [[ "${output}" == *"_shows co co"* ]]
    [[ "${output}" == *"this one opens co"* ]]
    [[ "${output}" == *"~/checkouts/tool is not a folder inside co"* ]]
    # the tier stays inside its boundary whatever the rest of its line says
    export GUARD_WORK_FOLDER="${WORK}"
    reads s1 "${LAB}/notes.md"; denied
}

@test "tier-boundary: a name of a boundary elsewhere is not taken by a tier inside another" {
    tiers_alone
    printf 'shop\n' > "${LAB}/boundary.txt"
    run python3 "${SCAN}" --settings
    [[ "${output}" == *"shop is an area outside co"* ]]
    # the tier is the company's, so a session of the shop does not read it
    export GUARD_WORK_FOLDER="${SHOP}"
    reads s1 "${LAB}/notes.md"; denied
}

@test "tier-boundary: a path in a boundary.txt may be written from the tier's folder" {
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'shop ../../../../../field/co\n' > "${SHOP}/boundary.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    reads s1 "${WORK}/plan.md"; denied
    [[ "${output}" == *"reads inside shop"* ]]
}

@test "tier-boundary: a boundary.txt that cannot be read refuses what changes anything, and can be mended" {
    tiers_alone
    printf 'shop \xff\n' > "${SHOP}/boundary.txt"
    printf 'areas.txt\n' > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    writes s1 "${PERSONAL}/a.md"; denied
    [[ "${output}" == *"boundary.txt"* ]]
    runs s1 "touch ${PERSONAL}/a.md"; denied
    reads s1 "${PERSONAL}/readme.md"; passed
    writes s1 "${SHOP}/boundary.txt" "shop"; passed
    : > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    writes s1 "${SHOP}/boundary.txt" "shop"; denied
}

# --- who may write a boundary.txt ----------------------------------------------

grants() { printf '%s\n' "$@" > "${GUARD_CONFIG_DIR}/agent-writes.txt"; }

@test "tier-boundary: a session working in a tier, or below it, does not write, make, remove or move its boundary.txt" {
    tiers_alone
    grants '*'
    local file="${CO}/boundary.txt" command
    for GUARD_WORK_FOLDER in "${CO}" "${CO}/pages"; do
        export GUARD_WORK_FOLDER
        mkdir -p "${GUARD_WORK_FOLDER}"
        writes s1 "${file}" "co"; denied
        edits s1 "${file}" "co " "co2 "; denied
        for command in "echo co > ${file}" "rm ${file}" "mv ${file} ${H}/kept" "ln -sf ${H}/nothing.txt ${file}" \
                       "cp ${H}/nothing.txt ${file}" "rm -rf ${CO}" "mv ${CO} ${AGENT}/tiers/other" \
                       "python3 -c \"open('${file}','w').write('x')\""; do
            runs s1 "${command}"
            denied || { echo "from ${GUARD_WORK_FOLDER} passed: ${command}"; false; }
        done
    done
    # a new one in its own tier
    export GUARD_WORK_FOLDER="${AGENT}/tiers/fresh"
    mkdir -p "${GUARD_WORK_FOLDER}"
    writes s1 "${AGENT}/tiers/fresh/boundary.txt" "fresh"; denied
}

@test "tier-boundary: with no grant, no session writes a tier's boundary.txt" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    local command
    writes s1 "${CO}/boundary.txt" "co"; denied
    writes s1 "${AGENT}/tiers/fresh/boundary.txt" "fresh"; denied
    for command in "echo x >> ${CO}/boundary.txt" "rm ${CO}/boundary.txt" "mv ${SHOP}/boundary.txt ${H}/kept" \
                   "rm -rf ${SHOP}" "mv ${CO} ${H}/old-co" "rm -rf ${AGENT}/tiers" \
                   "ln -sf ${H}/nothing.txt ${SHOP}/boundary.txt" "echo x > ${SHOP}/Boundary.TXT"; do
        runs s1 "${command}"
        denied || { echo "passed: ${command}"; false; }
    done
}

@test "tier-boundary: an outermost boundary.txt takes its own boundary's key, an inner one the outer's" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/co co'
    writes s1 "${CO}/boundary.txt" $'co ~/field/co\n_carries co lab'; passed
    edits s1 "${CO}/boundary.txt" "_carries co lab" "_carries co co"; passed
    writes s1 "${LAB}/boundary.txt" "lab"; passed
    writes s1 "${SHOP}/boundary.txt" "shop"; denied
    # the inner boundary's own key does not write it: its definition is the outer one's
    grants 'areas/lab'
    writes s1 "${LAB}/boundary.txt" "lab"; denied
}

@test "tier-boundary: a new boundary.txt takes the outer boundary's key, or the machine's where there is none" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/co co' 'areas/fresh'
    writes s1 "${CO}/tiers/team/boundary.txt" "team"; passed
    writes s1 "${AGENT}/tiers/fresh/boundary.txt" "fresh"; denied
    grants 'areas.txt'
    writes s1 "${AGENT}/tiers/fresh/boundary.txt" "fresh"; passed
    writes s1 "${CO}/tiers/team/boundary.txt" "team"; denied
}

@test "tier-boundary: an Edit or a Write that renames an outermost boundary takes the keys of both names" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/co'
    writes s1 "${CO}/boundary.txt" "shop ~/field/co"; denied
    edits s1 "${CO}/boundary.txt" "co ~/field/co" "shop ~/field/co"; denied
    grants 'areas/shop'
    writes s1 "${CO}/boundary.txt" "shop ~/field/co"; denied
    grants 'areas/co' 'areas/shop'
    writes s1 "${CO}/boundary.txt" "shop ~/field/co"; passed
    edits s1 "${CO}/boundary.txt" "co ~/field/co" "shop ~/field/co"; passed
}

@test "tier-boundary: an outermost boundary.txt that takes in more from outside its tier needs the machine's key" {
    tiers_alone
    printf 'shop\n' > "${SHOP}/boundary.txt"
    mkdir -p "${SHOP}/docs"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/shop' 'areas/co'
    local text
    # a folder of another boundary, a root on another machine, a path that leaves the tier, and two
    # whose end the file does not tell
    for text in "shop ~/field/co/minutes" "shop host:build1:/srv/co" "shop ../../tiers/co" 'shop $ELSEWHERE' \
                "shop docs/*"; do
        writes s1 "${SHOP}/boundary.txt" "${text}"
        denied || { echo "passed: ${text}"; false; }
    done
    edits s1 "${SHOP}/boundary.txt" "shop" "shop ~/field/co/minutes"; denied
    # nothing taken in from outside: the area's key is enough, and what was there may stay or go
    writes s1 "${SHOP}/boundary.txt" "shop"; passed
    writes s1 "${SHOP}/boundary.txt" "shop docs"; passed
    writes s1 "${CO}/boundary.txt" "co ~/field/co"; passed
    writes s1 "${CO}/boundary.txt" "co"; passed
    grants 'areas.txt'
    writes s1 "${SHOP}/boundary.txt" "shop ~/field/co/minutes"; passed
}

@test "tier-boundary: where a marked session may not write, its key lets through the lines of a boundary alone" {
    tiers_alone
    printf '新しい炉の温度分布は左側が高く出るので、補正の係数を掛けてから比べる。\n' > "${WORK}/report.md"
    export GUARD_WORK_FOLDER="${WORK}"
    grants 'areas/shop co' 'areas/co co'
    reads s1 "${WORK}/report.md"; passed
    # the shop lies outside what the session has read inside
    writes s1 "${SHOP}/boundary.txt" "shop"; passed
    writes s1 "${SHOP}/boundary.txt" $'shop\n\n'; passed
    writes s1 "${SHOP}/boundary.txt" $'shop\n# kept for the next one'
    denied; [[ "${output}" == *"a comment is free text"* ]]
    writes s1 "${SHOP}/boundary.txt" "shop   # kept for the next one"
    denied; [[ "${output}" == *"a comment is free text"* ]]
    writes s1 "${SHOP}/boundary.txt" $'shop\n_exempt ~/notes'
    denied; [[ "${output}" == *"would not be read"* ]]
    writes s1 "${SHOP}/boundary.txt" $'shop\nthe rest of what was read'
    denied; [[ "${output}" == *"would not be read"* ]]
    writes s1 "${SHOP}/boundary.txt" $'shop\n_carries shop co'
    denied; [[ "${output}" == *"would not be read"* ]]
    writes s1 "${SHOP}/boundary.txt" "shop 新しい炉の温度分布は左側が高く出るので、補正の係数を掛けてから比べる。"
    denied; [[ "${output}" == *"only as the lines of a boundary"* ]]
    # where the session may write anyway, and for a session that has read nothing, a comment is a comment
    writes s1 "${CO}/boundary.txt" $'# the company\nco ~/field/co'; passed
    writes s2 "${SHOP}/boundary.txt" $'# the shop\nshop'; passed
}

@test "tier-boundary: a command takes the machine's key, so the shell renames no boundary with an area's key" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/co' 'areas/shop'
    local command
    for command in "echo 'shop ~/checkouts/tool' > ${CO}/boundary.txt" "sed -i '' 's/^co /shop /' ${CO}/boundary.txt" \
                   "rm ${CO}/boundary.txt" "rm -rf ${CO}" "mv ${CO} ${AGENT}/tiers/renamed" \
                   "echo lab > ${LAB}/boundary.txt" "echo new > ${CO}/tiers/team/boundary.txt"; do
        runs s1 "${command}"
        denied || { echo "passed: ${command}"; false; }
    done
    grants 'areas.txt'
    for command in "echo co > ${CO}/boundary.txt" "rm ${SHOP}/boundary.txt" \
                   "mv ${CO} ${AGENT}/tiers/renamed"; do
        runs s1 "${command}"
        passed || { echo "refused: ${command}: ${output}"; false; }
    done
}

# The calls of Python that take a folder away from where it is, by the names the program table gives them and by the
# names code binds them to: a move, a replace, a rename of a path, a removal; and a source the code does not hold.
python_takes_away() {
    local folder="$1" moved="$1-old"
    printf '%s\n' \
        "python3 -c \"import os; os.rename('${folder}', '${moved}')\"" \
        "python3 -c \"import os; os.replace('${folder}', '${moved}')\"" \
        "python3 -c \"import os; os.renames('${folder}', '${moved}')\"" \
        "python3 -c \"import shutil; shutil.move('${folder}', '${moved}')\"" \
        "python3 -c \"import shutil; shutil.rmtree('${folder}')\"" \
        "python3 -c \"from pathlib import Path; Path('${folder}').rename('${moved}')\"" \
        "python3 -c \"from pathlib import Path; Path('${folder}').replace('${moved}')\"" \
        "python3 -c \"from os import rename; rename('${folder}', '${moved}')\"" \
        "python3 -c \"from os import rename as put_away; put_away('${folder}', '${moved}')\"" \
        "python3 -c \"import shutil as sh; sh.move('${folder}', '${moved}')\"" \
        "python3 -c \"from pathlib import Path; held = Path('${folder}'); held.rename(held.with_name('kept'))\"" \
        "python3 -c \"import os; src = os.environ['SRC']; os.rename(src, src + '.old')\""
}

# What Python moves or removes without a tier's boundary.txt in it or below it: a file of a tier, a folder of it that holds
# no boundary, a folder outside the tiers, and text a name only stands for.
python_takes_away_nothing() {
    printf '%s\n' \
        "python3 -c \"import os; os.rename('${CO}/notes.md', '${CO}/notes.old')\"" \
        "python3 -c \"from pathlib import Path; Path('${SHOP}/notes.md').rename('${SHOP}/notes.old')\"" \
        "python3 -c \"import shutil; shutil.move('${CO}/pages', '${CO}/pages-old')\"" \
        "python3 -c \"import shutil; shutil.rmtree('${H}/scratch')\"" \
        "python3 -c \"import os; os.replace('${H}/scratch/a', '${H}/scratch/b')\"" \
        "python3 -c \"print('abc'.replace('a', 'b'))\""
}

# python_case — the state the tests below start from: a session no area holds, so that only the key of the boundary stands
# between a call and the tier, and the keys of both areas given.
python_case() {
    tiers_alone
    unset GUARD_WORK_FOLDER
    mkdir -p "${CO}/pages" "${H}/scratch"
    grants 'areas/co' 'areas/shop'
}

# python_refused <folder> <first> <last> — the <first>th to the <last>th call of python_takes_away, each refused. Each call is in
# a session of its own: a call that passed has read inside the area it names.
python_refused() {
    local command n=0
    while IFS= read -r command; do
        runs "s$((n += 1))" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done < <(python_takes_away "$1" | sed -n "$2,$3p")
}

# python_passes <folder> <first> <last> — the same calls with the machine's key, each let through.
python_passes() {
    local command n=0
    grants 'areas.txt'
    while IFS= read -r command; do
        runs "s$((n += 1))" "${command}"
        passed || { echo "refused with the machine's key: ${command}: ${output}"; return 1; }
    done < <(python_takes_away "$1" | sed -n "$2,$3p")
}

@test "tier-boundary: Python that moves or removes a tier's folder takes the machine's key as a mv does: part 1" {
    python_case
    python_refused "${CO}" 1 6
}

@test "tier-boundary: Python that moves or removes a tier's folder takes the machine's key as a mv does: part 2" {
    python_case
    python_refused "${CO}" 7 12
}

@test "tier-boundary: Python that moves or removes a folder above a tier takes the machine's key as a mv does: part 1" {
    python_case
    python_refused "${AGENT}/tiers" 1 6
}

@test "tier-boundary: Python that moves or removes a folder above a tier takes the machine's key as a mv does: part 2" {
    python_case
    python_refused "${AGENT}/tiers" 7 12
}

@test "tier-boundary: Python in a heredoc takes the machine's key as a mv does, and a stored program is judged by the words it is handed" {
    python_case
    local command
    printf -v command '%s\n' "python3 - <<'PY'" "import os" "os.rename('${CO}', '${AGENT}/tiers/co-old')" "PY"
    runs s1 "${command}"; denied
    # a stored program renames paths it takes in as it runs (`os.replace(temporary, path)`): the words it is handed are judged, not it
    printf 'import os\nos.replace(os.environ["A"], os.environ["B"])\n' > "${H}/store.py"
    runs s2 "python3 ${H}/store.py"; passed
}

@test "tier-boundary: Python that moves or removes no tier's boundary.txt is not refused" {
    python_case
    local command n=0
    while IFS= read -r command; do
        runs "s$((n += 1))" "${command}"
        passed || { echo "refused: ${command}: ${output}"; false; }
    done < <(python_takes_away_nothing)
}

@test "tier-boundary: Python that moves or removes a tier's folder passes with the machine's key: part 1" {
    python_case
    python_passes "${CO}" 1 6
}

@test "tier-boundary: Python that moves or removes a tier's folder passes with the machine's key: part 2" {
    python_case
    python_passes "${CO}" 7 12
}

@test "tier-boundary: Python that moves or removes a folder above a tier passes with the machine's key: part 1" {
    python_case
    python_passes "${AGENT}/tiers" 1 6
}

@test "tier-boundary: Python that moves or removes a folder above a tier passes with the machine's key: part 2" {
    python_case
    python_passes "${AGENT}/tiers" 7 12
}

@test "tier-boundary: a folder that brings a boundary.txt into the agents' folder takes the machine's key" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/prepared"
    printf 'co ~/checkouts/public-tool\n' > "${H}/prepared/boundary.txt"
    runs s1 "mv ${H}/prepared ${AGENT}/tiers/prepared"; denied
    grants 'areas.txt'
    runs s1 "mv ${H}/prepared ${AGENT}/tiers/prepared"; passed
}

@test "tier-boundary: git, and a copy that names no boundary.txt, change one as any other command does" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    grants 'areas/co' 'areas/shop'
    mkdir -p "${H}/loose" "${H}/prepared"
    printf 'co ~/checkouts/public-tool\n' > "${H}/loose/boundary.txt"
    printf 'co ~/checkouts/public-tool\n' > "${H}/prepared/boundary.txt"
    local command
    for command in "git -C ${AGENT} rm tiers/co/boundary.txt" "git -C ${AGENT} mv tiers/co tiers/renamed" \
                   "git -C ${AGENT} checkout HEAD -- tiers/shop/boundary.txt" \
                   "git -C ${AGENT} restore tiers/shop/boundary.txt" "git -C ${AGENT} rm -r tiers/shop" \
                   "cp ${H}/loose/boundary.txt ${SHOP}/" "cp -r ${H}/prepared ${AGENT}/tiers/prepared" \
                   "rsync -a ${H}/prepared/ ${SHOP}/"; do
        runs s1 "${command}"
        denied || { echo "passed: ${command}"; false; }
    done
    export GUARD_WORK_FOLDER="${SHOP}"
    grants '*'
    for command in "git -C ${AGENT} rm tiers/shop/boundary.txt" "cp ${H}/loose/boundary.txt ${SHOP}/" \
                   "rsync -a ${H}/prepared/ ${SHOP}/"; do
        runs s2 "${command}"
        denied || { echo "from its own tier passed: ${command}"; false; }
    done
}

@test "tier-boundary: writing the file a boundary.txt links to is writing the boundary.txt" {
    tiers_alone
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf 'shop\n' > "${H}/elsewhere.txt"
    ln -sf "${H}/elsewhere.txt" "${SHOP}/boundary.txt"
    writes s1 "${H}/elsewhere.txt" "other"; denied
    runs s1 "echo other >> ${H}/elsewhere.txt"; denied
    ln -s "${SHOP}" "${H}/shortcut"
    writes s1 "${H}/shortcut/boundary.txt" "other"; denied
}

@test "tier-boundary: a session that has read inside the boundary writes it with the key its mark is named on" {
    tiers_alone
    export GUARD_WORK_FOLDER="${WORK}"
    grants 'areas/co co'
    reads s1 "${CO}/notes.md"; passed
    writes s1 "${CO}/boundary.txt" "co ~/field/co"; passed
    writes s1 "${LAB}/boundary.txt" "lab"; passed
}

@test "tier-boundary: other files of a tier are written as before" {
    tiers_alone
    export GUARD_WORK_FOLDER="${CO}"
    writes s1 "${CO}/vision.md"; passed
    writes s1 "${CO}/journal/boundary.txt"; passed
    runs s1 "echo x > ${CO}/notes.md"; passed
    runs s1 "cp ${CO}/notes.md ${CO}/copy.md"; passed
    runs s1 "rm ${CO}/copy.md"; passed
    runs s1 "cp ${CO}/notes.md ${CO}/"; passed
    mkdir -p "${CO}/assets"
    runs s1 "cp -r ${CO}/assets ${CO}/assets-2"; passed
    runs s1 "cd ${AGENT} && cp -r ${CO}/assets tiers/co/assets-3"; passed
    runs s1 "cp -r ${CO}/assets ${CO}/assets-4 && ls ${CO}"; passed
    runs s1 "rm -rf ${CO}/assets-4 && ls ${AGENT}"; passed
    runs s1 "git -C ${AGENT} status"; passed
    runs s1 "git -C ${AGENT} checkout -b topic"; passed
}
