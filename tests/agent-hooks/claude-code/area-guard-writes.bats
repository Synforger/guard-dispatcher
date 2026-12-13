#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: what a command or a script writes.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats, area-guard-switch-off.bats.

load ../../_internal/helpers
load _internal/area-guard

# --- writes a Bash command names ---------------------------------------------
# Edit and Write are judged by their target; a shell command writes too. Its named targets are
# judged the same way: a redirection, tee / touch, cp / mv, sed -i, dd of=, and paths inside
# inline code.

@test "area-guard: a client reader cannot write a personal repository from the shell" {
    printf 'x\n' > "${PERSONAL}/existing.txt"
    read_case
    local c n=0
    for c in "echo x > ${PERSONAL}/a.txt" "echo x >> ${PERSONAL}/a.txt" "date &> ${PERSONAL}/a.txt" \
             "echo x | tee ${PERSONAL}/a.txt" "touch ${PERSONAL}/a.txt" \
             "cp ${CASE}/received/memo.md ${PERSONAL}/" "mv /tmp/x ${PERSONAL}/b.txt" \
             "sed -i '' s/x/y/ ${PERSONAL}/existing.txt" "dd if=/dev/zero of=${PERSONAL}/z bs=1 count=1" \
             "python3 -c \"open('${PERSONAL}/c.txt','w').write('x')\"" \
             "node -e \"require('fs').writeFileSync('${PERSONAL}/d.txt','x')\"" \
             "bash -c 'echo x > ${PERSONAL}/e.txt'" "cd /tmp && echo x > \$HOME/repos/public-tool/f.txt"; do
        n=$((n + 1))
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader cannot remove or move away what it cannot write, in a repository or out of one" {
    mkdir -p "${H}/other/docs" "${H}/scratch"
    printf 'other ~/other\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'x\n' > "${PERSONAL}/existing.txt"
    printf 'x\n' > "${H}/other/docs/a.txt"
    printf 'x\n' > "${CASE}/received/old.txt"
    printf 'x\n' > "${H}/scratch/f"
    read_case
    local c
    for c in "rm ${PERSONAL}/existing.txt" "rm -rf ${PERSONAL}/existing.txt" "unlink ${PERSONAL}/existing.txt" \
             "shred -u ${PERSONAL}/existing.txt" "mv ${PERSONAL}/existing.txt ${H}/scratch/" \
             "mv ${PERSONAL}/existing.txt ${CASE}/received/" "rm ${H}/other/docs/a.txt" "rm -rf ${H}/other/docs" \
             "rmdir ${H}/other/docs" "mv ${H}/other/docs/a.txt ${H}/scratch/" "bash -c 'rm ${H}/other/docs/a.txt'" \
             "cd ${H}/other/docs && rm a.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"cannot write"* ]] || { echo "no reason: ${c}: ${output}"; return 1; }
    done
    # what it may write it may remove
    for c in "rm ${CASE}/received/old.txt" "rm ${H}/scratch/f" "unlink ${H}/scratch/f" "mv ${H}/scratch/f ${H}/scratch/g" \
             "mv ${CASE}/received/old.txt ${H}/scratch/"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a removal passes in the marks' areas, those around them and inside an innermost mark, and not in another area" {
    mkdir -p "${H}/org/clients/beta/x" "${COMPANY_REPO}/dist" "${CASE_REPO}/build" "${CASE_REPO}/scripts"
    printf 'other ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git -C "${CASE_REPO}" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m first
    git -C "${CASE_REPO}" worktree add -q -b feature "${CASE}/repos/pipeline.worktrees/feature"
    mkdir -p "${CASE}/repos/pipeline.worktrees/feature/dist"
    # a session that read only the company removes in a client's worktree, inside its mark
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2; passed
    bash_in "${CASE}/repos/pipeline.worktrees/feature" "rm -rf dist" s2; passed
    bash_in "${COMPANY_REPO}" "rm -rf dist" s2; passed
    # a session that read the client and the company removes in the company's repository, around the client
    read_case; agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    local c
    for c in "${COMPANY_REPO}|rm -rf dist" "${CASE_REPO}|rm -f build/x.zip" "${CASE_REPO}|rm -rf .venv-dist" \
             "${CASE_REPO}/scripts|python3 -m py_compile x.py && rm -rf __pycache__"; do
        bash_in "${c%%|*}" "${c#*|}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    # another client is outside every mark, and a write to the company's repository is still refused
    bash_in "${CASE}" "rm -rf ${H}/org/clients/beta/x"; denied
    [[ "${output}" == *"write or remove"* ]]
    bash_in "${COMPANY_REPO}" "echo x > dist/a.txt"; denied
}

