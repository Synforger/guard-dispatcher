#!/usr/bin/env bash
# =============================================================================
# install-tree-parallel — register the side-by-side run of the two readers as a launchd agent (macOS)
# =============================================================================
# Generates ~/Library/LaunchAgents/com.guard-dispatcher.tree-parallel.plist
# pointing at this checkout's tree-parallel.sh --if-due, asked every hour and at
# login, so that the day's run is made whenever the machine is awake and logged
# in. Then loads it. Idempotent: re-running replaces the agent and re-points it
# at the checkout you ran it from.
#
# A machine without shfmt can install it: each day's run then records that it
# skipped (see tree-parallel.sh). What the runs find is in the guard's state
# folder (<root>/state/guard/tree-parallel/, or
# ~/.local/state/guard-dispatcher/tree-parallel/ with no platform root); what
# launchd itself prints goes next to the weekly audit's logs.
#
# Uninstall:
#   launchctl bootout "gui/$(id -u)/com.guard-dispatcher.tree-parallel"
#   rm ~/Library/LaunchAgents/com.guard-dispatcher.tree-parallel.plist
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL="com.guard-dispatcher.tree-parallel"
PLIST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
PLACES="${SCRIPT_DIR}/../_common/guard_places.py"
LOG_DIR="$(python3 "${PLACES}" audit-logs)"
# launchd does not read the shell's profile, so the job is handed the platform root the installer saw.
ROOT_ENTRY=""
if [ -n "${AGENT_PLATFORM_ROOT:-}" ]; then
    ROOT_ENTRY="<key>AGENT_PLATFORM_ROOT</key>
        <string>${AGENT_PLATFORM_ROOT}</string>"
fi

command -v shfmt >/dev/null || echo "warning: shfmt is not installed; each day's run will record that it skipped (brew install shfmt)" >&2

mkdir -p "${LOG_DIR}" "${HOME}/Library/LaunchAgents"

cat > "${PLIST}" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>${SCRIPT_DIR}/tree-parallel.sh</string>
        <string>--if-due</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${HOME}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        ${ROOT_ENTRY}
    </dict>
    <key>StartInterval</key>
    <integer>3600</integer>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>${LOG_DIR}/launchd-tree-parallel.out.log</string>
    <key>StandardErrorPath</key>
    <string>${LOG_DIR}/launchd-tree-parallel.err.log</string>
</dict>
</plist>
PLIST

plutil -lint "${PLIST}"

# Replace any prior registration, then load fresh.
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "${PLIST}"

echo "[tree-parallel] registered: ${LABEL}"
echo "  schedule : once a day, asked every hour and at login"
echo "  script   : ${SCRIPT_DIR}/tree-parallel.sh"
echo "  findings : $(dirname "${LOG_DIR}")/tree-parallel/differences.jsonl"
echo "  logs     : ${LOG_DIR}/"
echo "  verify   : launchctl print gui/\$(id -u)/${LABEL} | head -20"
