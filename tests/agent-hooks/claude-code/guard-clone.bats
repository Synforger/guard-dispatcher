#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — the guard's deployed clone is written only by the guard's own
# deployment: no write or removal passes, with or without marks, but what a program of the guard's own writes as
# it runs while it holds what origin/develop holds; a git is refused when it changes the working tree, the index,
# HEAD, the settings or a ref the deployment reads (develop, origin/develop), and every other ref, the
# deployment's own git and every read pass.
#
# A throwaway HOME holds a clone of the guard (`~/.git-hooks/scripts` leads into it, as the bootstrap links
# it), a worktree of it beside the clone, and an ordinary repository.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    G="${H}/tools/guard"
    WT="${H}/tools/guard.worktrees/feature"
    OTHER="${H}/repos/other"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER AGENT_PLATFORM_ROOT
    mkdir -p "${H}/hooks"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    mkdir -p "${G}/scripts" "${G}/agent-hooks" "${H}/.git-hooks" "${OTHER}" "${H}/pub"
    git init -q "${G}"
    git -C "${G}" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m first
    git -C "${G}" branch -M develop
    git init -q --bare "${H}/pub/guard.git"
    git -C "${G}" remote add origin "${H}/pub/guard.git"
    git -C "${G}" push -q origin develop
    git -C "${G}" fetch -q origin
    git -C "${G}" worktree add -q -b feature "${WT}"
    git init -q "${OTHER}"
    ln -s "${G}/scripts" "${H}/.git-hooks/scripts"
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '{}\n' > "${G}/agent-hooks/cache.json"
}

