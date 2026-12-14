#!/usr/bin/env bats
# agent-hooks/claude-code/credentials.py (through area-guard.py) — an agent's call that changes a
# password, a PIN, a key, a token or a login is refused, and no yes of the operator's opens it: the
# machine's and the operator's own sign-in is the operator's by hand, a service's sign-in is the guard's
# tab's to change. A call that only looks passes.
#
# A throwaway HOME with no areas; a made-up transcript holds what the operator answered.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/work" "${H}/.ssh"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER GUARD_TAB_BINDINGS AGENT_PLATFORM_ROOT AGENT_CHILD
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf '%s\n' '送信して' '!も' '!いい' '!ない' '!る' '!た' > "${GUARD_CONFIG_DIR}/orders.txt"
    T="${H}/.claude/projects/work/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
}

call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/work" --arg p "${T}" --arg q "p${PROMPT}" --arg u "${3:-toolu_1}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse",
          transcript_path: $p, prompt_id: $q, tool_use_id: $u}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')" "${2:-toolu_1}"; }
write_to() { call Write "$(jq -n --arg f "$1" '{file_path: $f, content: "x"}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
held() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] \
    && [[ "${output}" == *"does not change how the operator signs in"* ]]; }
# own_signin / service_signin — held, as the operator's own to do by hand / as the guard's tab's to change.
own_signin() { held && [[ "${output}" == *"the operator's own to do by hand"* ]]; }
service_signin() { held && [[ "${output}" == *"ask the guard's tab"* ]]; }