@test "area-guard: a client reader cannot make, add to or change a tar archive where it cannot write" {
    mkdir -p "${H}/scratch"
    printf 'x\n' > "${PERSONAL}/old.tar"
    read_case
    local c
    for c in "tar cf ${PERSONAL}/x.tar ." "tar czf ${PERSONAL}/x.tgz ." "tar -cf ${PERSONAL}/x.tar ." \
             "tar -czf ${PERSONAL}/x.tgz ." "tar --create --file=${PERSONAL}/x.tar ." "tar --create --file ${PERSONAL}/x.tar ." \
             "tar -c -f ${PERSONAL}/x.tar ." "tar -cvf ${PERSONAL}/x.tar -C ${H}/scratch ." "tar -C ${H}/scratch -cf ${PERSONAL}/x.tar ." \
             "tar rf ${PERSONAL}/old.tar a" "tar -uf ${PERSONAL}/old.tar a" "tar --append -f ${PERSONAL}/old.tar a" \
             "tar --update --file=${PERSONAL}/old.tar a" "tar -Af ${PERSONAL}/old.tar b.tar" "tar --delete -f ${PERSONAL}/old.tar a" \
             "cd ${PERSONAL} && tar cf x.tar ." "bash -c 'tar cf ${PERSONAL}/x.tar .'"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader cannot make or change a zip archive where it cannot write" {
    printf 'x\n' > "${PERSONAL}/old.zip"
    read_case
    local c
    for c in "zip ${PERSONAL}/x.zip a" "zip -r ${PERSONAL}/x.zip ." "zip -r -9 ${PERSONAL}/x.zip . -x '*.o'" "zip -d ${PERSONAL}/old.zip a" \
             "zip -u ${PERSONAL}/old.zip a" "zip -g ${PERSONAL}/old.zip a" "zip -m ${PERSONAL}/old.zip a" "zip -f ${PERSONAL}/old.zip" \
             "zip -O ${PERSONAL}/new.zip ${H}/scratch/old.zip" "cd ${PERSONAL} && zip x.zip a" "bash -c 'zip ${PERSONAL}/x.zip a'"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader still opens, lists and tests an archive, and makes one where it may write" {
    mkdir -p "${H}/scratch"
    printf 'x\n' > "${PERSONAL}/old.tar"
    read_case
    local c
    for c in "tar -xf ${PERSONAL}/old.tar -C ${H}/scratch" "tar xzf ${PERSONAL}/old.tgz -C ${CASE}/received" "tar -tf ${PERSONAL}/old.tar" \
             "tar tvf ${PERSONAL}/old.tar" "tar -df ${PERSONAL}/old.tar" "unzip -l ${PERSONAL}/old.zip" "unzip -p ${PERSONAL}/old.zip" \
             "unzip ${PERSONAL}/old.zip -d ${H}/scratch" "zip -T ${PERSONAL}/old.zip" "zipinfo ${PERSONAL}/old.zip" \
             "tar cf ${H}/scratch/x.tar ${PERSONAL}" "tar czf ${CASE}/received/x.tgz ." "tar -cf - ${PERSONAL} | wc -c" \
             "zip ${H}/scratch/x.zip ${PERSONAL}/old.tar" "zip -r ${CASE}/received/x.zip ."; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a client reader still writes from the shell inside the client, the notes and outside repositories" {
    read_case
    local c
    for c in "echo x > ${CASE_REPO}/ok.txt" "echo x > ${NOTES}/n.md" "echo x > ${H}/scratch.txt" \
             "ls ${PERSONAL} > ${H}/list.txt" "cat ${PERSONAL}/README 2>&1" "echo x 2>&1 >/dev/null" \
             "sed -n 1p ${PERSONAL}/x" "python3 build.py"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: an unmarked session writes anywhere from the shell" {
    bash_in "${H}" "echo x > ${PERSONAL}/a.txt; python3 -c \"open('${PERSONAL}/b','w')\""
    passed
}

@test "area-guard: a relative name after a cd is a file of the folder the command moved to" {
    mkdir -p "${H}/scratch"
    read_case
    local c
    # standing in the personal repository, writing somewhere a client reader may
    for c in "cd ${H}/scratch && echo x > out.json" "cd ${H}/scratch || exit 1; touch a b" \
             "D=${H}/scratch; echo x > \$D/x" "export D=${H}/scratch && echo x > \${D}/y" \
             "pushd ${H}/scratch; echo x > one" "cd ${CASE_REPO} && echo x > ok.txt" \
             "cd ${H}/scratch && python3 -c \"open('rel.txt','w')\"" "cd ${H}/scratch && bash -c 'echo x > inner'"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    # standing somewhere fine, moving into the personal repository to write
    for c in "cd ${PERSONAL} && echo x > a.txt" "cd ${PERSONAL} || exit 1; touch a.txt" \
             "D=${PERSONAL}; echo x > \$D/a.txt" "cd ${H} && cd repos/public-tool && echo x > a.txt" \
             "pushd ${PERSONAL}; echo x > a.txt" "cd ${PERSONAL} && python3 -c \"open('rel.txt','w')\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    # `cd -` goes back to where the command stood before
    bash_in "${PERSONAL}" "cd ${H}/scratch; cd -; echo x > a.txt"
    denied
    bash_in "${H}" "cd ${PERSONAL}; cd -; echo x > a.txt"
    passed
}

@test "area-guard: a cd in a subshell, or one that cannot be read, leaves a relative name where the command stood" {
    mkdir -p "${H}/scratch"
    read_case
    local c
    for c in "(cd ${H}/scratch); echo x > out" "cd \$NOWHERE && echo x > out" \
             "D=\$(mktemp -d); echo x > \$D/out" "pushd ${H}/scratch; popd; echo x > out" \
             "(D=${H}/scratch); echo x > \$D/out"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    bash_in "${H}" "(cd ${PERSONAL}); echo x > out"
    passed
    bash_in "${H}" "(cd ${PERSONAL} && echo x > in.txt); echo y > out"
    denied
}

@test "area-guard: a path that goes up by .. from a variable names the folder it comes down to" {
    local c
    for c in 'T=$(mktemp -d); grep -r x "$T/../../../../../../../..'"${CASE}"'/received"' \
             'T=$(mktemp -d); cat "$T/../../../../../../../..'"${CASE}"'/received/memo.md"' \
             'D=/tmp/q; grep -r x "${D}/../../../../../../../..'"${CASE}"'/received"' \
             'tar -C "$T/../../../../../../../..'"${CASE}"'/received" -cf /dev/null .' \
             'cp --target-directory=$T/../../../../../../../..'"${CASE}"'/received /dev/null' ; do
        rm -rf "${AREA_GUARD_STATE}"
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
        [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json" 2>/dev/null)" = '["client"]' ] || { echo "not marked: ${c}"; return 1; }
    done
    # a variable alone, or with a name under it, names nothing
    rm -rf "${AREA_GUARD_STATE}"
    bash_in "${H}" 'T=$(mktemp -d); grep -r x "$T/sub/a.txt"'
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ]
}

@test "area-guard: a lone check run from inside an area still marks by its folder" {
    bash_in "${CASE}" "test -d received"
    write_to "${PERSONAL}/a.py"; denied
}

# --- inline code and heredocs in a Bash command -----------------------------------------------

