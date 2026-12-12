"""Which commands and files change how the operator signs in: a password, a PIN, a key, a token,
a login. area-guard.py refuses such a call to an agent. A command that only looks (a status, a
list, printing a token or a public key) is not one. Of what changes, `is_own` and `own_file` tell
the machine's and the operator's own sign-in (nobody changes it but the operator) from the
sign-in of a service's tool or a token under `agent-platform/secrets` (the guard's tab changes
those, as it changes the guard's settings). Judging only: nothing here reads a file or runs a
command."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

import path_checks
from programs import registry


#: Subcommands that sign in or out, or make a token to sign in with.
LOGIN_WORDS = {
    "login", "logout", "signin", "signout", "sign-in", "sign-out", "adduser", "reauth",
    "setup-token", "add-authtoken", "authtoken",
}
#: The verbs after `auth` that only look.
AUTH_READS = {
    "status", "token", "list", "whoami", "show", "info", "help", "describe", "can-i",
    "print-access-token", "print-identity-token",
}
#: Nouns of what signs in: a following change verb changes it (`gh secret set`, `npm token create`).
KEY_NOUNS = {
    "token", "tokens", "access-token", "access-tokens", "api-key", "api-keys", "apikey", "apikeys",
    "key", "keys", "ssh-key", "ssh-keys", "gpg-key", "gpg-keys", "deploy-key", "deploy-keys",
    "secret", "secrets", "credential", "credentials", "password", "passwords", "passphrase",
    "keypair", "key-pair", "pat", "authorizations", "item", "items", "vault", "account",
}
CHANGE_VERBS = {
    "create", "new", "add", "generate", "gen", "set", "put", "update", "edit", "rotate",
    "regenerate", "renew", "reset", "revoke", "delete", "remove", "rm", "destroy", "import",
    "upload", "change", "insert", "init", "mv", "cp", "move", "forget", "unlock", "change-pass",
}
#: Programs that change the machine's or the operator's own sign-in, past those that every call of
#: changes one (`always` in the program table).
OWN_PROGRAMS = frozenset({
    "security", "fdesetup", "sysadminctl", "diskutil", "dscl", "pwpolicy", "chpass", "bioutil", "defaults",
    "ssh-keygen", "ssh-add", "gpg", "gpg2", "op",
})
#: How many subcommand words of a service tool are read: options and their values come later.
SUBCOMMAND_WORDS = 4

#: A configuration key that holds a credential (`credential.helper`, `//registry/:_authToken`,
#: `pypi-token.pypi`, `http.extraHeader`).
CREDENTIAL_KEY = re.compile(
    r"(?:^|[._:/-])(?:token|_?authtoken|_auth|password|passwd|secret|credentials?|api[-_]?key"
    r"|private[-_]?key|extraheader)(?:$|[._:/-])", re.IGNORECASE)
CONFIG_SET_VERBS = {"set", "add", "unset", "delete", "rm", "remove"}
CONFIG_WRITE_OPTIONS = {"--unset", "--unset-all", "--add", "--replace-all", "--remove-section"}
CONFIG_READ_OPTIONS = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l"}

#: A URL that holds a user and a password or token (`https://user:token@host/...`).
URL_WITH_LOGIN = re.compile(r"^[a-z][a-z0-9+.-]*://[^/@\s:]+:[^/@\s]+@", re.IGNORECASE)
TAILSCALE_REAUTH = re.compile(r"^--(?:auth-?key|force-reauth)(?:=|$)")
#: `gh api` endpoints of keys, tokens and secrets.
GH_API_CREDENTIALS = re.compile(
    r"(?:^|/)(?:keys|gpg_keys|ssh_signing_keys|deploy_keys|authorizations|access_tokens|secrets"
    r"|tokens|personal-access-tokens)(?:/|$)")
LOGIN_WINDOW = re.compile(r"loginwindow|askforpassword", re.IGNORECASE)


def change(words: list[str]) -> str | None:
    """What a simple command changes of how the operator signs in, or None. `words` start at the
    program, past what runs it (`sudo`, `env`, `xargs`: area-guard.py's program_words)."""
    words = past_runners(words)
    if not words:
        return None
    program = os.path.basename(words[0]).lower()
    args = words[1:]
    judge = SPECIFIC.get(program)
    if judge is not None:
        if found := judge(args):
            return f"{program} {found}"
        return None
    if program in _flagged(always=True):
        return f"{program} changes a password or a login"
    if program.startswith("git-credential-"):
        verb = _positional(args)[:1]
        return f"{program} {verb[0]}" if set(verb) & _told("git", "credential_verbs") else None
    if program in _flagged(service=True):
        return _service_change(program, args)
    return None


def is_own(words: list[str]) -> bool:
    """Whether a simple command that `change` names changes the machine's or the operator's own
    sign-in: a password, a login window, a keychain, FileVault, Touch ID, a key of the operator's.
    `words` start at the program, past what runs it."""
    words = past_runners(words)
    program = os.path.basename(words[0]).lower() if words else ""
    return program in OWN_PROGRAMS or program in _flagged(always=True)


def _told(program: str, key: str) -> frozenset[str]:
    """What the program table says under `key` of a program's `changes_credential`: its subcommands and options
    that read or change, and the words around them."""
    return registry.words_of(program, "changes_credential", key)


def _flagged(**keys: bool) -> frozenset[str]:
    """The programs the program table marks under `changes_credential` with `keys` (`service=True`)."""
    return registry.names_with("changes_credential", **keys)


def past_runners(words: list[str]) -> list[str]:
    """The words from the program a package runner runs (`npx vercel login` -> `vercel login`)."""
    for _ in range(4):
        if not words:
            return words
        program = os.path.basename(words[0]).lower()
        rest = words[1:]
        if program in registry.names_with("runs_rest", form="package"):
            words = _from_first_positional(rest)
        elif program in registry.names_with("runs_rest", form="leading") and (after := _after_leading(program, rest)) is not None:
            words = after
        elif program == "op" and rest[:1] == ["run"] and "--" in rest:
            words = rest[rest.index("--") + 1:]
        elif rest and _positional(rest)[:1] and _positional(rest)[0] in registry.words_of(program, "runs_rest", "subcommands", runner=True):
            words = _from_first_positional(rest[rest.index(_positional(rest)[0]) + 1:])
        else:
            return words
    return words


def _after_leading(program: str, rest: list[str]) -> list[str] | None:
    """The command a leading runner runs, or None when it runs none (`direnv allow`, `script` alone)."""
    leading = next(entry for entry in registry.entries(program, "runs_rest") if entry.get("form") == "leading")
    verb, taken = leading.get("verb"), leading["words_taken"]
    valued = registry.words_of(program, "runs_rest", "options_with_value", form="leading")
    words, skip = [], False
    for i, word in enumerate(rest):
        if skip:
            skip = False
        elif word.startswith("-") and not words:
            skip = word in valued
        else:
            words = rest[i:]
            break
    if verb is not None:
        if words[:1] != [verb]:
            return None
        words = words[1:]
    words = words[taken:]
    return words or None


def _from_first_positional(words: list[str]) -> list[str]:
    at = next((i for i, w in enumerate(words) if not w.startswith("-")), len(words))
    return words[at:]


def _positional(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-")]


def _letters(args: list[str]) -> set[str]:
    """The letters of the short options among `args` (`-lf` gives l and f)."""
    return {c for a in args if a.startswith("-") and not a.startswith("--") for c in a[1:]}


#: Subcommand groups a tool puts before its own (`gcloud beta auth login`).
RELEASE_TRACKS = {"alpha", "beta"}
#: Subcommands that only look, so nothing after them changes a login.
LOOKING = {"search", "view", "status", "list", "ls", "show", "get", "describe", "help"}


def _subcommands(program: str, args: list[str]) -> list[str]:
    """The subcommand words of a service tool: the words before its first option, past the global
    options it is given first (and their values). An option's value is no subcommand."""
    valued = _told(program, "global_options_with_value")
    words: list[str] = []
    skip = False
    for word in args:
        if word == "--":
            break
        elif skip:
            skip = False
        elif word.startswith("-"):
            if words and not _is_auth_group(words):
                break
            # Before the subcommand, or between the `auth` group and its verb (`gh auth --hostname h
            # login`), an option is passed, with its value when it is known to take one: an option
            # not known leaves the next word read, so a verb after it is not taken for its value.
            skip = word in valued
        else:
            words.append(word)
    return words[:SUBCOMMAND_WORDS]


def _is_auth_group(words: list[str]) -> bool:
    """Whether the words so far are the `auth` group of the tool's subcommands (`auth`, `beta auth`),
    not a name that happens to be `auth` (`docker run auth`)."""
    return words[-1] == "auth" and (len(words) == 1 or (len(words) == 2 and words[0] in RELEASE_TRACKS))


def _service_change(program: str, args: list[str]) -> str | None:
    words = _subcommands(program, args)
    pieces = [piece for w in words for piece in w.split(":")]
    if pieces[:1] and pieces[0] in LOOKING:
        return None
    if program in _flagged(password_store=True) and pieces[:1] and pieces[0] in CHANGE_VERBS | LOGIN_WORDS:
        return f"{program} {pieces[0]} changes a stored password"
    for i, word in enumerate(pieces):
        if word in LOGIN_WORDS:
            return f"{program} {' '.join(pieces[:i + 1])} signs in or out"
        if _is_auth_group(pieces[:i + 1]) and i + 1 < len(pieces) and pieces[i + 1] not in AUTH_READS:
            return f"{program} {' '.join(pieces[:i + 2])} changes a login"
        if word in KEY_NOUNS and i + 1 < len(pieces) and pieces[i + 1] in CHANGE_VERBS:
            return f"{program} {' '.join(pieces[:i + 2])} changes a key, a token or a secret"
        if program in _flagged(verb_first=True) and word in CHANGE_VERBS and i + 1 < len(pieces) \
                and pieces[i + 1] in {"secret", "secrets"}:
            return f"{program} {' '.join(pieces[:i + 2])} changes a secret"
        if program in _flagged(env_tool=True) and word == "env" and i + 1 < len(pieces) and pieces[i + 1] in CHANGE_VERBS:
            return f"{program} env {pieces[i + 1]} changes a secret the service keeps"
    if key := _config_key(_positional(args)[:SUBCOMMAND_WORDS], args):
        return f"{program} config {key} sets a credential"
    if program == "gh" and pieces[:1] == ["api"]:
        return _gh_api(args)
    if program == "tailscale":
        return _tailscale(pieces, args)
    if program == "kubectl" and pieces[:2] == ["config", "set-credentials"]:
        return "kubectl config set-credentials changes a login"
    if program == "aws":
        return _aws(pieces)
    return None


def _config_key(words: list[str], args: list[str]) -> str | None:
    """The credential key a `config` subcommand writes (`npm config set //r/:_authToken x`,
    `poetry config pypi-token.pypi x`, `git config --unset credential.helper`), or None."""
    if "config" not in words:
        return None
    rest = words[words.index("config") + 1:]
    options = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    if options & CONFIG_READ_OPTIONS and not options & CONFIG_WRITE_OPTIONS:
        return None
    if rest[:1] and rest[0] in CONFIG_SET_VERBS:
        key = rest[1] if len(rest) > 1 else None
    elif options & CONFIG_WRITE_OPTIONS or len(rest) >= 2:
        key = rest[0] if rest else None
    else:
        key = None
    return key if key and CREDENTIAL_KEY.search(key) else None


def _gh_api(args: list[str]) -> str | None:
    endpoint = next((a for a in _positional(args)[1:]), "")
    if not GH_API_CREDENTIALS.search(endpoint):
        return None
    method = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in {"-X", "--method"}), None)
    method = method or next((a.split("=", 1)[1] for a in args if a.startswith("--method=")), None)
    writes = method.upper() != "GET" if method else bool(set(args) & _told("gh", "api_body_options"))
    return f"api {endpoint} writes a key, a token or a secret" if writes else None