# Each line: a command that changes how the operator signs in, one of every kind.
CHANGES=(
    "passwd"
    "dscl . -passwd someone newpass"
    "sysadminctl -resetPasswordFor me -newPassword x"
    "pwpolicy -u me -setpolicy newPasswordRequired=1"
    "security set-keychain-password login.keychain"
    "security add-generic-password -s svc -a me -w x"
    "security delete-internet-password -s github.com"
    "security list-keychains -s a.keychain"
    "security authorizationdb write system.login.console allow"
    "fdesetup changerecovery -personal"
    "diskutil apfs changePassphrase disk3s1 -user me"
    "bioutil -w -u 0"
    "defaults write com.apple.loginwindow autoLoginUser me"
    "kinit me@EXAMPLE.COM"
    "ssh-keygen -t ed25519 -f ~/.ssh/id_new"
    "ssh-keygen -p -f ~/.ssh/id_ed25519"
    "ssh-keygen -R example.com"
    "ssh-add --apple-use-keychain ~/.ssh/id_ed25519"
    "ssh-copy-id me@example.com"
    "gpg --full-generate-key"
    "gpg --change-passphrase me"
    "openssl genrsa -out key.pem 2048"
    "openssl rsa -in key.pem -aes256 -out key2.pem"
    "openssl rsa -in key.pem -passin stdin -out plain.pem"
    "age-keygen -o key.txt"
    "wg genkey"
    "git credential approve"
    "git credential-osxkeychain erase"
    "git config --global credential.helper osxkeychain"
    "git -C repo config --unset credential.helper"
    "gh auth login --hostname github.com"
    "gh auth refresh -s admin:org"
    "gh auth --hostname github.com login"
    "gh auth --hostname=github.com login"
    "gcloud beta auth --quiet login"
    $'ssh other-mac <<\'EOF\'\necho (x)\ngh auth login\nEOF'
    $'cat > f <<EOF && gh auth login\nx)\nEOF'
    "gh auth switch"
    "gh auth setup-git"
    "gh secret set API_TOKEN"
    "gh ssh-key add ~/.ssh/id_ed25519.pub"
    "gh api user/keys -f key=ssh-ed25519"
    "tailscale login"
    "tailscale logout"
    "tailscale up --auth-key=tskey-abc"
    "tailscale lock sign nodekey:abc"
    "tailscale cert example.ts.net"
    "npm login"
    "npm token create"
    "npm config set //registry.npmjs.org/:_authToken abc"
    "npx vercel login"
    "pnpm dlx wrangler secret put API_TOKEN"
    "docker login ghcr.io"
    "gcloud auth login"
    "gcloud iam service-accounts keys create key.json"
    "aws configure"
    "aws iam create-access-key"
    "kubectl create secret generic db"
    "kubectl config set-credentials me"
    "claude setup-token"
    "codex login"
    "op item edit github"
    "pass insert github"
    "htpasswd -c users me"
    "poetry config pypi-token.pypi abc"
    "ngrok config add-authtoken abc"
    "direnv exec . gh auth login"
    "arch -arm64 gh auth login"
    "script -q /dev/null gh auth login"
    "op run -- gh auth login"
    "uv run gh auth login"
    "uvx --from pkg gh auth login"
    "mise exec node@20 -- gh auth login"
    "npm --prefix d exec gh auth login"
    "launchctl asuser 501 gh auth login"
    "su - someone -c 'passwd'"
    "ssh other-mac 'tailscale logout'"
    "ssh -p 22 other-mac gh auth login"
    "tmux send-keys -t 1 'passwd' Enter"
    "expect -c 'spawn passwd'"
    "osascript -e 'do shell script \"passwd\"'"
    "rm -f ~/.ssh/id_ed25519"
    "rm -rf ~/.ssh"
    "rm -rf ~/.gnupg"
    "trash ~/.ssh/id_ed25519"
    "unlink ~/.netrc"
    "mv ~/.config/gh/hosts.yml ~/.config/gh/hosts.yml.bak"
    "chmod 644 ~/.ssh/id_ed25519"
    "curl -X POST https://api.github.com/user/keys -d @k.json"
    "git remote set-url origin https://user:tok@github.com/o/r"
    "vercel env add SECRET production"
    "launchctl setenv ANTHROPIC_API_KEY x"
    "printf x > ~/.claude-work/.credentials.json"
    # A heredoc another than a shell by name runs as shell.
    $'source /dev/stdin <<\'EOF\'\ngh auth login\nEOF'
    $'. /dev/stdin <<\'EOF\'\ngh auth login\nEOF'
    $'command source /dev/fd/0 <<EOF\ngh auth login\nEOF'
    $'eval "$(cat <<\'EOF\'\necho "it\'s (a)"\ngh auth login\nEOF\n)"'
    $'source <(cat <<\'EOF\'\ngh auth login\nEOF\n)'
    $'bash -x -c "$(/bin/cat <<\'EOF\'\ngh auth login\nEOF\n)"'
    $'xargs -I{} sh -c \'{}\' <<\'EOF\'\ngh auth login\nEOF'
    $'crontab - <<\'EOF\'\n* * * * * gh auth login\nEOF'
    $'sudo crontab -u me <<\'EOF\'\nPATH=/bin\n*/5 1-5 1,15 jan mon-fri gh auth login\n@reboot true\nEOF'
    $'crontab <<\'EOF\'\n@reboot gh auth login\nEOF'
    $'at now <<\'EOF\'\ngh auth login\nEOF'
    $'cat > f <<\'A\'\nit\'s (data\nA\nbatch <<\'EOF\'\ngh auth login\nEOF'
    $'docker exec -i box sh <<\'EOF\'\ngh auth login\nEOF'
    $'kubectl -n ns exec -i p -- bash -s <<\'EOF\'\ngh auth login\nEOF'
    # A shell fed past the options and the words of what runs it.
    $'sudo -u root bash <<E\ngh auth login\nE'
    $'env -i bash <<E\ngh auth login\nE'
    $'env -u X bash <<E\ngh auth login\nE'
    $'timeout 5 bash <<E\ngh auth login\nE'
    $'timeout -s KILL 5 bash <<E\ngh auth login\nE'
    $'nice -n 5 bash <<E\ngh auth login\nE'
    $'if true; then /usr/bin/env bash <<E\ngh auth login\nE\nfi'
    # A line that cannot be split into words (an unclosed quote), read roughly.
    $'echo \'eval "$(cat <<\'E\' …\'; gh auth login\nit\'s\nE'
    $'# eval "$(cat <<E\nit\'s a note\nE\n)"\ngh auth login'
    $'echo $\'don\\\'t\'; sudo -u root gh auth login'
    $'echo $\'don\\\'t\'\nssh other-mac gh auth login'
    # A line shlex cannot split and the shell's reader can (`$'…\'…'`), read as the shell reads it.
    $'echo $\'don\\\'t\'; bash -c \'gh auth login\''
    $'echo $\'don\\\'t\'; x=$(gh auth login)'
    $'echo $\'don\\\'t\'; (gh auth login)'
    $'echo $\'don\\\'t\'; echo "$(gh auth login)"'
    $'echo $\'don\\\'t\'; sudo -u root bash <<E\ngh auth login\nE'
    $'echo $\'don\\\'t\'; source /dev/stdin <<E\ngh auth login\nE'
    $'echo $\'don\\\'t\'; echo "see <<EOF"\ngh auth login'
    # A `$'…'` string shlex reads wrong with no error: the line is read by the shell's reader first.
    $'echo $\'don\\\'t\'; echo \'see <<X\'; bash <<E\ngh auth login\nE'
    $'echo $\'don\\\'t\'; echo \'see <<X\'; env bash <<E\ngh auth login\nE'
    $'echo $\'don\\\'t\'; echo \'see <<X\'; nohup bash <<E\ngh auth login\nE'
    $'echo $\'don\\\'t\'; gh auth login # it\'s'
    # A `((` whose pair is no `))` is a nested subshell: the heredoc after it opens.
    $'((echo a) && bash <<E\ngh auth login\nE'
    $'echo $((echo a) | bash <<E\ngh auth login\nE'
    # A `<<` that opens no heredoc (in a quote or a comment), and a body bash expands: the lines run.
    $'echo "see <<EOF"\ngh auth login'
    $'echo \'see <<EOF\'\ngh auth login'
    $'echo $\'see <<EOF\'\ngh auth login'
    $'true # <<EOF\ngh auth login'
    $'cat <<EOF\n$(gh auth login)\nEOF'
    $'cat <<EOF\n`gh auth login`\nEOF'
    $'cat > f <<EOF\nnotes ) here\n$(gh auth login)\nEOF'
)

