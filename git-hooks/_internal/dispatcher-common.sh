#!/usr/bin/env bash
# =============================================================================
# Global Git Hooks Dispatcher — Common Library
# =============================================================================
# Shared helpers used by every dispatcher hook (pre-commit / commit-msg /
# pre-push). Sourced, never executed directly.
#
# Contract:
#   - Kept minimal: repo classification + delegation to repo-local hooks.
#   - Never mutates the working tree or git state.
#   - No external dependencies beyond POSIX + git.
# =============================================================================

# Repo classification.
#
# Emits one of:
#   enforced   — local opt-in via `git config guard.scope enforced`
#   corpus     — `guard.scope corpus`: a repository whose text holds the word
#                lists' words by design (an agent's own notes) — no word or
#                identity scan, but the private-document scan still runs:
#                on what a commit adds, against the areas the repository sits
#                outside of, and on what a push sends, against its destination.
#                A repository inside an agent's own folder
#                (`<platform root>/agents/<agent>/`) with no scope of its own
#                is `corpus` too: the place says what it holds
#   exempt     — opt-out via `guard.scope=exempt`, or the repo working tree
#                sits under a prefix configured via `guard.exemptPrefix`
#                (blanket opt-out for a private state tree whose contents
#                would structurally trip the baseline word list)
#   synforger  — remote URL points at the Synforger GitHub organisation
#   other      — remote URL points elsewhere (personal / third-party / work)
#   no-remote  — no `origin` remote configured (fresh repo / detached working tree)
#
# The `synforger` / `enforced` results are what the dispatcher uses to decide
# whether to enforce baseline scans on a repo that does not carry its own
# hooks. Everything else is opt-in: it only gets whatever hooks it ships.
# `exempt` is a hard skip — dispatcher does nothing at all, and doctor stops
# flagging local hook overrides as gaps.
#
# `guard.scope` enables machine-side blanket opt-ins through git's own
# conditional include — nothing is written into any repository:
#
#   # ~/.gitconfig
#   [includeIf "gitdir:~/path/to/corp-org/"]
#       path = ~/.gitconfig-corp
#   # ~/.gitconfig-corp
#   [guard]
#       scope = enforced
#       wordlist = $HOME/.config/anon-words/corp.txt
#       allowedEmails = you@users.noreply.github.com,noreply@github.com
#
# `guard.exemptPrefix` gives every repo whose physical working-tree root
# starts with the configured absolute path the `exempt` classification —
# useful for a private state directory whose contents include the very
# words the master list flags. Set once on the machine and every clone/init
# under that tree inherits the opt-out.
# Is this the URL of a repository of the Synforger org? Accepts both HTTPS
# (github.com/Synforger/…) and SSH (git@github.com:Synforger/…) forms, including custom
# host aliases like `github-synforger`. Case-insensitive to tolerate the org name being
# written in any case.
dispatcher::is_synforger_url() {
    printf '%s' "${1:-}" | grep -Eqi '(github[^/:]*[/:])synforger/'
}