def _tailscale(pieces: list[str], args: list[str]) -> str | None:
    if pieces[:1] == ["switch"]:
        return "tailscale switch changes the login"
    if pieces[:1] == ["up"] and any(TAILSCALE_REAUTH.match(a) for a in args):
        return "tailscale up signs in again"
    if pieces[:1] == ["lock"] and pieces[1:2] not in (["status"], ["log"], []):
        return f"tailscale lock {pieces[1]} changes the tailnet's signing keys"
    if pieces[:1] == ["cert"]:
        return "tailscale cert makes a TLS key"
    return None


def _aws(pieces: list[str]) -> str | None:
    if pieces[:1] == ["configure"] and pieces[1:2] not in (["get"], ["list"], ["list-profiles"],
                                                           ["export-credentials"]):
        return "aws configure sets the keys"
    action = pieces[1] if len(pieces) > 1 else ""
    if re.match(r"(?:create|delete|update|put|rotate|reset|change|upload|enable|deactivate|resync)-", action) \
            and re.search(r"secret|access-key|login-profile|password|credential|ssh-public-key|mfa"
                          r"|signing-certificate|key-pair|api-key", action):
        return f"aws {pieces[0]} {action} changes a key or a secret"
    return None


def _security(args: list[str]) -> str | None:
    verb = _positional(args)[:1]
    if not verb:
        return None
    if verb[0] in _told("security", "setter_subcommands") and "-s" in args:
        return f"{verb[0]} -s sets the keychains"
    if verb[0] == "authorizationdb":
        rest = _positional(args)[1:2]
        return None if rest == ["read"] else "authorizationdb changes who may sign in to what"
    return None if verb[0] in _told("security", "read_subcommands") else f"{verb[0]} changes the keychain"