# Each line: a command that only looks, beside the ones above.
LOOKS=(
    "security find-generic-password -s svc -w"
    "security list-keychains"
    "fdesetup status"
    "sysadminctl -secureTokenStatus me"
    "dscl . -read someone"
    "diskutil list"
    "defaults read com.apple.dock"
    "klist"
    "ssh-keygen -lf ~/.ssh/id_ed25519.pub"
    "ssh-keygen -y -f ~/.ssh/id_ed25519"
    "ssh-add -l"
    "gpg --list-keys"
    "openssl x509 -in cert.pem -text"
    "wg show"
    "git credential fill"
    "git config --get credential.helper"
    "git config user.name me"
    "git commit -m 'login page'"
    "gh auth status"
    "gh auth token"
    "gh secret list"
    "gh api user/keys"
    "gh pr list"
    "tailscale status"
    "tailscale up"
    "tailscale lock status"
    "tailscale serve 8080"
    "npm token list"
    "npm config get registry"
    "npm install"
    "gcloud auth list"
    "docker run auth -p 80:80 img"
    "kubectl exec auth -it -- sh"
    "docker compose logs auth --tail 100 web"
    "kubectl auth can-i get pods"
    "kubectl auth can-i --list"
    "docker run auth img"
    "docker compose restart auth web"
    "gh repo clone auth dir"
    "aws configure list"
    "aws s3 ls"
    "docker ps"
    "kubectl get pods"
    "op item get github"
    "pass show github"
    # A shift by a number, and a `$'…'` string that is only text.
    "echo \$((1<<20))"
    $'echo $\'it\\\'s fine\''
    # A heredoc bash does not expand, written as data; one opened inside a substitution in quotes.
    $'cat > f <<\'EOF\'\n$(gh auth login) (a)\nEOF'
    $'git commit -m "$(cat <<\'EOF\'\nnotes (a) here\ngh auth login\nEOF\n)"'
    # A heredoc written as data, and the readers of the same programs.
    $'cat > f <<\'EOF\'\ngh auth login\nEOF'
    $'git commit -F - <<\'EOF\'\ndocs: how to sign in\n\ngh auth login\nEOF'
    $'git commit -m "$(cat <<\'EOF\'\ngh auth login\nEOF\n)"'
    $'bash run.sh "$(cat <<\'EOF\'\ngh auth login\nEOF\n)"'
    $'docker exec -i box cat <<\'EOF\'\ngh auth login\nEOF'
    $'grep xargs <<\'EOF\'\ngh auth login\nEOF'
    "source ./env.sh"
    "at -l"
    "crontab -l"
    "echo login"
    "grep -rn 'gh auth login' docs"
    "cargo build"
    "uv run pytest"
    "gh pr list --search login"
    "gh pr create --title login --body x"
    "claude -p 'login'"
    "gh search issues token reset"
    "docker run --rm img token create"
    "gh label create secret"
    "uv add secret"
    "cargo add secret"
    "npm config set auth-type legacy"
    "chpass -s /bin/zsh"
    "gh --repo o/r pr list"
    "ssh other-mac uptime"
    "rm -f ~/.ssh/known_hosts.old"
    "mv ~/.ssh/config ~/.ssh/config.bak"
    "chmod 600 ~/notes.md"
    "curl https://api.github.com/user/keys"
    "git remote set-url origin https://github.com/o/r"
    "launchctl setenv PATH /usr/bin"
    "direnv allow"
    "rm ~/.claude.json.bak"
    "gh auth --hostname github.com status"
    $'cat > probes.txt <<\'EOF\'\n# names (a look)\npass docker run auth img\nEOF'
    $'cat > notes.txt <<\'EOF\'\nthen; gh auth login | done\nEOF'
    $'sudo -u root tee f <<E\ngh auth login\nE'
    $'timeout 5 cat <<E\ngh auth login\nE'
    # A line that cannot be split into words, where the change is only text in it.
    'echo "gh auth login'
    $'echo $\'don\\\'t run gh auth login\''
    $'grep -rn $\'can\\\'t\' docs; echo "run gh auth login'
    $'echo $\'it\\\'s\' && gh auth status'
    # The change is only text inside quotes, or in a heredoc written as data.
    $'echo $\'don\\\'t; gh auth login\''
    $'for c in $\'a\\\'b\' $\'echo $\\\'x\\\'; gh auth login\'; do echo "$c"; done'
    $'git commit -m "$(cat <<\'EOF\'\nsay "it\'s"\nrun it; gh auth login\nEOF\n)"'
    $'echo $\'don\\\'t\'; cat > f <<\'EOF\'\ngh auth login\nEOF'
)

