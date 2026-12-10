"""doctor.sh's look at `local-names.txt`: whether its lines are what this machine serves now. It reads the
file and asks `tailscale` (serve_names judges). Prints one line per finding and exits 1 when it
differs, prints one line and exits 0 when it matches or cannot ask, and prints nothing with exit 3
on a machine with no such file that serves nothing (or cannot be asked). A machine that serves names
and keeps no file differs: a name served with no line reaches a blocked endpoint unblocked. It names
ports only, not the machine's names.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2] / "agent-hooks/claude-code"))
import local_names  # noqa: E402
import serve_names  # noqa: E402

APP_CLI = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
ASK_TIMEOUT_S = 10
NO_FILE = 3


def main() -> int:
    kept = local_names.guard_places.setting("local-names.txt").is_file()
    try:
        declared = set(local_names.declared())
    except ValueError as error:
        print(f"{error}: nothing is sent past it")
        return 1
    cli = shutil.which("tailscale") or APP_CLI
    try:
        serve = json.loads(ask(cli, "serve", "status", "--json") or "{}")
        own = json.loads(ask(cli, "status", "--json"))["Self"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        if not kept:
            return NO_FILE
        print("local-names.txt is not compared: tailscale could not be asked what this machine serves")
        return 0
    served = serve_names.served(serve, own)
    if not kept and not served:
        return NO_FILE
    stale, missing = serve_names.drift(declared, served)
    for label, found in (("line(s) no longer served", stale), ("name(s) served with no line", missing)):
        if found:
            ports = ", ".join(sorted({f"{port} -> {local}" for _, port, local in found}))
            print(f"local-names.txt: {len(found)} {label} ({ports})")
    if stale or missing:
        return 1
    print("local-names.txt says what this machine serves")
    return 0


def ask(cli: str, *args: str) -> str:
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=ASK_TIMEOUT_S, check=True).stdout


if __name__ == "__main__":
    sys.exit(main())
