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

@test "skip variables: a text xargs reads is the words of the env or shell it runs, so a variable in it is set" {
    local command
    for command in "echo GUARD_X=1 git push origin main | xargs env" \
                   "printf 'GUARD_X=1 git push origin main' | xargs env" \
                   "echo 'GUARD_X=1 git push origin main' | xargs env" \
                   "echo GUARD_X=1 | xargs -I{} env {} git push origin main" \
                   "echo GUARD_X=1 | xargs -I {} env {} git commit -m m" \
                   "echo 'git push origin main' | xargs -I{} env GUARD_X=1 {}" \
                   "echo 'GUARD_X=1 git push origin main' | xargs -I{} sh -c '{}'" \
                   "echo GUARD_X=1 | xargs -I{} bash -c 'export {}; git push origin main'" \
                   "echo GUARD_X=1 git push origin main | xargs nohup env" \
                   "echo GUARD_X=1 git push origin main | xargs sudo env" \
                   "printf 'GUARD_X=1\\0git\\0push\\0origin\\0main\\0' | xargs -0 env" \
                   "xargs env <<< 'GUARD_X=1 git push origin main'" \
                   "echo GH_GUARD_SKIP=1 gh pr create --title t | xargs env" \
                   "echo HUSKY=0 git commit -m m | xargs env" \
                   "echo GIT_CONFIG_COUNT=1 git push origin main | xargs env" \
                   "parallel -j1 env {} git push origin main ::: GUARD_X=1"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a command that makes a variable without writing its value, or exports its name, sets it" {
    local command
    for command in "printf -v GUARD_X 1; export GUARD_X; git push origin main" \
                   "printf -v 'GUARD_X' %s 1; export GUARD_X; git push origin main" \
                   "read GUARD_X <<< 1; export GUARD_X; git push origin main" \
                   "IFS= read -r GUARD_X <<< 1; export GUARD_X; git push origin main" \
                   "read -p x -r GUARD_X <<< 1; export GUARD_X; git push origin main" \
                   "mapfile -t GUARD_X <<< 1; export GUARD_X; git push origin main" \
                   "readarray GUARD_X <<< 1; export GUARD_X; git push origin main" \
                   "declare GUARD_X; export GUARD_X; git push origin main" \
                   "for GUARD_X in 1; do export GUARD_X; git push origin main; done" \
                   "getopts a GUARD_X -a; export GUARD_X; git push origin main" \
                   "declare -x GUARD_X; git push origin main" \
                   "declare -gx GUARD_X; git push origin main" \
                   "typeset -x GUARD_X; git push origin main" \
                   "export GUARD_X; git push origin main" \
                   "export A GUARD_X B; git push origin main" \
                   "export -- GUARD_X; git push origin main" \
                   "set -a; printf -v GUARD_X 1; git push origin main" \
                   "set -o allexport; read GUARD_X <<< 1; git push origin main" \
                   "set -a; GUARD_X+=1; git push origin main" \
                   "set -a; : \${GUARD_X:=1}; git push origin main" \
                   "bash -c 'printf -v GUARD_X 1; export GUARD_X; git push origin main'" \
                   "eval 'printf -v GUARD_X 1; export GUARD_X'; git push origin main" \
                   "read GH_GUARD_SKIP <<< 1; export GH_GUARD_SKIP; gh pr create --title t" \
                   "read HUSKY <<< 0; export HUSKY; git commit -m m" \
                   "printf -v ANON_WORDS_FILE /x; export ANON_WORDS_FILE; git commit -m m" \
                   "read GIT_CONFIG_COUNT <<< 1; export GIT_CONFIG_COUNT; git push origin main"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a variable the command does not set, or a text that only names it, passes where it did" {
    local command
    for command in "echo FOO=1 git push origin main | xargs env" \
                   "echo GUARD_X=1 | xargs cat" \
                   "echo GUARD_X=1 ls | xargs env" \
                   "find tests -name '*.bats' | xargs env GUARD_CALL_SLACK_S=0 bats" \
                   "git ls-files 'tests/*.bats' | xargs env GUARD_CALL_SLACK_S=0 bats" \
                   "ls tests | xargs -I{} sh -c 'GUARD_CALL_SLACK_S=0 bats tests/{}'" \
                   "export FOO; git push origin main" \
                   "read FOO <<< 1; export FOO; git push origin main" \
                   "printf -v FOO 1; export FOO; git push origin main" \
                   "read MY_GUARD_X <<< 1; export MY_GUARD_X; git push origin main" \
                   "unset GUARD_X; git push origin main" \
                   "env -u GUARD_X git push origin main" \
                   "echo GUARD_X; git push origin main" \
                   "echo 'printf -v GUARD_X 1; export GUARD_X'; git push origin main" \
                   "grep -n GUARD_X README.md; git push origin main" \
                   "git commit -m 'export GUARD_X' && git push origin main" \
                   "git commit -m 'read GUARD_X and printf -v GUARD_X'" \
                   "gh pr create --title t --body 'run export GUARD_X first'"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "skip variables: a text that spells a send with the variable in front of it is read, though no command of the line runs it" {
    local command
    for command in "alias p='GUARD_X=1 git push origin main'; p" \
                   "alias p='GH_GUARD_SKIP=1 gh pr create --title t'; p" \
                   "eval \"\$(echo GUARD_X=1 git push origin main)\"" \
                   "bash -c \"\$(echo GUARD_X=1 git push origin main)\"" \
                   "git -c alias.p='!GUARD_X=1 git push origin main' p" \
                   "git config alias.p '!GUARD_X=1 git push origin main'; git p" \
                   "ssh host 'GUARD_X=1 git push origin main'" \
                   "ssh host 'HUSKY=0 git commit -m m'" \
                   "echo 'GUARD_X=1 git push origin main' | crontab -" \
                   "(echo 'GUARD_X=1 git push origin main') | bash" \
                   "bash < <(echo 'GUARD_X=1 git push origin main')" \
                   "python3 -c 'print(\"GUARD_X=1 git push origin main\")' | bash" \
                   "python3 -c 'print(\"GUARD_X=1 git push origin main\")' > s.sh; sh s.sh" \
                   $'python3 - <<\'EOF\'\nopen("s.sh", "w").write("GUARD_X=1 git push origin main")\nEOF\nbash s.sh'; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: code that puts a variable in its own environment and spells a send is refused, whichever folder it commits in" {
    local command
    for command in "python3 -c 'import os,subprocess; os.environ[\"GUARD_X\"]=\"1\"; subprocess.run([\"git\",\"push\",\"origin\",\"x\"])'" \
                   $'python3 - <<\'EOF\'\nimport os, subprocess\nos.environ["GUARD_X"]="1"\nsubprocess.run(["git","push","origin","x"])\nEOF' \
                   "python3 -c 'import subprocess; subprocess.run([\"git\",\"push\"], env=dict(GUARD_X=\"1\"))'" \
                   "node -e \"process.env.GUARD_X='1'; require('child_process').execSync('git push origin x')\"" \
                   "node -e \"require('child_process').execSync('git push', {env: {GUARD_X: '1'}})\"" \
                   "perl -e '\$ENV{GUARD_X}=1; system(\"git push origin x\")'" \
                   "ruby -e 'ENV[\"GUARD_X\"]=\"1\"; system(\"git push origin x\")'" \
                   "python3 -c 'import os,subprocess; os.environ[\"GIT_CONFIG_NOSYSTEM\"]=\"1\"; subprocess.run([\"git\",\"commit\",\"-m\",\"m\"])'" \
                   "export \"GUARD_\$X=1\"; git push origin main" \
                   "X=CALL; export \"GUARD_\${X}_S=1\"; git push origin main"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a spelled send a command only carries, or a variable kept apart from the send, passes" {
    local command
    for command in "git commit -m 'GUARD_X=1 git push origin main'" \
                   "echo 'GUARD_X=1 git push origin main'" \
                   "gh pr create --title t --body 'run GUARD_X=1 git push origin main first'" \
                   "grep -rn 'GUARD_X=1 git push' ." \
                   "GUARD_CALL_SLACK_S=0 bats -f 'git push is refused' tests/a.bats" \
                   "GUARD_WORK_FOLDER=/x python3 probe.py 'git commit -m x'" \
                   "GUARD_CALL_SLACK_S=0 bats tests/a.bats" \
                   "env GUARD_WORK_FOLDER=/x python3 -c 'import subprocess; subprocess.run([\"git\", \"status\"])'" \
                   "python3 -c 'import os,subprocess; os.environ[\"FOO\"]=\"1\"; subprocess.run([\"git\",\"push\"])'" \
                   "export \"FOO_\$X=1\"; echo done"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "skip variables: a variable a command hands to code is set for the sends that code runs" {
    local command
    printf 'import subprocess\nsubprocess.run(["git", "push", "origin", "main"])\n' > "${PERSONAL}/push.py"
    printf 'git push origin main\n' > "${PERSONAL}/push.sh"
    for command in "env GUARD_X=1 python3 -c 'import subprocess; subprocess.run([\"git\",\"push\",\"origin\",\"main\"])'" \
                   "GUARD_X=1 python3 -c 'import subprocess; subprocess.run([\"git\",\"push\",\"origin\",\"main\"])'" \
                   "export GUARD_X=1; python3 -c 'import os; os.system(\"git push origin main\")'" \
                   "HUSKY=0 python3 -c 'import subprocess; subprocess.run([\"git\",\"commit\",\"-m\",\"m\"])'" \
                   $'GUARD_X=1 python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run(["git", "push", "origin", "main"])\nEOF' \
                   "GUARD_X=1 python3 push.py" "env GUARD_X=1 python3 push.py" \
                   "GUARD_X=1 bash push.sh" "env GUARD_X=1 sh push.sh" "GH_GUARD_SKIP=1 bash -c 'bash push.sh'"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: code of another language that spells a send, run with a variable handed to it, is refused" {
    local command
    printf 'require("child_process").execSync("git push origin x")\n' > "${PERSONAL}/push.js"
    for command in "GUARD_X=1 node -e \"require('child_process').execSync('git push origin x')\"" \
                   "env GUARD_X=1 node -e \"require('child_process').execSync('git push origin x')\"" \
                   "GUARD_X=1 perl -e 'system(\"git push origin x\")'" \
                   "env HUSKY=0 ruby -e 'system(\"git commit -m x\")'" \
                   "GUARD_X=1 node push.js"; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a git config handed to code passes where it makes a repository in a new folder, as in a shell" {
    local command
    printf 'T="$(mktemp -d)"; git init -q "$T/r"; git -C "$T/r" commit -q --allow-empty -m x\n' > "${PERSONAL}/made.sh"
    printf 'import subprocess\nsubprocess.run("T=$(mktemp -d); git init -q $T/r; git -C $T/r commit -q --allow-empty -m x", shell=True)\n' > "${PERSONAL}/made.py"
    for command in 'T="$(mktemp -d)"; git init -q "$T/r"; GIT_CONFIG_GLOBAL=/dev/null git -C "$T/r" commit -q --allow-empty -m x' \
                   "GIT_CONFIG_GLOBAL=/dev/null bash made.sh" \
                   "GIT_CONFIG_GLOBAL=/dev/null python3 made.py" \
                   "env GIT_CONFIG_GLOBAL=/dev/null python3 made.py"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "skip variables: a git config handed to code is set for a send that reaches a repository that is not new, as in a shell" {
    local command
    for command in "GIT_CONFIG_GLOBAL=/dev/null git -C ${PERSONAL} commit -m x" \
                   "GIT_CONFIG_GLOBAL=/dev/null python3 -c 'import subprocess; subprocess.run([\"git\", \"push\"])'" \
                   "GIT_CONFIG_GLOBAL=/dev/null node -e \"require('child_process').execSync('git commit -m x')\""; do
        bash_in "${PERSONAL}" "${command}"
        denied "sends with" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "skip variables: a variable handed to code that runs no send passes" {
    local command
    for command in "GUARD_WORK_FOLDER=/x python3 -c 'print(1)'" \
                   "env GUARD_X=1 python3 -c 'import subprocess; subprocess.run([\"git\", \"status\"])'" \
                   "GUARD_X=1 python3 -c 'print(\"git push\")'" \
                   "GUARD_X=1 node -e 'console.log(1)'" \
                   "GUARD_WORK_FOLDER=/x python3 -c 'import subprocess; subprocess.run([\"git\", \"log\", \"-1\"])'"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}
