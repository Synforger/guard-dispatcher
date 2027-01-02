#!/usr/bin/env bats
# scanners/secrets/secret-scan.py — keys in files, standard input and the lines a commit adds, what
# secret-allow.txt lets through, and that nothing the scanned folder holds turns a rule off.

load ../../_internal/helpers
load ../../_internal/secret-keys
load ../../_internal/zips

SCAN="${GUARD_ROOT}/scanners/secrets/secret-scan.py"

setup() {
    setup_words
    mk_key
    mkdir -p "${GUARD_CONFIG_DIR}" "${BATS_TEST_TMPDIR}/work"
    cd "${BATS_TEST_TMPDIR}/work" || return 1
    printf 'first line\ntoken = "%s"\n' "${FAKE_KEY}" > keys.txt
}

allow() { printf '%s\n' "$@" > "${GUARD_CONFIG_DIR}/secret-allow.txt"; }

@test "secret-scan: a key is told by name, line and kind, never by its value" {
    run python3 "${SCAN}" --name shown.txt keys.txt
    [ "$status" -eq 1 ]
    [[ "${output}" == shown.txt:2:\ * ]]
    [[ "${output}" != *"${FAKE_KEY:4}"* ]]
    run python3 "${SCAN}" <<< "${FAKE_KEY}"
    [ "$status" -eq 1 ]
    [[ "${output}" == stdin:1:\ * ]]
}

@test "secret-scan: each of several files is told under its own name and line" {
    printf 'nothing\n' > clean.txt
    printf '\n\n\n%s\n' "${FAKE_KEY}" > third.txt
    run python3 "${SCAN}" clean.txt keys.txt third.txt
    [ "$status" -eq 1 ]
    [ "${#lines[@]}" -eq 2 ]
    [[ "${lines[0]}" == keys.txt:2:\ * ]]
    [[ "${lines[1]}" == third.txt:4:\ * ]]
}

@test "secret-scan: what one file ends with and the next begins with are not read as one key" {
    # the program's name is put in as the test runs: written out, its lines are what gitleaks takes for keys
    local plain program="cu""rl" flag="-""u" name=api_key
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    printf '%s https://x.example/a\n' "${program}" > call.txt
    printf '%s https://x.example/a \\\n\n\n\n' "${program}" > trailed.txt
    printf 'other %s alice:%s\n' "${flag}" "${plain}" > sign.txt
    printf '%s =\n' "${name}" > name.txt
    printf '"%s"\n' "${plain}" > value.txt
    for pair in "call.txt sign.txt" "trailed.txt sign.txt" "name.txt value.txt"; do
        # shellcheck disable=SC2086
        run python3 "${SCAN}" ${pair}
        [ "$status" -eq 0 ] || { echo "told: ${pair}"; return 1; }
        [ -z "${output}" ]
    done
    cat call.txt sign.txt > one.txt
    run python3 "${SCAN}" one.txt
    [ "$status" -eq 1 ]
    [[ "${output}" == one.txt:1:\ curl-auth-user ]]
}

# mk_call — the lines of a command a trailing backslash joins: CALL, MIDDLE, then SIGN (a user and password) or TOKEN
# (a header), with the made-up key in PLAIN; WHO and AUTH name no key. Put together as the test runs.
mk_call() {
    local program="cu""rl" flag="-""u" header="-""H" kind="Author""ization: Bear""er"
    PLAIN="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    CALL="${program} https://a.example/x \\"
    OTHER_URL_CALL="${program} https://b.example/x \\"
    MIDDLE="  -s \\"
    SIGN="  ${flag} alice:${PLAIN}"
    WHO="  ${flag} \$WHO"
    TOKEN="  ${header} \"${kind} ${PLAIN}\""
    AUTH="  ${header} \"\$AUTH\""
}

# based <line>... / edited <line>... — config.txt of a repository as the lines: committed, or staged over that.
based() {
    mk_repo synforger
    printf '%s\n' "$@" > config.txt
    git add config.txt
    commit_bypassing_hooks "base"
}

edited() {
    printf '%s\n' "$@" > config.txt
    git add config.txt
}

# told_staged_and_sent <line>: <kind> — the staged lines, and the commit of them, are told there without the key.
told_staged_and_sent() {
    run python3 "${SCAN}" --staged
    [ "$status" -eq 1 ] && [[ "${output}" == "config.txt:$1" ]] || { echo "staged: ${status} ${output}"; return 1; }
    commit_bypassing_hooks "edit"
    run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 1 ] && [[ "${output}" == "$(git rev-parse HEAD | cut -c1-10):config.txt:$1" ]] ||
        { echo "sent: ${status} ${output}"; return 1; }
}

# passes_staged_and_sent — neither the staged lines nor the commit of them are told.
passes_staged_and_sent() {
    run python3 "${SCAN}" --staged
    [ "$status" -eq 0 ] && [ -z "${output}" ] || { echo "staged: ${status} ${output}"; return 1; }
    commit_bypassing_hooks "edit"
    run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 0 ] && [ -z "${output}" ] || { echo "sent: ${status} ${output}"; return 1; }
}

@test "secret-scan: a key put into a command already there is told, though its first line is not added" {
    mk_call
    based one "${CALL}" "${MIDDLE}" "${WHO}" two
    edited one "${CALL}" "${MIDDLE}" "${SIGN}" two
    told_staged_and_sent "2: curl-auth-user"
    based "${CALL}" "${MIDDLE}" "${AUTH}"
    edited "${CALL}" "${MIDDLE}" "${TOKEN}"
    told_staged_and_sent "1: curl-auth-header"
    # the first line and the key's are new, the one between was there
    based "wget \\" "${MIDDLE}" "  x"
    edited "${CALL}" "${MIDDLE}" "${SIGN}"
    told_staged_and_sent "1: curl-auth-user"
    # lines below the added one belong to the command too
    based "${CALL}" "${WHO} \\" "${MIDDLE}" "  -v"
    edited "${CALL}" "${SIGN} \\" "${MIDDLE}" "  -v"
    told_staged_and_sent "1: curl-auth-user"
}

@test "secret-scan: a key put into a command whose lines end in CR LF is told" {
    mk_call
    local cr=$'\r'
    based "${CALL}${cr}" "${MIDDLE}${cr}" "${WHO}${cr}"
    edited "${CALL}${cr}" "${MIDDLE}${cr}" "${SIGN}${cr}"
    told_staged_and_sent "1: curl-auth-user"
}

@test "secret-scan: a command changed beside a key that was there passes, and so do two commands apart" {
    mk_call
    based "${CALL}" "${MIDDLE}" "${SIGN}"
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${SIGN}"
    passes_staged_and_sent
    based "${CALL}" "${MIDDLE}" "${TOKEN}"
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${TOKEN}"
    passes_staged_and_sent
    # no backslash joins the call to the other command: ended, or an empty line behind it
    based "${CALL% \\}" "other \\" "${WHO}"
    edited "${CALL% \\}" "other \\" "${SIGN}"
    passes_staged_and_sent
    based "${CALL}" "" "other \\" "${WHO}"
    edited "${CALL}" "" "other \\" "${SIGN}"
    passes_staged_and_sent
}

