"""Tests for refs/hooks/review_session_guard.py. Run: python3 -m unittest discover refs/hooks/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "review_session_guard.py")


def put(path, text, mode="w"):
    with open(path, mode) as fh:
        fh.write(text)


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(os.path.join(self.tmp.name, "repo"))
        os.makedirs(self.repo)
        sh(self.repo, "git", "init", "-q", "-b", "main")
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "t")
        for f in ("old.py", "other.py"):
            put(os.path.join(self.repo, f), "x = 1\n")
        sh(self.repo, "git", "add", ".")
        sh(self.repo, "git", "commit", "-qm", "base")
        sh(self.repo, "git", "checkout", "-qb", "feature")
        put(os.path.join(self.repo, "feature.py"), "y = 2\n")
        sh(self.repo, "git", "add", ".")
        sh(self.repo, "git", "commit", "-qm", "feature")
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        self.write_transcript([("Edit", {"file_path": os.path.join(self.repo, "feature.py")})])

    def tearDown(self):
        self.tmp.cleanup()

    def write_transcript(self, calls, sidechain=False):
        with open(self.transcript, "w") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
            for name, inp in calls:
                fh.write(json.dumps({
                    "type": "assistant", "isSidechain": sidechain, "cwd": self.repo,
                    "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]},
                }) + "\n")

    def run_hook(self, payload, env=None, raw=None):
        base = {"session_id": "s", "transcript_path": self.transcript, "cwd": self.repo,
                "permission_mode": "default"}
        base.update(payload)
        e = dict(os.environ)
        e.pop("REVIEW_SESSION_GUARD", None)
        e.update(env or {})
        r = subprocess.run([sys.executable, SCRIPT], input=raw if raw is not None else json.dumps(base),
                           capture_output=True, text=True, env=e)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def skill(self, name, args="", **extra):
        p = {"hook_event_name": "PreToolUse", "tool_name": "Skill",
             "tool_input": {"skill": name, "args": args}}
        p.update(extra)
        return p

    def assertAsk(self, out):
        self.assertIsNotNone(out)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")
        return out["hookSpecificOutput"]["permissionDecisionReason"]

    # --- inline reviews by the author: ask
    def test_inline_review_by_author_asks(self):
        reason = self.assertAsk(self.run_hook(self.skill("zord-addyosmani:addyosmani-code-review-and-quality")))
        self.assertIn("feature.py", reason)
        self.assertIn("claude", reason)

    def test_fanout_with_inline_flag_asks(self):
        self.assertAsk(self.run_hook(self.skill("zord-review:multi-agent-review", "pr 12 --inline")))

    def test_commit_in_repo_counts_as_authoring(self):
        self.write_transcript([("Bash", {"command": "git commit -m wip"})])
        self.assertIn("committed", self.assertAsk(self.run_hook(self.skill("code-review"))))

    def test_fork_reviewer_asks(self):
        p = {"hook_event_name": "PreToolUse", "tool_name": "Agent",
             "tool_input": {"subagent_type": "fork", "description": "Review the diff", "prompt": "..."}}
        self.assertIn("forked", self.assertAsk(self.run_hook(p)))

    # --- fresh-context reviews: silent
    def test_fanout_review_by_author_is_silent(self):
        self.assertIsNone(self.run_hook(self.skill("zord-review:dw-review")))
        self.assertIsNone(self.run_hook(self.skill("multi-agent-review", "pr 12")))

    def test_fresh_subagent_reviewer_is_silent(self):
        p = {"hook_event_name": "PreToolUse", "tool_name": "Agent",
             "tool_input": {"subagent_type": "general-purpose", "description": "Review the diff", "prompt": "."}}
        self.assertIsNone(self.run_hook(p))

    def test_fork_for_non_review_work_is_silent(self):
        p = {"hook_event_name": "PreToolUse", "tool_name": "Agent",
             "tool_input": {"subagent_type": "fork", "description": "Draft tests", "prompt": "write tests"}}
        self.assertIsNone(self.run_hook(p))

    def test_inside_subagent_is_silent(self):
        self.assertIsNone(self.run_hook(self.skill("code-review", agent_id="a1", agent_type="general-purpose")))

    # --- not the author: silent
    def test_edits_outside_change_set_are_silent(self):
        self.write_transcript([("Edit", {"file_path": os.path.join(self.repo, "old.py")})])
        sh(self.repo, "git", "checkout", "-q", "old.py")
        self.assertIsNone(self.run_hook(self.skill("code-review")))

    def test_subagent_edits_do_not_count(self):
        self.write_transcript([("Edit", {"file_path": os.path.join(self.repo, "feature.py")})], sidechain=True)
        self.assertIsNone(self.run_hook(self.skill("code-review")))

    def test_uncommitted_edit_counts(self):
        put(os.path.join(self.repo, "other.py"), "z = 3\n", "a")
        self.write_transcript([("Write", {"file_path": "other.py"})])
        self.assertAsk(self.run_hook(self.skill("code-review")))

    def test_unrelated_skill_is_silent(self):
        self.assertIsNone(self.run_hook(self.skill("chiquita")))

    # --- other paths
    def test_typed_command_warns_without_blocking(self):
        out = self.run_hook({"hook_event_name": "UserPromptExpansion", "command_name": "code-review",
                             "command_args": "", "expansion_type": "slash_command"})
        self.assertIn("Self-review", out["systemMessage"])
        self.assertNotIn("decision", out)

    def test_modes(self):
        self.assertIsNone(self.run_hook(self.skill("code-review"), env={"REVIEW_SESSION_GUARD": "off"}))
        out = self.run_hook(self.skill("code-review"), env={"REVIEW_SESSION_GUARD": "warn"})
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        out = self.run_hook(self.skill("code-review", permission_mode="bypassPermissions"))
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])

    def test_bad_input_never_blocks(self):
        self.assertIsNone(self.run_hook({}, raw="not json"))
        self.assertIsNone(self.run_hook(self.skill("code-review", transcript_path="/nope")))
        self.assertIsNone(self.run_hook(self.skill("code-review", cwd=self.tmp.name)))


class HooksFile(unittest.TestCase):
    def test_hooks_file_shape(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "review-session-guard.json")) as fh:
            d = json.load(fh)
        self.assertIn("PreToolUse", d["hooks"])
        self.assertIn("UserPromptExpansion", d["hooks"])


if __name__ == "__main__":
    unittest.main()