def _fdesetup(args: list[str]) -> str | None:
    verb = _positional(args)[:1]
    return f"{verb[0]} changes FileVault's keys" if verb and verb[0].lower() not in _told("fdesetup", "read_subcommands") else None


def _sysadminctl(args: list[str]) -> str | None:
    found = [a for a in args if a.lower() in _told("sysadminctl", "change_options")]
    return f"{found[0]} changes a password or a login" if found else None


def _diskutil(args: list[str]) -> str | None:
    found = [a for a in args if a.lower() in _told("diskutil", "change_subcommands")]
    return f"{found[0]} changes a disk's passphrase" if found else None


def _dscl(args: list[str]) -> str | None:
    if "-passwd" in args:
        return "-passwd changes a password"
    if set(args) & _told("dscl", "edit_options") \
            and any(registry.regex("dscl", "changes_credential", "password_attribute").search(a) for a in args):
        return "changes a password attribute"
    return None


def _pwpolicy(args: list[str]) -> str | None:
    found = [a for a in args if re.match(r"-(?:set|clear|enable|disable)", a, re.IGNORECASE)]
    return f"{found[0]} changes the password policy" if found else None


def _ssh_keygen(args: list[str]) -> str | None:
    letters = _letters(args)
    changes = letters & registry.letters_of("ssh-keygen", "changes_credential", "change_letters")
    if changes:
        return f"-{sorted(changes)[0]} changes a key or the trusted hosts"
    if letters & registry.letters_of("ssh-keygen", "changes_credential", "read_letters"):
        return None
    return "makes a key"


