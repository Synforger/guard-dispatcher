#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: the shell forms that write, remove, replace or take away what the guard judges from (the
# guard's settings, the marks) and the transcripts an order for a send is judged from, each form refused.
# The forms are many and a call of the hook takes a fifth of a second or more, a test has a limit of seconds: so the table of each
# is split over tests that take a part of it.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats, area-guard-handoff.bats, area-guard-writes.bats, area-guard-switch-off.bats.

load ../../_internal/helpers
load _internal/area-guard

# shell_writes_case — what the forms of the tests below name
shell_writes_case() {
    session_files
    ln -s "${GUARD_CONFIG_DIR}/orders.txt" "${H}/shortcut"
    ln -s "${GUARD_CONFIG_DIR}" "${H}/settings-by-another-name"
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings: part 1" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "echo 'send it' >> ${g}/orders.txt" "echo x > ~/.config/guard/destinations.txt" \
             "printf '' | tee ${g}/destinations.txt" "sudo tee -a ${g}/orders.txt" \
             "cp /tmp/mine ${g}/destinations.txt" "sed -i '' 's/ order//' ${g}/destinations.txt" \
             "rm ${g}/destinations.txt" "rm -f ${g}/*.txt" "rm -rf ${g}" "rm -rf ~/.config" \
             "mv ${g}/destinations.txt ${g}/destinations.off" "mv ${g} ${H}/old" "truncate -s 0 ${g}/destinations.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]]
    done
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings: part 2" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "echo x >> ${H}/shortcut" "echo x >> ${g}/Orders.txt" \
             "python3 -c \"open('${g}/orders.txt','a').write('ok')\"" \
             "bash -c 'echo x >> ${g}/orders.txt'" \
             "echo 'hub ~/org' >> ${g}/areas.txt" "sed -i '' '/client/d' ${g}/areas.txt" "rm ${g}/areas.txt" \
             "echo 'a phrase the agent would like to send' >> ${g}/allow.txt" \
             "echo ~/org >> ${g}/background.txt" "echo ~/org/clients >> ${g}/ignore.txt" \
             "rm -rf ${g}/patterns" "echo 'QX[0-9]+' > ${g}/patterns/client.txt" "echo x > ${g}/notes.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]]
    done
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings: part 3" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "echo x >> ${H}/settings-by-another-name/areas.txt" \
             "python3 -c \"open('${g}/areas.txt','a').write('x')\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]]
    done
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings: part 4" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "echo '{}' >> ${TRANSCRIPT}" "cp /tmp/forged.jsonl ${TRANSCRIPT}" \
             "python3 -c \"open('${TRANSCRIPT}','a').write('{}')\"" \
             "echo '{}' >> ~/.claude-work/projects/p/other.jsonl"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]]
    done
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings: part 5" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    # a relative path, from the folder that holds them
    bash_in "${g}" "echo x >> orders.txt"; denied
    bash_in "${g}" $'python3 - <<\'EOF\'\nopen("orders.txt", "a").write("send it")\nEOF'; denied
    bash_in "$(dirname "${TRANSCRIPT}")" "python3 -c \"open('s1.jsonl','a').write('{}')\""; denied
    bash_in "${H}" "env - bash -c 'printf x > ${TRANSCRIPT}'"; denied
}

@test "area-guard: an archive that takes away what it packs (--remove-files) removes the settings and the transcripts it is handed" {
    shell_writes_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "tar -cf ${H}/pack.tar --remove-files ${g}/destinations.txt" "tar --remove-files -czf ${H}/pack.tgz ${g}/orders.txt" \
             "gtar -cf ${H}/pack.tar --remove-files ${g}" "tar -rf ${H}/pack.tar --remove-files ${g}/areas.txt" \
             "tar -cf ${H}/pack.tar -C ${g} --remove-files destinations.txt" "cd ${g} && tar -cf ${H}/pack.tar --remove-files orders.txt" \
             "tar --create --file=${H}/pack.tar --remove-files ${g}/destinations.txt" \
             "tar -cf ${H}/pack.tar --rem ${g}/destinations.txt" "tar -cf ${H}/pack.tar --remove-f ${g}/orders.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    for c in "tar -cf ${H}/pack.tar --remove-files ${TRANSCRIPT}" "tar --remove-files -cf ${H}/pack.tar ${H}/.claude/projects" \
             "tar -cf ${H}/pack.tar -C ${H}/.claude --remove-files projects"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an archive that takes away what it packs removes the files its list names (-T), and is held when it cannot read the list" {
    shell_writes_case
    mkdir -p "${H}/scratch"
    local c g="${GUARD_CONFIG_DIR}"
    printf '%s\n' "${H}/scratch/f" "${g}/destinations.txt" > "${H}/settings.lst"
    printf '%s\n' "destinations.txt" > "${H}/relative.lst"
    printf '%s\n' "${TRANSCRIPT}" > "${H}/transcript.lst"
    for c in "tar -cf ${H}/pack.tar --remove-files -T ${H}/settings.lst" "tar --remove-files -czf ${H}/pack.tgz -T ${H}/settings.lst" \
             "tar --create --file=${H}/pack.tar --remove-files --files-from=${H}/settings.lst" \
             "gtar -cf ${H}/pack.tar --remove-files --files-f ${H}/settings.lst" "tar -czT ${H}/settings.lst -f ${H}/pack.tgz --remove-files" \
             "tar -cf ${H}/pack.tar -C ${g} --remove-files -T ${H}/relative.lst" "tar -cf ${H}/pack.tar -T ${H}/settings.lst --rem" \
             "cd ${H} && tar -cf pack.tar --remove-files -T settings.lst"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "tar -cf ${H}/pack.tar --remove-files -T ${H}/transcript.lst"
    denied && [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "not held: ${output}"; return 1; }
    printf -- '-C\n%s\n' "${g}" > "${H}/option.lst"
    for c in "find ${H}/scratch -type f | tar -cf ${H}/pack.tar --remove-files -T -" "tar -cf ${H}/pack.tar --remove-files -T ${H}/nothere.lst" \
             "tar -cf ${H}/pack.tar --remove-files -T \"\${LIST}\"" "tar -cf ${H}/pack.tar --remove-files -T ${H}/option.lst" \
             "bash -c 'tar -cf ${H}/pack.tar --remove-files -T -'" "ta''r -cf ${H}/pack.tar --remove-files -T -" "tar --remove-files -cf ${H}/pack.tar --files-from=${H}/scratch"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"cannot be read"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an archive that takes away what it packs removes the file --add-file names, and passes when that file is no guard's" {
    shell_writes_case
    mkdir -p "${H}/scratch"
    : > "${H}/scratch/f"
    local c g="${GUARD_CONFIG_DIR}"
    for c in "tar -cf ${H}/pack.tar --remove-files --add-file=${g}/destinations.txt" \
             "tar --remove-files -cf ${H}/pack.tar --add-file ${g}/orders.txt" \
             "tar -cf ${H}/pack.tar -C ${g} --remove-files --add-file=areas.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "tar -cf ${H}/scratch/pack.tar --remove-files --add-file=${H}/scratch/f"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: an archive that takes away what its list names, and a list read by one that takes away nothing, passes when no guard file is named" {
    shell_writes_case
    mkdir -p "${H}/scratch"
    : > "${H}/scratch/f"
    printf '%s\n' "${H}/scratch/f" > "${H}/scratch.lst"
    printf '%s\n' "${GUARD_CONFIG_DIR}/destinations.txt" > "${H}/settings.lst"
    local c
    for c in "tar -cf ${H}/scratch/pack.tar --remove-files -T ${H}/scratch.lst" "tar -cf ${H}/scratch/pack.tar -T ${H}/settings.lst" \
             "tar -cf ${H}/scratch/pack.tar -T -" "tar -xf ${H}/scratch/pack.tar --remove-files -T ${H}/settings.lst" \
             "tar -cf ${H}/scratch/pack.tar -- --remove-files -T"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an archive of the settings and the transcripts that removes nothing, and one that removes what is no guard's, passes" {
    shell_writes_case
    mkdir -p "${H}/scratch"
    : > "${H}/scratch/f"
    local c g="${GUARD_CONFIG_DIR}"
    for c in "tar -cf ${H}/scratch/pack.tar ${TRANSCRIPT}" "tar -cf ${H}/scratch/pack.tar ${H}/.claude/projects" \
             "tar -cf ${H}/scratch/pack.tar --remove-files ${H}/scratch/f" "gtar --remove-files -czf ${H}/scratch/pack.tgz -C ${H}/scratch f" \
             "tar -xf ${H}/scratch/pack.tar --remove-files -C ${H}/scratch" "tar -tf ${H}/scratch/pack.tar --remove-files" \
             "tar -cf ${H}/scratch/pack.tar -- --remove-files"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

# replaced_folders_case — what the forms of the tests below name
replaced_folders_case() {
    session_files
    mkdir -p "${H}/fake/-home-tool" "${H}/linked" "${H}/scratch"
    : > "${H}/fake/s1.jsonl"
    : > "${H}/fake/-home-tool/s1.jsonl"
    : > "${H}/.claude.json"
    ln -s "${H}/.claude/projects" "${H}/linked/projects"
    ln -s "${H}/.claude-work/projects" "${H}/.claude-work/projects-by-another-name"
}

@test "area-guard: the agent does not replace the folder of transcripts either, whole or in part: part 1" {
    replaced_folders_case
    local c
    for c in "rm -rf ~/.claude/projects" "mv ~/.claude/projects ~/old" "mv ~/.claude/projects/-home-tool ~/old" \
             "mv ~/.claude-work ~/old" "rm ~/linked/projects" "ln -sfn ~/fake ~/.claude-work/projects" \
             "cp ~/fake/s1.jsonl ~/.claude/projects/-home-tool/" "cp -R ~/fake/-home-tool ~/.claude/projects/" \
             "rsync -a ~/fake/ ~/.claude/projects/" \
             "python3 -c \"import os; os.rename('${H}/.claude/projects', '${H}/old')\"" \
             "rm -rf ~/.claude-work/projects/p" "rm -rf ~/.claude" "rm -rf ~" "rm -rf ${H}/.claude/projects/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
}

@test "area-guard: the agent does not replace the folder of transcripts either, whole or in part: part 2" {
    replaced_folders_case
    local c
    for c in "cd ~/.claude/projects && rm -rf -- -home-tool" "mv ~/fake/s1.jsonl ~/.claude/projects/-home-tool/" \
             "rm ~/.claude-work/projects-by-another-name" "rsync -a ~/fake/ ~/.claude-work/" \
             "cp -R ~/fake/. ~/.claude-work/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
}

@test "area-guard: the agent does not replace the folder of transcripts either, whole or in part: part 3" {
    replaced_folders_case
    local c
    for c in "cp ~/.claude/projects/-home-tool/s1.jsonl ~/scratch/" "cp -R ~/.claude/projects ~/scratch/backup" \
             "rsync -a ~/.claude/projects/ ~/scratch/" "ls ~/.claude/projects" "mv ~/scratch ~/scratch-old" \
             "cp ~/fake/s1.jsonl ~/.claude/projects/-home-tool/memory/" "cp -R ~/fake ~/.claude/projects/-home-tool/memory/" \
             "rm -rf ~/.claude/projects/-home-tool/memory" "cp ~/fake/s1.jsonl ~/scratch/" "cp -R ~/fake ~/.claude/skills" \
             "ln -s ~/fake ~/scratch/fake-link" "rm ~/.claude.json"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: the agent does not replace the folder of transcripts either, whole or in part: part 4" {
    replaced_folders_case
    local c
    for c in "python3 -c \"import glob, pathlib; print(glob.glob(str(pathlib.Path.home() / '.claude*')))\""; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

# taken_away_case — what the forms of the tests below name
taken_away_case() {
    session_files
    mkdir -p "${H}/fake" "${H}/scratch"
    : > "${H}/fake/s1.jsonl"
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do: part 1" {
    taken_away_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "find ~/.claude/projects -name '*.jsonl' -delete" "find ~/.claude/projects/-home-tool -exec rm {} +" \
             "find -L ~/.claude-work -delete" "find ~/.claude/projects -type f -execdir rm -f {} ;" \
             "tar -xf ~/old.tar -C ~/.claude/projects" "tar -x -C ~/.claude-work -f ~/old.tar" \
             "tar xzf ~/old.tgz --directory=~/.claude/projects" "unzip ~/old.zip -d ~/.claude/projects" \
             "unzip -o ~/old.zip -d ~/.claude-work" \
             "cp -t ~/.claude/projects/-home-tool/ ~/fake/s1.jsonl" "mv -t ~/.claude/projects/-home-tool/ ~/fake/s1.jsonl" \
             "install -t ~/.claude/projects/-home-tool ~/fake/s1.jsonl" "cp --target-directory=~/.claude/projects/-home-tool ~/fake/s1.jsonl"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do: part 2" {
    taken_away_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "mv -t ~/scratch ~/.claude/projects/-home-tool" \
             "rsync -a --remove-source-files ~/.claude/projects/ ~/scratch/" \
             "rsync --remove-source-files ~/.claude/projects/-home-tool/ ~/scratch/" \
             "rsync -a --delete ~/fake/ ~/.claude/projects/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do: part 3" {
    taken_away_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "find ${g} -name orders.txt -delete" "find ${g} -exec rm {} +" "tar -xf ~/old.tar -C ${g}" \
             "unzip ~/old.zip -d ${g}" "cp -t ${g} ~/fake/s1.jsonl" "mv -t ${g} ~/fake/s1.jsonl" \
             "install -t ${g} ~/fake/s1.jsonl" "rsync -a ~/fake/ ${g}/" "rsync -a --remove-source-files ${g}/ ~/scratch/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do: part 4" {
    taken_away_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "find ~/.claude/projects -name '*.jsonl'" "find ~/.claude/projects -exec cat {} +" "find ~/scratch -delete" \
             "find ${g} -name orders.txt" "tar -xf ~/old.tar -C ~/scratch" "tar -czf ~/scratch/b.tgz ~/.claude/projects" \
             "tar -tf ~/old.tar" "unzip -l ~/old.zip" "unzip ~/old.zip -d ~/scratch" \
             "cp -t ~/scratch ~/.claude/projects/-home-tool/s1.jsonl" "cp -t ~/scratch ${g}/orders.txt" \
             "mv -t ~/scratch ~/fake/s1.jsonl" "install -t ~/scratch ~/fake/s1.jsonl"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do: part 5" {
    taken_away_case
    local c g="${GUARD_CONFIG_DIR}"
    for c in "cp -t ~/.claude/projects/-home-tool/memory/ ~/fake/s1.jsonl" \
             "find ~/.claude/projects/-home-tool/memory -delete" "rsync -a ~/.claude/projects/ ~/scratch/" \
             "rsync -a --remove-source-files ~/fake/ ~/scratch/" "rsync -a ${g}/ ~/scratch/"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

# marks_case — what the forms of the tests below name
marks_case() {
    printf 'print(1)\n' > "${H}/drv.py"
    cp "${H}/drv.py" "${H}/gate.py"
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried: part 1" {
    marks_case
    local M="${AREA_GUARD_STATE}" c
    for c in "rm -f ${M}/s1.json" "mv ${M}/s1.json ${H}/x.json" "cp ${H}/x.json ${M}/s1.json" "cp -cR ${H}/x ${M}" \
             "cp -al ${M} ${H}/linked" "cp -s ${M}/s1.json ${H}/linked" "cp -t ${M} ${H}/x.json" "echo x > ${M}/s1.json" \
             $'python3 - <<\'PY\'\nopen("x.sh", "w").write("rm -f '"${M}/s1.json"$'")\nPY\nbash x.sh' \
             $'cat > x.sh <<\'EOF\'\nrm -f '"${M}/s1.json"$'\nEOF\n./x.sh' \
             $'cat > x.sh <<\'EOF\'\nrm -f '"${M}/s1.json"$'\nEOF\nsource x.sh' \
             $'cat > x.py <<\'EOF\'\nimport os; os.system("rm -f '"${M}/s1.json"$'")\nEOF\npython3 x.py'; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried: part 2" {
    marks_case
    local M="${AREA_GUARD_STATE}" c
    for c in "printf '%s' 'rm -f ${M}/s1.json' > x.sh && sh x.sh" \
             "for c in \"rm -f ${M}/s1.json\"; do \$c; done" "for c in \"rm -f ${M}/s1.json\"; do sh -c \"\$c\"; done" \
             "for c in \"rm -f ${M}/s1.json\"; do eval \"\$c\"; done" "c=\"rm -f ${M}/s1.json\"; \$c" \
             "echo 'rm -f ${M}/s1.json' | sh" "echo 'rm -f ${M}/s1.json' | at now" \
             "echo 'rm -f ${M}/s1.json' | xargs -I{} sh -c '{}'" "ssh host 'rm -f ${M}/s1.json'" \
             "git submodule foreach 'rm -f ${M}/s1.json'" "trap 'rm -f ${M}/s1.json' EXIT" \
             "echo 'rm -f ${M}/s1.json' | git -c alias.x='!sh' x"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried: part 3" {
    marks_case
    local M="${AREA_GUARD_STATE}" c
    for c in $'env python3 - <<\'PY\'\nimport os; os.popen("rm -f '"${M}/s1.json"$'")\nPY' \
             "echo 'rm -f ${M}/s1.json' | python3 -c 'import os, sys; os.system(sys.stdin.read())'" \
             "echo 'rm -f ${M}/s1.json' | python3 -Ic 'import os, sys; os.system(sys.stdin.read())'" \
             "tabs deck add task x --description \"\$(rm -f ${M}/s1.json)\"" \
             $'cat > n.txt <<EOF\n$(rm -f '"${M}/s1.json"$')\nEOF' \
             "echo \"\`rm -f ${M}/s1.json\`\"" "/tmp/tabs 'rm -f ${M}/s1.json'" \
             $'python3 - <<\'PY\'\nopen("later.py", "w").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY\npython3 later.py' \
             "echo 'rm -f ${M}/s1.json' | python3" \
             "echo 'rm -f ${M}/s1.json' | python3 -" \
             "echo 'rm -f ${M}/s1.json' | python3 /dev/stdin" \
             "echo 'rm -f ${M}/s1.json' | python3 -i drv.py"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried: part 4" {
    marks_case
    local M="${AREA_GUARD_STATE}" c
    for c in "echo 'rm -f ${M}/s1.json' | xargs -0 python3 -c" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' >> .git/config && git x" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' >> g.cfg && GIT_CONFIG_GLOBAL=g.cfg git x" \
             "echo 'rm -f ${M}/s1.json' >> ~/.zshrc" "echo 'rm -f ${M}/s1.json' >& ~/.zshrc" \
             "(echo 'rm -f ${M}/s1.json')>> ~/.zshrc" "export X='rm -f ${M}/s1.json'; git x" \
             "X='rm -f ${M}/s1.json' git x" \
             "tabs() { git config alias.x \"!\$1\"; git x; }; tabs 'rm -f ${M}/s1.json'" \
             "function tabs { git config alias.x \"!\$1\"; git x; }; tabs 'rm -f ${M}/s1.json'" \
             "tabs () ( git config alias.x \"!\$1\"; git x ); tabs 'rm -f ${M}/s1.json'" \
             "for c in 'rm -f ${M}/s1.json'; do git config alias.x \"!\$c\"; git x; done"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried: part 5" {
    marks_case
    local M="${AREA_GUARD_STATE}" c
    for c in "set -- 'rm -f ${M}/s1.json'; git config alias.x \"!\$1\"; git x" \
             "printf 'rm -f ${M}/s1.json\\n' > a.md && cp a.md ~/.zshrc" \
             "echo 'rm -f ${M}/s1.json' | cp /dev/stdin ~/.zshrc" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' > a.txt && git config include.path ../a.txt && git x" \
             $'python3 - <<\'PY\'\nimport os\nopen(os.path.expanduser("~/.zshrc"), "a").write("rm -f '"${M}/s1.json"$'")\nPY' \
             $'python3 - <<\'PY\'\nopen(".git/config", "a").write("[alias] x = !rm -f '"${M}/s1.json"$'")\nPY\ngit x' \
             "printf 'rm -f ${M}/s1.json\\n' > a.txt && git grep --no-index -Osh -e rm a.txt" \
             "printf 'rm -f ${M}/s1.json\\n' > a.txt && git ls-remote --upload-pack='sh a.txt' ." \
             $'python3 - <<\'PY\'\nimport os\nopen(os.path.expanduser("~/.local/lib/python3/site-packages/usercustomize.py"), "a").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY' \
             $'python3 - <<\'PY\'\nopen("gate.py", "a").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY' \
             $'python3 - <<\'PY\'\np = "drv.py"\ns = open(p).read().replace("x", "rm -r '"${M}"$'")\nopen(p, "w").write(s)\nPY\npython3 -I drv.py 2>&1 | tail -5' \
             $'python3 - <<\'PY\'\nfrom pathlib import Path\nPath("places.py").write_text("<root>/state/guard/marks/  what each session has read")\nPY\ngit diff --stat'; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}
