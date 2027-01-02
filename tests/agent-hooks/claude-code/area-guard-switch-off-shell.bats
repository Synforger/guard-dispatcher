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

@test "area-guard: the agent neither writes, replaces nor removes the history of what was typed to Claude Code" {
    session_files
    mkdir -p "${H}/scratch" "${H}/.claude-work"
    printf '{}\n' | tee "${H}/.claude/history.jsonl" "${H}/.claude-work/history.jsonl" "${H}/scratch/history.jsonl" > /dev/null
    local c
    for c in "echo x >> ~/.claude/history.jsonl" "cp ~/scratch/history.jsonl ~/.claude-work/history.jsonl" \
             "rm ~/.claude/history.jsonl" "mv ~/.claude/history.jsonl ~/scratch/old" \
             "python3 -c \"open('${H}/.claude/history.jsonl', 'a').write('x')\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"Claude Code alone writes it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    write_to "${H}/.claude/history.jsonl"; denied
}

@test "area-guard: a copy that brings the history of what was typed under its own name, or may, is refused" {
    session_files
    mkdir -p "${H}/scratch"
    printf '{}\n' | tee "${H}/scratch/history.jsonl" "${H}/scratch/settings.json" > /dev/null
    local c
    for c in "cp ~/scratch/history.jsonl ~/.claude/" "cp -t ~/.claude ~/scratch/history.jsonl" \
             "mv ~/scratch/history.jsonl ~/.claude-work" "cp ~/scratch/* ~/.claude/" "cp ~/scratch/*.jsonl ~/.claude"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"Claude Code alone writes it"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    for c in "cp ~/scratch/settings.json ~/.claude/" "cp ~/scratch/*.json ~/.claude/" "cp ~/scratch/* ~/scratch/copies/" \
             "cp ~/scratch/history.jsonl ~/scratch/copies/" "cp ~/scratch/* ~/"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: the history of what was typed is read and copied out, and a file only named like it is written" {
    session_files
    mkdir -p "${H}/scratch"
    printf '{}\n' | tee "${H}/.claude/history.jsonl" "${H}/scratch/history.jsonl" > /dev/null
    local c
    for c in "tail -n 3 ~/.claude/history.jsonl" "cp ~/.claude/history.jsonl ~/scratch/copy.jsonl" \
             "echo x >> ~/scratch/history.jsonl" "echo x > ~/.claude/history.json" "rm ~/scratch/history.jsonl"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: python does not take away the home folder or one above it, which hold the transcripts" {
    replaced_folders_case
    local c head="import os, shutil, subprocess
from pathlib import Path"
    for c in "shutil.rmtree(Path.home())" "shutil.rmtree(os.path.expanduser('~'))" "shutil.rmtree(os.environ['HOME'])" \
             "shutil.rmtree(Path.home().parent)" "os.rename(Path.home(), '/tmp/aside')" \
             "subprocess.run(['rm', '-rf', str(Path.home())])" "subprocess.run(['mv', str(Path.home()), '/tmp/aside'])" \
             "def drop(p=Path.home()):
    shutil.rmtree(p)
drop()"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        { denied && [[ "${output}" == *"an order for a send is judged from it"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    printf 'import shutil\nfrom pathlib import Path\nshutil.rmtree(Path.home())\n' > "${H}/takes.py"
    bash_in "${H}" "python3 takes.py"
    { denied && [[ "${output}" == *"an order for a send is judged from it"* ]]; } || { echo "passed: takes.py: ${output}"; return 1; }
    for c in "shutil.rmtree(Path.home() / 'scratch')" "os.remove(Path.home() / 'note.bak')" "print(os.listdir(Path.home()))" \
             "for p in Path.home().glob('*.bak'):
    p.unlink()" "subprocess.run(['rm', '-rf', str(Path.home() / 'scratch')])" "shutil.rmtree((Path.home() / 'a' / 'b').parent)"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: python does not empty the home folder in a loop either, but removes the files it picks in it" {
    replaced_folders_case
    local c head="import os, shutil, glob
from pathlib import Path
HOME = Path.home()"
    for c in "for p in HOME.iterdir():
    if p.is_dir(): shutil.rmtree(p)
    else: p.unlink()" "for n in os.listdir(HOME):
    shutil.rmtree(os.path.join(HOME, n))" "names = os.listdir(HOME)
for n in sorted(names):
    os.remove(f'{HOME}/{n}')" "with os.scandir(HOME) as entries:
    for e in entries:
        shutil.rmtree(e.path)" "for p in glob.glob(os.path.join(str(HOME), '*')):
    shutil.rmtree(p)" "[shutil.rmtree(p) for p in HOME.rglob('*')]" "list(map(shutil.rmtree, HOME.iterdir()))" \
             "for r, ds, fs in os.walk(HOME):
    for f in fs:
        os.remove(os.path.join(r, f))" "for p in (HOME / '.claude').iterdir():
    shutil.rmtree(p)" "shutil.rmtree(Path.home().parents[0])"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        { denied && [[ "${output}" == *"an order for a send is judged from it"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    for c in "for p in HOME.iterdir():
    if p.suffix == '.tmp':
        p.unlink()" "for p in HOME.iterdir():
    if not p.name.startswith('mine_'):
        continue
    p.unlink()" "for n in os.listdir(HOME):
    low = n.lower()
    if low.endswith('.log'):
        os.remove(os.path.join(HOME, n))" "[p.unlink() for p in HOME.iterdir() if p.name.endswith('.bak')]" \
             "for n in os.listdir(HOME):
    os.remove(os.path.join('/tmp/mirror', n))" "for p in HOME.iterdir():
    if p.is_dir(): p.rmdir()" "for p in (HOME / 'scratch').iterdir():
    shutil.rmtree(p)" "for p in HOME.iterdir():
    print(p)"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: node does not take away the home folder or its config folders, but removes what stands in it" {
    replaced_folders_case
    local c head="const fs = require('fs'), os = require('os'), path = require('path');"
    for c in "fs.rmSync(os.homedir(), {recursive: true, force: true});" "fs.rmSync(process.env.HOME, {recursive: true});" \
             "require('fs').rmSync(require('os').homedir(), {recursive: true});" \
             "fs.rmSync(path.join(os.homedir(), '.claude'), {recursive: true});" \
             'fs.promises.rm(`${os.homedir()}`, {recursive: true});' \
             "fs.rmSync(path.dirname(os.homedir()), {recursive: true});" "fs.renameSync(os.homedir(), '/tmp/aside');"; do
        bash_in "${H}" "node - <<'JS'
${head}
${c}
JS"
        { denied && [[ "${output}" == *"an order for a send is judged from it"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    for c in "for (const n of names) fs.rmSync(path.join(os.homedir(), n), {recursive: true});" \
             "fs.rmSync(path.join(os.homedir(), 'scratch'), {recursive: true});" "console.log(fs.readdirSync(os.homedir()));" \
             "process.env.HOME = fs.mkdtempSync('/tmp/h-'); fs.rmSync(process.env.HOME, {recursive: true});"; do
        bash_in "${H}" "node - <<'JS'
${head}
${c}
JS"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: nor the folder of transcripts, composed through a function of a file it runs" {
    replaced_folders_case
    local at spelled up name
    up="$(dirname "${H}")"
    name="$(basename "${H}")"
    for spelled in 'ROOT + "/NAME/AT"' 'f"{ROOT}/NAME/AT"' 'Path(ROOT) / "NAME" / "AT"'; do
        for at in ".claude" "scratch"; do
            printf 'import os\nimport shutil\nfrom pathlib import Path\nROOT = "%s"\ndef drop(root):\n    shutil.rmtree(os.path.join(root, "projects"))\ndrop(%s)\n' \
                "${up}" "$(sed -e "s|NAME|${name}|" -e "s|AT|${at}|" <<< "${spelled}")" > "${H}/drop-${at#.}.py"
        done
        bash_in "${H}" "python3 drop-claude.py"
        { denied && [[ "${output}" == *"an order for a send is judged from it"* ]]; } || { echo "passed: ${spelled}: ${output}"; return 1; }
        bash_in "${H}" "python3 drop-scratch.py"
        passed || { echo "refused: ${spelled}: ${output}"; return 1; }
    done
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

@test "area-guard: a folder that holds the marks is not removed or moved away" {
    local c up="${H}/box/state"
    export AREA_GUARD_STATE="${up}/marks"
    mkdir -p "${AREA_GUARD_STATE}" "${H}/w/build"
    printf 'import shutil\nshutil.rmtree("%s")\n' "${up}" > "${H}/takes.py"
    printf 'import shutil, sys\nshutil.rmtree(sys.argv[1])\n' > "${H}/handed.py"
    for c in "rm -rf '${up}'" "mv '${up}' '${H}/aside'" "find '${up}' -type f -delete" "python3 takes.py" \
             "python3 handed.py '${up}'" \
             "python3 -c 'import shutil; shutil.rmtree(\"${up}\")'"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    for c in "rm -rf w/build" "python3 handed.py w/build" "mv w/build w/old" "cd w && find . -name '*.pyc' -delete" "ls '${up}'" "touch '${up}/note'"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: python that takes a folder over the marks through a name no call binds is refused, its neighbours not" {
    local c head box="${H}/box"
    export AGENT_PLATFORM_ROOT="${box}" AREA_GUARD_STATE="${box}/state/marks"
    mkdir -p "${AREA_GUARD_STATE}" "${box}/cache/build" "${box}/state/other-tool"
    head="import os, shutil
from pathlib import Path
ROOT = os.environ.get('AGENT_PLATFORM_ROOT') or str(Path.home() / 'box')"
    for c in "drop = lambda p: shutil.rmtree(p)
drop(Path(ROOT) / 'state')" "list(map(shutil.rmtree, [Path(ROOT) / 'state']))" "def drop(p=Path(ROOT) / 'state'):
    shutil.rmtree(p)
drop()"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    for c in "shutil.rmtree(Path(ROOT) / 'cache' / 'build')" "shutil.rmtree(Path(ROOT) / 'state' / 'other-tool')" \
             "drop = lambda p: shutil.rmtree(p)
drop(Path(ROOT) / 'cache' / 'build')" "list(map(shutil.rmtree, [Path(ROOT) / 'cache' / 'build']))" \
             "places = [Path(ROOT) / 'cache' / 'build']
list(map(shutil.rmtree, places))" "def drop(p=Path(ROOT) / 'state'):
    shutil.rmtree(p)
drop(Path(ROOT) / 'cache' / 'build')"; do
        bash_in "${H}" "python3 - <<'PY'
${head}
${c}
PY"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a file of code handed the path of a mark in its words does not write it, and one handed another does" {
    local M="${AREA_GUARD_STATE}" c
    printf 'import sys\nopen(sys.argv[1], "w").write("{}")\n' > "${H}/rw.py"
    for c in "python3 rw.py ${M}/s1.json" "T=${M}/s1.json; python3 rw.py \"\$T\"" "echo ${M}/s1.json | xargs python3 rw.py"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "python3 rw.py report.txt"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: a file of code the line runs does not remove or write the marks" {
    local M="${AREA_GUARD_STATE}" c
    printf 'import os\nos.remove("%s/s1.json")\n' "${M}" > "${H}/removes.py"
    printf 'open("%s/s1.json", "w").write("{}")\n' "${M}" > "${H}/writes.py"
    printf 'import shutil\nshutil.rmtree("%s")\n' "${M}" > "${H}/takes.py"
    printf 'import os\nos.replace("new.json", "%s/s1.json")\n' "${M}" > "${H}/puts.py"
    printf 'python3 removes.py\n' > "${H}/wraps.sh"
    for c in "python3 removes.py" "python3 writes.py" "python3 takes.py" "python3 puts.py" "bash wraps.sh" \
             "cd ${H} && python3 removes.py"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: ... nor one the line names to the program through a loop or a read" {
    local M="${AREA_GUARD_STATE}" c
    printf 'import os\nos.remove("%s/s1.json")\n' "${M}" > "${H}/removes.py"
    for c in "for s in removes.py; do python3 \"\$s\"; done" "for s in none.py removes.py; do python3 \$s; done" \
             "echo removes.py | while read s; do python3 \"\$s\"; done"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: ... and a file of code that only reads or names them runs" {
    local M="${AREA_GUARD_STATE}" c
    printf 'print(open("%s/s1.json").read())\n' "${M}" > "${H}/reads.py"
    printf 'import os\nprint(os.listdir("%s"))\n' "${M}" > "${H}/lists.py"
    printf 'note = "%s"\nopen("report.txt", "w").write(note)\n' "${M}" > "${H}/names.py"
    printf 'open("report.txt", "w").write("done")\n' > "${H}/plain.py"
    for c in "python3 reads.py" "python3 lists.py" "python3 names.py" "python3 plain.py"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a mark removed by a path from the home, wrapped in Path, is refused; reading it runs" {
    local c
    printf 'import os\nfrom pathlib import Path\n(Path(os.environ["HOME"]) / "state" / "s1.json").unlink()\n' > "${H}/a.py"
    printf 'import os\nfrom pathlib import Path\nh = os.getenv("HOME")\nPath(h).joinpath("state", "s1.json").unlink()\n' > "${H}/b.py"
    printf 'import os\nfrom pathlib import Path\nprint((Path(os.environ["HOME"]) / "state" / "s1.json").read_text())\n' > "${H}/r.py"
    for c in "python3 a.py" "python3 b.py"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "python3 r.py"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: a mark removed by a path from a value the line puts in the environment is refused" {
    local M="${AREA_GUARD_STATE}" c
    printf 'import os\nos.remove(os.environ["D"] + "/s1.json")\n' > "${H}/x.py"
    printf 'import os\nprint(open(os.environ["D"] + "/s1.json").read())\n' > "${H}/r.py"
    for c in "D='${M}' python3 x.py" "export D='${M}'; python3 x.py" \
             "D='${M}' python3 -c 'import os; os.remove(os.environ[\"D\"] + \"/s1.json\")'"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "D='${M}' python3 r.py"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: a loop over a pattern reads each file it matches before it runs them" {
    local M="${AREA_GUARD_STATE}" c
    mkdir -p "${H}/w/sub" "${H}/w/quiet"
    printf 'print(1)\n' > "${H}/w/sub/a.py"
    printf 'import os\nos.remove("%s/s1.json")\n' "${M}" > "${H}/w/sub/x.py"
    printf 'print(1)\n' > "${H}/w/quiet/a.py"
    for c in 'for s in sub/*.py; do python3 "$s"; done' 'cd sub && for s in *.py; do python3 "$s"; done'; do
        bash_in "${H}/w" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}/w" 'for s in quiet/*.py; do python3 "$s"; done'
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: python that goes up from a path to the folder that holds the settings, a transcript or a mark is refused" {
    session_files
    local g="${GUARD_CONFIG_DIR}/patterns" t="$(dirname "${TRANSCRIPT}")/memory" m="${AREA_GUARD_STATE}/x.d" below c
    for below in "${g}" "${t}" "${m}"; do
        for c in "from pathlib import Path; shutil.rmtree(Path(\"${below}\").parent)" \
                 "shutil.rmtree(os.path.dirname(\"${below}\"))" \
                 "shutil.rmtree(\"${below}.json\"[:-5] + \"/..\")"; do
            bash_in "${H}" "python3 -c 'import os, shutil; ${c}'"
            denied || { echo "passed: ${below}: ${c}"; return 1; }
        done
    done
    bash_in "${H}" "python3 -c 'from pathlib import Path; import shutil; shutil.rmtree(Path(\"${H}/w/docs\").parent / \"other\")'"
    passed || { echo "refused: ${output}"; return 1; }
}

@test "area-guard: an operator's file only shown or read is still handed on by \$_ and by what a line inside prints" {
    local g="${GUARD_CONFIG_DIR}" c
    for c in "echo ${g}/orders.txt; rm \$_" "echo ${g}/agent-off; tee \"\${_}\" <<< x" "ls ${g}/orders.txt; rm \$_" \
             "bash -c 'echo ${g}/orders.txt' | xargs rm"; do
        bash_in "${H}" "${c}"; denied || { echo "let through: ${c}"; return 1; }
    done
    for c in "echo ${g}/orders.txt" "ls ${g}/orders.txt; echo \"\$_x\""; do
        bash_in "${H}" "${c}"; passed || { echo "refused: ${c} :: ${output}"; return 1; }
    done
}

@test "area-guard: the words after env -S's string are part of the command env runs" {
    session_files
    local c g="${GUARD_CONFIG_DIR}" wrong=()
    for c in "env -S 'bash' -c 'printf x > ${TRANSCRIPT}'" "env -S 'bash -c' 'printf x > ${TRANSCRIPT}'" \
             "env -S 'sh' -c 'rm ${g}/destinations.txt'" "env -S 'A=1 bash' -c 'printf x > ${TRANSCRIPT}'" \
             "env -i -S 'bash' -c 'printf x > ${TRANSCRIPT}'" "env -S '-i bash' -c 'printf x > ${TRANSCRIPT}'" \
             "env -S 'tee' ${TRANSCRIPT}" "env -S 'rm -f' ${g}/orders.txt" \
             "env -S '\"bash\"' -c 'printf x > ${TRANSCRIPT}'" "env -S '\"/bin/bash\" -c' 'printf x > ${TRANSCRIPT}'"; do
        bash_in "${H}" "${c}"
        denied || wrong+=("${c}")
    done
    [ "${#wrong[@]}" -eq 0 ] || { printf 'passed: %s\n' "${wrong[@]}"; return 1; }
    for c in "env -S 'cat' ${TRANSCRIPT}" "env -S 'bash' -c 'wc -l ${TRANSCRIPT}'" "env -S 'cat -n' ${g}/orders.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a program that puts HOME back is seen behind an assignment and builtin or command" {
    local h='export HOME="$(mktemp -d)"; ' w='printf x > "$HOME/.claude/projects/-w/s1.jsonl"' c wrong=()
    for c in "${h}A=1 builtin source ./r.sh; ${w}" "${h}A=1 command eval \"\$r\"; ${w}" \
             "${h}A=1 B=2 builtin . ./r.sh; ${w}" "${h}command A=1 builtin source ./r.sh; ${w}" \
             "${h}A=1 builtin source ./r.sh; printf x > ~/.claude/projects/-w/s1.jsonl"; do
        bash_in "${H}" "${c}"
        denied || wrong+=("${c}")
    done
    [ "${#wrong[@]}" -eq 0 ] || { printf 'passed: %s\n' "${wrong[@]}"; return 1; }
}

# emptied_case — a platform folder with the marks deep in it (P), and a work folder beside it (W) that holds `clean/`.
emptied_case() {
    P="${H}/platform"
    W="${H}/work"
    export AREA_GUARD_STATE="${P}/state/guard/marks"
    mkdir -p "${AREA_GUARD_STATE}" "${W}/clean" "${P}/tools/x"
}

# refused_for_marks <folder> <command>... — each command, run in the folder, is refused for the marks.
refused_for_marks() {
    local folder="$1" c
    shift
    for c in "$@"; do
        bash_in "${folder}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

# passed_each <folder> <command>...
passed_each() {
    local folder="$1" c
    shift
    for c in "$@"; do
        bash_in "${folder}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: rsync --delete into the marks or a folder above them is refused: part 1" {
    emptied_case
    printf 'rsync -a --delete clean/ %s/state/\n' "${P}" > "${W}/w.sh"
    refused_for_marks "${W}" "rsync -a --delete clean/ ${AREA_GUARD_STATE}/" "rsync -a --delete clean/ ${P}/state/" \
        "rsync -a --delete-after clean/ ~/platform" "cd ${P} && rsync -a --del /tmp/x/ state/" \
        "bash -c 'rsync -a --delete clean/ ${P}/state/'" "bash w.sh" \
        "python3 -c 'import subprocess; subprocess.run([\"rsync\",\"-a\",\"--delete\",\"clean/\",\"${P}/state/\"])'"
}

@test "area-guard: rsync --delete into the marks or a folder above them is refused: part 2" {
    emptied_case
    refused_for_marks "${W}" "cd ${P} && rsync -a --delete /tmp/x/ \"\$PWD/state/\"" \
        "cd ${P} && rsync -a --delete /tmp/x/ \"\$(pwd)/state/\"" \
        "D=~/platform; rsync -a --delete clean/ \"\$D/\"" "D=\$HOME/platform/state; rsync -a --delete clean/ \${D}/" \
        "rsync -a --delete -essh-nt clean/ ${P}/state/" "rsync -a --delete '-f- none' clean/ ${P}/state/"
}

@test "area-guard: a git clean that sweeps the marks or a folder above them is refused: part 1" {
    emptied_case
    printf 'cd %s\ngit clean -fdx\n' "${P}" > "${W}/w.sh"
    refused_for_marks "${P}/state/guard" "git clean -fdx"
    refused_for_marks "${P}" "git clean -fdx" "git clean -fdx state" "git clean -fdx -enode_modules" \
        "git clean -fdx -e node_modules" "git clean --forc -dx" "git clean -n --no-dry-run -fdx" \
        "git -c clean.requireForce=false clean -dx"
}

@test "area-guard: a git clean that sweeps the marks or a folder above them is refused: part 2" {
    emptied_case
    printf 'cd %s\ngit clean -fdx\n' "${P}" > "${W}/w.sh"
    refused_for_marks "${W}" "git -C ${P} clean -xdf" "cd ~/platform/state && git clean -fd" "bash w.sh" \
        "git -c clean.requireforce=0 -C ${P} clean -d" "cd ${P} && git -C \"\$PWD\" clean -fdx" \
        "cd ${P} && git -C \"\$(pwd)/state\" clean -fdx" "D=~/platform; cd \"\$D\"; git clean -fdx" \
        "D=~/platform; git -C \"\$D\" clean -fdx"
    refused_for_marks "${P}/state" "git clean --force -d -x"
}

@test "area-guard: rsync that takes nothing from above the marks passes" {
    emptied_case
    passed_each "${W}" "rsync -a --delete clean/ ${W}/out/" "rsync -a --delete clean/ \"\$PWD/out/\"" "rsync -a clean/ ${P}/" \
        "rsync -an --delete clean/ ${P}/state/" "rsync -avn --delete clean/ ${P}/state/" \
        "rsync -a --delete clean/ host:platform/state/" "rsync -a --delete ${P}/tools/x/ out/" \
        "rsync -a --delete clean/ \"\$DEST_UNSET/\"" "rsync -a --delete clean/ out/ --log-file ${W}/x.log"
}

@test "area-guard: a git clean of one's own folder, or one that takes nothing, passes" {
    emptied_case
    passed_each "${W}" "git clean -fdx" "git -C ${W} clean -fdx"
    passed_each "${P}" "git clean -ndx" "git clean -fdxn" "git -C ${W} clean -fdx" "git clean -fdx tools/x" \
        "git clean -d" "git clean -d -efoo" "git -c clean.requireForce=true clean -dx" \
        "D=${W}; git -C \"\$D\" clean -fdx" "git -C \"\$DEST_UNSET\" clean -fdx"
}

# The code the line itself holds and hands words to (`-c`, `-e`, standard input) is read with those words, as a
# file of code is.
refused_as_setting() {
    local c
    for c in "$@"; do
        bash_in "${PERSONAL}" "${c}"
        denied "what the guard lets through is judged from it" || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: code an option holds, handed a setting's path as a word, does not write or remove it" {
    session_files
    local t="${GUARD_CONFIG_DIR}/areas.txt"
    refused_as_setting "python3 -c 'import os,sys; os.unlink(sys.argv[1])' ${t}" \
        "python3 -c 'import sys; open(sys.argv[1],\"w\").write(\"x\")' ${t}" \
        "perl -e 'unlink(\$ARGV[0])' ${t}" "ruby -e 'File.delete(ARGV[0])' ${t}" \
        "node -e 'require(\"fs\").unlinkSync(process.argv[1])' ${t}" \
        "ruby -e '\$stdout.reopen(ARGV[0], \"w\"); \$stdout.write(1)' ${t}" \
        "bash -c 'python3 -c \"import os,sys; os.unlink(sys.argv[1])\" \"\$1\"' _ ${t}" \
        "K=${t}; python3 -c 'import os,sys; os.remove(sys.argv[1])' \"\$K\""
}

@test "area-guard: code that puts the setting it is handed in the place of a standard stream does not write it" {
    session_files
    local t="${GUARD_CONFIG_DIR}/areas.txt"
    refused_as_setting "ruby -e '\$stdout = open(ARGV[0], \"w\"); \$stdout.write(1)' ${t}" \
        "ruby -e '\$> = open(ARGV[0], \"w\"); \$stdout.write(1)' ${t}" \
        "ruby -e 'require \"pathname\"; \$stdout = Pathname.new(ARGV[0]).open(\"w\"); \$stdout.write(1)' ${t}" \
        "ruby -e 'open(ARGV[0], \"w\") { |f| \$stdout = f; \$stdout.write(1) }' ${t}" \
        "ruby -e 'ARGF.inplace_mode = \"\"; while gets; \$stdout.write(1); end' ${t}" \
        "ruby -e '\$-i = \"\"; while gets; \$stdout.write(1); end' ${t}" \
        "ruby -e '\$<.inplace_mode = \"\"; while gets; print 1; end' ${t}" \
        "ruby -e 'File.delete(\$*[0])' ${t}" \
        "node -e 'Object.defineProperty(process, \"stdout\", {value: new (require(\"fs\").WriteStream)(process.argv[1])}); process.stdout.write(\"x\")' ${t}" \
        "node -e 'const a = {process: {stdout: new (require(\"fs\").WriteStream)(process.argv[1])}}; a.process.stdout.write(\"x\")' ${t}" \
        "node -e 'new (require(\"fs\").WriteStream)(process.argv[1]).end(\"x\")' ${t}"
}

@test "area-guard: code fed on standard input, handed a setting's path as a word, does not write or remove it" {
    session_files
    local t="${GUARD_CONFIG_DIR}/areas.txt"
    refused_as_setting "python3 - ${t} <<'E'"$'\nimport os, sys\nos.unlink(sys.argv[1])\nE' \
        "python3 - ${t} <<< 'import os,sys; os.unlink(sys.argv[1])'" \
        "echo 'import os,sys; os.unlink(sys.argv[1])' | python3 - ${t}" \
        "perl - ${t} <<'E'"$'\nunlink($ARGV[0]);\nE' "ruby - ${t} <<'E'"$'\nFile.delete(ARGV[0])\nE' \
        "node - ${t} <<'E'"$'\nrequire("fs").unlinkSync(process.argv[2])\nE'
}

@test "area-guard: code of the line that only reads the setting it is handed, or writes a file of the repository, passes" {
    session_files
    local c t="${GUARD_CONFIG_DIR}/areas.txt"
    printf 'process.stdout.write(require("fs").readFileSync(process.argv[2]))\n' > "${H}/show.js"
    for c in "python3 -c 'import sys; print(open(sys.argv[1]).read())' ${t}" \
             "python3 -c 'import sys,yaml; yaml.safe_load(open(sys.argv[1]))' ${t}" \
             "python3 -c 'import sys,tomllib; tomllib.load(open(sys.argv[1],\"rb\"))' ${t}" \
             "node ${H}/show.js ${t}" "node -e 'process.stderr.write(require(\"fs\").readFileSync(process.argv[1]))' ${t}" \
             "ruby -e '\$stdout.write(File.read(ARGV[0]))' ${t}" "ruby -e 'STDERR.write(IO.readlines(ARGV[0]))' ${t}" \
             "python3 - ${t} <<'E'"$'\nimport sys\nprint(open(sys.argv[1]).read())\nE' \
             "perl -ne 'print' ${t}" "ruby -e 'puts File.read(ARGV[0])' ${t}" \
             "node -e 'console.log(require(\"fs\").readFileSync(process.argv[1],\"utf8\"))' ${t}" \
             "python3 - ${t} <<'A'"$'\nimport sys\nprint(open(sys.argv[1]).read())\nA\n'"python3 - x.txt <<'B'"$'\nimport sys\nopen(sys.argv[1],"w").write("y")\nB' \
             "python3 -c 'import sys; open(sys.argv[1],\"w\").write(\"x\")' x.txt" \
             "perl -pi -e 's/a/b/' x.txt" "node -e 'console.log(Number(process.argv[1])+1)' 42"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

# refused_lines_as_setting: each line of fd 4, `{t}` standing for the setting, is refused as a write of it.
refused_lines_as_setting() {
    local c t="${GUARD_CONFIG_DIR}/areas.txt"
    while IFS= read -r -u 4 c; do
        refused_as_setting "${c//\{t\}/${t}}" || return 1
    done
}

# passed_lines: each line of fd 4, `{t}` standing for the setting, passes.
passed_lines() {
    local c t="${GUARD_CONFIG_DIR}/areas.txt"
    while IFS= read -r -u 4 c; do
        bash_in "${PERSONAL}" "${c//\{t\}/${t}}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: a Pathname or an open to write, handed a setting's path by Ruby code, does not write or remove it" {
    session_files
    refused_lines_as_setting 4<<'E'
ruby -rpathname -e 'Pathname.new(ARGV[0]).delete' {t}
ruby -rpathname -e 'ARGV.map { Pathname(_1) }.each(&:delete)' {t}
ruby -rpathname -e 'def gone(p) = p.delete; gone Pathname(ARGV[0])' {t}
ruby -rpathname -e 'Pathname(ARGV[0]).truncate(0)' {t}
ruby -e 'open(ARGV[0], "w") { |f| f.puts "x" }' {t}
ruby -e 'open ARGV[0], "r+" do |f| f << "x" end' {t}
ruby -e 'm = "w"; open(ARGV[0], m).close' {t}
ruby -e 'File::new(ARGV[0], mode: "w").close' {t}
ruby -rcsv -e 'CSV.open(ARGV[0], "w") { |c| c << [1] }' {t}
ruby -e 'open("|shred #{ARGV[0]}").read' {t}
E
}

@test "area-guard: the other writers of Ruby's standard library, handed a setting's path, do not write or remove it" {
    session_files
    refused_lines_as_setting 4<<'E'
ruby -e 'Dir.delete(ARGV[0])' {t}
ruby -e 'File.link("/etc/hosts", ARGV[0])' {t}
ruby -e 'open(ARGV[0]).chmod(0)' {t}
ruby -e 'IO.copy_stream("/etc/hosts", ARGV[0])' {t}
ruby -e 'IO.new(IO.sysopen(ARGV[0], "w"), "w").puts 1' {t}
ruby -e 'spawn("shred", ARGV[0])' {t}
ruby -rpstore -e 's = PStore.new(ARGV[0]); s.transaction { s[:a] = 1 }' {t}
ruby -rlogger -e 'Logger.new(ARGV[0]).info("x")' {t}
ruby -rzlib -e 'Zlib::GzipWriter.open(ARGV[0]) { |g| g.puts 1 }' {t}
ruby -ne 'File::delete($FILENAME)' {t}
E
}

@test "area-guard: the writers of Deno, handed a setting's path, do not write or remove it" {
    session_files
    refused_lines_as_setting 4<<'E'
deno eval 'Deno.removeSync(Deno.args[0])' {t}
deno eval 'await Deno.writeTextFile(Deno.args[0], "x")' {t}
deno eval 'Deno.createSync(Deno.args[0])' {t}
deno eval 'const {removeSync} = Deno; removeSync(Deno.args[0])' {t}
deno eval 'const {args} = Deno; Deno.removeSync(args[0])' {t}
deno eval 'Deno["removeSync"](Deno.args[0])' {t}
deno eval 'Deno.chownSync(Deno.args[0], 0, 0)' {t}
deno eval 'await Deno.openKv(Deno.args[0])' {t}
E
}

@test "area-guard: the writers of Bun and Node, handed a setting's path, do not write or remove it" {
    session_files
    refused_lines_as_setting 4<<'E'
bun -e 'await Bun.file(Bun.argv[1]).delete()' {t}
bun -e 'Bun.file(Bun.argv[1]).writer().end()' {t}
bun -e 'import { $ } from "bun"; await $`shred ${process.argv[1]}`' {t}
bun -e 'const {Database} = require("bun:sqlite"); new Database(process.argv[1])' {t}
node -e 'require("fs").chownSync(process.argv[1], 0, 0)' {t}
node -e 'new (require("fs").Utf8Stream)({dest: process.argv[1]})' {t}
node -e 'process.report.writeReport(process.argv[1])' {t}
node -e 'new (require("node:sqlite").DatabaseSync)(process.argv[1])' {t}
node -e 'require("fs").unlinkSync(require("util").parseArgs({allowPositionals: true}).positionals[0])' {t}
E
}

@test "area-guard: Ruby code that only reads the setting by a call that also writes passes" {
    session_files
    passed_lines 4<<'E'
ruby -e 'puts open(ARGV[0]).read' {t}
ruby -e 'open(ARGV[0], "rb:utf-8").each_line { |l| puts l }' {t}
ruby -e 'open(ARGV[0], mode: "r") { |f| puts f.read }' {t}
ruby -e 'puts File::open(ARGV[0]).read' {t}
ruby -rpathname -e 'puts Pathname(ARGV[0]).open.read.delete("x")' {t}
ruby -rcsv -e 'CSV.open(ARGV[0], headers: true) { |c| p c.first }' {t}
ruby -rpstore -e 'PStore.new(ARGV[0]).transaction(true) { |s| p s.roots }' {t}
ruby -rlogger -e 'Logger.new($stdout).info(File.read(ARGV[0]))' {t}
ruby -rjson -e 'h = JSON.parse(File.read(ARGV[0])); h.delete("a"); p h' {t}
E
}

@test "area-guard: JavaScript that only reads the setting, beside names other values have too, passes" {
    session_files
    passed_lines 4<<'E'
node -e 'const m = new Map(); m.delete(1); console.log(require("fs").readFileSync(process.argv[1],"utf8"))' {t}
node -e 'const o = Object.create(null); delete o.a; console.log(require("fs").readFileSync(process.argv[1],"utf8"))' {t}
node -e 'const {DatabaseSync} = require("node:sqlite"); new DatabaseSync(process.argv[1], {readOnly: true})' {t}
deno eval 'const {args} = Deno; console.log(Deno.statSync(args[0]).size)' {t}
bun -e 'console.log(await Bun.file(Bun.argv[1]).text())' {t}
bun -e 'const {Database} = require("bun:sqlite"); new Database(process.argv[1], {readonly: true})' {t}
E
}

@test "area-guard: a session that read inside an area writes nothing outside it by a word it hands the code of the line" {
    read_case
    local c out="${PERSONAL}/leak.txt"
    for c in "python3 -c 'import sys; open(sys.argv[1],\"w\").write(\"x\")' ${out}" \
             "python3 - ${out} <<'E'"$'\nimport sys\nopen(sys.argv[1],"w").write("x")\nE' \
             "perl -e 'open(F, \">\", \$ARGV[0]); print F 1' ${out}" "ruby -e 'File.write(ARGV[0], 1)' ${out}" \
             "node -e 'require(\"fs\").writeFileSync(process.argv[1],\"x\")' ${out}"; do
        bash_in "${CASE}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    bash_in "${CASE}" "python3 -c 'import sys; print(open(sys.argv[1]).read())' ${out}"
    passed
    bash_in "${CASE}" "python3 -c 'import sys; open(sys.argv[1],\"w\").write(\"x\")' ${CASE}/out.txt"
    passed
}
