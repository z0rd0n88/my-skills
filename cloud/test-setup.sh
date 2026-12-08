#!/usr/bin/env bash
# Runs cloud/setup.sh in a throwaway HOME and checks what it leaves behind.
#   bash cloud/test-setup.sh
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
setting() { python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2]))' "$tmp/.claude/settings.json" "$1"; }

bash -n "$here/setup.sh" && bash -n "$here/loader.sh" || fail "syntax error"

# Fresh home: the file is created with auto-compact off.
HOME="$tmp" bash "$here/setup.sh" >/dev/null
[ "$(setting autoCompactEnabled)" = False ] || fail "auto-compact not off in a fresh home"
grep -q 'cloud-setup: done' "$tmp/.claude/cloud-setup.log" || fail "log has no done line"

# Existing settings: other entries stay, a true value is turned off, a second run changes nothing.
echo '{"autoCompactEnabled": true, "model": "keep-me"}' > "$tmp/.claude/settings.json"
HOME="$tmp" bash "$here/setup.sh" >/dev/null
[ "$(setting autoCompactEnabled)" = False ] || fail "auto-compact not turned off"
[ "$(setting model)" = keep-me ] || fail "an existing setting was dropped"
before=$(cat "$tmp/.claude/settings.json")
HOME="$tmp" bash "$here/setup.sh" >/dev/null
[ "$before" = "$(cat "$tmp/.claude/settings.json")" ] || fail "second run changed settings"

# Broken settings file: the step warns, the script still exits 0 and leaves the file alone.
echo 'not json' > "$tmp/.claude/settings.json"
out=$(HOME="$tmp" bash "$here/setup.sh") || fail "setup.sh exited non-zero on broken settings"
grep -q 'WARN could not turn auto-compact off' <<<"$out" || fail "no warning on broken settings"
[ "$(cat "$tmp/.claude/settings.json")" = 'not json' ] || fail "broken settings file was overwritten"

echo "cloud/test-setup.sh: all checks passed"