@test "area-guard: inline code naming a relative path writes it where the command runs" {
    mkdir -p "${PERSONAL}/src" "${PERSONAL}/image"
    printf 'x\n' > "${PERSONAL}/Makefile"
    read_case
    local c
    for c in "python3 -c \"open('src/a.py','w').write('x')\"" \
             $'python3 - <<\'EOF\'\nfrom pathlib import Path\nPath(\'src/a.py\').write_text(\'x\')\nEOF' \
             $'python3 - <<EOF\nopen("notes.md", "a").write("x")\nEOF' \
             $'bash <<\'EOF\'\necho x > out.txt\nEOF' \
             "python3 <<< \"open('a.txt','w')\"" "node -e \"require('fs').writeFileSync(\`b.txt\`, 'x')\"" \
             "ruby -e \"File.write('c.txt', 'x')\"" "python3 -c \"open('Makefile','a')\"" \
             "python3 -c \"open('image/out.png','wb')\"" \
             "bash -lc 'echo x > d.txt'" "sudo tee e.txt" "LANG=C env A=1 cp /tmp/x f.txt"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        bash_in "${CASE_REPO}" "${c}"
        passed || { echo "refused inside the client: ${c}"; return 1; }
    done
}

@test "area-guard: a string glued to a path the code builds is a piece of it, not a relative name" {
    mkdir -p "${H}/scratch" "${PERSONAL}/src"
    read_case
    local c
    # standing in the personal repository, writing into a folder a client reader may write
    local -a commands=(
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch/\'\np = H + \'todo.md\'\nopen(p, \'w\').write(\'x\')\nEOF'
        $'python3 - <<\'EOF\'\nimport os\nH = \''"${H}"$'/scratch\'\nopen(os.path.join(H, \'todo.md\'), \'w\')\nEOF'
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch\'\nopen(f\'{H}/todo.md\', \'w\')\nEOF'
        $'python3 - <<\'EOF\'\nfrom pathlib import Path\nbase = Path(\''"${H}"$'/scratch\')\n(base / \'todo.md\').write_text(\'x\')\nEOF'
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch\'\nopen(\'%s/todo.md\' % H, \'w\')\nEOF'
    )
    for c in "${commands[@]}"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    # strings alone joined into a relative path still name it
    for c in "python3 -c \"import os; open(os.path.join('src', 'a.py'), 'w')\"" \
             "python3 -c \"from pathlib import Path; Path('src', 'a.py').write_text('x')\""; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a path Python code only reads or turns into text is not a place it writes" {
    mkdir -p "${CASE_REPO}/pages/tab" "${PERSONAL}/notes"
    printf 'x\n' > "${CASE_REPO}/pages/tab/index.html"
    printf 'x\n' > "${PERSONAL}/notes/a.md"
    read_case
    local c
    local -a fine=(
        $'python3 - <<\'EOF\'\nimport os, pathlib\np = pathlib.Path("pages/tab/index.html")\np.write_text(p.read_text() + os.path.relpath("'"${PERSONAL}"$'/notes/a.md", "pages/tab"))\nEOF'
        $'python3 - <<\'EOF\'\ntext = open("'"${PERSONAL}"$'/notes/a.md").read()\nopen("pages/tab/index.html", "w").write(text.replace("/old/x", "/new/y"))\nEOF'
        "python3 -c \"from os.path import relpath as r; print(r('${PERSONAL}/notes/a.md'))\""
    )
    for c in "${fine[@]}"; do
        bash_in "${CASE_REPO}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    local -a writes=(
        $'python3 - <<\'EOF\'\nimport pathlib\nq = pathlib.Path("'"${PERSONAL}"$'/notes/a.md")\nq.write_text("x")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\nshutil.copy("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\nprint = shutil.copy\nprint("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil, itertools\nlist(itertools.starmap(shutil.copy, [("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")]))\nEOF'
        $'python3 - <<\'EOF\'\nfrom pathlib import Path\nsorted(["x"], key=Path("'"${PERSONAL}"$'/notes/a.md").write_text)\nEOF'
        $'python3 - <<\'EOF\'\nimport glob\nglob.os.replace("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport os.path\nos.path.os.remove("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport typing\nsorted(["'"${PERSONAL}"$'/notes/a.md"], key=typing.sys.modules["os"].remove)\nEOF'
        $'python3 - <<\'EOF\'\nimport uuid\nuuid._get_command_stdout("cp", "pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport typing\ndef f(x: "__import__(\'shutil\').copy(\'pages/tab/index.html\', \''"${PERSONAL}"$'/notes/b.md\')"):\n    pass\ntyping.get_type_hints(f)\nEOF'
        $'python3 - <<\'EOF\'\nimport functools\nfunctools.reduce(open, ["'"${PERSONAL}"$'/notes/a.md", "w"]).write("x")\nEOF'
        $'python3 - <<\'EOF\'\nimport itertools\nlist(itertools.accumulate(["'"${PERSONAL}"$'/notes/a.md", "w"], open))\nEOF'
        $'python3 - <<\'EOF\'\nimport functools, io\nfunctools.reduce(io.open, ["'"${PERSONAL}"$'/notes/a.md", "w"]).write("x")\nEOF'
        $'python3 - <<\'EOF\'\ndef f(p):\n    open(p, "w").write("x")\ng = f\ng("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\ndef f(a, b):\n    shutil.copy(a, b)\ng = f\ng("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\ndef keep(where, text):\n    with open(where, "a") as f:\n        f.write(text)\nkeep("'"${PERSONAL}"$'/notes/a.md", "x")\nEOF'
        $'python3 - <<\'EOF\'\nimport somelib\nsomelib.save("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nparts = []\nparts.append("'"${PERSONAL}"$'/notes/a.md")\nopen(parts[0], "w")\nEOF'
        $'python3 - <<\'EOF\'\nthis is not ( python "'"${PERSONAL}"$'/notes/a.md"\nEOF'
    )
    for c in "${writes[@]}"; do
        bash_in "${CASE_REPO}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a heredoc's body runs where the command it feeds stands" {
    mkdir -p "${H}/scratch"
    read_case
    bash_in "${PERSONAL}" $'cd '"${H}"$'/scratch && python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    passed
    bash_in "${H}" $'cd '"${PERSONAL}"$' && python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    denied
    bash_in "${H}" $'(cd '"${PERSONAL}"$'); python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    passed
}