# judged <command>... — the hook's credential_change on each command, in one process: `held` or
# `passes`, a tab, the command. The tables are judged this way; the hook's own refusal is the tests below.
judged() {
    run python3 - "${H}/work" "$@" <<PY
import importlib.util, sys
sys.path.insert(0, "${GUARD_ROOT}/agent-hooks/claude-code")
spec = importlib.util.spec_from_file_location("area_guard", "${HOOK}")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
for command in sys.argv[2:]:
    found = guard.credential_change(command, sys.argv[1])
    print(("own" if found and found.operators else "held" if found else "passes") + "\t" + command)
PY
}

@test "credentials: every kind of change to a password, a key, a token or a login is refused" {
    judged "${CHANGES[@]}"
    [ "${status}" -eq 0 ]
    [ "$(grep -cE $'^(held|own)\t' <<< "${output}")" -eq "${#CHANGES[@]}" ] || { grep $'^passes\t' <<< "${output}"; return 1; }
}

@test "credentials: a command that only looks at a key, a token or a login passes" {
    judged "${LOOKS[@]}"
    [ "${status}" -eq 0 ]
    [ "$(grep -c $'^passes\t' <<< "${output}")" -eq "${#LOOKS[@]}" ] || { grep -E $'^(held|own)\t' <<< "${output}"; return 1; }
}

