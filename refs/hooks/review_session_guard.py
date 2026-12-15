#!/usr/bin/env python3
"""Warn when a code review is about to run in the context that wrote the code.

Wired by refs/hooks/review-session-guard.json (zord-review plugin) on:
  PreToolUse  matcher Skill   Claude calls a review skill
  PreToolUse  matcher Agent   Claude forks itself (subagent_type "fork") to review
  UserPromptExpansion         the user types /<review-skill>

"Same context" is what matters, not "same session":
  - A non-fork subagent starts with a fresh context window and sees only the brief.
    Skills that hand the review to such subagents (FANOUT below) are not a
    self-review, so they pass silently.
  - A fork inherits the whole conversation, so a forked reviewer is a self-review
    even though it is a subagent.
  - A FANOUT skill run with a flag that keeps the review in the caller's context
    (multi-agent-review --inline) is a self-review too.
  - A hook firing inside a subagent (agent_id present) is in a fresh context: pass.

"Wrote the code" means the main conversation's transcript has Edit/Write/
MultiEdit/NotebookEdit calls on files that the current branch changes against its
base (or uncommitted/untracked files), or a `git commit` run inside this repo.

Decision: PreToolUse returns "ask" (the user approves or declines in the
permission prompt) with a ready-to-run command for a fresh session.
UserPromptExpansion cannot ask, so it shows a warning and lets the command run.

REVIEW_SESSION_GUARD=off disables the hook; =warn never prompts (warning only).
Any internal error exits 0 with no output: the hook must never block work.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

# Review skills, by bare name (the part after the last ':').
# INLINE: the review runs in the caller's own context.
INLINE = {
    "addyosmani-code-review-and-quality",
    "code-review",
    "review",
    "security-review",
}
# FANOUT: reviewers are fresh-context subagents or Workflow agents.
# Value: args that move the review back into the caller's context.
FANOUT = {
    "dw-review": [],
    "dw-review-codex": [],
    "multi-agent-review": ["--inline"],
    "multi-agent-review-codex": ["--inline"],
    "reasoned-review": [],  # runs multi-agent-review, which this hook checks itself
    "reasoned-review-codex": [],
    "total-review": [],
    "review-pr": [],  # pr-review-toolkit
    "thermo-nuclear-code-quality-review": [],
}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
REVIEW_WORDS = re.compile(r"\b(review|reviewer|audit|critique|refute|skeptic)\w*", re.I)
COMMIT_RE = re.compile(r"\bgit\b[^|;&]*\bcommit\b")


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=10)
    return r.stdout.strip() if r.returncode == 0 else None


def repo_root(cwd):
    return git(cwd, "rev-parse", "--show-toplevel")


def base_ref(root):
    head = git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    for ref in [head, "origin/main", "origin/master", "main", "master"]:
        if ref and git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}"):
            return ref
    return None


def changed_files(root):
    """Absolute paths the current branch changes vs its base, plus uncommitted work."""
    names = set()
    base = base_ref(root)
    mb = git(root, "merge-base", base, "HEAD") if base else None
    out = git(root, "diff", "--name-only", mb or "HEAD")
    if out:
        names.update(out.splitlines())
    out = git(root, "ls-files", "--others", "--exclude-standard")
    if out:
        names.update(out.splitlines())
    return {os.path.realpath(os.path.join(root, n)) for n in names}, base


def inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def authored(transcript, root, changed):
    """Return (edited files in the change set, committed-here flag) from the main thread."""
    edited, committed = set(), False
    root = os.path.realpath(root)
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"tool_use"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("type") != "assistant" or entry.get("isSidechain"):
                continue
            ecwd = entry.get("cwd") or root
            for block in (entry.get("message") or {}).get("content") or []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                name, inp = block.get("name"), block.get("input") or {}
                if name in EDIT_TOOLS:
                    p = inp.get("file_path") or inp.get("notebook_path")
                    if p:
                        p = os.path.realpath(os.path.join(ecwd, p))
                        if p in changed:
                            edited.add(os.path.relpath(p, root))
                elif name == "Bash":
                    cmd = inp.get("command") or ""
                    if COMMIT_RE.search(cmd) and (
                        inside(os.path.realpath(ecwd), root) or root in cmd
                    ):
                        committed = True
    return edited, committed


def fresh_command(root, skill, args):
    slash = "/" + skill + (" " + args if args else "")
    return f"cd {shlex.quote(root)} && claude {shlex.quote(slash)}"


def main():
    mode = os.environ.get("REVIEW_SESSION_GUARD", "ask").lower()
    if mode == "off":
        return
    data = json.load(sys.stdin)
    if data.get("agent_id"):
        return  # inside a subagent: a fresh context (forks are caught at spawn time)
    event = data.get("hook_event_name")
    tool_input = data.get("tool_input") or {}

    if event == "UserPromptExpansion":
        skill, args, how = data.get("command_name") or "", data.get("command_args") or "", "typed"
    elif data.get("tool_name") == "Skill":
        skill, args, how = tool_input.get("skill") or "", tool_input.get("args") or "", "skill"
    elif data.get("tool_name") == "Agent":
        if tool_input.get("subagent_type") != "fork":
            return
        text = f"{tool_input.get('description', '')} {tool_input.get('prompt', '')}"
        if not REVIEW_WORDS.search(text):
            return
        skill, args, how = "", "", "fork"
    else:
        return

    bare = skill.rsplit(":", 1)[-1]
    if how != "fork":
        if bare in FANOUT:
            flags = FANOUT[bare]
            if not any(f in args.split() for f in flags):
                return  # reviewers start fresh: not a self-review
        elif bare not in INLINE:
            return

    cwd = data.get("cwd") or os.getcwd()
    root = repo_root(cwd)
    transcript = data.get("transcript_path")
    if not root or not transcript or not os.path.isfile(transcript):
        return
    root = os.path.realpath(root)
    changed, base = changed_files(root)
    if not changed:
        return
    edited, committed = authored(transcript, root, changed)
    if not edited and not committed:
        return

    if edited:
        sample = ", ".join(sorted(edited)[:3]) + (" …" if len(edited) > 3 else "")
        evidence = f"this session edited {len(edited)} file(s) in the change under review ({sample})"
    else:
        evidence = "this session committed in this repo"
    if how == "fork":
        what = "A forked subagent inherits this whole conversation, so this review"
        fix = ("Start the reviewer as a fresh subagent (e.g. general-purpose) "
               "with a self-contained brief, or review in a new session.")
    else:
        what = f"/{bare} reviews in this conversation's context, so it"
        fix = "Run it in a new session instead:\n  " + fresh_command(root, skill, args)
    reason = (
        f"Self-review: {evidence}. {what} carries the author's assumptions. "
        f"{fix}\nBase: {base or 'HEAD'}. Approve to review here anyway."
    )

    if event == "UserPromptExpansion":
        print(json.dumps({
            "systemMessage": reason,
            "hookSpecificOutput": {
                "hookEventName": "UserPromptExpansion",
                "additionalContext": "Note for the review: " + reason +
                " Tell the user this before starting, in one line.",
            },
        }))
        return
    out = {"hookEventName": "PreToolUse"}
    if mode == "warn" or data.get("permission_mode") in ("bypassPermissions", "dontAsk"):
        out["additionalContext"] = reason
        print(json.dumps({"systemMessage": reason, "hookSpecificOutput": out}))
    else:
        out["permissionDecision"] = "ask"
        out["permissionDecisionReason"] = reason
        print(json.dumps({"hookSpecificOutput": out}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # never block a tool call because the guard broke
        pass
    sys.exit(0)