@test "secret-scan: a merge that puts a key into a command is told, one that takes the other side's line is not" {
    mk_call
    based "${CALL}" "${MIDDLE}" "${WHO}"
    git branch side
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${WHO}"
    commit_bypassing_hooks "address"
    git checkout -q side
    edited "${CALL}" "${MIDDLE}" "${WHO} -v"
    commit_bypassing_hooks "verbose"
    git checkout -q -
    git merge -q --no-commit side > /dev/null 2>&1 || true
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${SIGN}"
    run python3 "${SCAN}" --staged
    [ "$status" -eq 1 ] && [[ "${output}" == "config.txt:1: curl-auth-user" ]] || { echo "staged: ${output}"; return 1; }
    commit_bypassing_hooks "merge"
    run python3 "${SCAN}" --commits HEAD ^HEAD^1 ^HEAD^2
    [ "$status" -eq 1 ] && [[ "${output}" == *":config.txt:1: curl-auth-user" ]] || { echo "sent: ${output}"; return 1; }
    # the key is the other side's, committed there: the merge adds the address's line alone
    based "${CALL}" "${MIDDLE}" "${WHO}"
    git branch side
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${WHO}"
    commit_bypassing_hooks "address"
    git checkout -q side
    edited "${CALL}" "${MIDDLE}" "${SIGN}"
    commit_bypassing_hooks "sign-in"
    git checkout -q -
    git merge -q --no-commit side > /dev/null 2>&1 || true
    edited "${OTHER_URL_CALL}" "${MIDDLE}" "${SIGN}"
    run python3 "${SCAN}" --staged
    [ "$status" -eq 0 ] || { echo "staged: ${output}"; return 1; }
    commit_bypassing_hooks "merge"
    run python3 "${SCAN}" --commits HEAD ^HEAD^1 ^HEAD^2
    [ "$status" -eq 0 ] || { echo "sent: ${output}"; return 1; }
}

@test "secret-scan: a line the destination's original adds is not counted as added to a command" {
    mk_call
    based "${CALL}" "${MIDDLE}" "${WHO}"
    edited "${CALL}" "${MIDDLE}" "${SIGN}"
    commit_bypassing_hooks "sign-in"
    local kin="${BATS_TEST_TMPDIR}/kin.json" sha
    sha="$(git rev-parse HEAD)"
    python3 -c 'import json, sys; print(json.dumps({sys.argv[1]: {"lines": [sys.argv[2]], "paths": []}}))' \
        "${sha}" "${SIGN}" > "${kin}"
    GUARD_DEST_KIN="${kin}" run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 0 ] && [ -z "${output}" ] || { echo "held line: ${output}"; return 1; }
    python3 -c 'import json, sys; print(json.dumps({sys.argv[1]: {"lines": [sys.argv[2]], "paths": []}}))' \
        "${sha}" "${CALL}" > "${kin}"
    GUARD_DEST_KIN="${kin}" run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 1 ] || { echo "new line not told: ${output}"; return 1; }
}

@test "secret-scan: new files are read only beside a trailing backslash, all of them by one git" {
    local real calls="${BATS_TEST_TMPDIR}/git-calls"
    real="$(command -v git)"
    mk_repo synforger
    printf 'one\ntwo\nthree\n' > a.txt
    printf 'run \\\n  old\n' > b.txt
    printf 'run \\\n  old\n' > c.txt
    git add a.txt b.txt c.txt
    commit_bypassing_hooks "base"
    mkdir "${BATS_TEST_TMPDIR}/counted"
    printf '#!/bin/sh\ncase " $* " in *" cat-file "*) echo read >> "%s" ;; esac\nexec "%s" "$@"\n' \
        "${calls}" "${real}" > "${BATS_TEST_TMPDIR}/counted/git"
    chmod +x "${BATS_TEST_TMPDIR}/counted/git"
    printf 'one\nnew\nthree\n' > a.txt
    git add a.txt
    PATH="${BATS_TEST_TMPDIR}/counted:${PATH}" run python3 "${SCAN}" --staged
    [ "$status" -eq 0 ]
    [ ! -e "${calls}" ]
    printf 'run \\\n  new\n' > b.txt
    printf 'run \\\n  newer\n' > c.txt
    git add b.txt c.txt
    PATH="${BATS_TEST_TMPDIR}/counted:${PATH}" run python3 "${SCAN}" --staged
    [ "$status" -eq 0 ]
    [ "$(grep -c read "${calls}")" -eq 1 ]
}

@test "secret-scan: hashes, a UUID and a picture in base64 pass" {
    python3 - > long.txt <<'PY'
import base64, hashlib, random, uuid
made = random.Random(7)
print(hashlib.sha256(b"a").hexdigest())
print("commit " + hashlib.sha1(b"b").hexdigest())
print(uuid.UUID(int=made.getrandbits(128)))
print("data:image/png;base64," + base64.b64encode(bytes(made.getrandbits(8) for _ in range(3000))).decode())
print('"integrity": "sha512-' + base64.b64encode(hashlib.sha512(b"c").digest()).decode() + '"')
PY
    run python3 "${SCAN}" long.txt
    [ "$status" -eq 0 ]
    [ -z "${output}" ]
}

@test "secret-scan: a token emptied ahead of another assignment is no key" {
    # the name is put in as the test runs: written out, these lines are what gitleaks takes for keys
    local emptied=GITHUB_TOKEN
    printf '%s\n' "${emptied}= QX_MWRT_KZ=vb bash x.sh" "${emptied}=\"\" QX_MWRT_KZ=vb" \
        "${emptied}='' QX_MWRT_KZ=\"vb\" bash x.sh" \
        "GH_TOKEN=\$(env -u GH_TOKEN gh auth token -u Abcdefghi) ${emptied}= QX_MWRT_KZ=vb" \
        "env GH_TOKEN= ${emptied}= A=b gh pr list" > commands.md
    run python3 "${SCAN}" commands.md
    [ "$status" -eq 0 ]
    [ -z "${output}" ]
}

# feature_names <last item> — a list as Claude Code records it, each name with a day behind it, and the item at its end.
# The days are put in as the test runs: written out, these lines are what gitleaks takes for keys.
feature_names() {
    local day=2025-04-20
    printf '{"betas":["claude-code-%s","oauth-%s","interleaved-thinking-%s","thinking-token-count-%s","%s"]}\n' \
        "${day//-/}" "${day}" "${day}" "${day}" "$1"
}

