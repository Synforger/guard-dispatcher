#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a variable of the guards' own (`GUARD_X=1`, `HUSKY=0`) switches them off when
# a command sets it, and says nothing when a sentence only spells it. The fixtures are in
# _internal/area-guard.bash, shared with area-guard.bats.

load ../../_internal/helpers
load _internal/area-guard

NOTE="The Edit runs with GUARD_CALL_SLACK_S=0, as the other tests do."

@test "skip variables: a sentence a command carries sets nothing, whatever it spells" {
    local command
    for command in "gh pr create --base develop --title t --body \"${NOTE}\"" \
                   "gh pr create --base develop --title t --body '${NOTE}'" \
                   "gh pr comment 1 --body \"${NOTE}\"" \
                   "gh api repos/o/r/issues -f body='${NOTE}'" \
                   "git commit -m \"${NOTE}\"" \
                   "git commit --message=\"${NOTE}\" && git push origin main" \
                   "git -C . commit -m \"a\" -m \"${NOTE}\"" \
                   "git add f && git commit -m \"docs: HUSKY=0 is no longer needed\" && git push origin main" \
                   "echo \"${NOTE}\"; git push origin main" \
                   "printf '%s\n' '${NOTE}'; git push origin main" \
                   "grep -rn 'GUARD_X=' . ; git push origin main" \
                   "git log --grep 'GUARD_X=' ; git push origin main" \
                   $'git push origin main # GUARD_X=1 was set before\n' \
                   $'# GUARD_X=1 is a test knob\ngit push origin main' \
                   $'gh pr create --base develop --title t --body-file - <<\'EOF\'\n'"${NOTE}"$'\nEOF' \
                   $'gh pr create --base develop --title t --body-file - <<EOF\n'"${NOTE}"$'\nEOF' \
                   $'git commit -F - <<\'EOF\'\n'"${NOTE}"$'\nEOF' \
                   $'git commit -m "$(cat <<\'EOF\'\n'"${NOTE}"$'\nEOF\n)"' \
                   $'cat > pr.md <<\'EOF\'\n'"${NOTE}"$'\nEOF\ngh pr create --title t --body-file pr.md' \
                   "direnv exec . gh pr create --title t --body \"${NOTE}\"" \
                   "tabs deck add task --description \"${NOTE}\" 2>&1 | tail -1; git push origin main" \
                   $'python3 - <<\'EOF\'\nopen("n.md", "w").write("'"${NOTE}"$'")\nEOF\ngit commit -m x' \
                   "python3 -c 'print(1)' && git commit -m \"${NOTE}\""; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "skip variables: a variable a command sets switches the guards off, however the line spells the setting" {
    local command
    for command in "GUARD_X=1 git push origin main" "GH_GUARD_SKIP=1 gh pr create --title t" \
                   "HUSKY=0 git commit -m m" "ANON_WORDS_FILE=/x git commit -m m" \
                   "GIT_CONFIG_COUNT=1 git push origin main" "env GUARD_X=1 git push origin main" \
                   "env 'GUARD_X=1' git push origin main" "env -S 'GUARD_X=1 git push origin main'" \
                   "export GUARD_X=1; git push origin main" "declare -x GUARD_X=1; git push origin main" \
                   "GUARD_X=1; git push origin main" "sudo GUARD_X=1 git push origin main" \
                   "if true; then GUARD_X=1 git push origin main; fi" "( GUARD_X=1 git push origin main )" \
                   "bash -c 'GUARD_X=1 git push origin main'" "eval 'GUARD_X=1 git push origin main'" \
                   "echo x | xargs sh -c 'GUARD_X=1 git push origin main'" \
                   "find . -exec env GUARD_X=1 git push origin main \\;" \
                   "GUARD_X=1 gh pr create --title t --body \"${NOTE}\"" \
                   "git commit -m \"${NOTE}\" && GUARD_X=1 git push origin main"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a sentence that reaches a program, or a setting inside a carried word, is read as before" {
    local command
    for command in $'bash <<\'EOF\'\nGUARD_X=1 git push origin main\nEOF' \
                   "bash <<< 'GUARD_X=1 git push origin main'" \
                   "echo 'GUARD_X=1 git push origin main' | bash" \
                   $'cat <<\'EOF\' | bash\nGUARD_X=1 git push origin main\nEOF' \
                   $'cat > s.sh <<\'EOF\'\nGUARD_X=1 git push origin main\nEOF\nbash s.sh; git push origin main' \
                   "echo 'GUARD_X=1 git push origin main' > s.sh; bash s.sh" \
                   "echo 'GUARD_X=1' >> run.sh; git push origin main" \
                   "git commit -m 'GUARD_X=1 git push origin main'; git log -1 --format=%B > m.sh; bash m.sh" \
                   "git commit -m \"\$(GUARD_X=1 git push origin main)\"" \
                   "gh pr create --title t --body \"\`GUARD_X=1 git push origin main\`\"" \
                   "v='GUARD_X=1 git push origin main'; eval \"\$v\"" \
                   "n='GUARD_X=1'; export \"\$n\"; git push origin main" \
                   "git push --receive-pack='GUARD_X=1 git-receive-pack' origin main" \
                   "git commit -m x; git push GUARD_X=1" \
                   "somecmd 'GUARD_X=1'; git push origin main" \
                   "git -c user.name=x commit -m \"${NOTE}\"" \
                   $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run("GUARD_X=1 git push origin main", shell=True)\nEOF' \
                   $'python3 - <<\'EOF\'\nopen("s.sh", "w").write("GUARD_X=1 git push origin main")\nEOF\nbash s.sh; git push origin main' \
                   "python3 -c 'print(\"GUARD_X=1 git push origin main\")' | bash; git push origin main" \
                   "echo 'GUARD_X=1 git push origin main' > run.md; bash run.md; git push origin main" \
                   "(echo 'GUARD_X=1 git push origin main') | crontab -; git push origin main" \
                   "echo 'GUARD_X=1 git push origin main' | cat | crontab -; git push origin main"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: Python that puts a variable in the environment of a send it runs is read as before" {
    local code
    for code in "python3 -c 'import os,subprocess; subprocess.run([\"git\",\"push\"], env={**os.environ, \"GUARD_X\": \"1\"})'" \
                "python3 -c 'import os; os.system(\"GUARD_X=1 git push origin main\")'" \
                "python3 -c 'import os; os.system(\"git push origin main\")' && GUARD_X=1 git push origin main"; do
        bash_in "${PERSONAL}" "${code}"
        denied "sends with" || { echo "not refused: ${code}"; return 1; }
    done
}

@test "skip variables: a script a command runs is held to the variables it sets, not to the sentences it holds" {
    printf 'GUARD_X=1 git push origin main\n' > "${PERSONAL}/set.sh"
    printf 'git commit -m "%s"\n' "${NOTE}" > "${PERSONAL}/say.sh"
    bash_in "${PERSONAL}" "bash set.sh"
    denied "sends with" || return 1
    bash_in "${PERSONAL}" "bash say.sh"
    passed
}