@test "credentials: a change is read past what runs it and inside what it hands on" {
    local wrapped=(
        "sudo passwd"
        "env FOO=1 gh auth login"
        "timeout 30 tailscale login"
        "bash -c 'gh auth login'"
        "echo ok && sh -c \"security delete-generic-password -s svc\""
        "eval 'ssh-keygen -t ed25519 -f k'"
        "x=\$(gh auth token) && echo \$(gh auth refresh)"
        "printf y | xargs -I{} npm token create"
        $'bash <<\'SH\'\ngh auth logout\nSH'
        "python3 -c 'import subprocess; subprocess.run([\"gh\", \"auth\", \"login\"])'"
    )
    for c in "${wrapped[@]}"; do
        bash_call "${c}"
        held || { echo "passed: ${c}"; echo "${output}"; return 1; }
    done
}

@test "credentials: a shell script the command runs is held to the same lines, its comments left out" {
    printf '#!/bin/sh\n# gh auth login is how you would sign in\necho hi\n' > "${H}/work/quiet.sh"
    bash_call "sh ${H}/work/quiet.sh"
    passed
    printf '#!/bin/sh\ngh auth login --web\n' > "${H}/work/login.sh"
    bash_call "bash ${H}/work/login.sh"
    held
}

@test "credentials: writing a file that keeps a key or a token is held, the other files there pass" {
    for f in "${H}/.ssh/id_ed25519" "${H}/.ssh/authorized_keys" "${H}/.config/gh/hosts.yml" \
             "${H}/.git-credentials" "${H}/agent-platform/secrets/bot/token"; do
        write_to "${f}"
        held || { echo "passed: ${f}"; return 1; }
    done
    bash_call "printf 'key' > ~/.ssh/id_rsa"
    held
    for f in "${H}/.ssh/config" "${H}/.ssh/known_hosts" "${H}/.config/gh/config.yml" "${H}/work/notes.md"; do
        write_to "${f}"
        passed || { echo "held: ${f}"; echo "${output}"; return 1; }
    done
}

# py_heredoc <code> — a Bash call that feeds <code> to python3 on a quoted heredoc.
py_heredoc() { bash_call "$(printf "python3 - <<'EOF'\n%s\nEOF" "$1")"; }

@test "credentials: Python that only reads a file that keeps a key or a token passes, one that writes it is held" {
    mkdir -p "${H}/agent-platform/secrets/google"
    printf '{"installed": {"client_id": "x"}, "scopes": ["a"]}\n' > "${H}/agent-platform/secrets/google/calendar-company.json"
    local kept='"~/agent-platform/secrets/google/calendar-company.json"' body refused=""
    for body in \
"import json, os
d = json.load(open(os.path.expanduser(${kept})))
print(sorted(d.keys()))" \
"import json, os
d = json.load(open(os.path.expanduser(${kept})))
for key, value in d.items():
    print(key, type(value).__name__)" \
"import json, os
with open(os.path.expanduser(${kept})) as f:
    d = json.load(f)
print([k for k in d], d.get('scopes'))" \
"import json
from pathlib import Path
d = json.loads((Path.home() / 'agent-platform/secrets/google/calendar-company.json').read_text())
print(list(d))" \
"import json, os
p = os.path.expanduser(${kept})
print(list(json.load(open(p))))"; do
        py_heredoc "${body}"
        passed || refused="${refused}"$'\n'"${body}"
    done
    [ -z "${refused}" ] || { echo "held:${refused}"; return 1; }
    py_heredoc "import os
open(os.path.expanduser(${kept}), 'w').write('x')"
    held
    py_heredoc "import json, os
p = os.path.expanduser(${kept})
d = json.load(open(p))
json.dump(d, open(p, 'w'))"
    held
}