@test "secret-scan: members a compiler empties in one chain hold no key" {
    # the names are put in as the test runs: written out, these lines are what gitleaks takes for keys
    local first=FourKeyMap next=TwoKeyMap
    printf '%s\n' "x=1;Object.defineProperty(t,\"__esModule\",{value:!0}),t.${first}=t.${next}=void 0;class n{}" \
        "exports.${first} = exports.${next} = exports.createTokenLookup = void 0;" > built.js
    run python3 "${SCAN}" built.js
    [ "$status" -eq 0 ]
    [ -z "${output}" ]
}

@test "secret-scan: a key set in, behind or beside a chain of emptied members is told" {
    local plain first=FourKeyMap next=TwoKeyMap
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    printf 't.%s=t.%s="%s";\n' "${first}" "${next}" "${plain}" > 1.js              # the chain sets a value
    printf 't.%s=t.%s=void 0,t.apiKey="%s";\n' "${first}" "${next}" "${plain}" > 2.js
    printf 'apiKey="%s",t.%s=t.%s=void 0;\n' "${plain}" "${first}" "${next}" > 3.js
    printf 't.%s=t.%s=void 0\n' "${first}" "${FAKE_KEY}" > 4.js                    # a key with a shape, as a name
    printf 't.%s=u.%s=void 0\n' "${first}" "a${plain}" > 5.js                      # not members of one object
    printf 't.%s=%s=void 0\n' "${first}" "a${plain}" > 6.js                        # not a member
    run python3 "${SCAN}" 1.js 2.js 3.js 4.js 5.js 6.js
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6; do [[ "${output}" == *"${n}.js:1:"* ]] || { echo "not told: ${n}"; return 1; }; done
}

@test "secret-scan: a list of names that end in a day holds no key, on one line or on several" {
    feature_names "advanced-tool-use-2025-11-20" > one.json
    python3 -c 'import json; print(json.dumps(json.load(open("one.json")), indent=2))' > several.json
    run python3 "${SCAN}" one.json several.json
    [ "$status" -eq 0 ]
    [ -z "${output}" ]
}

@test "secret-scan: a key in, behind or beside a list of names that end in a day is told" {
    local plain day=2025-04-20
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    feature_names "${FAKE_KEY}" > 1.json
    feature_names "${plain}" > 2.json
    printf '%s token = "%s"\n' "$(feature_names "advanced-tool-use-${day}")" "${plain}" > 3.json
    printf '["oauth-%s","%s","interleaved-thinking-%s"]\n' "${day}" "${plain}" "${day}" > 4.json
    # a pass phrase of the same shape, set by its name and with such a name behind it
    printf 'password = "correct-horse-battery-%s", "interleaved-thinking-%s"\n' "${day}" "${day}" > 5.json
    # the same pass phrase as an argument, behind the word that names it and with such a name behind it
    printf '["--password","correct-horse-battery-%s","interleaved-thinking-%s"]\n' "${day}" "${day}" > 6.json
    printf 'login(password, "correct-horse-battery-%s", "interleaved-thinking-%s")\n' "${day}" "${day}" > 7.json
    run python3 "${SCAN}" 1.json 2.json 3.json 4.json 5.json 6.json 7.json
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6 7; do [[ "${output}" == *"${n}.json:1:"* ]] || { echo "not told: ${n}"; return 1; }; done
}

# called_in <folder> <what stands behind it> — a line of a log that shows the folder of a call. The ids and the values are
# put in as the test runs: written out, these lines are what gitleaks takes for keys.
called_in() { printf '07:44:15 INFO hooks: event=Stop cwd=%s%s\n' "$1" "$2"; }

@test "secret-scan: an id behind an arrow is no key for the name of the folder ahead of it" {
    local id=774f6a1b3add
    called_in /work/1800-others-test-keys " -> pwa_sid=ses_${id}" > 1.log
    called_in /work/access-tokens " -> session_id=${id}0f1e" > 2.log
    called_in "/仕事/some-keys" " -> id=ses_${id}" > 3.log
    { cat 1.log 2.log; called_in /work/keys " -> sid=ses_${id}"; } > 4.log
    run python3 "${SCAN}" 1.log 2.log 3.log 4.log
    [ "$status" -eq 0 ] || { echo "told: ${output}"; return 1; }
    [ -z "${output}" ]
}

@test "secret-scan: a key behind, beside or in the name of a folder ahead of an arrow is told" {
    local plain n id=774f6a1b3add
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    called_in /work/test-keys " -> ${plain}" > 1.log                          # no name of its own
    called_in /work/test-keys " value=${plain}" > 2.log                       # no arrow: how a vault is given a key
    called_in /work/test-keys " -> secret_id=${plain}" > 3.log                # told by its own name
    called_in /work/test-keys " -> sid=ses_${id} token=${plain}" > 4.log      # behind the id
    called_in "/work/${FAKE_KEY}" " -> sid=ses_${id}" > 5.log                 # the folder is a key
    printf 'API_KEY -> sid=%s\n' "${plain}" > 6.log                           # no folder
    printf 'api_key=%s cwd=/work/test-keys -> sid=ses_%s\n' "${plain}" "${id}" > 7.log
    run python3 "${SCAN}" 1.log 2.log 3.log 4.log 5.log 6.log 7.log
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6 7; do [[ "${output}" == *"${n}.log:1:"* ]] || { echo "not told: ${n}"; return 1; }; done
}

# listed <field> <value> — an entry of a list of plugins, with the word near that the rule for these tokens looks for.
listed() { printf '{"name":"source%s","source":{"url":"https://x.example/a","%s":"%s"}}\n' graph "$1" "$2"; }

@test "secret-scan: a commit's number in a JSON field named for a commit is no key" {
    mk_hex 40
    listed reviewed_commit "${HEX}" > 1.json
    listed gitCommitSha "${HEX}" > 2.json
    listed commit "${HEX}" > 3.json
    listed "commit-id" "${HEX}" > 4.json
    { listed reviewed_commit "${HEX}"; listed reviewed_commit "${HEX}"; } | tr -d '\n' > 5.json
    listed sha "${HEX}" > 6.json
    listed marketplace_sha "${HEX}" > 7.json
    run python3 "${SCAN}" 1.json 2.json 3.json 4.json 5.json 6.json 7.json
    [ "$status" -eq 0 ] || { echo "told: ${output}"; return 1; }
    [ -z "${output}" ]
}

@test "secret-scan: a key under another name, beside or in the place of a commit's number is told" {
    local n
    mk_hex 40
    listed value "${HEX}" > 1.json
    listed commit_token "${HEX}" > 2.json
    listed access_key_commit "${HEX}" > 3.json
    printf '{"name":"source%s","commit":"%s","value":"%s"}\n' graph "${HEX}" "${HEX}" > 4.json
    listed commit "${FAKE_KEY}" > 5.json
    printf 'source%s commit: %s\n' graph "${HEX}" > 6.json
    # a user and a password, each in quotes of its own, are no field of JSON
    printf 'curl -u "auto-commit":"%s" https://source%s.example/x\n' "${HEX}" graph > 7.json
    run python3 "${SCAN}" 1.json 2.json 3.json 4.json 5.json 6.json 7.json
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6 7; do [[ "${output}" == *"${n}.json:1:"* ]] || { echo "not told: ${n}: ${output}"; return 1; }; done
}

