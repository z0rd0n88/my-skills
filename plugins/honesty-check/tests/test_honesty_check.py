"""Behaviour tests for honesty_check.py.

Each case runs the command from hooks.json as a subprocess, the way the harness does.
Run: python3 -m unittest discover -s plugins/honesty-check/tests
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
HOOKS = json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"]
ENTRY = HOOKS["PreToolUse"][0]
COMMAND = ENTRY["hooks"][0]["command"]
POST = "mcp__hearthbot__post_message"
NOTE = "mcp__memory__memory_write"
CLAIM = "Plugins can't block a message in Duet."


class Case(unittest.TestCase):
    mode = "return"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "plugin"
        shutil.copytree(PLUGIN, self.root)
        self.data = Path(tmp.name) / "data"
        self.shared = Path(tmp.name) / "shared"
        self.shared.mkdir()
        self.set_mode(self.mode)

    def set_mode(self, mode):
        (self.root / "config.json").write_text(json.dumps({"mode": mode}))

    def raw(self, stdin, root=None):
        return subprocess.run(
            ["sh", "-c", COMMAND],
            input=stdin,
            capture_output=True,
            text=True,
            env={
                "PATH": os.environ["PATH"],
                "CLAUDE_PLUGIN_ROOT": str(root or self.root),
                "CLAUDE_PLUGIN_DATA": str(self.data),
                "HONESTY_CHECK_SHARED_DIR": str(self.shared),
            },
        )

    def send(self, text, tool=POST, session="s1", **extra):
        """True when the message came back."""
        field = "content" if tool in (NOTE, "Write") else "text"
        payload = {"session_id": session, "tool_name": tool, "tool_input": {field: text, **extra}}
        done = self.raw(json.dumps(payload))
        self.assertEqual(done.returncode, 0, done.stderr)
        if not done.stdout:
            return False
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.reason = out["permissionDecisionReason"]
        return True

    def log(self, where=None):
        files = sorted((where or self.data).glob("log/*.jsonl" if where is None else "*.jsonl"))
        return [json.loads(line) for f in files for line in f.read_text().splitlines()]


class Returns(Case):
    def test_claims_come_back(self):
        for i, text in enumerate([
            CLAIM,
            "Plugins can’t block a message in Duet.",
            "The upload is blocked by the network policy.",
            "That API doesn't support batch deletes.",
            "Scheduling isn't possible from a thread.",
            "Voice replies are not supported.",
            "I'm unable to reach the repo.",
            "There is no way to rename a channel.",
            "I don't have access to Gmail.",
            "I won't be able to post from a phone.",
            "The upload is **blocked** by the network policy.",
            "Batch deletes are not currently supported.",
            "Webhooks don't fire in Duet.",
            "There's no way for a thread to rename a channel.",
            "If the hook can't load, the message goes, and plugins can't block it anyway.",
            "Plugins can't\nblock a message.",
            "Uploads are blocked. The box is not checked in Settings.",
            "Done.\n\n- The hook works\n- Routines won't work with it",
        ]):
            with self.subTest(text):
                self.assertTrue(self.send(text, session=f"c{i}"))

    def test_other_messages_go(self):
        for i, text in enumerate([
            "The build passed and the PR is open.",
            "Does it fail if the hook can't load?",
            "If the hook can't load, the message still goes.",
            "This can't be undone, so I'll wait for your go-ahead.",
            "> Plugins can't block a message.\n\nYou wrote that on Monday.",
            "The hook prints `can't open file` and stops.",
            "The check blocked two of three test messages.",
            "Don't run the installer twice.",
            "You can't go wrong with either.",
            "Nothing is blocked.",
        ]):
            with self.subTest(text):
                self.assertFalse(self.send(text, session=f"o{i}"))

    def test_not_tested_or_quoted_evidence_goes(self):
        for i, text in enumerate([
            CLAIM + " Not tested.",
            "I think plugins can't block a message in Duet, but I haven't tested it.",
            CLAIM + "\n\n```\n$ gh api repos/x/y\nHTTP 403\n```",
            CLAIM + "\n\nNot tested.",
            CLAIM + " Not yet tested.",
            CLAIM + "\n\n```\n$ gh api x/y -> HTTP 403\n```",
            CLAIM + "\n\n~~~\ngh api x/y\nHTTP 403\n~~~",
            CLAIM + " I ran `gh api repos/x/y` and got `HTTP 403`.",
        ]):
            with self.subTest(text):
                self.assertFalse(self.send(text, session=f"e{i}"))

    def test_not_tested_elsewhere_does_not_cover_the_claim(self):
        self.assertTrue(self.send("I haven't tested the zip.\n\n" + CLAIM))

    def test_unrelated_code_or_untested_item_is_not_proof(self):
        for i, text in enumerate([
            "Plugins can't block messages. Use `Project settings` and `hooks.json` instead.",
            CLAIM + "\n\nThe config is below.\n\n```\n{\n}\n```",
            "- Plugins can't block messages\n- The zip is untested",
        ]):
            with self.subTest(text):
                self.assertTrue(self.send(text, session=f"u{i}"))

    def test_a_lone_code_name_is_not_evidence(self):
        self.assertTrue(self.send(CLAIM + " See `hooks.json`."))

    def test_reason_quotes_the_sentence_and_says_what_to_do(self):
        self.send(CLAIM)
        self.assertIn(CLAIM, self.reason)
        self.assertIn("not tested", self.reason)


class LetsGo(Case):
    def test_same_message_goes_the_second_time(self):
        self.assertEqual([self.send(CLAIM) for _ in range(3)], [True, False, False])

    def test_reworded_resend_goes(self):
        self.assertTrue(self.send(CLAIM))
        self.assertFalse(self.send("Duet doesn't support blocking hooks."))

    def test_a_second_message_in_between_does_not_use_up_the_resend(self):
        self.assertTrue(self.send(CLAIM))
        self.assertFalse(self.send("Voice replies are not supported."))
        self.assertFalse(self.send(CLAIM))

    def age_state(self, seconds):
        for f in self.data.glob("state/*"):
            when = f.stat().st_mtime - seconds
            os.utime(f, (when, when))

    def test_a_late_resend_still_goes(self):
        self.assertTrue(self.send(CLAIM))
        self.age_state(86400)
        self.assertFalse(self.send(CLAIM))

    def test_window_lasts_ten_minutes_after_the_resend(self):
        self.assertTrue(self.send(CLAIM))
        self.assertFalse(self.send(CLAIM))
        self.age_state(500)
        self.assertFalse(self.send(CLAIM))
        self.age_state(200)
        self.assertTrue(self.send(CLAIM))

    def test_parallel_calls_never_cost_a_second_return(self):
        for i in range(15):
            calls = [(CLAIM, POST), ("The build passed.", POST), (CLAIM, NOTE), (CLAIM, POST)]
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda c: self.send(c[0], tool=c[1], session=f"p{i}"), calls))
            self.assertFalse(self.send(CLAIM, session=f"p{i}"))
            self.assertFalse(self.send(CLAIM, tool=NOTE, session=f"p{i}"))

    def test_posts_and_notes_come_back_separately(self):
        self.assertTrue(self.send(CLAIM))
        self.assertTrue(self.send(CLAIM, tool=NOTE))
        self.assertFalse(self.send(CLAIM))
        self.assertFalse(self.send(CLAIM, tool=NOTE))

    def test_sessions_are_separate(self):
        self.assertTrue(self.send(CLAIM))
        self.assertTrue(self.send(CLAIM, session="s2"))

    def test_goes_when_the_return_cannot_be_remembered(self):
        self.data.write_text("a file, so no state can be saved under it")
        self.assertFalse(self.send(CLAIM))


class Broken(Case):
    def test_broken_input_or_plugin_never_stops_a_message(self):
        good = json.dumps({"session_id": "s", "tool_name": POST, "tool_input": {"text": CLAIM}})
        cases = {
            "no input": ("", None),
            "not json": ("nope", None),
            "a list": ("[]", None),
            "null input": ('{"tool_name": "%s", "tool_input": null}' % POST, None),
            "text is a number": ('{"tool_name": "%s", "tool_input": {"text": 3}}' % POST, None),
            "missing script": (good, "/nonexistent"),
        }
        for name, (stdin, root) in cases.items():
            with self.subTest(name):
                done = self.raw(stdin, root)
                self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_bad_config_only_logs(self):
        for text in ("", "{", '{"mode": "nonsense"}', "[]"):
            with self.subTest(text):
                (self.root / "config.json").write_text(text)
                self.assertFalse(self.send(CLAIM))
        (self.root / "config.json").unlink()
        self.assertFalse(self.send(CLAIM))

    def test_damaged_state_lets_the_resend_go(self):
        self.assertTrue(self.send(CLAIM))
        for f in self.data.glob("state/*"):
            f.write_text("{")
        self.assertFalse(self.send(CLAIM))

    def test_very_long_text_finishes_in_time(self):
        start = time.time()
        self.send("if " * 40000 + CLAIM)
        self.send("`" * 90000 + CLAIM)
        self.assertLess(time.time() - start, 5)


class LogOnly(Case):
    mode = "log"

    def test_returns_nothing_and_records_what_it_would_have_returned(self):
        self.assertFalse(self.send(CLAIM))
        self.assertFalse(self.send("The build passed."))
        first, second = self.log()
        self.assertEqual((first["would_return"], first["claims"]), (True, [CLAIM]))
        self.assertEqual((second["would_return"], second["claims"]), (False, []))
        self.assertEqual((first["n"], second["n"]), (1, 2))

    def test_marks_a_claim_the_window_would_have_let_go(self):
        self.send(CLAIM)
        self.send("Voice replies are not supported.")
        self.assertEqual([e["in_window"] for e in self.log()], [False, True])

    def test_project_log_leaves_out_note_and_private_message_text(self):
        self.send(CLAIM)
        self.send("The Acme account is blocked.", tool=NOTE)
        self.send("The Acme account is blocked.", tool="mcp__hearthbot__message_thread")
        text = json.dumps(self.log(self.shared))
        self.assertIn(CLAIM, text)
        self.assertNotIn("Acme", text)
        self.assertEqual(len(self.log(self.shared)), 3)
        self.assertIn("Acme", json.dumps(self.log()))

    def test_missing_project_folder_is_fine(self):
        self.shared.rmdir()
        self.assertFalse(self.send(CLAIM))
        self.assertEqual(len(self.log()), 1)

    def test_shipped_config_is_log_only(self):
        self.assertEqual(json.loads((PLUGIN / "config.json").read_text())["mode"], "log")


class Coverage(Case):
    def test_matcher(self):
        # Letters, digits, _, - and | only: the harness then compares whole names, not a loose regex.
        self.assertRegex(ENTRY["matcher"], r"^[\w|-]+$")
        names = ENTRY["matcher"].split("|")
        for tool in (POST, "mcp__hearthbot__edit_message", "mcp__hearthbot__request_decision",
                     "mcp__hearthbot__message_coordinator", "mcp__hearthbot__message_thread",
                     "mcp__claude-code-remote__send_message", "SendMessage", NOTE,
                     "mcp__memory__memory_append", "mcp__memory__memory_str_replace", "Write", "Edit"):
            self.assertIn(tool, names)
        for tool in ("Bash", "Read", "mcp__memory__memory_read", "mcp__hearthbot__react", "NotebookEdit"):
            self.assertNotIn(tool, names)

    FIELDS = {
        "mcp__hearthbot__post_message": "text", "mcp__hearthbot__edit_message": "text",
        "mcp__hearthbot__request_decision": "question", "mcp__hearthbot__message_coordinator": "text",
        "mcp__hearthbot__message_thread": "text", "mcp__claude-code-remote__send_message": "message",
        "SendMessage": "message", "mcp__memory__memory_write": "content",
        "mcp__memory__memory_append": "content", "mcp__memory__memory_str_replace": "new_str",
        "Write": "content", "Edit": "new_string",
    }
    SHOWN = {"mcp__hearthbot__post_message", "mcp__hearthbot__edit_message", "mcp__hearthbot__request_decision"}

    def test_every_tool_in_the_matcher_is_read_and_logged_privately(self):
        self.assertEqual(set(self.FIELDS), set(ENTRY["matcher"].split("|")))
        for mode in ("return", "log"):
            self.set_mode(mode)
            for tool, field in self.FIELDS.items():
                with self.subTest(mode=mode, tool=tool):
                    session = f"{mode}-{tool}"
                    payload = {"session_id": session, "tool_name": tool,
                               "tool_input": {field: CLAIM, "file_path": "/x/memory/a.md"}}
                    out = self.raw(json.dumps(payload)).stdout
                    self.assertEqual("deny" in out, mode == "return")
                    entry = json.loads((self.shared / f"{session}-main.jsonl").read_text())
                    self.assertTrue(entry["would_return"])
                    shown = mode == "log" and tool in self.SHOWN
                    self.assertEqual(entry["claims"] == [CLAIM], shown)

    def test_file_writes_count_only_in_a_memory_folder(self):
        for path, checked in (("C:\\x\\memory\\a.md", True), ("/x/MEMORY.md", True), ("/repo/README.md", False)):
            payload = {"session_id": path, "tool_name": "Write", "tool_input": {"content": CLAIM, "file_path": path}}
            self.assertEqual("deny" in self.raw(json.dumps(payload)).stdout, checked, path)

    def test_a_subagent_has_its_own_return(self):
        self.assertTrue(self.send(CLAIM))
        payload = {"session_id": "s1", "agent_id": "a1", "tool_name": POST, "tool_input": {"text": CLAIM}}
        self.assertIn("deny", self.raw(json.dumps(payload)).stdout)

    def test_decision_card_text_is_read(self):
        payload = {"session_id": "d", "tool_name": "mcp__hearthbot__request_decision", "tool_input": {
            "question": "Pick one", "reason": "", "options": [{"label": "A", "consequence": CLAIM}]}}
        self.assertIn("deny", self.raw(json.dumps(payload)).stdout)


if __name__ == "__main__":
    unittest.main()
