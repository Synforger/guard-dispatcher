#!/usr/bin/env bats
# agent-hooks/claude-code/substitution_words.py — a command line with an unquoted `$( … )`, a backtick or a
# process substitution among its words is judged with those words kept in their command. shlex splits a
# word at the `(`, so what stood after the `)` was read as a command of its own and the checks did not see
# the call it belonged to. The fixtures are _internal/area-guard.bash.

load ../../_internal/helpers
load _internal/area-guard

# held <command> — refused when run from the public repository; unheld <command> — passes there.
held() { bash_in "${PERSONAL}" "$1" "${2:-s1}"; denied || { echo "passed: $1"; return 1; }; }
unheld() { bash_in "${PERSONAL}" "$1" "${2:-s1}"; passed || { echo "refused: $1: ${output}"; return 1; }; }

@test "substitution: a switch of the hooks is seen past an assignment whose substitution is glued to more" {
    local call
    for call in 'git push --no-verify' 'git commit -n -m x' 'git -c core.hooksPath=/dev/null commit -m x'; do
        held "X=\$(pwd)/x ${call}"
        held "X=\`echo a b\`/x ${call}"
        held "env X=\$(pwd)/x ${call}"
    done
    held 'X=$((1 + 1))x git push --no-verify'
    held 'X=${Y:-$(pwd)} git push --no-verify'
}

@test "substitution: a command keeps the words that follow a substitution among them" {
    local call
    for call in 'git -C $(pwd) push --no-verify' 'git -C `pwd` commit -n -m x' 'git -c user.name=$(whoami) commit -n -m x' \
        'git commit -F <(printf x) --no-verify' 'bash -c "git -C $(pwd) push --no-verify"' \
        "rm -f \$(echo) ${GUARD_CONFIG_DIR}/areas.txt" 'security delete-generic-password -a $(whoami) -s x'; do
        held "${call}"
    done
}

@test "substitution: a send from a session that read inside an area is seen past a substitution" {
    record_of s2 client
    local call
    for call in 'X=$(pwd)/x git push origin main' 'git -C $(pwd) push origin main' 'git -C $(pwd) commit -m x' \
        "cp -f \$(echo) ${CASE}/received/memo.md ${PERSONAL}/memo.md"; do
        held "${call}" s2
    done
}

@test "substitution: what a substitution stands in front of is still read as it was" {
    held 'env $(cat .env) git push --no-verify'
    held 'timeout $(cat limit) git push --no-verify'
    held 'echo $(git push --no-verify) done'
    held 'X=$(git commit -n -m x)/y ls'
}

@test "substitution: a command that switches nothing off passes with a substitution among its words" {
    local call
    for call in 'X=$(pwd)/x ls' 'echo $(date) done' 'git log --since=$(date +%F) -1' 'ls $(pwd)/x | head -1' \
        'diff <(git log -1) <(git log -2)' 'V=$(git rev-parse HEAD) && echo "${V}"' \
        'git -C $(pwd) status --short' 'echo "it'\''s $(date)" $(date) x'; do
        unheld "${call}"
    done
}

# The copy runs after the line as written, with the values it gave: the folder `mktemp` made is still the new one.
@test "substitution: a commit in a folder mktemp makes passes with a substitution among other words" {
    local made='T="$(mktemp -d)"; R="${T}/r"; git init -q "${R}"; git -C "${R}" commit -q --allow-empty -m a'
    unheld "${made}; echo \$(date) done"
    unheld "echo \$(date) done; ${made}"
    unheld 'T=$(mktemp -d); git init -q "${T}"; ls $(pwd) x; git -C "${T}" commit -q --allow-empty -m a'
    held 'T="$(mktemp -d)"; T="$(cat list)"; echo $(date) x; git -C "${T}" commit -m a'
    held 'git -C "$(cat list)" commit -m a; echo $(date) x'
}

@test "substitution: the line as written stands at the head of what is read, so no reading of it is lost" {
    run python3 - "${GUARD_ROOT}" <<'PY'
import sys
sys.path[:0] = [sys.argv[1] + "/agent-hooks/claude-code", sys.argv[1] + "/_common"]
from substitution_words import with_substitutions_held as held

for line in ("git -C $(pwd) push", "diff <(sed -n 1p a) b && echo x", "case $(uname) in Darwin) X=$(a)/b ls;; esac"):
    assert held(line).startswith(line + " ; ( "), (line, held(line))
for line in ("ls", "echo \"$(date) x\"", "V=$(date)", "V=$(date) && ls", "echo '$(date) x'", "echo ${HOME}/x y",
             "echo \\$(date) x", "echo $(unclosed x"):
    assert held(line) == line, (line, held(line))
PY
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}