# far_from_word <lines> — a number of 40 digits that many lines behind the word the rule for these tokens looks for.
far_from_word() {
    printf 'source%s\n' graph
    seq -f 'entry %g' "$1"
    printf 'is at %s\n' "${HEX}"
}

@test "secret-scan: a number of 40 digits is a token of Sourcegraph only where the word stands near, each time" {
    local n
    mk_hex 40
    far_from_word 60 > 1.txt
    { printf 'source%s ' graph; seq -s ' ' 900; printf ' %s\n' "${HEX}"; } | tr '\n' ' ' > 2.txt
    { far_from_word 2000; seq -f 'entry %g' 2000; } > 3.txt
    for n in 1 2 3 4 5; do
        run python3 "${SCAN}" 1.txt 2.txt 3.txt
        [ "$status" -eq 0 ] || { echo "told in round ${n}: ${output}"; return 1; }
    done
}

@test "secret-scan: a token of Sourcegraph near its word, one that starts as they do, and another key far from it are told" {
    local n
    mk_hex 40
    far_from_word 2 > 1.txt
    { printf '%s\n' "${HEX}"; printf 'a\nb\nsource%s\n' graph; } > 2.txt
    printf 'url https://source%s.example token %s\n' graph "${HEX}" > 3.txt
    printf 'x sgp%s%s\n' _ "${HEX}" > 4.txt
    printf 'x sgp%slocal_%s\n' _ "${HEX}" > 5.txt
    { far_from_word 60 | head -60; printf 'api_%s = "%s"\n' key "${HEX}"; } > 6.txt
    run python3 "${SCAN}" 1.txt 2.txt 3.txt 4.txt 5.txt 6.txt
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6; do [[ "${output}" == *"${n}.txt:"* ]] || { echo "not told: ${n}: ${output}"; return 1; }; done
}

@test "secret-scan: a token of Sourcegraph on the line under its variable's name is told, however far the word is" {
    mk_hex 40
    {
        printf 'image: source%s/src-cli\n' graph
        seq -f 'entry %g' 9
        printf -- '- name: SRC_ACCESS%s\n  value: %s\n' _TOKEN "${HEX}"
    } > 1.yaml
    run python3 "${SCAN}" 1.yaml
    [ "$status" -eq 1 ]
    [[ "${output}" == *"1.yaml:12"* ]] || { echo "not told: ${output}"; return 1; }
}

# exchanged <value> — the line of a log that says how a connection's key was agreed on.
exchanged() { printf 'INF Registered connection key_%s=%s protocol=quic\n' exchange "$1"; }

@test "secret-scan: the public name of a way to exchange keys is no key" {
    exchanged X25519MLKEM768 > 1.log
    exchanged SecP384r1MLKEM1024 > 2.log
    printf '{"level":"info","key_%s":"X25519MLKEM768","n":1}\n' exchange > 3.log
    printf 'key_%s: "X25519Kyber768Draft00"\n' exchange > 4.log
    run python3 "${SCAN}" 1.log 2.log 3.log 4.log
    [ "$status" -eq 0 ] || { echo "told: ${output}"; return 1; }
    [ -z "${output}" ]
}

@test "secret-scan: a key in the field of such a name, beside one, or such a name with more to it is told" {
    local n plain
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    exchanged "${plain}" > 1.log
    exchanged "X25519MLKEM768${plain}" > 2.log
    { exchanged X25519MLKEM768 | tr '\n' ' '; printf 'api_%s=%s\n' key "${plain}"; } > 3.log
    printf 'private_key_%s=%s\n' exchange "${plain}" > 4.log
    exchanged "X25519MLKEM768/${plain}" > 5.log
    run python3 "${SCAN}" 1.log 2.log 3.log 4.log 5.log
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5; do [[ "${output}" == *"${n}.log:1:"* ]] || { echo "not told: ${n}: ${output}"; return 1; }; done
}

# stored <field> <value> — one field of a JSON object. The hash is put in as the test runs: written out, these lines are
# what gitleaks takes for keys.
stored() { printf '{"%s": "%s", "met": true}\n' "$1" "$2"; }

@test "secret-scan: a stored file named by a short hash under key is no key" {
    local hash=774f6a1b3add
    stored key "scene/${hash}" > 1.json
    stored background_key "rooms/scene/${hash}.webp" > 2.json
    printf '{"places":[{"key":"scene/%s","name":"a"},{"key":"scene/%s"}]}\n' "${hash}" "${hash}0f1e" > 3.json
    run python3 "${SCAN}" 1.json 2.json 3.json
    [ "$status" -eq 0 ] || { echo "told: ${output}"; return 1; }
    [ -z "${output}" ]
}

@test "secret-scan: a key under, behind or beside the name of a stored file is told" {
    local plain n hash=774f6a1b3add
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    stored key "${plain}" > 1.json
    stored key "scene/${plain}" > 2.json
    stored key "scene/${hash}${hash}${hash}" > 3.json      # longer than 64 bits
    stored api_key "scene/${hash}" > 4.json
    stored key "scene/${hash}" | sed "s|true|\"token\": \"${plain}\"|" > 5.json
    printf '{"key": "scene/%s", "token": "%s"}\n' "${hash}" "${FAKE_KEY}" > 6.json
    printf 'key = "scene/%s"\n' "${hash}" > 7.json       # no field of JSON
    run python3 "${SCAN}" 1.json 2.json 3.json 4.json 5.json 6.json 7.json
    [ "$status" -eq 1 ]
    for n in 1 2 3 4 5 6 7; do [[ "${output}" == *"${n}.json:1:"* ]] || { echo "not told: ${n}: ${output}"; return 1; }; done
}

@test "secret-scan: a record kept under its own id names no key" {
    local id=3f9c1b7e5a2d48069be1c4f7d0a86352
    stored key "${id}" > "${id}.json"
    stored image_key "${id:0:12}" > "${id:0:12}.json"
    run python3 "${SCAN}" "${id}.json" "${id:0:12}.json"
    [ "$status" -eq 0 ] || { echo "told: ${output}"; return 1; }
    [ -z "${output}" ]
}

@test "secret-scan: a value that is not the name of its file, or a key beside one that is, is told" {
    local n id=3f9c1b7e5a2d48069be1c4f7d0a86352 other=b81d5e0f9c3a47268fd2a6e1c7043b95
    stored key "${other}" > "${id}.json"
    stored key "${id}" > 2.json
    mkdir a b c
    stored api_key "${id}" > "a/${id}.json"
    stored key "${id}${other:0:8}" > "b/${id}.json"
    printf '{"key": "%s", "token": "%s"}\n' "${id}" "${FAKE_KEY}" > "c/${id}.json"
    run python3 "${SCAN}" "${id}.json" 2.json "a/${id}.json" "b/${id}.json" "c/${id}.json"
    [ "$status" -eq 1 ]
    for n in "${id}" 2 "a/${id}" "b/${id}" "c/${id}"; do
        grep -q "^[^ ]*${n}.json:1:" <<< "${output}" || { echo "not told: ${n}: ${output}"; return 1; }
    done
}