def _ssh_add(args: list[str]) -> str | None:
    return None if _letters(args) & registry.letters_of("ssh-add", "changes_credential", "read_letters") else "changes the keys the agent signs in with"


def _gpg(args: list[str]) -> str | None:
    found = [a for a in args if a.split("=", 1)[0] in _told("gpg", "change_options")]
    return f"{found[0]} changes a key" if found else None


def _git(args: list[str]) -> str | None:
    rest, skip = [], False
    for i, a in enumerate(args):
        if skip:
            skip = False
        elif a in registry.words_of("git", "reads", "option", position="global") | registry.value_arguments("git"):
            skip = True
        elif a.startswith("-") and not rest:
            continue
        else:
            rest = args[i:]
            break
    if rest[:1] and (rest[0] == "credential" or rest[0].startswith("credential-")) \
            and set(_positional(rest[1:])[:1]) & _told("git", "credential_verbs"):
        return f"{rest[0]} {_positional(rest[1:])[0]} changes a stored login"
    if rest[:2] in (["remote", "set-url"], ["remote", "add"]) and any(URL_WITH_LOGIN.search(a) for a in rest[2:]):
        return f"remote {rest[1]} keeps a login in the URL"
    if rest[:1] == ["config"] and (key := _config_key(["config", *_positional(rest[1:])], rest[1:])):
        return f"config {key} sets a credential"
    return None