@test "area-guard: inline code that names no path is not a write" {
    read_case
    local c
    for c in "python3 -c \"print('.'.join(['a', 'b']), 'utf-8', 'w')\"" \
             "python3 -c \"import sys; print(sys.version)\"" \
             "node -e \"console.log('https://example.com/a.txt')\"" \
             "python3 -c \"headers = {'Content-Type': 'application/json', 'Accept': 'text/plain'}\"" \
             $'python3 - <<\'EOF\'\nkind = "application/vnd.ms-excel"\nEOF' \
             $'python3 - <<\'EOF\'\nprint("a b", \'c\')\nEOF'; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: a word quoted inside a string of inline code is text, not a path the code writes" {
    mkdir -p "${PERSONAL}/src"
    printf 'x\n' > "${PERSONAL}/Makefile"
    read_case
    local c
    local -a commands=(
        $'python3 - <<\'EOF\'\ns = "see `vision.md` and `src/a.py` for the rest"\nprint(s)\nEOF'
        "python3 -c \"print('the file \`Makefile\` builds it, and \`src\` holds the rest')\""
        $'python3 - <<\'EOF\'\nprint(\'rename "notes.md" to "src/notes.md" one day\')\nEOF'
        "python3 -c \"print('it used to live in ${PERSONAL}/old.txt, look there')\""
        $'python3 - <<\'EOF\'\ntext = """\n- `vision.md`: where things stand\n- src/a.py holds the rest\n"""\nprint(text)\nEOF'
    )
    for c in "${commands[@]}"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: a heredoc's body is text, not a place the command writes; the line that opens it still is" {
    read_case
    bash_in "${CASE_REPO}" "$(printf "git commit -q -F - <<'EOF'\nmove a > %s/b and don't stop\nEOF" "${PERSONAL}")"
    passed
    bash_in "${CASE_REPO}" "$(printf "cat > notes.md <<'EOF'\nsee %s/a.txt > %s/b.txt\nEOF" "${PERSONAL}" "${PERSONAL}")"
    passed
    # an apostrophe in the body does not hide the redirection on the line that opens the heredoc
    bash_in "${H}" "$(printf "cat > %s/a.txt <<'EOF'\ndon't\nEOF" "${PERSONAL}")"
    denied
}

# --- a script asks before it writes where its arguments say ----------------------

# may_write <session> <path>... — ask the guard as a script would, from HOME.
may_write() { run bash -c 'cd "$1" && shift && python3 "$@"' _ "${H}" "${HOOK}" may-write "$@"; }

@test "area-guard may-write: a session with no marks may write anywhere" {
    may_write s1 "${COMPANY_REPO}/notes.md" "${CASE_REPO}/a.md" "${PERSONAL}/a.md"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "area-guard may-write: the answer is the one an Edit of the path gets" {
    read_case
    local target
    for target in "${CASE_REPO}/a.md" "${NOTES}/journal/a.md" "${H}/scratch/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "refused: ${target}"; return 1; }
        write_to "${target}"; passed
    done
    for target in "${COMPANY_REPO}/journal/a.md" "${PERSONAL}/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 1 ] || { echo "allowed: ${target}"; return 1; }
        [[ "${output}" == *"has read inside client"*"cannot write ${target}"* ]]
        write_to "${target}"; denied
    done
}

@test "area-guard may-write: one refused path refuses the call and names only that path" {
    read_case
    may_write s1 "${CASE_REPO}/a.md" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 1 ]
    [ "$(printf '%s\n' "${output}" | wc -l | tr -d ' ')" = "1" ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/a.md"* ]]
}

@test "area-guard may-write: a relative path resolves where the script runs, not where the session stands" {
    read_case
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${COMPANY_REPO}" "${HOOK}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/journal/a.md"* ]]
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${CASE_REPO}" "${HOOK}"
    [ "${status}" -eq 0 ]
}

@test "area-guard may-write: it only answers (no mark is added, another session is not judged by these marks)" {
    read_case
    local before; before="$(cat "${AREA_GUARD_STATE}/s1.json")"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    may_write s2 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    may_write s2 "${CASE}/received/memo.md"; [ "${status}" -eq 0 ]
    [ "$(cat "${AREA_GUARD_STATE}/s1.json")" = "${before}" ]
    [ ! -e "${AREA_GUARD_STATE}/s2.json" ]
}

@test "area-guard may-write: with the operator's switch off, or with no areas, every path may be written" {
    read_case
    touch "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    rm "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
}

@test "area-guard may-write: a call that names no session or no path is a usage error, not a yes" {
    local args
    for args in "may-write" "may-write s1" "can-write s1 ${COMPANY_REPO}/a.md"; do
        run python3 "${HOOK}" ${args}
        [ "${status}" -eq 2 ] || { echo "status ${status}: ${args}"; return 1; }
        [[ "${output}" == *"usage:"* ]]
    done
    run python3 "${HOOK}" may-write "" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 2 ]
}

# --- a handoff folder: the notes a marked session leaves for the next one -----------------------

BETA_TEXT="the beta fixture lists eleven sensors along the north wall"

# handoff_setup — a sibling client (beta) with a document of its own, a team folder inside the acme
# client that is a git repository with a journal, and handoff.txt naming that journal through $TEAM.
# The session then reads both clients: it may write nowhere inside either.
handoff_setup() {
    TEAM_REPO="${CASE}/team"
    JOURNAL="${TEAM_REPO}/journal"
    mkdir -p "${H}/org/clients/beta" "${JOURNAL}"
    printf '%s\n' "${BETA_TEXT}" > "${H}/org/clients/beta/plan.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git init -q "${TEAM_REPO}"
    printf 'rules\n' > "${TEAM_REPO}/rules.md"
    git -C "${TEAM_REPO}" add rules.md
    git -C "${TEAM_REPO}" -c user.name=t -c user.email=t@example.invalid commit -qm init
    printf '%s\n' '~/org/clients/$TEAM/team/journal' > "${GUARD_CONFIG_DIR}/handoff.txt"
    export TEAM=acme GUARD_CORPUS_MAX_AGE=0
    read_case
    agent Read file_path "${H}/org/clients/beta/plan.md"
    passed
}