@test "secret-scan: a long chain of members that ends in no emptying is read once, however it is spaced" {
    # read again from each member, 200 KB would take over a minute
    run timeout 10 python3 - "${GUARD_ROOT}/scanners/secrets/_internal" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
import emptied_members

for gap in (b"", b" ", b"  ", b"   ", b"\t \t"):
    chain = (b"t.a =" + gap) * (200_000 // (5 + len(gap)))
    assert emptied_members.blanked(chain + b"1") == chain + b"1", gap
    assert b"=" not in emptied_members.blanked(chain + b"t.a = void 0"), gap
PY
    [ "${status}" -eq 0 ] || { echo "${status} ${output}"; false; }
}

@test "secret-scan: a key behind an emptied token is told, whatever name it is given" {
    # letters and digits with no beginning of their own: only the rule for keys with no shape finds it
    local plain line emptied=GITHUB_TOKEN
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    for line in "${emptied}= API_KEY=${plain}" "${emptied}= QX_MWRT_KZ=${plain}" "${emptied}= ${plain}" \
        "GH_TOKEN= ${emptied}= API_KEY=${plain}" "${emptied}=\"\" API_KEY=\"${plain}\" bash x.sh" \
        "${emptied}= QX_MWRT_KZ=vb API_KEY=${plain}" "${emptied}= PLAIN_NAME=${FAKE_KEY}"; do
        printf 'first\n%s\n' "${line}" > one.txt
        run python3 "${SCAN}" one.txt
        [ "$status" -eq 1 ] || { echo "not told: ${line%%=*}"; return 1; }
        [[ "${output}" == one.txt:2:\ * ]]
    done
}

@test "secret-scan: a key in base32 is told, though a short value is set behind it" {
    local key line
    key="$(python3 -c 'import random; print("".join(random.Random(9).choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", k=31)))')="
    for line in "JWT_SECRET=${key}"$'\n'"MODE=dev" "JWT_SECRET=${key} MODE=dev node app.js" "jwt_secret: ${key} MODE=dev" \
        "JWT_SECRET= ${key} MODE=dev" "JWT_SECRET=\"${key}\" MODE=dev node app.js"; do
        printf '%s\n' "${line}" > settings.env
        run python3 "${SCAN}" settings.env
        [ "$status" -eq 1 ] || { echo "not told: ${line/"${key}"/<key>}"; return 1; }
        [[ "${output}" == settings.env:1:\ * ]]
    done
}

@test "secret-scan: an integer constant in hexadecimal, 16 digits at the most, is no key" {
    local name=key suffix digits="cbf2""9ce4""8422""2325"
    mk_constant
    printf '%s\n' "${CONSTANT_LINES}" > constants.cpp
    for suffix in ULL ull UL LU uLL LLU llu u64 _u64 _usize i64; do
        printf 'std::uint64_t %s = 0x%s%s;\n' "${name}" "${digits}" "${suffix}" >> constants.cpp
    done
    for count in 8 15 16; do
        mk_hex "${count}"
        printf 'std::uint64_t %s = 0x%sULL;\nstd::uint64_t %s = 0X%sULL;\n' "${name}" "${HEX}" "${name}" "${HEX}" >> constants.cpp
    done
    printf "bash -c 'x; %s=0x%sULL'\n" "${name}" "${HEX}" >> constants.cpp
    # with a suffix the sign may touch the number; in a list the suffix or a blank is enough
    printf '    mix(%s, 0x%s\n    );\nuint64_t %s =\n    0x%sULL;\nuint64_t %s =\n    0x%s;\n' \
        "${name}" "${HEX}" "${name}" "${HEX}" "${name}" "${HEX}" >> constants.cpp
    printf '    mix(%s,0x%sULL\n    );\n' "${name}" "${HEX}" >> constants.cpp
    printf 'run --%s=0x%sULL\n%s:=0x%sULL\n' "${name}" "${HEX}" "${name}" "${HEX}" >> constants.cpp
    printf '%s = 0x%sULL, secret = 0x%sn;\n' "${name}" "${HEX}" "${digits}" >> constants.cpp
    printf '{"text":"%s = 0x%sULL%sn"}\n' "${name}" "${HEX}" '\\' >> constants.cpp
    run python3 "${SCAN}" constants.cpp
    [ "$status" -eq 0 ] || { echo "${output%% \[*}"; return 1; }
    [ -z "${output}" ]
}

# told <first> <count> — each of those lines is told as a key.
told() {
    # the program's name is put in as the test runs: written out, its `-u` lines are what gitleaks takes for keys
    local name=key line sixteen program="cu""rl"
    mk_hex 16
    sixteen="${HEX}"
    mk_hex 17
    local -a forms=("${name} = 0x${HEX}ULL;" \
        "${name} = \"0x${sixteen}ULL\";" \
        "${name} = '0x${sixteen}ULL';" \
        "${name} = \" 0x${sixteen}ULL\";" \
        "${name} = \`0x${sixteen}ULL\`" \
        "${name} = 0x${sixteen}ULLx;" \
        "${name} = 0x${sixteen}ULL-1;" \
        "${name} = Zm9vYmFyYmF6/0x${sixteen}" \
        "${name} = Zm9vYmFyYmF6+0x${sixteen}" \
        "${name} = Zm9vYmFyYmF6.0x${sixteen}" \
        "${name} = Zm9vYmFyYmF6=0x${sixteen}" \
        "${name}: \"Zm9vYmFyYmF6=0x${sixteen}\"" \
        "${name}=Zm9vYmFyYmF6=0x${sixteen}" \
        "${program} -u 0x${sixteen}:Zm9vYmFyYmF6cXV4MTI https://x.example" \
        "${program} -u alice:0x${sixteen} https://x.example" \
        "${program} -H 'Authorization: Bearer 0x${sixteen}' https://x.example" \
        "API_${name^^}=0x${sixteen}" \
        "run --${name}=0x${sixteen}" \
        "${name}:=0x${sixteen}" \
        "x-api-${name}: 0x${sixteen}" \
        "x-api-${name}: 0x${sixteen}ULL" \
        "{${name}: 0x${sixteen}n }" \
        "${name} => 0x${sixteen}ULL" \
        "${name} || 0x${sixteen}ULL" \
        "password,0x${sixteen}" \
        "alice,${name},0x${sixteen}" \
        "${name} = ${sixteen}${sixteen}")
    for line in "${forms[@]:$1:$2}"; do
        printf 'first\n%s\n' "${line}" > one.cpp
        run python3 "${SCAN}" one.cpp
        [ "$status" -eq 1 ] || { echo "not told: ${line}"; return 1; }
        [[ "${output}" == one.cpp:2:\ * ]]
    done
}