def _openssl(args: list[str]) -> str | None:
    verb = _positional(args)[:1]
    if not verb:
        return None
    if verb[0] in _told("openssl", "key_maker_subcommands"):
        return f"{verb[0]} makes a key"
    if verb[0] == "req" and "-newkey" in args:
        return "req -newkey makes a key"
    if verb[0] == "ecparam" and "-genkey" in args:
        return "ecparam -genkey makes a key"
    key_tool = verb[0] in _told("openssl", "key_tool_subcommands")
    if key_tool and any(registry.regex("openssl", "changes_credential", "encrypts_option").match(a) for a in args):
        return f"{verb[0]} sets a key's passphrase"
    if key_tool and any(a.startswith("-passin") for a in args) and "-out" in args:
        return f"{verb[0]} writes a key without its passphrase"
    return None


def _htpasswd(args: list[str]) -> str | None:
    return None if "-v" in args else "changes a password"


def _key_maker(letters: str):
    def judge(args: list[str]) -> str | None:
        found = _letters(args) & set(letters)
        return f"-{sorted(found)[0]} makes or changes a key" if found else None
    return judge


def _wg(args: list[str]) -> str | None:
    verb = _positional(args)[:1]
    if verb and verb[0] in {"genkey", "genpsk"}:
        return f"{verb[0]} makes a key"
    if verb == ["set"] and {"private-key", "preshared-key"} & set(args):
        return "set changes a key"
    return None


def _bioutil(args: list[str]) -> str | None:
    found = [a for a in args if a in _told("bioutil", "change_options")]
    return f"{found[0]} changes Touch ID" if found else None


def _defaults(args: list[str]) -> str | None:
    verb = _positional(args)[:1]
    if verb and verb[0] in {"write", "delete"} and any(LOGIN_WINDOW.search(a) for a in args):
        return f"{verb[0]} changes how the Mac signs in"
    return None


def _op(args: list[str]) -> str | None:
    words = _positional(args)[:SUBCOMMAND_WORDS]
    if words[:1] and words[0] in LOGIN_WORDS:
        return f"{words[0]} signs in or out"
    if len(words) > 1 and words[1] in CHANGE_VERBS:
        return f"{words[0]} {words[1]} changes a stored password"
    return None


def _chpass(args: list[str]) -> str | None:
    """chpass edits the password too, but for `-s <shell>` (and `-u <user>`), which sets the shell only."""
    rest, skip = [], False
    for word in args:
        if skip:
            skip = False
        elif word in ("-s", "-u"):
            skip = True
        else:
            rest.append(word)
    return None if "-s" in args and not rest else "changes a password or a login"