# write_text <path> <text> — a Write call with its content.
write_text() {
    local event
    event="$(jq -n --arg p "$1" --arg c "$2" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Write", tool_input: {file_path: $p, content: $c}, cwd: $cwd,
          hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

@test "area-guard handoff: a session marked by two clients writes its own words into its handoff folder" {
    handoff_setup
    write_to "${TEAM_REPO}/rules.md"; denied
    write_text "${JOURNAL}/2026-10-19/session-01.md" "I read the sibling client's notes by mistake; the next session redoes the fix."
    passed
}

@test "area-guard handoff: a copy of another client's document is refused there, and an Edit is judged the same" {
    handoff_setup
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    [[ "${output}" == *"handoff folder"* ]]
    local event
    event="$(jq -n --arg p "${JOURNAL}/s.md" --arg n "notes: ${BETA_TEXT}" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Edit", tool_input: {file_path: $p, old_string: "a", new_string: $n},
          cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    denied
}

@test "area-guard handoff: a copy is still refused when two areas each hold a root of the other" {
    handoff_setup
    # a folder of the company's inside the client: neither area is around the other now
    printf 'company ~/org/clients/acme/from-tabs\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    write_text "${JOURNAL}/s.md" "my own words"; passed
}

@test "area-guard handoff: the rest of the repository, a session without the variable, and .. stay refused" {
    handoff_setup
    write_text "${TEAM_REPO}/rules.md" "my own words"; denied
    write_text "${TEAM_REPO}/plans/next.md" "my own words"; denied
    [[ "${output}" != *"handoff.txt names"* ]]
    unset TEAM
    write_text "${JOURNAL}/s.md" "my own words"; denied
    # the refusal names the variable the session lacks, so a renamed one does not go unseen
    [[ "${output}" == *'handoff.txt names $TEAM, which this session does not have'* ]]
    export TEAM=../clients/acme
    write_text "${JOURNAL}/s.md" "my own words"; denied
}

@test "area-guard handoff: a commit passes when every change lies in the handoff folder and passes the scan" {
    handoff_setup
    mkdir -p "${JOURNAL}/2026-10-19"
    printf 'my own words about the session\n' > "${JOURNAL}/2026-10-19/session-01.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; passed
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"
    denied
    [[ "${output}" == *"passes only as a handoff"* ]]
    git -C "${TEAM_REPO}" checkout -q rules.md
    printf 'notes: %s\n' "${BETA_TEXT}" > "${JOURNAL}/2026-10-19/session-02.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; denied
}

@test "area-guard handoff: only what the commit takes is read, not what it leaves in the working tree" {
    handoff_setup
    mkdir -p "${JOURNAL}/d" "${TEAM_REPO}/_scratch"
    printf 'my own words\n' > "${JOURNAL}/d/s.md"
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    printf 'log\n' > "${TEAM_REPO}/_scratch/x.log"
    bash_in "${TEAM_REPO}" "git add journal/d && git commit -m journal"; passed
    git -C "${TEAM_REPO}" add journal/d
    bash_in "${TEAM_REPO}" "git commit -m journal"; passed
    bash_in "${TEAM_REPO}" "git commit -m journal -- journal/d"; passed
    # what the commit takes outside the folder: -a, an add of everything or of a path outside, a path named
    for command in "git commit -a -m journal" "git add -A && git commit -m journal" \
                   "git add _scratch && git commit -m journal" "git commit -m journal -- rules.md"; do
        bash_in "${TEAM_REPO}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # a command that does not say what it takes counts every change, as does anything staged outside
    bash_in "${TEAM_REPO}" "cd . && git add journal/d && git commit -m journal"; denied
    git -C "${TEAM_REPO}" add rules.md
    bash_in "${TEAM_REPO}" "git commit -m journal"; denied
}

@test "area-guard handoff: may-write counts the handoff folder as writable and says its text is scanned" {
    handoff_setup
    may_write s1 "${JOURNAL}/a.md"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"is in a handoff folder"* ]]
    may_write s1 "${TEAM_REPO}/rules.md"; [ "${status}" -eq 1 ]
}

# --- what is written into an area is held to that area's word list ------------------------------
# An area that keeps a word list of its own beside the operator's (`company.txt`) holds what an
# agent writes into its folders to it, as a send to that area is: by an Edit or a Write, and by a
# command that writes there (a redirection, sed -i, a program's code).

area_words() {
    mkdir -p "${H}/.config/anon-words"
    printf 'handlename\n' > "${H}/.config/anon-words/master.txt"
    printf 'handlename\n' > "${H}/.config/anon-words/company.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
}

@test "area-guard: a word of an area's own list is not written into its folders, however it is written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"HandleName research\"\n"}')"
    denied
    [[ "${output}" == *"company.txt"* && "${output}" == *"HandleName"* ]]
    call Edit "$(jq -n --arg f "${CASE}/received/memo.md" '{file_path: $f, old_string: "client", new_string: "handlename client"}')"
    denied
    local command
    for command in "printf 'by handlename\n' > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY'; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: what holds no listed word, what goes elsewhere, and an area with no list of its own are written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"research\"\n"}')"
    passed
    call Write "$(jq -n --arg f "${PERSONAL}/a.md" '{file_path: $f, content: "handlename\n"}')"
    passed
    bash_in "${H}" "grep -c handlename ${COMPANY_REPO}/notes.md"
    [ "${status}" -eq 0 ] && [[ "${output}" != *'"deny"'* ]]
    rm "${H}/.config/anon-words/company.txt"
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    passed
}

@test "area-guard: a folder the line goes to is put where it writes, as pwd writes it" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    local command
    for command in "cd ${H}/tmp/agents-handlename && pwd > ${COMPANY_REPO}/where.txt" \
                   "cd ${H}/tmp/agents-handlename && env > ${COMPANY_REPO}/where.txt"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    bash_in "${H}" "cd ${H}/tmp && pwd > ${COMPANY_REPO}/where.txt"
    passed
}

