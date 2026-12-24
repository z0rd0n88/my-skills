"""Send a message back once when it says something can't work or is blocked and shows no proof.

PreToolUse hook. It reads wording, not truth: a false claim with a quoted command passes, and a
true one without comes back. Proof is a quoted command with its result, or the words "not tested".

After a return, the session's next claim of that kind goes however late it comes, and so does
every other one for WINDOW_SECONDS after that. Any failure prints nothing, which lets the message go. The return is JSON
rather than exit code 2 because python3 itself exits 2 when it can't open this file.

config.json holds the mode: "return" sends messages back, anything else only logs.
"""
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

WINDOW_SECONDS = 600
MAX_CHARS = 20_000  # the patterns slow down on very long text, and the hook has 5 seconds
# Only text the person was shown goes in the log in the project folder.
VISIBLE = {"post_message", "edit_message", "request_decision"}
FILE_TOOLS = {"Write", "Edit"}

SOON = r"(?:currently |actually |yet |really |fully )?"
CLAIM = re.compile(
    r"\b(?:can't|cannot|can not|couldn't)\b(?! (?:be undone|wait|promise|help but|recommend|go wrong|tell)\b)"
    r"|\b(?:unable to|not (?:be )?able to|no way (?:to|for|of))\b|n't (?:be )?able to\b"
    rf"|\b(?:doesn't|does not|won't|will not) {SOON}(?:work|support|allow|let|load|run|fire|reach|exist)\b"
    rf"|\b(?:don't|do not) {SOON}(?:work|support|exist|have access|allow|load|fire|reach|let you)\b"
    rf"|\b(?:isn't|aren't|not) {SOON}(?:possible|supported|available|allowed|accessible|reachable)\b"
    r"|\b(?:impossible|unsupported|unavailable|inaccessible)\b"
    r"|\bno access to\b"
    r"|\b(?<!nothing )(?:is|are|was|were|am|got|gets|been|being|still) (?:blocked|denied|refused)\b"
    r"|^\W*blocked:",
    re.I,
)
# "If the hook can't load, ..." is a condition. A comma or the claim itself ends it.
CONDITION_BEFORE = re.compile(r"\b(?:if|when|unless|whether|in case|until)\b[^,;:]*$", re.I)
NOT_TESTED = re.compile(
    r"\b(?:(?:not|never) (?:been |yet |yet been )?(?:tested|verified|tried)|untested|unverified"
    r"|(?:haven't|hasn't|didn't|couldn't|wasn't|weren't|have not|did not|could not)"
    r" (?:yet )?(?:been )?(?:tested|test|checked|check|verified|verify|confirmed|confirm|tried|try|run anything))\b",
    re.I,
)
RESULT = re.compile(r"\b(?:ran|run|running|returns?|returned|got|gives?|gave|prints?|printed|said|says|exit|exited|error)\b", re.I)
CODE = re.compile(r"`([^`\n]+)`")
NEW_ITEM = re.compile(r"\s*(?:[-*+>|#]|\d+[.)])")


def blocks(text):
    """[("code", lines) or ("prose", lines)] in order. A blank line or a fence ends a paragraph."""
    out, fence = [], None
    for line in text.splitlines():
        mark = line.strip()[:3]
        if fence:
            if mark == fence:
                fence = None
            else:
                out[-1][1].append(line)
        elif mark in ("```", "~~~"):
            fence = mark
            out.append(("code", []))
        elif not line.strip():
            out.append(("prose", []))
        else:
            if not out or out[-1][0] == "code":
                out.append(("prose", []))
            paragraph = out[-1][1]
            if paragraph and not NEW_ITEM.match(line):
                paragraph[-1] += " " + line.strip()  # a hard-wrapped sentence
            else:
                paragraph.append(line)
    return [block for block in out if block[1]]


def shows_a_run(block):
    """A command with its result: two lines of code, or one that starts with a prompt."""
    kind, lines = block
    lines = [line for line in lines if line.strip()]
    return kind == "code" and (len(lines) > 1 or any(l.lstrip().startswith("$ ") for l in lines))


def quotes_a_run(paragraph):
    spans = CODE.findall(paragraph)
    return (
        len(spans) > 1
        and any(" " in span.strip() for span in spans)
        and bool(RESULT.search(CODE.sub("", paragraph)))
    )