def _curl(args: list[str]) -> str | None:
    urls = [a for a in args if GITHUB_API.match(a)]
    if not any(GH_API_CREDENTIALS.search(GITHUB_API.sub("", url).split("?", 1)[0]) for url in urls):
        return None
    method = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-X", "--request")), None)
    writes = method.upper() != "GET" if method else any(
        a in _told("curl", "body_options")
        or a.startswith(tuple(_told("curl", "body_prefixes"))) for a in args)
    return "writes to a keys, tokens or secrets endpoint of GitHub" if writes else None


#: A GitHub API address, and the options that give curl a body (which make it a POST).
GITHUB_API = re.compile(r"^https?://api\.github\.com/")


def _launchctl(args: list[str]) -> str | None:
    if args[:1] == ["setenv"] and len(args) > 1 and SECRET_NAME.search(args[1]):
        return f"setenv {args[1]} hands a secret to every program of the session"
    return None


#: A variable's name that holds a secret.
SECRET_NAME = re.compile(r"token|key|secret|passw|credential", re.IGNORECASE)


#: The programs judged by their own reading of the arguments.
SPECIFIC = {
    "security": _security, "fdesetup": _fdesetup, "sysadminctl": _sysadminctl,
    "diskutil": _diskutil, "dscl": _dscl, "pwpolicy": _pwpolicy, "ssh-keygen": _ssh_keygen,
    "ssh-add": _ssh_add, "gpg": _gpg, "gpg2": _gpg, "git": _git, "openssl": _openssl,
    "htpasswd": _htpasswd, "minisign": _key_maker("GC"), "signify": _key_maker("G"), "wg": _wg,
    "bioutil": _bioutil, "defaults": _defaults, "op": _op, "chpass": _chpass, "curl": _curl,
    "launchctl": _launchctl,
}

def handed_lines(words: list[str]) -> list[str]:
    """The command lines a simple command hands on as text to run: `su -c '…'`, `ssh <host> <command>`
    (the other machine runs it), `tmux send-keys '…' Enter` (typed into a shell), the `spawn` lines of
    `expect -c`, and the `do shell script "…"` strings of `osascript -e`. `words` start at the program."""
    if not words:
        return []
    program, args = os.path.basename(words[0]).lower(), words[1:]
    if program == "su" and "-c" in args[:-1]:
        return [args[args.index("-c") + 1]]
    if program == "ssh":
        rest, skip = [], False
        for i, word in enumerate(args):
            if skip:
                skip = False
            elif word.startswith("-") and not rest:
                skip = word in registry.words_of("ssh", "sends", "options_with_value")
            else:
                rest = args[i:]
                break
        return [" ".join(rest[1:])] if len(rest) > 1 else []
    if program == "tmux" and set(args) & {"send-keys", "send"}:
        at = next(i for i, w in enumerate(args) if w in ("send-keys", "send"))
        keys, skip = [], False
        for word in args[at + 1:]:
            if skip:
                skip = False
            elif word in ("-t", "-N"):
                skip = True
            elif not word.startswith("-") and word not in registry.words_of("tmux", "sends", "key_names"):
                keys.append(word)
        return [" ".join(keys)] if keys else []
    if program == "expect" and "-c" in args[:-1]:
        return [m.group(1) for m in EXPECT_SPAWN.finditer(args[args.index("-c") + 1])]
    if program == "osascript":
        scripts = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-e"]
        return [m.group(1).replace('\\"', '"') for code in scripts for m in DO_SHELL_SCRIPT.finditer(code)]
    return []


EXPECT_SPAWN = re.compile(r"\bspawn\s+([^;\n]+)")
DO_SHELL_SCRIPT = re.compile(r'do shell script\s+"((?:[^"\\]|\\.)*)"')