# agent <tool> <key> <value> [cwd] — run the hook on one tool call of a session that has read nothing.
agent() {
    local event
    event="$(jq -n --arg tool "$1" --arg key "$2" --arg value "$3" --arg cwd "${4:-${H}}" \
        '{session_id: "s1", tool_name: $tool, tool_input: {($key): $value}, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
bash_in() { agent Bash command "$2" "$1"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
refused_as_clone() { denied && [[ "${output}" == *"written only by the guard's own deployment"* ]]; }

@test "guard clone: a write, a removal or a move into the clone is refused, in any form that names it" {
    local c
    for c in "echo x > ${G}/a.txt" "echo x >> ${G}/agent-hooks/area-guard.py" "cp /etc/hosts ${G}/a.txt" \
             "echo x | tee ${G}/a.txt" "touch ${G}/a.txt" "mv /etc/hosts ${G}/a.txt" "rm ${G}/agent-hooks/cache.json" \
             "echo '{}' > ${G}/agent-hooks/cache.json" "mkdir -p ${G}/agent-hooks/__pycache__ && : > ${G}/agent-hooks/__pycache__/x.pyc" \
             "cd ${G} && echo x > a.txt" "bash -c 'echo x > ${G}/a.txt'" \
             "python3 -c \"open('${G}/a.py','w').write('x')\"" "sed -i '' s/a/b/ ${G}/agent-hooks/cache.json" \
             "ln -s /etc/hosts ${G}/link" "tar cf ${G}/a.tar ." "tar -czf ${G}/a.tgz ." "zip ${G}/a.zip a" "zip -r ${G}/a.zip ."; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
    agent Write file_path "${G}/agent-hooks/new.py"; refused_as_clone
    agent Edit file_path "${G}/agent-hooks/cache.json"; refused_as_clone
}

@test "guard clone: the clone's folder is refused for every session, with a mark or none" {
    printf 'client ~/org/clients/acme\ncompany ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/org/clients/acme"
    printf 'x\n' > "${H}/org/clients/acme/m.md"
    agent Read file_path "${H}/org/clients/acme/m.md"
    passed
    bash_in "${H}" "echo x > ${G}/a.txt"
    denied
}

@test "guard clone: what is not the clone is written: a worktree beside it, another repository, the temporary folder" {
    local c
    for c in "echo x > ${WT}/a.txt" "cp /etc/hosts ${WT}/a.txt" "rm ${WT}/a.txt" "echo x > ${OTHER}/a.txt" \
             "echo x > ${G}.worktrees/b.txt" "echo x > ${TMPDIR:-/tmp}/guard-clone-probe" \
             "cd ${WT} && echo x > a.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    agent Write file_path "${WT}/new.py"; passed
}

@test "guard clone: a git that changes the clone's working tree, index, HEAD, settings or remotes is refused" {
    local c
    for c in "git -C ${G} checkout FETCH_HEAD -- a.txt" "git -C ${G} restore --source=FETCH_HEAD a.txt" \
             "git -C ${G} pull /tmp/x develop" "git -C ${G} commit --allow-empty -m x" "git -C ${G} switch feature" \
             "git -C ${G} reset --hard HEAD~1" "git -C ${G} reset --hard origin/other" "git -C ${G} checkout -b trial" \
             "git -C ${G} checkout -B trial origin/develop" "git -C ${G} merge origin/develop" \
             "git -C ${G} merge --ff-only other" "git -C ${G} stash" "git -C ${G} stash pop" "git -C ${G} clean -fd" \
             "git -C ${G} add -A" "git -C ${G} rebase develop" "git -C ${G} apply /tmp/x.patch" \
             "git -C ${G} bisect start" "git -C ${G} replace HEAD HEAD~1" \
             "git -C ${G} config core.hooksPath /dev/null" "git -C ${G} config --unset core.bare" \
             "git -C ${G} remote set-url origin /tmp/x" "git -C ${G} remote add other /tmp/x" \
             "git -C ${G} remote rename origin old" "git -C ${G} remote remove origin"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a git that writes a ref the deployment reads, or a fetch that runs or redirects, is refused" {
    local c
    # develop, origin/develop and HEAD, and a tag or a branch git would take one of those names for first
    for c in "git -C ${G} branch -f develop HEAD~1" "git -C ${G} branch -D develop" "git -C ${G} branch -m develop old" \
             "git -C ${G} branch -m renamed" "git -C ${G} branch -M other develop" "git -C ${G} branch origin/develop" \
             "git -C ${G} branch -rd origin/develop" "git -C ${G} branch -u origin/other" \
             "git -C ${G} tag develop" "git -C ${G} tag -f origin/develop HEAD" \
             "git -C ${G} update-ref refs/remotes/origin/develop HEAD" "git -C ${G} update-ref refs/heads/develop HEAD~1" \
             "git -C ${G} update-ref -d refs/remotes/origin/develop" "git -C ${G} update-ref HEAD HEAD~1" \
             "git -C ${G} update-ref develop HEAD" "git -C ${G} update-ref --stdin" \
             "git -C ${G} symbolic-ref HEAD refs/heads/feature" \
             "git -C ${G} fetch /tmp/x develop:refs/remotes/origin/develop" \
             "git -C ${G} fetch origin develop:refs/remotes/origin/develop" "git -C ${G} fetch origin +other:develop" \
             "git -C ${G} fetch origin other:refs/heads/develop" "git -C ${G} fetch origin 'refs/heads/*:refs/heads/*'" \
             "git -C ${G} fetch origin tag develop" "git -C ${G} worktree add -B develop ${H}/tools/guard.worktrees/d" \
             "git -C ${G} worktree add -f ${H}/tools/guard.worktrees/d develop" \
             "git -C ${G} fetch -u origin develop" "git -C ${G} fetch --upload-pack=/tmp/x origin" \
             "git -C ${G} fetch --refmap=x origin develop" "git -C ${G} fetch --set-upstream origin other"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a ref the deployment does not read is made and removed in the clone" {
    local c
    for c in "git -C ${G} branch trial" "git -C ${G} branch -D feature/x" "git -C ${G} branch -c copy" \
             "git -C ${G} tag v1.2.3 HEAD" "git -C ${G} tag -d v1.2.3" "git -C ${G} tag -a v1 -m develop HEAD" \
             "git -C ${G} update-ref refs/heads/other HEAD" "git -C ${G} update-ref -d refs/remotes/pr/5" \
             "git -C ${G} fetch -q origin pull/5/head:refs/remotes/pr/5" "git -C ${G} fetch origin +develop:other" \
             "git -C ${G} fetch /tmp/x develop" "git -C ${G} push -q origin v1.2.3" "git -C ${G} push -q origin --delete feature/x" \
             "git -C ${G} worktree remove ${WT}" "git -C ${G} worktree prune" "git -C ${G} gc --auto" "git -C ${G} prune" \
             "git -C ${G} notes add -m x" "git -C ${G} reflog expire --all"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a git told to run in the clone by a folder, a git dir, a work tree or the environment is refused" {
    local c
    for c in "cd ${G} && git commit --allow-empty -m x" "cd ${G}/agent-hooks && git checkout -b trial" \
             "git --git-dir=${G}/.git update-ref refs/heads/develop HEAD" "git --git-dir ${G}/.git commit --allow-empty -m x" \
             "git --git-dir=${G}/.git --work-tree=${G} checkout -- ." "GIT_DIR=${G}/.git git commit --allow-empty -m x" \
             "export GIT_WORK_TREE=${G}; git checkout -- ." "(cd ${G} && git reset --hard HEAD~1)" \
             "bash -c 'git -C ${G} commit --allow-empty -m x'" "env -C ${G} git commit --allow-empty -m x" \
             "W=${G}; git -C \$W checkout -b trial"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: the deployment's own git, and any fetch of origin, pass in the clone" {
    local c
    for c in "git -C ${G} fetch -q origin develop" "git -C ${G} fetch origin" "git -C ${G} fetch --quiet origin develop" \
             "git -C ${G} fetch -q" "git -C ${G} fetch" "git -C ${G} fetch -q origin feature/other" "git -C ${G} fetch --prune" \
             "git -C ${G} checkout -q -B develop origin/develop" "git -C ${G} checkout -B develop origin/develop" \
             "git -C ${G} reset --hard origin/develop" "git -C ${G} merge --ff-only origin/develop" \
             "git -C ${G} push origin develop" "git -C ${G} worktree list" \
             "git -C ${G} worktree add -q -b other ${H}/tools/guard.worktrees/other" \
             "git -C ${G} worktree add -b feature/y ${H}/tools/guard.worktrees/y origin/develop"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a git that only reads passes in the clone" {
    local c
    for c in "git -C ${G} status --porcelain" "git -C ${G} log --oneline origin/develop..develop" "git -C ${G} log -1 --format=%h" \
             "git -C ${G} diff" "git -C ${G} rev-parse HEAD" "git -C ${G} show HEAD" "git -C ${G} ls-files" \
             "git -C ${G} config --get remote.origin.url" "git -C ${G} config remote.origin.url" "git -C ${G} config --list" \
             "git -C ${G} branch --show-current" "git -C ${G} branch --list" "git -C ${G} branch -vv" "git -C ${G} tag --list" \
             "git -C ${G} stash list" "git -C ${G} remote -v" "git -C ${G} remote show origin" "git -C ${G} blame a.txt" \
             "cd ${G} && git status" "git --git-dir=${G}/.git log -1"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a worktree's own tree, index and HEAD, another repository and a folder not told are not the clone's" {
    local c
    for c in "git -C ${WT} commit --allow-empty -m x" "git -C ${WT} checkout -b trial" "git -C ${OTHER} commit --allow-empty -m x" \
             "cd ${WT} && git reset --hard HEAD~0" "git -C ${WT} merge origin/develop" "git -C ${WT} push -u origin feature" \
             "git -C ${WT} branch -D feature/x" "git -C ${WT} branch -m renamed" "git -C ${WT} stash" \
             "git -C ${WT} fetch -q origin" "git -C ${G} worktree remove ${WT}" "git -C \"\$X\" commit --allow-empty -m x"; do
        bash_in "${H}" "${c}"
        if [[ "${c}" == *'$X'* ]]; then denied; else passed; fi || { echo "unexpected: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a git in a worktree of the clone that changes what the worktree shares with it is refused" {
    local c
    for c in "git -C ${WT} config core.hooksPath /dev/null" "git -C ${WT} remote set-url origin /tmp/x" \
             "git -C ${WT} branch -f develop HEAD" "git -C ${WT} branch -D develop" \
             "git -C ${WT} update-ref refs/remotes/origin/develop HEAD" "git -C ${WT} fetch origin +other:develop" \
             "git -C ${WT} tag origin/develop" "git -C ${WT} checkout -B develop origin/develop" \
             "git -C ${WT} switch --ignore-other-worktrees develop" "git -C ${WT} replace HEAD HEAD~1" \
             "cd ${WT} && git branch -f develop HEAD"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a name holding a variable set to mktemp is a new file; any other value not shown stands in the clone" {
    bash_in "${G}" "cd ${G} && T=\$(mktemp) && echo x > \"\$T\""; passed
    bash_in "${G}" "cd ${G} && D=\$(mktemp -d) && echo x > \"\$D/out\""; passed
    bash_in "${G}" "cd ${G} && X=\$(echo y); echo x > \"\$X\""; refused_as_clone
    # a name made under the new folder lies in it; one that leaves it by .. stands in the clone
    bash_in "${G}" "cd ${G} && D=\$(mktemp -d); f=\"\$D/\${n}.yml\"; echo x > \"\$f\""; passed
    bash_in "${G}" "cd ${G} && D=\$(mktemp -d); f=\"\$D/../../\${n}\"; echo x > \"\$f\""; refused_as_clone
    # TMPDIR named by the command may move where mktemp makes it
    bash_in "${G}" "cd ${G} && TMPDIR=${G} T=\$(mktemp) && echo x > \"\$T\""; refused_as_clone
    bash_in "${G}" "cd ${G} && echo x > \"\$UNSET_NAME\""; refused_as_clone
    [[ "${output}" == *'guard/$UNSET_NAME'* ]]          # the refusal shows the path as it was counted
    # TMPDIR a command only reads is the environment's: a log under it, written from the clone, is not the clone's
    export TMPDIR="${BATS_TEST_TMPDIR}/tmp"
    mkdir -p "${TMPDIR}"
    bash_in "${G}" "LOG=\"\${TMPDIR:-/tmp}/update.log\"; : > \"\${LOG}\"; git fetch -q origin 2>> \"\${LOG}\""; passed
    bash_in "${G}" "echo x >> \"\$TMPDIR/update.log\""; passed
    bash_in "${G}" "TMPDIR=${G}; LOG=\"\${TMPDIR:-/tmp}/update.log\"; : > \"\${LOG}\""; refused_as_clone
    bash_in "${G}" "export TMPDIR=. && echo x > \"\${TMPDIR}/update.log\""; refused_as_clone
}

@test "guard clone: a script that takes the clone as a variable is read as the deployment reads it" {
    cat > "${H}/update.sh" <<'SCRIPT'
#!/usr/bin/env bash
set -uo pipefail
GUARD_CLONE="${GUARD_CLONE:-$(cd -P "$HOME/.git-hooks/scripts" 2>/dev/null && cd .. && pwd)}"
git -C "${GUARD_CLONE}" fetch -q origin develop || exit 1
[ -z "$(git -C "${GUARD_CLONE}" log --oneline origin/develop..develop 2>/dev/null)" ] || exit 1
[ -z "$(git -C "${GUARD_CLONE}" status --porcelain)" ] || exit 1
git -C "${GUARD_CLONE}" checkout -q -B develop origin/develop || exit 1
git -C "${GUARD_CLONE}" log -1 --format='%h %s'
SCRIPT
    cat > "${H}/rewrite.sh" <<'SCRIPT'
#!/usr/bin/env bash
git -C "${GUARD_CLONE}" checkout FETCH_HEAD -- a.txt
SCRIPT
    # the clone told by the line that runs it: the script's git is judged there
    bash_in "${H}" "GUARD_CLONE=${G} bash ${H}/update.sh"; passed
    bash_in "${H}" "GUARD_CLONE=${G} bash ${H}/rewrite.sh"; refused_as_clone
    # the clone the script finds at run time is a folder only the run knows: it is not told to the hook
    bash_in "${H}" "bash ${H}/update.sh"; passed
    bash_in "${H}" "GUARD_CLONE=${G} bash ${H}/update.sh"; passed
}

@test "guard clone: a subcommand the guard does not know, or a setting given for the call, is refused but in a read" {
    local c
    for c in "git -C ${G} fast-import --quiet" "printf 'reset refs/tags/origin/develop\nfrom HEAD\n\n' | git -C ${G} fast-import" \
             "git -C ${G} -c alias.t=tag t origin/develop HEAD" "git -C ${G} t origin/develop HEAD" \
             "git -C ${G} -c 'remote.origin.fetch=+refs/heads/*:refs/tags/origin/*' fetch origin" \
             "git -C ${G} --config-env=remote.origin.fetch=SPEC fetch origin" "git -C ${G} archive -o ${G}/a.tar HEAD" \
             "git -C ${G} archive --remote=. --exec=x HEAD" \
             "git -C ${WT} fast-import --quiet"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "git -C ${G} fast-import --quiet"
    [[ "${output}" == *"the guard does not know what it changes"* ]]
    for c in "git -C ${G} -c core.pager=cat log -1" "git -C ${G} -c color.ui=never status" \
             "git -C ${G} config get user.name" "git -C ${G} config list" "git -C ${G} config get --all remote.origin.fetch" \
             "git -C ${G} for-each-ref" "git -C ${G} ls-remote origin" "git -C ${G} maintenance run --task=gc" \
             "git -C ${G} archive HEAD | tar -t" "git -C ${G} archive --format=tar --prefix=x/ HEAD > /dev/null"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: what a real git showed moves develop or makes origin/develop resolve elsewhere is refused" {
    git -C "${OTHER}" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m x
    git -C "${OTHER}" remote add guard "${G}"
    local c
    # a worktree's HEAD pointed at develop (a commit there moves it), and a worktree's pull into a ref the deployment reads
    for c in "git -C ${WT} symbolic-ref HEAD refs/heads/develop" "git -C ${WT} pull origin develop:refs/tags/origin/develop" \
             "git -C ${WT} pull --refmap=x origin develop" \
             "git -C ${G} config edit" "git -C ${G} config set x.y 1" "git -C ${G} config unset user.name" \
             "git -C ${G} branch -f Develop HEAD" "git -C ${G} tag ORIGIN/DEVELOP HEAD" "git -C ${G} update-ref REFS/HEADS/DEVELOP HEAD" \
             "git -C ${OTHER} push ${G} HEAD:refs/tags/origin/develop" "git -C ${OTHER} push file://${G} HEAD:refs/tags/x" \
             "git -C ${OTHER} push guard HEAD:refs/heads/other" "git -C ${OTHER} push ${WT} HEAD:refs/heads/x" \
             "cd ${G} && git push . HEAD:refs/tags/origin/develop"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
    # the worktree's own pull, and a push to origin from another repository
    for c in "git -C ${WT} pull origin develop" "git -C ${WT} pull --rebase origin develop" \
             "git -C ${OTHER} push ${H}/pub/guard.git HEAD:refs/heads/other"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

# deploy <path> <body> — place a file of code in the clone as the deployment would: committed and on origin/develop.
deploy() {
    mkdir -p "$(dirname "${G}/$1")"
    printf '%s\n' "$2" > "${G}/$1"
    git -C "${G}" add "$1"
    git -C "${G}" -c user.name=t -c user.email=t@example.invalid commit -q -m "add $1"
    git -C "${G}" push -q origin develop
    git -C "${G}" fetch -q origin
}

@test "guard clone: a program of the guard's own, as the deployment placed it, writes the clone as it runs" {
    deploy scripts/doctor.sh "echo '{}' > ${G}/agent-hooks/cache.json"
    deploy agent-hooks/tool.py "open('${G}/agent-hooks/cache.json', 'w').write('{}')"
    local c
    for c in "cd ${G} && bash scripts/doctor.sh" "bash ${G}/scripts/doctor.sh" "cd ${G}/scripts && bash ./doctor.sh" \
             "python3 ${G}/agent-hooks/tool.py words" "cd ${G} && python3 agent-hooks/tool.py --summary"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    # the command line's own words still write the clone
    for c in "cd ${G} && bash scripts/doctor.sh > out.txt" "bash ${G}/scripts/doctor.sh && echo x > ${G}/a.txt" \
             "python3 ${G}/agent-hooks/tool.py > ${G}/agent-hooks/log.txt"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: the guard's scanner, as the deployment placed it, runs from elsewhere on a repository it is told" {
    deploy scanners/corpus/corpus-scan.py "open('${G}/scanners/corpus/.cache.json', 'w').write('{}')"
    mkdir -p "${H}/scratch" "${H}/org/notes"
    git init -q "${H}/org/notes"
    bash_in "${H}/scratch" "python3 ${G}/scanners/corpus/corpus-scan.py --repo ${OTHER} --summary"; passed
    bash_in "${H}/scratch" "cat >> ${H}/org/notes/ignore.txt <<'EOF'
build/
EOF
python3 ${G}/scanners/corpus/corpus-scan.py --repo ${H}/org/notes"; passed
}

@test "guard clone: a file of the clone that origin/develop does not hold as it is, is read as any code" {
    deploy scripts/doctor.sh "echo '{}' > ${G}/agent-hooks/cache.json"
    printf '# changed by hand\n' >> "${G}/scripts/doctor.sh"
    bash_in "${H}" "bash ${G}/scripts/doctor.sh"; refused_as_clone
    # held by the clone's develop but not by origin/develop
    printf "open('%s/agent-hooks/cache.json', 'w')\n" "${G}" > "${G}/agent-hooks/local.py"
    git -C "${G}" add agent-hooks/local.py
    git -C "${G}" -c user.name=t -c user.email=t@example.invalid commit -q -m local
    bash_in "${H}" "python3 ${G}/agent-hooks/local.py"; refused_as_clone
    # a script outside the clone that writes it is the agent's
    printf "echo x > %s/a.txt\n" "${G}" > "${H}/write.sh"
    bash_in "${H}" "bash ${H}/write.sh"; refused_as_clone
}

@test "guard clone: the merge of a pull request run from the clone tags, pushes and cleans up" {
    # the git the merge tool runs after the merge (pr-land.sh): fetch the base, tag the merge, push the tag,
    # remove the merged branch from origin and here; it reads its words in a loop and writes a temporary file
    cat > "${H}/land.sh" <<'SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
pr="" squash=0
while [ $# -gt 0 ]; do
    case "$1" in
        --squash) squash=1; shift ;;
        *) pr="$1"; shift ;;
    esac
done
checks_err="$(mktemp)"
trap 'rm -f "${checks_err}"' EXIT
gh pr checks "${pr}" 2>"${checks_err}" || true
folder="$(mktemp -d)"
files=()
for path in a b; do
    file="${folder}/${#files[@]}.yml"
    gh api "repos/{owner}/{repo}/contents/${path}" > "${file}" || rm -f "${file}"
    files+=("${file}")
done
rm -rf "${folder}"
git fetch -q origin develop
git cat-file -e "HEAD^{commit}"
git tag v1.2.3 HEAD
git push -q origin v1.2.3
git push -q origin --delete feature/x
git branch -D feature/x
SCRIPT
    bash_in "${G}" "cd ${G} && bash ${H}/land.sh 5 --squash"; passed
    bash_in "${H}" "git -C ${G} fetch -q origin pull/5/head:refs/remotes/pr/5 && git -C ${G} branch -D feature/x"; passed
    # a path of the clone handed to it is still the clone's
    bash_in "${G}" "cd ${G} && bash ${H}/land.sh ${G}/agent-hooks/cache.json"; refused_as_clone
    # the same tool made to move develop is refused
    printf 'git branch -f develop HEAD~1\n' >> "${H}/land.sh"
    bash_in "${G}" "cd ${G} && bash ${H}/land.sh 5 --squash"; refused_as_clone
}

# A tool that asks the guard before it walks where the guard cannot see (`area-guard.py may-read`, the README's
# "A tool asks before it reads where the guard cannot see it walk") runs the hook as a file it reads. The hook is
# the program the call runs and `may-read` the one command that only answers, so neither is a place the call writes.
HOOK_LINK='.git-hooks/agent-hooks/claude-code/area-guard.py'

ask_setup() {
    ln -s "${G}/agent-hooks" "${H}/.git-hooks/agent-hooks"
    deploy agent-hooks/claude-code/area-guard.py 'import sys; sys.exit(0)'
    mkdir -p "${H}/tool"
}

# asks <body> — a Python file of a tool that runs the hook with the lines of <body> inside a function.
asks() {
    printf 'from __future__ import annotations\nimport os\nimport subprocess\nimport sys\nfrom pathlib import Path\n%s\n' "$1" > "${H}/tool/ask.py"
}

@test "guard clone: a tool that runs the hook's may-read as a list in Python does not write the clone, as a file or as code" {
    ask_setup
    local body c
    for body in \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", *map(str, sys.argv[1:])], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)' \
'DEFAULT = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
def ask(folders):
    hook = Path(os.environ.get("AREA_GUARD_HOOK", DEFAULT))
    if hook.is_file():
        return subprocess.run([sys.executable, str(hook), "may-read", *map(str, folders)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
ask(sys.argv[1:])' \
'out = subprocess.check_output(["python3", os.path.expanduser("~/.git-hooks/agent-hooks/claude-code/area-guard.py"), "may-read", "a", "b"])' \
'hook = str(Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py")
command = [sys.executable, hook, "may-read", *sys.argv[1:]]
print(subprocess.run(command, capture_output=True, text=True).returncode)' \
'subprocess.run([sys.executable, "'"${G}"'/agent-hooks/claude-code/area-guard.py", "may-read", "x"])'; do
        asks "${body}"
        for c in "python3 ${H}/tool/ask.py a b" "cd ${H}/tool && python3 ask.py ${HOOK_LINK}"; do
            bash_in "${H}" "${c}"
            passed || { echo "refused: ${c}: ${output}"; echo "${body}"; return 1; }
        done
        bash_in "${H}" "python3 -c '$(sed 's/'"'"'/'"'"'"'"'"'"'"'"'/g' "${H}/tool/ask.py")'"
        passed || { echo "refused as code: ${output}"; echo "${body}"; return 1; }
    done
}

# fall_behind — merge a change of the hook into origin/develop and fetch it, as the startup check's fetch does, while the
# clone is not yet deployed (guard-update.sh has not moved it): origin/develop is ahead of the clone's develop.
fall_behind() {
    git clone -q -b develop "${H}/pub/guard.git" "${H}/pusher"
    printf '# merged later\n' >> "${H}/pusher/agent-hooks/claude-code/area-guard.py"
    git -C "${H}/pusher" -c user.name=t -c user.email=t@example.invalid commit -q -am merged
    git -C "${H}/pusher" push -q origin develop
    git -C "${G}" fetch -q origin
}

@test "guard clone: a tool that asks may-read still passes while the clone is behind origin/develop, and a write still stops" {
    ask_setup
    deploy scripts/doctor.sh "echo '{}' > ${G}/agent-hooks/cache.json"
    asks 'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", *sys.argv[1:]], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)'
    fall_behind
    local c
    for c in "python3 ${H}/tool/ask.py a b" "cd ${H}/tool && python3 ask.py a" \
             'python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" may-read a b' "bash ${G}/scripts/doctor.sh"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused while behind: ${c}: ${output}"; return 1; }
    done
    for c in "echo x > ${G}/a.txt" "cp /etc/hosts ${H}/${HOOK_LINK}" "bash ${G}/scripts/doctor.sh > ${G}/a.txt"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a hook changed by hand, or committed in the clone, is still any other code while origin/develop is ahead" {
    ask_setup
    asks 'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", *sys.argv[1:]])'
    fall_behind
    bash_in "${H}" "python3 ${H}/tool/ask.py a"; passed
    printf '# changed by hand\n' >> "${G}/agent-hooks/claude-code/area-guard.py"
    bash_in "${H}" "python3 ${H}/tool/ask.py a"; refused_as_clone
    git -C "${G}" -c user.name=t -c user.email=t@example.invalid commit -q -am local
    bash_in "${H}" "python3 ${H}/tool/ask.py a"; refused_as_clone
}

@test "guard clone: the program of a Python list that asks may-read is the interpreter in use, one the PATH finds, or one of the machine's" {
    ask_setup
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local program
    for program in '"python3"' '"python3.12"' '"python"' '"/usr/bin/python3"' '"/opt/homebrew/bin/python3.12"' \
                   '"/usr/local/bin/python3"' '"/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"' \
                   "\"${AGENT_PLATFORM_ROOT}/envs/claude-pwa-client/bin/python\""; do
        asks "hook = Path.home() / \".git-hooks/agent-hooks/claude-code/area-guard.py\"
subprocess.run([${program}, str(hook), \"may-read\", \"a\"])"
        bash_in "${H}" "python3 ${H}/tool/ask.py"
        passed || { echo "refused: ${program}: ${output}"; return 1; }
    done
    for program in '"./python"' '"python3/"' '"bin/python3"' '"../tool/python3"' '"/tmp/python3"' "\"${H}/tool/python\"" \
                   '"/usr/bin/../../tmp/python3"' '"/usr/bin/python3/x"' '"/opt/homebrew/bin/evil"' \
                   "\"${AGENT_PLATFORM_ROOT}/envs/claude-pwa-client/python\"" \
                   "\"${AGENT_PLATFORM_ROOT}/envs/claude-pwa-client/bin/python/../../x\"" \
                   "\"${AGENT_PLATFORM_ROOT}/state/bin/python\"" '"~/envs/x/bin/python"'; do
        asks "hook = Path.home() / \".git-hooks/agent-hooks/claude-code/area-guard.py\"
subprocess.run([${program}, str(hook), \"may-read\", \"a\"])"
        bash_in "${H}" "python3 ${H}/tool/ask.py"
        refused_as_clone || { echo "not refused as the clone's: ${program}: ${output}"; return 1; }
    done
}

@test "guard clone: the README's shell tool that asks may-read passes, run as a script or written into the command" {
    ask_setup
    printf '%s\n' '#!/usr/bin/env bash' 'python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" may-read "$@"' > "${H}/tool/ask.sh"
    local c
    for c in "bash ${H}/tool/ask.sh a b" "sh ${H}/tool/ask.sh" "cd ${H}/tool && bash ask.sh a" \
             'python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" may-read a b' \
             "python3 ${H}/${HOOK_LINK} may-read a" "python3 ${G}/agent-hooks/claude-code/area-guard.py may-read a b" \
             "bash -c 'python3 \"\$HOME/${HOOK_LINK}\" may-read a'"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a tool that runs another command of the hook, or writes the hook, is still refused" {
    ask_setup
    local body c
    for body in \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "child", "add", "x"])' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-write", "s1", "a"])' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook)])' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", "a"])
open(hook, "w").write("x")' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", "a"])
hook.write_text("x")' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run(["cp", "/etc/hosts", str(hook)])' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run(["python3", "-c", "x", str(hook), "may-read"])' \
'subprocess.run([sys.executable, "'"${H}"'/tool/area-guard.py", "may-read", "'"${G}"'/a.txt"])' \
\
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
command = [sys.executable, str(hook), "may-read", "a"]
subprocess.run(command)
open(command[1], "w").write("x")' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", "a"]); subprocess.run(["cp", "/etc/hosts", "'"${G}"'/a.txt"])' \
'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", "a"], cwd="'"${G}"'/agent-hooks", env={"X": "1"}, stdout=open("'"${G}"'/a.txt", "w"))'; do
        asks "${body}"
        bash_in "${H}" "python3 ${H}/tool/ask.py"
        refused_as_clone || { echo "not refused as the clone's: ${output}"; echo "${body}"; return 1; }
    done
    # a hook the deployment did not place (changed by hand) is any other file: what it is run with counts
    asks 'hook = Path.home() / ".git-hooks/agent-hooks/claude-code/area-guard.py"
subprocess.run([sys.executable, str(hook), "may-read", *sys.argv[1:]])'
    bash_in "${H}" "python3 ${H}/tool/ask.py a"; passed
    printf '# changed by hand\n' >> "${G}/agent-hooks/claude-code/area-guard.py"
    bash_in "${H}" "python3 ${H}/tool/ask.py a"; refused_as_clone
    for c in 'python3 "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py" may-read a > "$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py"' \
             "cp /etc/hosts ${H}/${HOOK_LINK}" "echo x > ${H}/${HOOK_LINK}" "tee ${H}/${HOOK_LINK} < /dev/null"; do
        bash_in "${H}" "${c}"
        refused_as_clone || { echo "not refused as the clone's: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: with no deployed clone on the machine, nothing is the clone's" {
    rm "${H}/.git-hooks/scripts"
    bash_in "${H}" "echo x > ${G}/a.txt"; passed
    bash_in "${H}" "git -C ${G} commit --allow-empty -m x"; passed
}

# --- the repositories the table of public text is read from -----------------

# published — `~/src` holds published repositories (`tool`, with a worktree outside it), `~/texts` is a folder of
# public text with a repository of its own.
published() {
    SRC="${H}/src/tool"
    SRC_WT="${H}/wt/tool-fix"
    git init -q "${SRC}"
    git -C "${SRC}" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m first
    git -C "${SRC}" worktree add -q -b fix "${SRC_WT}"
    git init -q "${H}/texts/notes"
    printf 'published ~/src\n~/texts\n' > "${GUARD_CONFIG_DIR}/background.txt"
}

@test "guard clone: a ref the table of public text is read at is not moved by hand in a repository it is read from" {
    published
    local c
    for c in "git -C ${SRC} update-ref refs/remotes/origin/main HEAD" \
             "git -C ${SRC} update-ref -d refs/remotes/origin/main" \
             "git -C ${SRC} symbolic-ref refs/remotes/origin/HEAD refs/heads/fix" \
             "git -C ${SRC} fetch ./x +main:refs/remotes/origin/main" \
             "git -C ${SRC} fetch ${OTHER} main:refs/remotes/origin/main" \
             "git -C ${SRC} fetch file://${OTHER} main:remotes/origin/main" \
             "git -C ${SRC} fetch . 'refs/heads/*:refs/remotes/origin/*'" \
             "git -C ${SRC} fetch ../other 'refs/heads/*:refs/remotes/*'" \
             "git -C ${SRC} fetch --refmap=+refs/heads/*:refs/remotes/origin/* ./x main" \
             "git -C ${SRC} fetch --upload-pack=/tmp/x origin" \
             "git -C ${SRC} pull ./x main:refs/remotes/origin/main" \
             "cd ${SRC} && git update-ref refs/remotes/origin/main HEAD" \
             "git --git-dir=${SRC}/.git update-ref refs/remotes/origin/main HEAD" \
             "git -C ${SRC_WT} update-ref refs/remotes/origin/main HEAD" \
             "git -C ${H}/texts/notes update-ref refs/remotes/origin/main HEAD"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"table of public text is read from"* ]]; } \
            || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a fetch of origin, a branch of one's own, and a repository the table is not read from pass" {
    published
    local c
    for c in "git -C ${SRC} fetch" "git -C ${SRC} fetch -q origin" "git -C ${SRC} pull" \
             "git -C ${SRC} pull --set-upstream origin main" "git -C ${SRC} fetch origin main:refs/remotes/origin/main" \
             "git -C ${SRC} update-ref refs/heads/x HEAD" "git -C ${SRC} symbolic-ref refs/remotes/origin/HEAD" \
             "git -C ${SRC} fetch ./x main" "git -C ${SRC} fetch ./x main:refs/remotes/pr/5" \
             "git -C ${SRC_WT} fetch -q origin" "git -C ${OTHER} update-ref refs/remotes/origin/main HEAD"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    rm "${GUARD_CONFIG_DIR}/background.txt"
    bash_in "${H}" "git -C ${SRC} update-ref refs/remotes/origin/main HEAD"; passed
}

@test "guard clone: a fetch of the URL origin names, spelled any way and with no credential helper, is a fetch of origin" {
    published
    git -C "${SRC}" remote add origin git@github.com:me/tool.git
    local url=https://github.com/me/tool.git spec="+refs/heads/develop:refs/remotes/origin/develop" c
    for c in "git -C ${SRC} -c credential.helper= fetch -q ${url} ${spec}" \
             "git -C ${SRC} -c credential.helper= fetch -q --prune ${url} '+refs/heads/*:refs/remotes/origin/*'" \
             "git -C ${SRC} fetch https://GitHub.com/me/tool/ ${spec}" \
             "git -C ${SRC} fetch ssh://git@github.com/me/tool ${spec}" \
             "git -C ${SRC} pull ${url} main:refs/remotes/origin/main" \
             "git -C ${SRC_WT} -c credential.helper= fetch -q ${url} ${spec}"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    for c in "git -C ${SRC} -c credential.helper= fetch -q https://github.com/other/tool.git ${spec}" \
             "git -C ${SRC} -c credential.helper= fetch -q https://example.com/me/tool.git ${spec}" \
             "git -C ${SRC} fetch --upload-pack=/tmp/x ${url} ${spec}" \
             "git -C ${SRC} -c url./tmp/x.insteadOf=${url} fetch ${url} ${spec}" \
             "git -C ${SRC} -c credential.helper=store fetch ${url} ${spec}" \
             "git -C ${H}/texts/notes fetch ${url} ${spec}"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"table of public text is read from"* ]]; } \
            || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "guard clone: a host name ssh's settings give stands for its host, where origin's URL is fetched" {
    published
    mkdir -p "${H}/.ssh" "${H}/bin"
    printf 'Host gh-alias\n    HostName github.com\nHost gh-elsewhere\n    HostName example.com\n' > "${H}/.ssh/config"
    # ssh reads the settings of the account, not of HOME: the real ssh, handed the throwaway HOME's file.
    printf '#!/bin/sh\nexec %s -F "${HOME}/.ssh/config" "$@"\n' "$(command -v ssh)" > "${H}/bin/ssh"
    chmod +x "${H}/bin/ssh"
    PATH="${H}/bin:${PATH}"
    git -C "${SRC}" remote add origin git@gh-alias:o/r.git
    local url=https://github.com/o/r.git spec="+refs/heads/develop:refs/remotes/origin/develop" c
    for c in "git -C ${SRC} -c credential.helper= fetch -q ${url} ${spec}" \
             "git -C ${SRC} -c credential.helper= fetch -q --prune ${url} '+refs/heads/*:refs/remotes/origin/*'" \
             "git -C ${SRC} fetch ssh://git@github.com/o/r ${spec}"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    for c in "git -C ${SRC} fetch https://github.com/other/r.git ${spec}" \
             "git -C ${SRC} fetch git@-oProxyCommand=true:o/r.git ${spec}"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"table of public text is read from"* ]]; } \
            || { echo "not refused: ${c}: ${output}"; return 1; }
    done
    git -C "${SRC}" remote set-url origin git@gh-elsewhere:o/r.git
    bash_in "${H}" "git -C ${SRC} fetch ${url} ${spec}"
    denied || { echo "not refused under an alias of another host: ${output}"; return 1; }
    # An alias is a name of ssh's alone: an https URL's host is read as it is written.
    git -C "${SRC}" remote set-url origin "${url}"
    bash_in "${H}" "git -C ${SRC} fetch git@gh-alias:o/r.git ${spec}"
    passed || { echo "refused an SSH alias of an https origin: ${output}"; return 1; }
    bash_in "${H}" "git -C ${SRC} fetch https://gh-alias/o/r.git ${spec}"
    denied || { echo "an https host was read as an alias: ${output}"; return 1; }
}

# A deployed program names the paths that keep a sign-in to judge by them: what it names as it runs is the
# guard at work. The same code anywhere else, or changed by hand there, is the agent's.
@test "guard clone: the paths a deployed program names as it runs change no sign-in" {
    local body='import sys
from pathlib import Path
import places
places.look(str(Path.home()) + "/.ssh/id_rsa")'
    deploy agent-hooks/tables.py "${body}"
    printf '%s\n' "${body}" > "${OTHER}/tables.py"
    bash_in "${H}" "python3 ${G}/agent-hooks/tables.py"; passed
    bash_in "${H}" "python3 ${OTHER}/tables.py"
    denied && [[ "${output}" == *"how the operator signs in"* ]]
    bash_in "${H}" "python3 -c 'open(\"${H}/.ssh/id_rsa\", \"w\")'"
    denied && [[ "${output}" == *"how the operator signs in"* ]]
    printf '\n# changed\n' >> "${G}/agent-hooks/tables.py"
    bash_in "${H}" "python3 ${G}/agent-hooks/tables.py"
    denied && [[ "${output}" == *"how the operator signs in"* ]]
}
