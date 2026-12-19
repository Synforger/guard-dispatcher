#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (ssh_routes.py): an ssh command given to a call that sends or fetches
# (`GIT_SSH_COMMAND`, `-c core.sshCommand`, the repository's own `core.sshCommand`) passes where `routes.txt` -- the
# machine's, or a boundary's own for the hosts its destinations place inside it -- spells that very command for the
# host the call goes to; every other swap stays refused. The fixtures are in _internal/area-guard.bash.

load ../../_internal/helpers
load _internal/area-guard

VPN="ssh -i /keys/vpn -o ProxyJump=bastion.vpn.example.com"

# vpn — a remote of the personal repository that lives behind the customer's VPN.
vpn() {
    git -C "${PERSONAL}" remote add vpn git@git.vpn.example.com:o/r.git
    seed_visibility o/r private
}

# route <hosts> <command> — a line of the machine's routes.txt.
route() { printf '%s %s\n' "$1" "$2" >> "${GUARD_CONFIG_DIR}/routes.txt"; }

# refused <line> <phrase> — the hook refuses the line in the personal repository, with the phrase in its reason.
refused() { bash_in "${PERSONAL}" "$1"; denied "$2" || { echo "not refused: $1: ${output}"; return 1; }; }
passes() { bash_in "${PERSONAL}" "$1"; passed || { echo "refused: $1: ${output}"; return 1; }; }

@test "ssh routes: an ssh command a line of routes.txt spells for the host passes, given in each way" {
    vpn
    route 'git.vpn.example.com' "${VPN}"
    local line
    for line in "GIT_SSH_COMMAND='${VPN}' git push vpn main" "GIT_SSH_COMMAND=\"${VPN}\" git fetch vpn" \
                "export GIT_SSH_COMMAND='${VPN}'; git pull vpn main" "env GIT_SSH_COMMAND='${VPN}' git ls-remote vpn" \
                "git -c core.sshCommand='${VPN}' push vpn main" "git -c core.sshCommand='${VPN}' fetch vpn" \
                "GIT_SSH_COMMAND='${VPN}' git push git@git.vpn.example.com:o/r.git main" \
                "GIT_SSH_COMMAND='  ${VPN}  ' git push vpn main"; do
        passes "${line}"
    done
    git -C "${PERSONAL}" config core.sshCommand "${VPN}"
    passes "git push vpn main"
    passes "git fetch vpn"
}

@test "ssh routes: an ssh command one character off, or no line for the host, or a host behind an alias, is refused" {
    vpn
    route 'git.vpn.example.com' "${VPN}"
    local line
    for line in "GIT_SSH_COMMAND='${VPN}x' git push vpn main" "GIT_SSH_COMMAND='ssh -i /keys/vpn' git push vpn main" \
                "GIT_SSH_COMMAND='${VPN}' git push origin main" "GIT_SSH_COMMAND='${VPN}' git fetch origin" \
                "git -c core.sshCommand='${VPN}x' push vpn main" "git -c core.sshCommand='${VPN}' push origin main" \
                "export GIT_SSH_COMMAND='${VPN}'; git push vpn main && git push origin main" \
                "GIT_SSH_COMMAND='\$X' git push vpn main" "export GIT_SSH_COMMAND='${VPN}x'; git push vpn main"; do
        refused "${line}" "sends with"
    done
    git -C "${PERSONAL}" config core.sshCommand "${VPN}x"
    refused "git push vpn main" "sends with the core.sshCommand of the repository"
    git -C "${PERSONAL}" config core.sshCommand "${VPN}"
    refused "git push origin main" "sends with the core.sshCommand of the repository"
}

@test "ssh routes: with no routes.txt every ssh command is refused, and the refusal names where one is written" {
    vpn
    refused "GIT_SSH_COMMAND='${VPN}' git push vpn main" "routes.txt"
    refused "GIT_SSH_COMMAND='${VPN}' git push vpn main" "the boundary's owner tab writes that line"
    refused "git -c core.sshCommand='${VPN}' fetch vpn" "routes.txt"
}

@test "ssh routes: a line of routes.txt lets nothing else through: the other variables and settings are refused all the same" {
    vpn
    route '*' "${VPN}"
    local line
    for line in "GIT_SSH=/x git push vpn main" "GIT_SSH_VARIANT=ssh git push vpn main" "GIT_EXEC_PATH=/x git push vpn main" \
                "GIT_PROXY_COMMAND=/x git push vpn main" "https_proxy=http://x:1 git push vpn main" \
                "PATH=/x:\$PATH git push vpn main" "GIT_SSL_NO_VERIFY=1 git fetch vpn" \
                "GIT_SSH_COMMAND='${VPN}' PATH=/x git push vpn main" \
                "git -c core.gitProxy=/x push vpn main" "git -c http.proxy=http://x:1 fetch vpn" \
                "git -c url.git@evil:.insteadOf=git@git.vpn.example.com: push vpn main"; do
        refused "${line}" "sends with"
    done
}

@test "ssh routes: a line in a boundary's own routes.txt works for the hosts its destinations place inside the boundary, and for no other" {
    vpn
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf '%s %s\n' 'git.vpn.example.com' "${VPN}" > "${GUARD_CONFIG_DIR}/areas/company/routes.txt"
    # no destinations line places the host in the company yet: the line is skipped, and says why
    refused "GIT_SSH_COMMAND='${VPN}' git push vpn main" "is not used: its destinations.txt places git.vpn.example.com outside company"
    printf 'host:*.other.example.com company\n' > "${GUARD_CONFIG_DIR}/areas/company/destinations.txt"
    refused "GIT_SSH_COMMAND='${VPN}' git push vpn main" "is not used"
    printf 'host:*.vpn.example.com company\n' > "${GUARD_CONFIG_DIR}/areas/company/destinations.txt"
    passes "GIT_SSH_COMMAND='${VPN}' git push vpn main"
    passes "git -c core.sshCommand='${VPN}' fetch vpn"
    refused "GIT_SSH_COMMAND='${VPN}x' git push vpn main" "sends with"
    # a line of the boundary for a host outside it is read, and skipped: the machine's own file is not the boundary's
    printf '%s %s\n' '*' "ssh -J elsewhere" > "${GUARD_CONFIG_DIR}/areas/company/routes.txt"
    refused "GIT_SSH_COMMAND='ssh -J elsewhere' git push origin main" "sends with"
}

@test "ssh routes: a push or a fetch with no ssh command given passes as before" {
    vpn
    local line
    for line in "git push origin main" "git fetch origin" "git pull origin main" "git push vpn main" "git ls-remote vpn" \
                "unset GIT_SSH_COMMAND; git push vpn main" "GIT_SSH_COMMAND='${VPN}' git status" \
                "GIT_SSH_COMMAND='${VPN}' make"; do
        passes "${line}"
    done
}

@test "ssh routes: a host is read as the address writes it: an ssh alias is the name routes.txt has to spell" {
    git -C "${PERSONAL}" remote add va vpnbox:o/r.git
    seed_visibility o/r private
    mkdir -p "${H}/.ssh"
    printf 'Host vpnbox\n  HostName 10.0.0.9\n' > "${H}/.ssh/config"
    route '10.0.0.9' "${VPN}"
    refused "GIT_SSH_COMMAND='${VPN}' git push va main" "no line of routes.txt declares it for vpnbox"
    route 'vpnbox' "${VPN}"
    passes "GIT_SSH_COMMAND='${VPN}' git push va main"
}