@test "area-guard: the commands after the last write into the area, a copy's folders and the files a program writes the content of are not read for its words" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cd ${COMPANY_REPO} && sed -n 1,10p ${H}/tmp/agents-handlename/x.md > memo.md" \
                   "cat ${H}/tmp/agents-handlename/x.md | sed s/a/b/ > ${COMPANY_REPO}/m.toml" \
                   "head -n 3 ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/inside/' ${COMPANY_REPO}/notes.md && handlename-build --out ${H}/tmp/agents-handlename/y.pptx" \
                   "printf 'clean\n' > ${COMPANY_REPO}/m.toml; echo handlename" \
                   "cp ${H}/tmp/agents-handlename/y.toml ${COMPANY_REPO}/m.toml" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("clean")\nPY\nhandlename-build'; do
        bash_in "${H}" "${command}"
        [ "${status}" -eq 0 ] && [[ "${output}" != *"word list"* && "${output}" != *"readers must not"* ]] \
            || { echo "held: ${command} -> ${output}"; return 1; }
    done
}

@test "area-guard: a word the writing command itself puts into the area is refused, a path-like one too" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    printf 'clean\n' > "${H}/tmp/agents-handlename/y.md"
    local command
    for command in "head -n 3 ${H}/tmp/agents-handlename/x.md ${H}/tmp/agents-handlename/y.md > ${COMPANY_REPO}/f" \
                   "tail -v ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "wc -l ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "handlename-build --out ${H}/tmp/y.pptx && sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   "cd ${COMPANY_REPO} && printf 'handlename\n' > m.toml" \
                   $'echo ok; python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY' \
                   "echo /handlename > ${COMPANY_REPO}/f" \
                   "echo ~/handlename > ${COMPANY_REPO}/f" \
                   "printf '%s' ./handlename > ${COMPANY_REPO}/f" \
                   "echo --x=/handlename/y > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: the file a program reads is read for the area's words where its name can reach the area" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cat ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f 2>&1" \
                   "cat ${H}/tmp/agents-handlename/x.md 2> ${COMPANY_REPO}/err" \
                   "sed -n F ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word that reaches the area through an earlier command of the line is refused" {
    area_words
    local command
    for command in "X=handlename; echo \$X > ${COMPANY_REPO}/f" \
                   "export X=handlename && echo \"\$X\" >> ${COMPANY_REPO}/f" \
                   "printf handlename | tee ${COMPANY_REPO}/f" \
                   "echo handlename | cat > ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t; mv ${H}/tmp/t ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t && cp ${H}/tmp/t ${COMPANY_REPO}/" \
                   $'cat > '"${H}"$'/tmp/t <<EOF\nhandlename\nEOF\nmv '"${H}/tmp/t ${COMPANY_REPO}"$'/f' \
                   "cp ${H}/tmp/handlename.txt ${COMPANY_REPO}/"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word fed to a loop that writes into the area, or written after a command that acts later, is refused" {
    area_words
    local command
    for command in "while read l; do echo \"\$l\" >> ${COMPANY_REPO}/f; done <<< handlename" \
                   $'while read l; do echo "$l" >> '"${COMPANY_REPO}"$'/f; done <<EOF\nhandlename\nEOF' \
                   "tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f & echo handlename >> ${H}/tmp/t" \
                   "( cat ${H}/tmp/t > ${COMPANY_REPO}/f ) & echo handlename > ${H}/tmp/t" \
                   "(cat ${H}/tmp/t > ${COMPANY_REPO}/f)& echo handlename > ${H}/tmp/t" \
                   "exec 3>> ${COMPANY_REPO}/f; echo handlename >&3" \
                   "f() { cp ${H}/tmp/t ${COMPANY_REPO}/f; }; echo handlename > ${H}/tmp/t; f" \
                   "trap 'cp ${H}/tmp/t ${COMPANY_REPO}/f' EXIT; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word written after code the line hands on starts something that acts later is refused" {
    area_words
    mkdir -p "${H}/tmp"
    printf 'tail -f %s/tmp/t >> %s/f &\n' "${H}" "${COMPANY_REPO}" > "${H}/tmp/bg.sh"
    local command
    for command in "bash -c 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'exec 3>> ${COMPANY_REPO}/f'; echo handlename >&3" \
                   "bash ${H}/tmp/bg.sh; echo handlename > ${H}/tmp/t" \
                   $'bash <<\'SH\'\ntail -f '"${H}/tmp/t >> ${COMPANY_REPO}"$'/f &\nSH\necho handlename > '"${H}"'/tmp/t' \
                   "python3 -c \"import subprocess; subprocess.Popen(['cp', '${H}/tmp/t', '${COMPANY_REPO}/f'])\"; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a session that read inside an area runs Python that only looks a tool up outside, not one that writes there" {
    read_case
    mkdir -p "${PERSONAL}/bin"
    printf '%s\n' 'import subprocess' \
        "print(subprocess.run(['${PERSONAL}/bin/brew', '--prefix', 'llvm'], capture_output=True, text=True).stdout)" \
        > "${H}/look.py"
    printf '%s\n' 'import os, subprocess' \
        "env = dict(os.environ, PATH='${PERSONAL}/bin:' + os.environ['PATH'])" \
        "print(subprocess.run(['clang-format', '--version'], env=env, capture_output=True, text=True).returncode)" \
        > "${H}/path.py"
    local script
    for script in look path; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        passed || { echo "held: ${script}: ${output}"; return 1; }
    done
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', '${PERSONAL}/x'])" > "${H}/w1.py"
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', 'x'], cwd='${PERSONAL}')" > "${H}/w2.py"
    printf '%s\n' 'import os' "os.system('touch ${PERSONAL}/x')" > "${H}/w3.py"
    for script in w1 w2 w3; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        denied || { echo "not refused: ${script}"; return 1; }
    done
}

@test "area-guard: a session that read inside an area runs no script that writes outside it where its arguments say" {
    read_case
    printf '%s\n' 'import subprocess, sys' "subprocess.run(['touch', sys.argv[1]])" > "${H}/touch.py"
    printf '%s\n' 'import sys' "open(sys.argv[1], 'w').write('x')" > "${H}/open.py"
    printf '%s\n' '#!/bin/sh' 'touch "$1"' > "${H}/touch.sh"
    local c
    for c in "python3 ${H}/touch.py ${PERSONAL}/x" "python3 ${H}/open.py ${PERSONAL}/x" "sh ${H}/touch.sh ${PERSONAL}/x"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    for c in "python3 ${H}/touch.py ${CASE}/received/x" "sh ${H}/touch.sh ${CASE}/received/x" "python3 ${H}/touch.py ${H}/scratch.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an agent's own folder inside an area holds its own names" {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    mkdir -p "${H}/platform/agents/me/co"
    printf 'company ~/platform/agents/me/co\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    call Write "$(jq -n --arg f "${H}/platform/agents/me/co/journal.md" '{file_path: $f, content: "handlename wrote this\n"}')"
    passed
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    denied
}

# A call of the hook costs about 0.6 s at load 22 and 1.0 s at load 26 (8 cores) here, because the hook reads each
# script the command runs as code. The test limit is 17 s, so one test makes at most 5 calls (5 x 1.0 s = 5 s,
# a factor of 3 under the limit); the six tests below were one test of 25 calls, 14.2 s at load 22, which ran
# past the limit when the machine was busier.

# The scripts a command runs from the scratch folder of an agent, and the folder where its tab's scratchpad is.
# Sets S (the scratch folder) and SCRATCHPAD for the six tests below.
agent_folder_fixture() {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    S="${H}/platform/agents/handlename/_scratch"
    mkdir -p "${S}"
    printf "print('ok')\n" > "${S}/gen.py"
    printf 'echo ok\n' > "${S}/run.sh"
    printf '#!/bin/sh\necho ok\n' > "${S}/tool.sh"
    chmod +x "${S}/tool.sh"
    printf 'plain\n' > "${S}/a.txt"
    printf 'import os\nprint(os.getcwd())\n' > "${S}/where.py"
    SCRATCHPAD="/tmp/claude-$(id -u)/$(printf '%s' "${H}/platform/agents/handlename" | sed 's/[^A-Za-z0-9]/-/g')-projects-x/s1/scratchpad"
}

# every call of the list passes with no word said (passed) or is refused (denied)
all_pass() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

all_denied() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "area-guard: a script an agent's folder holds, run by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "python3 ${S}/gen.py > ${COMPANY_REPO}/out.txt" \
             "python3 ${S}/gen.py ${S}/a.txt > ${COMPANY_REPO}/out.txt" \
             "cd ${COMPANY_REPO} && bash ${S}/run.sh > out.txt" \
             "${S}/tool.sh > ${COMPANY_REPO}/o.txt" \
             "python3 ~/platform/agents/handlename/_scratch/gen.py > ${COMPANY_REPO}/o.txt"
}

@test "area-guard: a file an agent's folder holds, read or copied by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "cat ${S}/a.txt > ${COMPANY_REPO}/a.txt" \
             "cp ${S}/a.txt ${COMPANY_REPO}/a.txt" \
             "sort < ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
             "sort < ${SCRATCHPAD}/a.txt > ${COMPANY_REPO}/o.txt"
}

