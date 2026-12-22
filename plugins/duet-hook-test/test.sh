#!/usr/bin/env bash
# Runs the command from hooks.json on sample input. Usage: bash test.sh
cd "$(dirname "$0")" || exit 1
cmd=$(python3 -c 'import json; print(json.load(open("hooks/hooks.json"))["hooks"]["PreToolUse"][0]["hooks"][0]["command"])')
fail=0

check() { # name, deny|allow, stdin, [plugin root]
  out=$(printf '%s' "$3" | CLAUDE_PLUGIN_ROOT="${4:-$PWD}" sh -c "$cmd" 2>/dev/null)
  code=$?
  case "$out" in
    *'"permissionDecision": "deny"'*) got=deny ;;
    '') got=allow ;;
    *) got="unexpected output" ;;
  esac
  if [ "$got" = "$2" ] && [ "$code" = 0 ]; then
    echo "ok   $1"
  else
    echo "FAIL $1: $got, exit $code"
    fail=1
  fi
}
msg() { printf '{"tool_name":"mcp__hearthbot__post_message","tool_input":{"text":"%s","update_type":"result"}}' "$1"; }

check "marker is blocked"             deny  "$(msg 'hello HOOK-TEST-BLOCK there')"
check "normal message is sent"        allow "$(msg 'The build passed.')"
check "partial marker is sent"        allow "$(msg 'HOOK-TEST')"
check "empty message is sent"         allow "$(msg '')"
check "input with no text is sent"    allow '{"tool_input":{}}'
check "input that isn't JSON is sent" allow 'not json'
check "no input is sent"              allow ''
check "missing script is sent"        allow "$(msg 'HOOK-TEST-BLOCK')" /nonexistent
exit $fail
