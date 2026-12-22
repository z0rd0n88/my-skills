"""Deny a Duet message that contains MARKER. Print nothing, so it is sent, in every other case.

Denies with JSON rather than exit code 2: python3 itself exits 2 when it can't open
this file, which would block every message. hooks.json turns any failure into exit 0.
"""
import json
import sys

MARKER = "HOOK-TEST-BLOCK"

if MARKER in json.load(sys.stdin)["tool_input"]["text"]:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "duet-hook-test blocked this message because it contains the test marker. "
                "The hook works. Tell the user so in a new message that leaves the marker out."
            ),
        }
    }))