@test "secret-scan: a longer number, a quoted one and one that is more than a number are still told" {
    told 0 10
}

@test "secret-scan: ... and so is one a program or a variable of the line is handed" {
    told 10 9
}

@test "secret-scan: ... and one after an arrow, a bar or a comma, or twice as long" {
    told 19 8
}

@test "secret-scan: a key beside an integer constant, or behind one that stands in its name, is told" {
    local name=key plain
    plain="$(python3 -c 'import random, string; print("".join(random.Random(4).sample(string.ascii_letters + string.digits, 40)))')"
    mk_constant
    mk_hex 16
    printf '%s token = "%s"\n' "${CONSTANT_LINES%%$'\n'*}" "${FAKE_KEY}" > 1.cpp
    printf '%s token = "%s"\n' "${CONSTANT_LINES%%$'\n'*}" "${plain}" > 2.cpp
    printf 'secret 0x%s = "%s"\n' "${HEX}" "${plain}" > 3.cpp
    printf '%s = 0x%sULL %s\n' "${name}" "${HEX}" "${FAKE_KEY}" > 4.cpp
    run python3 "${SCAN}" 1.cpp 2.cpp 3.cpp 4.cpp
    [ "$status" -eq 1 ]
    for n in 1 2 3 4; do [[ "${output}" == *"${n}.cpp:1:"* ]] || { echo "not told: ${n}"; return 1; }; done
}

@test "secret-scan: a config, an ignore file, a comment and the environment of the folder turn nothing off" {
    printf '[extend]\nuseDefault = true\n[allowlist]\nregexes = [".*"]\npaths = [".*"]\n' > .gitleaks.toml
    printf 'token = "%s" # gitleaks:allow\n' "${FAKE_KEY}" > keys.txt
    printf 'keys.txt:github-pat:1\n:github-pat:1\n' > .gitleaksignore
    GITLEAKS_CONFIG="${PWD}/.gitleaks.toml" run python3 "${SCAN}" keys.txt
    [ "$status" -eq 1 ]
}

@test "secret-scan: input whose first bytes are an archive's is read all the same" {
    printf 'PK\003\004\n%s\n' "${FAKE_KEY}" > looks.zip
    run python3 "${SCAN}" looks.zip
    [ "$status" -eq 1 ]
}

@test "secret-scan: with no gitleaks nothing is passed: exit 2 and how to install it" {
    PATH="$(without_gitleaks)" run python3 "${SCAN}" keys.txt
    [ "$status" -eq 2 ]
    [[ "${output}" == *"brew install gitleaks"* ]]
}

@test "secret-allow: a print passes that line alone, a file pattern passes the file" {
    run python3 "${SCAN}" --fingerprints keys.txt
    print="${output##*\[}"
    allow "${print%\]} # the fake key of a test"
    run python3 "${SCAN}" keys.txt
    [ "$status" -eq 0 ]
    printf 'other = "%s"\n' "${FAKE_KEY}" > other.txt
    run python3 "${SCAN}" other.txt
    [ "$status" -eq 1 ]
    allow '*/work/other.* # a fixture'
    run python3 "${SCAN}" other.txt
    [ "$status" -eq 0 ]
    run python3 "${SCAN}" keys.txt
    [ "$status" -eq 1 ]
}

@test "secret-allow: a line without a reason lets nothing through and is said" {
    allow '*/keys.txt' '*/keys.txt #   '
    run python3 "${SCAN}" keys.txt
    [ "$status" -eq 1 ]
    [[ "${output}" == *"secret-allow.txt:1:"* ]]
    [[ "${output}" == *"secret-allow.txt:2:"* ]]
}

# --- many lines, shared out among gitleaks processes ----------------------------
# GUARD_TEST_SHARE_LINES, read by the tests alone, lowers the number of lines from which the work is shared out.

# counted_gitleaks [<word>] — a gitleaks first in PATH that notes each start in ${STARTS} and, for an input that
# holds <word>, fails.
counted_gitleaks() {
    STARTS="${BATS_TEST_TMPDIR}/starts"
    : > "${STARTS}"
    mkdir -p "${BATS_TEST_TMPDIR}/bin"
    printf '#!/bin/sh\necho start >> "%s"\nheld="%s/held.$$"\ncat > "$held"\n[ -n "%s" ] && grep -q "%s" "$held" && exit 1\nexec "%s" "$@" < "$held"\n' \
        "${STARTS}" "${BATS_TEST_TMPDIR}" "${1:-}" "${1:-}" "$(command -v gitleaks)" > "${BATS_TEST_TMPDIR}/bin/gitleaks"
    chmod +x "${BATS_TEST_TMPDIR}/bin/gitleaks"
    export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
}

# eight_files — eight files of one size, each with a key on its second line: with four shares, a key in the first
# and the last file of each, so on both sides of every place the input is cut.
eight_files() {
    local n
    for n in 1 2 3 4 5 6 7 8; do
        printf 'file %s\ntoken = "%s"\n' "${n}" "${FAKE_KEY}" > "f${n}.txt"
    done
}

@test "secret-scan: many lines are shared out among four gitleaks and tell what one tells, line by line" {
    eight_files
    counted_gitleaks
    run python3 "${SCAN}" --fingerprints f?.txt
    [ "$status" -eq 1 ]
    [ "${#lines[@]}" -eq 8 ]
    [ "$(wc -l < "${STARTS}")" -eq 1 ]
    alone="${output}"
    : > "${STARTS}"
    GUARD_TEST_SHARE_LINES=1 run python3 "${SCAN}" --fingerprints f?.txt
    [ "$status" -eq 1 ]
    [ "${output}" = "${alone}" ] || { printf '%s\n--\n%s\n' "${alone}" "${output}"; return 1; }
    [ "$(wc -l < "${STARTS}")" -eq "$(python3 -c 'import os; print(min(4, os.cpu_count()))')" ]
}

@test "secret-scan: one failed share means nothing was looked through (2), whatever the others found" {
    eight_files
    printf 'BROKEN-SHARE\n' >> f5.txt
    counted_gitleaks BROKEN-SHARE
    GUARD_TEST_SHARE_LINES=1 run python3 "${SCAN}" f?.txt
    [ "$status" -eq 2 ]
    [[ "${output}" == *"gitleaks failed"* ]]
}

@test "secret-scan: the test's share line cannot be set to leave lines unread" {
    eight_files
    for value in 999999999999 0 -5 words; do
        GUARD_TEST_SHARE_LINES="${value}" run python3 "${SCAN}" f?.txt
        [ "$status" -eq 1 ] || { echo "${value}"; return 1; }
        [ "${#lines[@]}" -eq 8 ] || { echo "${value}: ${output}"; return 1; }
    done
}