# dispatcher::in_agent_folder — true when the repository's working tree lies inside an agent's
# own folder (`<platform root>/agents/<agent>/`). Without a platform root there are no such folders.
dispatcher::in_agent_folder() {
    [ -n "${AGENT_PLATFORM_ROOT:-}" ] || return 1
    local agents top
    agents="$(python3 "$(dispatcher::guard_root)/_common/guard_places.py" agents 2>/dev/null || true)"
    [ -n "${agents}" ] && [ -d "${agents}" ] || return 1
    agents="$(cd -P "${agents}" && pwd)"
    top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
    [ -n "${top}" ] || return 1
    top="$(cd -P "${top}" && pwd)"
    case "${top}/" in
        "${agents}"/*/*) return 0 ;;
    esac
    return 1
}

dispatcher::detect_repo_kind() {
    local scope
    scope="$(git config --get guard.scope 2>/dev/null || true)"
    if [ "${scope}" = "enforced" ]; then
        echo "enforced"
        return 0
    fi
    if [ "${scope}" = "exempt" ]; then
        echo "exempt"
        return 0
    fi
    if [ "${scope}" = "corpus" ]; then
        echo "corpus"
        return 0
    fi

    # Path-prefix opt-out. Reads the working tree root and matches it
    # against `guard.exemptPrefix`; a leading `~` is expanded to $HOME so
    # the config value can stay portable across machines.
    local exempt_prefix
    exempt_prefix="$(git config --get guard.exemptPrefix 2>/dev/null || true)"
    if [ -n "${exempt_prefix}" ]; then
        exempt_prefix="${exempt_prefix/#\~/${HOME}}"
        local top
        top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
        case "${top}" in
            "${exempt_prefix}"|"${exempt_prefix}"/*)
                echo "exempt"
                return 0
                ;;
        esac
    fi

    # A repository inside an agent's own folder holds that agent's notes, the words the word lists
    # flag among them by design: with no scope of its own it is `corpus`, as the agent itself is.
    # The place decides, so a repository the agent has just made (a tier with its own history)
    # needs nobody's yes before its first commit. A repository elsewhere inside an area (a work
    # repository, a deliverable) keeps the word scan.
    if dispatcher::in_agent_folder; then
        echo "corpus"
        return 0
    fi

    local url
    url="$(git config --get remote.origin.url 2>/dev/null || true)"

    if [ -z "${url}" ]; then
        echo "no-remote"
        return 0
    fi

    if dispatcher::is_synforger_url "${url}"; then
        echo "synforger"
        return 0
    fi

    echo "other"
}

# Does the machine trust this repository's own hooks? Judged from the machine's git settings and
# the repository's remote, never from a file the repository's tree carries (hook_trust.py):
#   guard.localHooks  true — this repository (its .git/config) or a whole folder of them (an
#                     includeIf file of the machine's config) is allowed
#   guard.hookOwners  comma-separated GitHub owners whose repositories are allowed, added to the
#                     built-in Synforger org, for a hook that a branch of origin carries as it is
# The fetch address of `origin` is the one git itself uses (url.<base>.insteadOf applied).
#
# Usage:  dispatcher::local_hooks_trusted <hook-name> <hook path>
# Exit 0: trusted. 1: the repository is not trusted. 2: its owner is, but no branch of origin
# carries this hook.
dispatcher::local_hooks_trusted() {
    local hook_name="$1" local_hook="$2"
    local allowed owners url hook_object origin_objects
    allowed="$(git config --type=bool --get guard.localHooks 2>/dev/null || true)"
    owners="$(git config --get-all guard.hookOwners 2>/dev/null | tr '\n' ',' || true)"
    url="$(git remote get-url origin 2>/dev/null || true)"
    # --no-filters: the bytes that run are counted, not what the attributes would turn them back into.
    hook_object="$(git hash-object --no-filters -- "${local_hook}" 2>/dev/null || true)"
    origin_objects="$(git for-each-ref --format="%(refname):.githooks/${hook_name}" refs/remotes/origin/ 2>/dev/null \
        | git cat-file --batch-check='%(objectname)' 2>/dev/null || true)"
    python3 "$(dispatcher::guard_root)/git-hooks/_internal/hook_trust.py" \
        --local-hooks "${allowed:-unset}" --owners "${owners}" --url "${url}" \
        --hook-object "${hook_object}" --origin-objects "${origin_objects}"
}

# Run the repo-local hook if it exists and the repository is trusted, then RETURN
# (AND-composition).
#
# Usage:  dispatcher::run_local_hook <hook-name> "$@"
#
# Looks for `<repo-root>/.githooks/<hook-name>` and, when present, executable and a hook the
# machine trusts (dispatcher::local_hooks_trusted), runs it with the original arguments
# and propagates its exit code. Unlike an exec-style delegation, control returns to the caller so
# the dispatcher's own baseline checks still run afterwards — a repo-local hook adds rules on top
# of the baseline, it can never replace it. A hook that is not run costs the operation nothing:
# one line on stderr names the hook and the settings that allow it.
#
# stdin is inherited; hooks that consume ref lines (pre-push) must capture
# stdin themselves before calling this and re-feed it (see pre-push).
#
# Returns:
#   0 — no local hook, a local hook that was not run, or the local hook passed
#   N — the local hook's non-zero exit code
dispatcher::run_local_hook() {
    local hook_name="$1"
    shift

    local repo_root
    repo_root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
    [ -n "${repo_root}" ] || return 0

    local local_hook="${repo_root}/.githooks/${hook_name}"
    [ -x "${local_hook}" ] || return 0

    local verdict=0
    dispatcher::local_hooks_trusted "${hook_name}" "${local_hook}" || verdict=$?
    case "${verdict}" in
        0) ;;
        2)
            printf 'guard: .githooks/%s of this repository was not run (no branch of its origin carries this hook: a branch fetched from elsewhere, or an edit not yet pushed). It runs once a branch of origin carries it, or with `git config guard.localHooks true` (this repository).\n' \
                "${hook_name}" >&2
            return 0
            ;;
        *)
            printf 'guard: .githooks/%s of this repository was not run (its origin is not a trusted owner). Allow it with `git config guard.localHooks true` (this repository) or `git config guard.hookOwners <owner>` (that owner'"'"'s repositories).\n' \
                "${hook_name}" >&2
            return 0
            ;;
    esac

    "${local_hook}" "$@"
}

# Root of the guard-dispatcher checkout this library lives in. Hooks are
# symlinked into ~/.git-hooks/, so resolve through the symlink to find the
# real checkout (and its bundled scanners/).
dispatcher::guard_root() {
    local src="${BASH_SOURCE[0]}"
    while [ -L "${src}" ]; do
        src="$(readlink "${src}")"
    done
    # cd -P resolves directory-level symlinks before walking up (the
    # installed lib is a symlinked directory, so the file inside it is not
    # itself a symlink and the readlink loop above does not fire).
    ( cd -P "$(dirname "${src}")" >/dev/null 2>&1 && cd ../.. >/dev/null 2>&1 && pwd )
}

# Locate a scanner by name: <guard-root>/scanners/<role>/<name>. A copy a
# repository carries is not used: an old or broken copy would replace the
# machine's scan without the guard knowing. A repository adds checks of its
# own through its `.githooks/`, which run first (AND-composition).
# Emits the path on stdout when found, nothing otherwise. Callers decide
# whether an absent scanner is fatal. A caller names the scanner alone, so
# the folder of its role is found here.
dispatcher::locate_scanner() {
    local name="$1"
    local bundled
    for bundled in "$(dispatcher::guard_root)"/scanners/*/"${name}"; do
        case "${bundled}" in
            */_internal/*) continue ;;
        esac
        if [ -f "${bundled}" ]; then
            printf '%s' "${bundled}"
            return 0
        fi
    done
}

dispatcher::locate_anon_scanner() { dispatcher::locate_scanner "anon-scan.sh"; }
dispatcher::locate_deep_scanner() { dispatcher::locate_scanner "anon-audit-deep.sh"; }

# The committer identities enforced repos may use (one per line).
#
# `git config guard.allowedEmails` (comma-separated) overrides the built-in
# list — set it in the same conditional-include file as `guard.scope` so a
# work scope can carry its own identities. Without the override, the
# built-in Synforger identities apply.
dispatcher::allowed_emails() {
    local configured
    configured="$(git config --get guard.allowedEmails 2>/dev/null || true)"
    if [ -n "${configured}" ]; then
        printf '%s' "${configured}" | tr ',' '\n' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | grep -v '^$'
        return 0
    fi
    printf '%s\n' \
        'synforge.dev@gmail.com' \
        'synforger@users.noreply.github.com' \
        'noreply@github.com'
    # The last entry is GitHub itself — it is the committer on every
    # server-side squash merge, so ranges that include merged history
    # would otherwise always fail.
}

# Identities that may legitimately appear in *history* but never as the
# operator's own.
#
# GitHub-hosted bot accounts always take the form
# `<numeric id>+<name>[bot]@users.noreply.github.com`. The account belongs to
# GitHub, the address is public on every pull request such a bot opens, and it
# carries no personal or organisational information — the same reasoning that
# already admits `noreply@github.com`. A merged dependabot PR puts one of these
# into the history, and promoting that history to another branch then fails an
# identity check that has nothing to protect: the commits are already public.
#
# Matched by shape rather than listed one literal at a time, because the next
# bot — renovate, copilot, a re-numbered dependabot — would otherwise fail in
# exactly the same way and need the same one-off entry.
#
# Deliberately NOT part of dispatcher::allowed_emails: pre-commit uses that
# list to check who *you* are committing as, and the operator is never a bot.
dispatcher::history_identity_exempt_re() {
    # The id in front is there for an app's bot and missing for GitHub's own (github-actions[bot]).
    printf '%s' '^([0-9]+\+)?[A-Za-z0-9._-]+\[bot\]@users\.noreply\.github\.com$'
}

# Branches that must never receive a direct push from this machine.
# PR merges happen server-side, so a local push to these refs is always a
# process violation, except the very first push that creates the branch
# on the remote (remote sha = zeros).
dispatcher::protected_branch() {
    case "$1" in
        refs/heads/main|refs/heads/develop) return 0 ;;
        *) return 1 ;;
    esac
}

# Does this push go to a host where merges happen through pull requests?
#
# The protected-branch refusal exists because such merges happen server-side:
# a direct local push to main/develop there skips the review. A remote with no
# pull requests at all (a plain ssh host holding a rail's history) has no such
# flow, and refusing there only makes the sanctioned direct push impossible.
# Unknown (= no URL given) counts as a pull-request host, the safe side.
dispatcher::merges_through_prs() {
    local url="${1:-}"
    [ -z "${url}" ] && return 0
    printf '%s' "${url}" | grep -Eqi '(^|[@/.])github[^/:]*[/:]'
}

# Return the name of the default branch (best effort, no origin fetch).
# Emits the branch name on stdout; falls back to whichever of main/master
# actually exists on origin, then plain "main" as a last resort.
#
# Self-heals when refs/remotes/origin/HEAD is stale (a force-push or a
# repo rename can leave it pointing at a ref that no longer exists — the
# original bug that made pre-push scan 22 commits instead of 1).
dispatcher::default_branch() {
    local ref
    ref="$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || true)"
    if [ -n "${ref}" ] && git rev-parse --verify "${ref}" >/dev/null 2>&1; then
        printf '%s' "${ref#origin/}"
        return 0
    fi
    local candidate
    for candidate in main master; do
        if git rev-parse --verify "origin/${candidate}" >/dev/null 2>&1; then
            printf '%s' "${candidate}"
            return 0
        fi
    done
    printf 'main'
}