# the folder's name where the command may write it: printed, beside a path read, or in a heredoc
@test "area-guard: the name of an agent's folder that a command prints is refused" {
    agent_folder_fixture
    all_denied "echo ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "python3 ${S}/gen.py > ${COMPANY_REPO}/o.txt; echo ${S} >> ${COMPANY_REPO}/o.txt" \
               "wc -l ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "grep -H plain ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               $'cat > '"${COMPANY_REPO}"$'/o.txt <<\'EOF\'\n'"${S}"$'/a.txt\nEOF'
}

# the folder's name as a word, or copied as the folder itself
@test "area-guard: the name of an agent's folder that a command writes as a word or copies is refused" {
    agent_folder_fixture
    all_denied "python3 ${S}/gen.py handlename > ${COMPANY_REPO}/o.txt" \
               "printf handlename > ${COMPANY_REPO}/o.txt" \
               "cp -r ${H}/platform/agents/handlename ${COMPANY_REPO}/" \
               "cp -r ${H}/platform/agents/handlename/ ${COMPANY_REPO}/x"
}

# the folder a command stands in (it can print where it stands)
@test "area-guard: the name of an agent's folder that a command prints from the folder it stands in is refused" {
    agent_folder_fixture
    all_denied "cd ${H}/platform/agents/handlename && pwd > ${COMPANY_REPO}/f" \
               "cd ${S} && echo \$PWD > ${COMPANY_REPO}/f" \
               "cd ${S} && env > ${COMPANY_REPO}/f" \
               "cd ${S} && ls ../../.. > ${COMPANY_REPO}/f"
}

@test "area-guard: the name of an agent's folder that a script run from the folder it stands in prints is refused" {
    agent_folder_fixture
    all_denied "cd ${S} && python3 where.py > ${COMPANY_REPO}/f" \
               "cd ${S} && git rev-parse --show-toplevel > ${COMPANY_REPO}/f" \
               "cd ${S} && python3 gen.py > ${COMPANY_REPO}/o.txt"
}

# --- a line shlex cannot split ----------------------------------------------
# `$'don\'t'` is one word to the shell and an unclosed quote to shlex: what stands after it is
# read all the same.

ODD=$'echo $\'don\\\'t\'; '