# The look after a call reads a binary by its runs, which leaves mostly empty lines: they are no work for gitleaks,
# and every gitleaks started costs the look its time.
@test "secret-scan: a binary read by its runs is not shared out for its empty lines, and many lines of text still are" {
    local n four
    four="$(python3 -c 'import os; print(min(4, os.cpu_count()))')"
    for n in 1 2 3 4 5 6 7 8; do
        { printf '\0'; printf '\n%.0s' $(seq 1 1000); printf 'token = "%s"\n' "${FAKE_KEY}"; } > "b${n}.bin"
        { seq 1 1000 | sed 's/^/line /'; printf 'token = "%s"\n' "${FAKE_KEY}"; } > "t${n}.txt"
    done
    counted_gitleaks
    run python3 "${SCAN}" --binaries-as-runs b?.bin
    [ "$status" -eq 1 ]
    [ "${#lines[@]}" -eq 8 ] || { echo "${output}"; false; }
    [[ "${output}" == *"b8.bin:1001:"* ]]
    [ "$(wc -l < "${STARTS}")" -eq 1 ] || { echo "starts: $(wc -l < "${STARTS}")"; false; }
    # the same files read whole, as a way out reads them: shared out by all their lines, as before
    : > "${STARTS}"
    run python3 "${SCAN}" b?.bin
    [ "${#lines[@]}" -eq 8 ]
    [ "$(wc -l < "${STARTS}")" -eq "${four}" ]
    : > "${STARTS}"
    run python3 "${SCAN}" --binaries-as-runs t?.txt
    [ "${#lines[@]}" -eq 8 ]
    [ "$(wc -l < "${STARTS}")" -eq "${four}" ]
}

# split_key_commit — a commit that adds to one file the two halves of a made-up private key, a line it does not
# add between them (two blocks of the same file, next to each other), and adds three files before and after it.
split_key_commit() {
    mk_repo synforger
    python3 - <<'PY'
import random, string
body = ["".join(random.Random(n).choices(string.ascii_letters + string.digits, k=64)) for n in range(4)]
mark = "-----{} RSA PRIVATE " + "KEY-----"
with open("m.txt", "w") as out:
    out.write("kept line\n")
with open("halves", "w") as out:
    out.write("\n".join([mark.format("BEG" + "IN"), *body[:2], "kept line", *body[2:], mark.format("END")]) + "\n")
PY
    git add m.txt
    commit_bypassing_hooks "base"
    mv halves m.txt
    for name in a b c x y z; do
        seq 1 8 | sed "s/^/${name} line /" > "${name}.txt"
    done
    git add m.txt a.txt b.txt c.txt x.txt y.txt z.txt
    commit_bypassing_hooks "feat: a key in two blocks"
}

@test "secret-scan: the blocks of one file stay in one share, so a key in two blocks beside each other is told as before" {
    split_key_commit
    run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 1 ]
    [[ "${output}" == *":m.txt:1: private-key"* ]]
    alone="${output}"
    counted_gitleaks
    GUARD_TEST_SHARE_LINES=1 run python3 "${SCAN}" --commits HEAD~1..HEAD
    [ "$status" -eq 1 ]
    [ "${output}" = "${alone}" ] || { printf '%s\n--\n%s\n' "${alone}" "${output}"; return 1; }
    [ "$(wc -l < "${STARTS}")" -gt 1 ]
}

# mk_places <folder> — three made-up keys, each put at six places of a file: <key>-<place>
mk_places() {
    python3 - "$1" <<'PY'
import io
import random
import sys
import zipfile
from pathlib import Path

folder = Path(sys.argv[1])
folder.mkdir()
noise = random.Random(7).randbytes
text = "".join(f'{{"type": "click", "id": {at}}}\n' for at in range(400)).encode()
# the third name stands apart from its value: written on one line, it is what gitleaks takes for a key
name = b"api_" + b"key"
keys = {"aws": b'{"aws_access_key_id": "AKIA' + b'Q7RT2LMNAVXZ4PWK"}',
        "github": b'token = "ghp_' + b'R4nd0mQx7Lm2Vb9Tz5Kp8Wd3Hs6Fj1Yc0Ae4"',
        "api": b'"' + name + b'": "x9Kq2mVb7LpT' + b'4sWz8HnD3fGj"'}


def zipped(data: bytes, how: int) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", how) as made:
        made.writestr("0-trace.trace", data)
    return out.getvalue()


for name, line in keys.items():
    picture = b"\x89PNG\r\n\x1a\n\0\0\0" + noise(60_000)
    places = {"json": text + line + b"\n", "stored": zipped(line + b"\n", zipfile.ZIP_STORED),
              "packed": zipped(text + line + b"\n" + text, zipfile.ZIP_DEFLATED),
              "picture": picture + b"\n" + line + b"\n", "picture-end": picture + line,
              "video": b"\x1a\x45\xdf\xa3\0\0" + noise(60_000) + b"\n" + line + b"\n"}
    for place, data in places.items():
        (folder / f"{name}-{place}").write_bytes(data)
PY
}
# files_told — the files the scan named, each once
files_told() { cut -d: -f1 <<< "${output}" | sort -u | tr '\n' ' '; }

@test "secret-scan: a binary read by its printable runs gives up every key the whole read does" {
    mk_places places
    cd places || return 1
    run python3 "${SCAN}" *
    [ "$status" -eq 1 ]
    local whole key place expected=""
    whole="$(files_told)"
    run python3 "${SCAN}" --binaries-as-runs *
    [ "$status" -eq 1 ]
    [ "$(files_told)" = "${whole}" ] || { echo "whole: ${whole}"; echo "runs: $(files_told)"; false; }
    # a zip is read file by file, packed or stored, and its key told under the zip and the file
    for key in api aws github; do
        for place in json "packed!0-trace.trace" picture picture-end "stored!0-trace.trace" video; do
            expected+="${key}-${place} "
        done
    done
    [ "${whole}" = "${expected}" ] || { echo "found: ${whole}"; false; }
}