@test "credentials: the machine's and the operator's own sign-in is the operator's by hand, whatever the operator says" {
    said "change my password"
    for c in "passwd" "dscl . -passwd someone newpass" "sysadminctl -resetPasswordFor me -newPassword x" \
             "security add-generic-password -s svc -a me -w x" "fdesetup changerecovery -personal" \
             "diskutil apfs changePassphrase disk3s1 -user me" "bioutil -w -u 0" \
             "defaults write com.apple.loginwindow autoLoginUser me" "ssh-keygen -t ed25519 -f ~/.ssh/id_new" \
             "gpg --change-passphrase me" "rm ~/.ssh/id_rsa" "sudo passwd"; do
        bash_call "${c}"
        own_signin || { echo "not the operator's own: ${c}"; echo "${output}"; return 1; }
    done
    for f in "${H}/.ssh/id_ed25519" "${H}/.ssh/authorized_keys" "${H}/Library/Keychains/login.keychain-db" \
             "${H}/.gnupg/pubring.kbx"; do
        write_to "${f}"
        own_signin || { echo "not the operator's own: ${f}"; echo "${output}"; return 1; }
    done
    replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\npasswd\n```\n')"
    said "はい"
    bash_call "passwd" toolu_2
    own_signin
    [[ "${output}" != *'```guard'* ]]
}

@test "credentials: a service's sign-in is the guard's tab's: a session asks that tab" {
    said "sign the gh CLI in again"
    for c in "gh auth login --web" "npm token create" "docker login ghcr.io" "gcloud auth login" "aws configure" \
             "claude setup-token" "tailscale up --auth-key=tskey-abc" "kubectl create secret generic db" \
             "rm ~/.npmrc" "git config --global credential.helper osxkeychain"; do
        bash_call "${c}"
        service_signin || { echo "not the guard's tab's: ${c}"; echo "${output}"; return 1; }
    done
    for f in "${H}/.config/gh/hosts.yml" "${H}/.git-credentials" "${H}/agent-platform/secrets/bot/token"; do
        write_to "${f}"
        service_signin || { echo "not the guard's tab's: ${f}"; echo "${output}"; return 1; }
    done
    [[ "${output}" == *'tabs ticket pass <id> 番人'* ]]
    said "はい"
    bash_call "gh auth login --web" toolu_2
    service_signin
}

@test "credentials: the guard's tab signs a service in, and still not the operator's own sign-in" {
    mkdir -p "${H}/tabs/guard"
    printf '%s\n' "${H}/tabs/guard" > "${GUARD_CONFIG_DIR}/guard-owners.txt"
    export GUARD_WORK_FOLDER="${H}/tabs/guard"
    said "sign the gh CLI in again"
    for c in "gh auth login --web" "npm token create" "docker login ghcr.io"; do
        bash_call "${c}"
        passed || { echo "refused for the guard's tab: ${c}"; echo "${output}"; return 1; }
    done
    write_to "${H}/.config/gh/hosts.yml"
    passed
    for c in "passwd" "security add-generic-password -s svc -a me -w x" "ssh-keygen -t ed25519 -f ~/.ssh/id_new"; do
        bash_call "${c}"
        own_signin || { echo "not the operator's own: ${c}"; echo "${output}"; return 1; }
    done
    write_to "${H}/.ssh/authorized_keys"
    own_signin
    AGENT_CHILD=1 bash_call "gh auth login --web"
    service_signin
}

@test "credentials: the judging names what the command changes" {
    run python3 -c "
import sys; sys.path.insert(0, '${GUARD_ROOT}/agent-hooks/claude-code')
import credentials
print(credentials.change(['gh', 'auth', 'login']))
print(credentials.change(['ssh-keygen', '-lf', 'k.pub']))
print(credentials.is_own(['gh', 'auth', 'login']), credentials.is_own(['passwd']), credentials.is_own(['ssh-keygen', '-p']))"
    [ "${lines[0]}" = "gh auth login changes a login" ]
    [ "${lines[1]}" = "None" ]
    [ "${lines[2]}" = "False True True" ]
}