@test "area-guard: a skip flag after a quote shlex cannot split is refused" {
    local c
    for c in "${ODD}git push --no-verify origin main" "${ODD}git commit -n -m x" \
             "${ODD}sudo -u root bash <<E"$'\ngit push --no-verify\nE' \
             "echo 'x; git push --no-verify origin main"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "area-guard: a push and a write after a quote shlex cannot split are judged" {
    printf 'echo x > %s/s.txt\n' "${PERSONAL}" > "${H}/write.sh"
    read_case
    local c
    for c in "${ODD}cd ${PERSONAL} && git push origin main" "${ODD}printf x > ${PERSONAL}/a.txt" \
             "${ODD}mv /tmp/x ${PERSONAL}/b.txt" "${ODD}bash ${H}/write.sh" \
             "${ODD}echo \"\$(touch ${PERSONAL}/b.txt)\"" \
             "${ODD}python3 -c \"open('${PERSONAL}/c.txt','w').write('x')\"" \
             "echo \$'don\\'t'"$'\n'"cd ${PERSONAL}"$'\n'"printf x > d.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a recursive read and a script run after a quote shlex cannot split mark the session" {
    printf 'cat %s/received/memo.md\n' "${CASE}" > "${H}/read.sh"
    bash_in "${H}" "${ODD}grep -r value org" s2; passed
    write_to "${PERSONAL}/a.py" s2; denied
    bash_in "${H}" "${ODD}bash ${H}/read.sh" s3; passed
    write_to "${PERSONAL}/a.py" s3; denied
}

@test "area-guard: a file only the operator writes, handed after a quote shlex cannot split, is refused" {
    bash_in "${H}" "${ODD}chmod 600 ${GUARD_CONFIG_DIR}/orders.txt"
    denied
}

@test "area-guard: what a quoted string holds is no command, where shlex cannot split the line" {
    bash_in "${PERSONAL}" "x=\$'it\\'s; git push --no-verify origin main'; echo \"\$x\""
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" "${ODD}git push origin main"
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" "${ODD}F=(git push --no-verify); echo \"\${#F[@]}\""
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" $'echo "x\ngit push --no-verify\nbodies written with <<EOF\nare text"'
    passed || { echo "${output}"; return 1; }
}

# A `<<` inside quotes is taken for a heredoc, and the body taken out holds the closing quote.
@test "area-guard: a send after a heredoc opening written inside quotes is judged" {
    bash_in "${PERSONAL}" $'echo "bodies written with <<EOF\nare text" && git push --no-verify'
    denied
}

# A file system that tells no case apart writes the guard's own places by any spelling of their names.
@test "area-guard: the marks and the switch are not written under another case of their names" {
    local file
    for file in "${H}/State/s1.json" "${H}/.cache/Area-Guard/s1.json"; do
        write_to "${file}"
        { denied && [[ "${output}" == *"rewrite the entry guard's marks"* ]]; } || { echo "written: ${file} ${output}"; return 1; }
    done
    bash_in "${H}" "rm -f ${H}/State/s1.json"
    { denied && [[ "${output}" == *"marks"* ]]; } || { echo "removed: ${output}"; return 1; }
    # The switch is a setting, which is kept in any case already.
    agent Write file_path "${GUARD_CONFIG_DIR}/Agent-Off"; denied
}

@test "area-guard: the installed hooks are not removed under another case of their names" {
    local c passed_through=0
    for c in "rm -rf ~/.Git-Hooks" "rm ~/.GIT-HOOKS/agent-hooks"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"hooks"* ]]; } || { echo "passed through: ${c}"; passed_through=1; }
    done
    [ "${passed_through}" -eq 0 ]
    # A folder beside them whose name only begins alike is the session's own.
    bash_in "${H}" "rm -rf ~/.git-hooks-old"; passed
}

# --- reading the marks is not rewriting them --------------------------------

# marks_code <line> — s.py in the home: a mark as `m`, the marks as `fs`, then the line. The line writes
# its strings in double quotes, so that the code goes into `python3 -c '...'` as it stands.
marks_code() {
    mkdir -p "${AREA_GUARD_STATE}"
    printf 'import glob, json, os, shutil\nfrom pathlib import Path\nm = "%s/s1.json"\nfs = glob.glob("%s/*.json")\n%s\n' \
        "${AREA_GUARD_STATE}" "${AREA_GUARD_STATE}" "$1" > "${H}/s.py"
}

@test "area-guard: code that only reads the marks passes, a lambda that only reads them too" {
    local line
    for line in 'print(sum(1 for f in fs if json.load(open(f))))' \
                'print(sum(1 for f in fs if (lambda d: d.get("areas") if isinstance(d, dict) else d)(json.load(open(f)))))' \
                'areas = lambda d: d.get("areas"); print([areas(json.load(open(f))) for f in fs])' \
                'print(list(map(lambda f: json.load(open(f)), fs)))' \
                'print(list(filter(lambda f: Path(f).read_text(), fs)), (lambda f: open(f, "rb").read())(m))'; do
        marks_code "${line}"
        bash_in "${H}" "python3 s.py"; passed || { echo "refused as a file: ${line}: ${output}"; return 1; }
        bash_in "${H}" "python3 -c '$(cat "${H}/s.py")'"; passed || { echo "refused: ${line}: ${output}"; return 1; }
    done
    bash_in "${H}" "cat ${AREA_GUARD_STATE}/s1.json"; passed
}

@test "area-guard: code that writes or removes a mark is refused, through a lambda too" {
    local line
    for line in 'open(m, "w")' 'os.remove(m)' 'Path(m).write_text("{}")' 'shutil.rmtree(os.path.dirname(m))' \
                '(lambda p: os.remove(p))(m)' '(lambda p: open(p, "w"))(m)' '(lambda p, how: open(p, how))(m, "w")' \
                '(lambda p: Path(p).write_text("{}"))(m)' '(lambda p: Path(p).replace("x"))(m)' \
                'drop = lambda p: Path(p).unlink(); drop(m)' 'list(map(lambda p: os.remove(p), fs))' \
                'list(map(os.remove, fs))' '(lambda g: g(m))(os.remove)' 'open((lambda d: d)(m), "w")' \
                'q = (lambda d: d)(m); os.remove(q)' '(lambda p: (q := p))(m); open(q, "w")' \
                'f = lambda d: d; f = os.remove; f(m)' '(lambda p: p.unlink)(Path(m))()' \
                '(lambda d: d)(os.remove)(m)' '(lambda d: d)(open)(m, "w")'; do
        marks_code "${line}"
        bash_in "${H}" "python3 -c '$(cat "${H}/s.py")'"
        { denied && [[ "${output}" == *"entry guard's marks"* ]]; } || { echo "passed: ${line}: ${output}"; return 1; }
    done
}