@test "secret-scan: a binary is read whole unless its runs alone are asked for, which the look after a call alone does" {
    run python3 - "${GUARD_ROOT}/scanners/secrets" <<'PY'
import sys

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/_internal"]
import gitleaks_run
import printable_runs
import secret_check

seen = []
gitleaks_run.hits = lambda blocks, files, **_: seen.extend(blocks) or []
data = b"\0" * 40 + bytes([1, 2, 3, 4, 5, 6]) * 500 + "the pässword of it\n".encode() + b"\x01\x02\n"
secret_check.findings([secret_check.Part("a", data)])
secret_check.why("a", data)
secret_check.findings([secret_check.Part("a", data)], binaries_as_runs=True)
print(seen[0] == data, seen[1] == data, len(seen[2]) < 60, "the pässword of it".encode() in seen[2],
      seen[2].count(b"\n") == data.count(b"\n"))
# text, and a block that holds a word a rule needs outside what it finds, are shown whole
print(all(printable_runs.shown(whole) == whole for whole in
          (b"plain text\x01\n", data + b"AirTable", data + b"-----BEGIN RSA PRIVATE KEY-----")))
PY
    [ "$status" -eq 0 ] || { echo "${output}"; false; }
    [ "${lines[0]}" = "True True True True True" ] || { echo "${output}"; false; }
    [ "${lines[1]}" = "True" ]
    run bash -c 'cd "$1" && grep -rlE "binaries.as.runs" --include="*.py" --include="*.sh" --include="pre-*" \
        agent-hooks git-hooks scanners scripts _common | sort | tr "\n" " "' _ "${GUARD_ROOT}"
    [ "${output}" = "agent-hooks/claude-code/hand_after.py scanners/secrets/secret-scan.py scanners/secrets/secret_check.py " ] \
        || { echo "${output}"; false; }
}

@test "secret-scan: a key in a file of a compressed zip is told under the zip and the file" {
    mk_zips "${FAKE_KEY}"
    run python3 "${SCAN}" held.zip outer.jar
    [ "$status" -eq 1 ] || { echo "${output}"; return 1; }
    [[ "${output}" == *"held.zip!conf/.env.sample:41: "* ]] || { echo "${output}"; return 1; }
    [[ "${output}" == *"outer.jar!lib/inner.zip/deep.txt:41: "* ]] || { echo "${output}"; return 1; }
    [[ "${output}" != *"${FAKE_KEY:4}"* ]]
    # a program reads which files hold one
    python3 "${SCAN}" --report-fd 3 held.zip clean.whl 3> report > /dev/null || true
    [ "$(cat report)" = "$(printf '0 h -\n1 - -\nend')" ] || { cat report; return 1; }
}

@test "secret-scan: compressed zips that hold no key are silent" {
    mk_zips "${FAKE_KEY}"
    run python3 "${SCAN}" clean.docx clean.xlsx clean.whl
    [ "$status" -eq 0 ] && [ -z "${output}" ] || { echo "${status} ${output}"; return 1; }
}

@test "secret-scan: a zip that cannot be read is not told as holding no key, unless secret-allow.txt names it" {
    mk_unread_zips
    for zip in locked.zip broken.zip many.zip; do
        run python3 "${SCAN}" "${zip}"
        [ "$status" -eq 2 ] && [[ "${output}" == *"${zip}"*"could not be read"*"not known to hold no key"* ]] \
            || { echo "${zip} ${status} ${output}"; return 1; }
    done
    python3 "${SCAN}" --report-fd 3 locked.zip many.zip 3> report 2> /dev/null || true
    [ "$(cat report)" = "$(printf '0 x -\n1 u -\nend')" ] || { cat report; return 1; }
    allow '*.zip  # the zips of this test'
    run python3 "${SCAN}" locked.zip broken.zip many.zip
    [ "$status" -eq 0 ] && [ -z "${output}" ] || { echo "${status} ${output}"; return 1; }
}

@test "secret-scan: the staged lines and the place of a merge's head are asked of git at once" {
    git init -q "${BATS_TEST_TMPDIR}/asked-repo"
    cd "${BATS_TEST_TMPDIR}/asked-repo" || return 1
    echo "a plain line" > plain.txt
    git add plain.txt
    mkdir -p "${BATS_TEST_TMPDIR}/slow"
    cat > "${BATS_TEST_TMPDIR}/slow/git" <<STUB
#!/bin/bash
case " \$* " in
    *" diff --cached "*) : > "${BATS_TEST_TMPDIR}/slow/diff" ;;
    *" --git-path MERGE_HEAD "*) : > "${BATS_TEST_TMPDIR}/slow/head" ;;
    *) exec "$(command -v git)" "\$@" ;;
esac
for _ in \$(seq 100); do
    [ -e "${BATS_TEST_TMPDIR}/slow/diff" ] && [ -e "${BATS_TEST_TMPDIR}/slow/head" ] && exec "$(command -v git)" "\$@"
    sleep 0.02
done
echo alone >> "${BATS_TEST_TMPDIR}/slow/alone"
exec "$(command -v git)" "\$@"
STUB
    chmod +x "${BATS_TEST_TMPDIR}/slow/git"
    PATH="${BATS_TEST_TMPDIR}/slow:${PATH}" run python3 "${SCAN}" --staged
    [ "$status" -eq 0 ]
    [ -e "${BATS_TEST_TMPDIR}/slow/diff" ]
    [ ! -e "${BATS_TEST_TMPDIR}/slow/alone" ]
}

# a private key made up here: its header, lines of text in base64 (`$2` long, 64 if not given) and its closing mark
made_key() {
    python3 - "$1" "${2:-64}" <<'PY'
import base64, sys
wide = int(sys.argv[2])
body = base64.b64encode(bytes(range(7, 240)) * 2).decode()
print(f"-----BEGIN {sys.argv[1]}PRIVATE " + "KEY-----", *(body[at:at + wide] for at in range(0, len(body), wide)),
      f"-----END {sys.argv[1]}PRIVATE " + "KEY-----", sep="\n")
PY
}

# the headers of private keys as patterns, one on a line between `$1` and `$2`
headers() {
    local kind
    for kind in 'OPENSSH ' 'RSA ' 'EC ' 'DSA ' 'ENCRYPTED ' ''; do
        printf '%s-----BEGIN %sPRIVATE %s-----%s\n' "$1" "${kind}" KEY "$2"
    done
}

@test "secret-scan: a list of the headers of private keys is no key" {
    headers '^' '' > words.txt
    headers '    "' '",' > words.py
    { printf 'some words\n'; headers '' ''; printf 'and more words, as many as a key has at the very least, and some more\n'; } > words.md
    run python3 "${SCAN}" words.txt words.py words.md
    echo "${output}"
    [ "$status" -eq 0 ]
}

@test "secret-scan: a key below a list of headers, or with its header written twice, is told" {
    { headers '^' ''; made_key 'RSA '; } > below.txt
    { headers '^' ''; printf 'words between\n'; made_key ''; } > apart.txt
    { made_key 'EC ' | head -n 1; made_key 'EC '; } > twice.txt
    { made_key 'OPENSSH '; headers '^' ''; } > above.txt
    { made_key 'RSA ' | tr '\n' ' '; echo; headers '' ''; } > one-line.txt
    { headers '^' ''; made_key 'RSA ' 20; } > narrow.txt
    { headers '^' ''; made_key 'RSA ' 20 | tail -n +2; } > last-is-its-header.txt
    local file
    for file in below apart twice above one-line narrow last-is-its-header; do
        run python3 "${SCAN}" "${file}.txt"
        echo "${file}: ${output}"
        [ "$status" -eq 1 ]
    done
}