def changed_paths(words: list[str]) -> list[str]:
    """The paths a simple command takes away (`rm`, `trash`, `unlink`), moves away (the sources of
    `mv`) or opens up (`chmod`, `chown`), as written: what it writes is read elsewhere."""
    if not words:
        return []
    program = os.path.basename(words[0]).lower()
    paths = _positional(words[1:])
    if program in registry.names_with("removes", paths="all"):
        return paths
    if program == "mv":
        return paths[:-1]
    if program in registry.names_with("writes", changes_mode=True):
        return paths[1:]
    return []


def holds_credentials(path: Path, home: Path, *, own: bool = False) -> bool:
    """Whether taking away, moving away or opening up `path` (resolved) reaches a file that keeps a
    password, a key or a token: the file itself, or a folder that holds one (`~/.ssh`, the home).
    With `own`, only a file that keeps the machine's or the operator's own sign-in counts."""
    if credential_file(path, home, own=own):
        return True
    try:
        parts = path.relative_to(home).parts
    except ValueError:
        return any(Path(f) == path or path in Path(f).parents for f in MACHINE_FILES)
    if path_checks.is_file(path, untold=False):
        return False          # a file is the credential itself or none: its name is no folder of one
    for pattern in OWN_HOME_FILES if own else HOME_FILES:
        folder = pattern.rsplit("/", 1)[0].split("/") if "/" in pattern else []
        # A part matched by a pattern (`.claude*`) names a folder of credentials only when it is one:
        # `~/.claude.json.bak` matches the name, and is no folder.
        if folder and len(parts) <= len(folder) and all(
                part == glob or (fnmatch.fnmatchcase(part, glob)
                                 and path_checks.is_dir(home.joinpath(*parts[:i + 1]), untold=True))
                for i, (part, glob) in enumerate(zip(parts, folder))):
            return True
    return not parts


#: Files that keep the operator's own sign-in, from the home folder: no tab changes them.
OWN_HOME_FILES = (
    ".ssh/id_*", ".ssh/*.pem", ".ssh/*.key", ".ssh/authorized_keys*", ".ssh/identity*",
    ".ssh/allowed_signers", ".gnupg/**", "Library/Keychains/**", ".config/op/**", ".password-store/**",
)
#: Files that keep a service's password, key or token, from the home folder: the guard's tab changes them.
SERVICE_HOME_FILES = (
    ".config/gh/hosts.yml", ".netrc", ".git-credentials", ".config/git/credentials", ".docker/config.json",
    ".npmrc", ".aws/credentials", ".config/gcloud/**", ".azure/**", ".pypirc", ".cargo/credentials",
    ".cargo/credentials.toml", ".gem/credentials", ".cache/huggingface/token", ".huggingface/token",
    ".claude*/.credentials.json", "agent-platform/secrets/**",
)
#: Every file that holds a password, a key or a token, from the home folder.
HOME_FILES = OWN_HOME_FILES + SERVICE_HOME_FILES
#: Files outside the home folder that hold the machine's sign-in.
MACHINE_FILES = ("/etc/kcpassword",)


def credential_file(path: Path, home: Path, *, own: bool = False) -> bool:
    """Whether writing `path` (already resolved) changes a password, a key or a token kept in a
    file. `home` is the resolved home folder. With `own`, only a file that keeps the machine's or
    the operator's own sign-in counts (OWN_HOME_FILES, MACHINE_FILES)."""
    if path.as_posix() in MACHINE_FILES:
        return True
    try:
        relative = path.relative_to(home).as_posix()
    except ValueError:
        return False
    return any(_matches(relative, pattern) for pattern in (OWN_HOME_FILES if own else HOME_FILES))


def _matches(relative: str, pattern: str) -> bool:
    """`folder/**` is everything under the folder; another pattern matches one file at its depth."""
    if pattern.endswith("/**"):
        folder = pattern[:-3]
        return relative == folder or relative.startswith(folder + "/")
    return fnmatch.fnmatchcase(relative, pattern) and relative.count("/") == pattern.count("/")