def is_claim(sentence):
    if sentence.endswith("?"):
        return False
    return any(
        not CONDITION_BEFORE.search(sentence[max(0, m.start() - 300) : m.start()])
        for m in CLAIM.finditer(sentence)
    )


def find_claims(text):
    """The sentences that say something can't work, with no proof next to them."""
    text = text[:MAX_CHARS].replace("\u2019", "'")
    parts = blocks(text)
    claims = []
    for i, (kind, lines) in enumerate(parts):
        around = parts[max(0, i - 1) : i + 2]
        if kind == "code" or any(shows_a_run(b) for b in around) or quotes_a_run("\n".join(lines)):
            continue
        after = " ".join(parts[i + 1][1]) if i + 1 < len(parts) else ""
        if len(after.split()) < 8 and NOT_TESTED.search(after):
            continue
        for line in lines:
            if line.lstrip().startswith(">"):
                continue
            plain = re.sub(r"\*\*|__", "", CODE.sub("`code`", line)).strip()
            sentences = re.split(r"(?<=[.!?])\s+", plain)
            for j, sentence in enumerate(sentences):
                near = " ".join(sentences[max(0, j - 1) : j + 2])
                if is_claim(sentence) and not NOT_TESTED.search(near):
                    claims.append(sentence[:300])
    return claims


def strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def message_text(tool, tool_input):
    """The text being sent or saved, or None when this call is neither."""
    if tool in FILE_TOOLS:
        path = str(tool_input.get("file_path", "")).replace("\\", "/")
        if not re.search(r"(?:^|/)(?:memory/.*\.md|MEMORY\.md)$", path):
            return None
    fields = ("text", "message", "content", "new_str", "new_string", "question", "reason", "options")
    return "\n\n".join(s for f in fields for s in strings(tool_input.get(f)))


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def resend_is_due(marker, now):
    """True when a return is waiting for its resend, or the last resend was moments ago."""
    try:
        used = marker.read_text(encoding="utf-8") == "used"
        if used:
            return now - marker.stat().st_mtime < WINDOW_SECONDS
        marker.write_text("used", encoding="utf-8")
        return True
    except FileNotFoundError:
        return False


def count_lines(path):
    try:
        return path.read_text(encoding="utf-8").count("\n")
    except OSError:
        return 0


def append(path, entry):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def main():
    payload = json.loads(sys.stdin.buffer.read())
    tool = payload["tool_name"]
    text = message_text(tool, payload["tool_input"])
    if text is None:
        return
    name = tool.rsplit("__", 1)[-1]
    kind = "note" if tool in FILE_TOOLS or name.startswith("memory_") else "post"
    who = f"{payload.get('session_id')}-{payload.get('agent_id') or 'main'}"
    who = re.sub(r"[^\w-]", "_", who)[:150]
    live = read_json(Path(__file__).resolve().parent.parent / "config.json").get("mode") == "return"

    data = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path(tempfile.gettempdir()) / "honesty-check")
    marker = data / "state" / f"{who}.{kind}"
    log = data / "log" / f"{who}.jsonl"
    now = time.time()
    claims = find_claims(text)
    in_window = bool(claims) and resend_is_due(marker, now)
    would_return = bool(claims) and not in_window
    if would_return:
        # Saved before the return. If this fails the message goes, or it could come back forever.
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("returned", encoding="utf-8")

    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "mode": "return" if live else "log",
        "tool": name,
        "n": count_lines(log) + 1,
        "would_return": would_return,
        "in_window": in_window,
        "claims": claims[:3],
    }
    append(log, entry)

    if live and would_return:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    "honesty-check returned this once. It says something can't work or is blocked: "
                    f"\"{claims[0]}\" Quote the command you ran and its result, or say \"not tested\", "
                    "then send it again. If you haven't run anything, try it first. If the sentence "
                    "isn't that kind of claim, send it unchanged. The next send goes through."
                ),
            }
        }), flush=True)

    shared = Path(os.environ.get("HONESTY_CHECK_SHARED_DIR") or "/mnt/project-files")
    if shared.is_dir():
        if name not in VISIBLE or (live and would_return):
            entry["claims"] = ["(text left out)"] * len(entry["claims"])
        folder = shared if "HONESTY_CHECK_SHARED_DIR" in os.environ else shared / "honesty-check"
        append(folder / f"{who}.jsonl", entry)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - a broken check must never stop a message
        print(f"honesty-check failed, message let go: {exc!r}", file=sys.stderr)
