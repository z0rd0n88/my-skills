"""Tests for check-spec.py. Run: python3 check-spec.py --self-test"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("check_spec", HERE / "check-spec.py")
cs = importlib.util.module_from_spec(_spec)
sys.modules["check_spec"] = cs
_spec.loader.exec_module(cs)

GOOD = """# Spec — Sync

## 0. Brief
- Outline: sync local notes to S3.

| ID | Kind | Statement | Basis | Status |
|---|---|---|---|---|
| L-1 | Assumption | Notes live in `notes/` | `src/store.py:12` | confirmed |
| L-2 | Decision | Use S3, not GCS | user statement | corrected |

## 4. Requirements
- FR-1: MUST upload changed notes.
- FR-2: MUST NOT upload unchanged notes.

## 5. Architecture & Design

### File manifest
| File | Create / Modify | Responsibility |
|---|---|---|
| `src/sync/client.py` | Create | S3 transport |
| `src/sync/index.py:40-95` | Modify | manifest diffing |

## 6. Decision Records
### DR-1: Storage backend
- Decision: S3
- Alternatives considered:
  - GCS — rejected because the team has no GCP account

## 7. Implementation Plan

### Phase 1 — Client
- Outcome: a client can put one object.
- Files:
  - Create: `src/sync/client.py` — transport
  - Test: `tests/test_client.py`
- Interfaces:
  - Consumes: none
  - Produces: `SyncClient.put(key: str, body: bytes) -> ETag`; raises `AuthError` on 401
- Non-goals: retries.
- Depends on: none
- Acceptance criteria:
  - AC-1.1: given valid creds, when put is called, then an ETag is returned (FR-1)
  - AC-1.2: given bad creds, when put is called, then `AuthError` is raised and nothing is written

### Phase 2 — Diff
- Outcome: only changed notes are uploaded.
- Files:
  - Modify: `src/sync/index.py:40-95` — diffing
- Interfaces:
  - Consumes: `SyncClient.put`
  - Produces: `diff(old: Manifest, new: Manifest) -> list[str]`
- Non-goals: deletes.
- Depends on: Phase 1
- Acceptance criteria:
  - AC-2.1: given an unchanged note, when sync runs, then no put is issued (FR-2)

## 9. Testing & Validation
| FR | Criterion | Check | Test |
|---|---|---|---|
| FR-1 | AC-1.1 | put returns an ETag | `tests/test_client.py::test_put` |
| FR-1 | AC-1.2 | bad creds raise AuthError | `tests/test_client.py::test_auth` |
| FR-2 | AC-2.1 | unchanged note not uploaded | `tests/test_index.py::test_skip` |

## 10. Open Questions
None.

## 11. Build Plan

### Waves
| Wave | Phases | Runs as | Why this grouping |
|---|---|---|---|
| 1 | 1 | one session | contract phase |
| 2 | 2 | one session | consumes 1 |

### Routing
| Phase | Build with | Review with | Why |
|---|---|---|---|
| 1 | addyosmani-api-and-interface-design | dw-review | contract |
| 2 | addyosmani-test-driven-development | dw-review | logic |

### Start here
1. Worktree `sync`.
2. `/baton-runner` over §7.
3. Checkpoint: AC-1.1 and AC-1.2 pass.
"""


def run(text: str):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
        f.write(text)
    try:
        return cs.check(Path(f.name))
    finally:
        Path(f.name).unlink()


def kinds(rep, check):
    return [i for i in rep.items if i[1] == check]


WAVES = "| 1 | 1 | one session | contract phase |\n| 2 | 2 | one session | consumes 1 |\n"
WAIVED_Q1 = ("## 10. Open Questions\n- Q-1: Which bucket? — blocks: Phase 2\n"
             "  WAIVED 2026-12-08 by user: later\n  Options considered: A; B\n"
             "  Recommendation: A\n  Impact of waiting: Phase 2 waits\n")


def gate_phase_2(text, add_question=True):
    """Gate Phase 2 on a waived Q-1 and take it out of the Build Plan."""
    if add_question:
        text = text.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1)
    return (text.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Gated on: Q-1\n")
            .replace("  - AC-2.1:", "  - [gated: Q-1] AC-2.1:")
            .replace("| 2 | 2 | one session | consumes 1 |\n", "")
            .replace("| 2 | addyosmani-test-driven-development | dw-review | logic |\n", ""))


class GoodSpec(unittest.TestCase):
    def test_clean_spec_passes(self):
        rep = run(GOOD)
        self.assertFalse(rep.failed, rep.render())


class Breaks(unittest.TestCase):
    def assertFails(self, text, check, needle=""):
        rep = run(text)
        hits = [i for i in kinds(rep, check) if i[0] == "FAIL" and needle in i[3]]
        self.assertTrue(hits, f"expected FAIL {check} {needle!r}\n{rep.render()}")

    def test_tbd_in_prose(self):
        self.assertFails(GOOD.replace("Non-goals: deletes.", "Non-goals: TBD."), "placeholder", "TBD")

    def test_tbd_in_code_is_review_only(self):
        rep = run(GOOD.replace("Non-goals: deletes.", "Non-goals: `grep TODO` stays."))
        self.assertFalse(rep.failed, rep.render())
        self.assertTrue(kinds(rep, "placeholder"))

    def test_semantic_placeholder(self):
        self.assertFails(GOOD.replace("Non-goals: retries.", "Non-goals: similar to Phase 2."),
                         "placeholder", "similar to Phase 2")

    def test_open_ledger_row(self):
        self.assertFails(GOOD.replace("| user statement | corrected |", "| user statement | open |"),
                         "ledger", "L-2")

    def test_inferred_basis(self):
        self.assertFails(GOOD.replace("`src/store.py:12`", "inferred"), "ledger", "basis")

    def test_missing_outcome(self):
        self.assertFails(GOOD.replace("- Outcome: only changed notes are uploaded.\n", ""),
                         "phase-shape", "Outcome")

    def test_too_many_criteria(self):
        extra = "".join(f"  - AC-2.{n}: given x, when y, then not z (FR-2)\n" for n in range(2, 7))
        text = GOOD.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n" + extra)
        self.assertFails(text, "sizing", "criteria")

    def test_interface_mismatch(self):
        self.assertFails(GOOD.replace("Consumes: `SyncClient.put`", "Consumes: `SyncClient.upload`"),
                         "interfaces", "SyncClient.upload")

    def test_import_form_consumes(self):
        rep = run(GOOD.replace("Consumes: `SyncClient.put`",
                               "Consumes: `from src.sync.client import SyncClient`"))
        self.assertFalse(kinds(rep, "interfaces"), rep.render())

    def test_manifest_file_unowned(self):
        self.assertFails(GOOD.replace("  - Modify: `src/sync/index.py:40-95` — diffing\n", ""),
                         "manifest", "index.py")

    def test_ac_missing_from_matrix(self):
        self.assertFails(GOOD.replace("| FR-2 | AC-2.1 |", "| FR-2 | AC-9.9 |"),
                         "traceability", "AC-2.1")

    def test_fr_unreached(self):
        text = GOOD.replace("- FR-2: MUST NOT", "- FR-3: MAY log.\n- FR-2: MUST NOT")
        self.assertFails(text, "traceability", "FR-3")

    def test_dr_without_rejection(self):
        self.assertFails(GOOD.replace("rejected because", "was considered;"), "decisions", "DR-1")

    def test_open_question_blocks(self):
        self.assertFails(GOOD.replace("## 10. Open Questions\nNone.",
                                      "## 10. Open Questions\n- Q-1: Which bucket? — blocks: Phase 1"),
                         "open-questions", "Q-1")

    def test_waiver_must_gate_a_phase(self):
        q = ("## 10. Open Questions\n- Q-1: Which bucket? — blocks: Phase 2\n"
             "  WAIVED 2026-12-08 by user: later\n  Options considered: A; B\n"
             "  Recommendation: A\n  Impact of waiting: Phase 2 waits\n")
        self.assertFails(GOOD.replace("## 10. Open Questions\nNone.\n", q), "waiver", "gates no phase")

    def test_gated_phase_in_wave(self):
        q = ("## 10. Open Questions\n- Q-1: Which bucket? — blocks: Phase 2\n"
             "  WAIVED 2026-12-08 by user: later\n  Options considered: A; B\n"
             "  Recommendation: A\n  Impact of waiting: Phase 2 waits\n")
        text = (GOOD.replace("## 10. Open Questions\nNone.\n", q)
                .replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Gated on: Q-1\n")
                .replace("  - AC-2.1:", "  - [gated: Q-1] AC-2.1:"))
        rep = run(text)
        self.assertFalse(kinds(rep, "waiver"), rep.render())
        self.assertTrue([i for i in kinds(rep, "build-plan") if "joins no wave" in i[3]], rep.render())

    def test_gated_phase_without_prefix(self):
        text = GOOD.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Gated on: Q-1\n")
        self.assertFails(text, "waiver", "[gated: Q-1]")

    def test_phase_missing_from_waves(self):
        self.assertFails(GOOD.replace("| 2 | 2 | one session | consumes 1 |\n", ""),
                         "build-plan", "Phase 2 is in no wave")

    def test_unlabelled_question_fails(self):
        self.assertFails(GOOD.replace("Open Questions\nNone.", "Open Questions\n1. Which bucket? Blocks Phase 2."),
                         "open-questions", "Q-<n>")

    def test_table_question_fails(self):
        self.assertFails(GOOD.replace("Open Questions\nNone.", "Open Questions\n| Question | Blocks |\n"
                                      "|---|---|\n| Which bucket? | Phase 2 |"),
                         "open-questions", "table row")

    def test_not_waived_is_open(self):
        text = gate_phase_2(GOOD).replace("WAIVED 2026-12-08 by user: later", "NOT WAIVED: user wants it")
        self.assertFails(text, "open-questions", "Q-1 is open")

    def test_missing_open_questions_fails(self):
        self.assertFails(GOOD.replace("## 10. Open Questions\nNone.\n", ""), "open-questions", "no Open Questions")

    def test_risk_table_and_waiver_pass(self):
        text = gate_phase_2(GOOD).replace(
            "## 10. Open Questions\n", "## 10. Risks & Open Questions\n| Risk | Likelihood / Impact | Mitigation |\n"
            "|---|---|---|\n| S3 outage | low / high | retry |\n\n")
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())

    def test_dependent_of_gated_phase_fails(self):
        text = (GOOD.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1)
                .replace("- Depends on: none\n", "- Depends on: none\n- Gated on: Q-1\n")
                .replace("  - AC-1.", "  - [gated: Q-1] AC-1.")
                .replace("| 1 | 1 | one session | contract phase |\n", "")
                .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", ""))
        self.assertFails(text, "gating", "Phase 2 builds on a phase gated on Q-1")
        rep = run(gate_phase_2(text, add_question=False))
        self.assertFalse(rep.failed, rep.render())

    def test_unqualified_consume_still_gates(self):
        base = (GOOD.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1)
                .replace("- Depends on: none\n", "- Depends on: none\n- Gated on: Q-1\n")
                .replace("  - AC-1.", "  - [gated: Q-1] AC-1.")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n")
                .replace("| 1 | 1 | one session | contract phase |\n", "")
                .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", ""))
        for consumed in ("`put(key: str, body: bytes) -> ETag` from `src/sync/client.py`",
                         "`client.put`", "`SyncClient.put`"):
            with self.subTest(consumed=consumed):
                self.assertFails(base.replace("Consumes: `SyncClient.put`", "Consumes: " + consumed),
                                 "gating", "Phase 2 builds on a phase gated on Q-1")

    def test_backticked_user_basis_passes(self):
        for basis in ("`user statement`", "`Approve` 2026-12-08", "`user:` keep S3"):
            with self.subTest(basis=basis):
                rep = run(GOOD.replace("| Use S3, not GCS | user statement |", f"| Use S3, not GCS | {basis} |"))
                self.assertFalse(rep.failed, rep.render())

    def test_backticked_non_user_basis_still_fails_for_decision(self):
        for basis in ("`user` said so", "`src/x.py:3`", "`users` were asked"):
            with self.subTest(basis=basis):
                self.assertFails(GOOD.replace("| Use S3, not GCS | user statement |", f"| Use S3, not GCS | {basis} |"),
                                 "ledger", "L-2")

    def test_consumer_in_producer_wave_fails(self):
        self.assertFails(GOOD.replace(WAVES, "| 1 | 1, 2 | parallel, one worktree each | both |\n"),
                         "build-plan", "Phase 2 builds on Phase 1")

    def test_reversed_waves_fail(self):
        self.assertFails(GOOD.replace(WAVES, "| 1 | 2 | one session | x |\n| 2 | 1 | one session | y |\n"),
                         "build-plan", "Phase 2 builds on Phase 1")

    def test_shared_file_in_one_wave_fails(self):
        text = (GOOD.replace("Consumes: `SyncClient.put`", "Consumes: none")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n")
                .replace("— diffing\n", "— diffing\n  - Modify: `src/sync/client.py` — add a header\n")
                .replace(WAVES, "| 1 | 1, 2 | parallel, one worktree each | both |\n"))
        self.assertFails(text, "build-plan", "both change `src/sync/client.py`")

    def test_restated_constraints_not_counted(self):
        extra = "".join(f"  - [constraint] AC-2.{n}: lockfile pins dep{n} >= 1.0, never lower (FR-2)\n"
                        for n in range(2, 7))
        rows = "".join(f"| FR-2 | AC-2.{n} | dep{n} pinned >= 1.0 | `tests/test_lock.py::test_{n}` |\n"
                       for n in range(2, 7))
        text = (GOOD.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n" + extra)
                .replace("`tests/test_index.py::test_skip` |\n", "`tests/test_index.py::test_skip` |\n" + rows))
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())

    def test_unmarked_criteria_still_capped(self):
        extra = "".join(f"  - [constraint] AC-2.{n}: pins dep{n} >= 1.0, never lower (FR-2)\n" for n in (7, 8))
        extra += "".join(f"  - AC-2.{n}: given x, when y, then not z (FR-2)\n" for n in range(2, 7))
        text = GOOD.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n" + extra)
        self.assertFails(text, "sizing", "besides [constraint]")

    def test_consumes_prefix_of_produced_name_fails(self):
        self.assertFails(GOOD.replace("Consumes: `SyncClient.put`", "Consumes: `SyncClient.pu`"),
                         "interfaces", "SyncClient.pu")

    def test_consumes_path_node_form_is_checked(self):
        self.assertFails(GOOD.replace("Consumes: `SyncClient.put`",
                                      "Consumes: `src/sync/client.py::SyncClient.upload`"),
                         "interfaces", "SyncClient.upload")

    def test_constraint_criterion_needs_no_fr(self):
        text = (GOOD.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n"
                             "  - [constraint] AC-2.2: lockfile pins python >= 3.11, never lower\n")
                .replace("`tests/test_index.py::test_skip` |\n", "`tests/test_index.py::test_skip` |\n"
                         "| §4 | AC-2.2 | python pinned >= 3.11 | `uv.lock` |\n"))
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())

    def test_undefined_fr_cited_fails(self):
        self.assertFails(GOOD.replace("an ETag is returned (FR-1)", "an ETag is returned (FR-1, FR-99)"),
                         "traceability", "FR-99 is cited but defined nowhere")

    def test_basis_must_be_path_or_user(self):
        self.assertFails(GOOD.replace("`src/store.py:12`", "assumed"), "ledger", "basis")

    def test_decision_basis_must_be_user(self):
        self.assertFails(GOOD.replace("| user statement | corrected |", "| `src/x.py:3` | corrected |"),
                         "ledger", "L-2 is a Decision")

    def test_indented_ledger_is_checked(self):
        text = (GOOD.replace("| L-1 |", "  | L-1 |")
                .replace("| L-2 | Decision | Use S3, not GCS | user statement | corrected |",
                         "  | L-2 | Decision | Use S3, not GCS | user statement | open |"))
        self.assertFails(text, "ledger", "L-2 status")

    def test_bullet_ledger_fails(self):
        self.assertFails(GOOD.replace("| L-1 | Assumption | Notes live in `notes/` | `src/store.py:12` | confirmed |\n",
                                      "- L-1: Notes live in notes/ (assumed)\n"),
                         "ledger", "list item")

    def test_test_file_in_manifest_is_owned(self):
        rep = run(GOOD.replace("| Modify | manifest diffing |\n",
                               "| Modify | manifest diffing |\n| `tests/test_client.py` | Create | client tests |\n"))
        self.assertFalse(rep.failed, rep.render())

    def test_backticked_ac_id_passes(self):
        rep = run(GOOD.replace("  - AC-1.1:", "  - `AC-1.1`:"))
        self.assertFalse(rep.failed, rep.render())

    def test_escaped_pipe_in_ledger_cell_passes(self):
        rep = run(GOOD.replace("Notes live in `notes/` |", "Notes live in `notes/` or `a\\|b` |"))
        self.assertFalse(rep.failed, rep.render())

    def test_todo_before_a_word_is_review_only(self):
        rep = run(GOOD.replace("- Outline: sync local notes", "- Outline: sync the TODO app's notes"))
        self.assertFalse(rep.failed, rep.render())
        self.assertTrue(kinds(rep, "placeholder"), rep.render())

    def test_lettered_phase_heading_fails(self):
        self.assertFails(GOOD.replace("### Phase 2 — Diff", "### Phase 2a — Diff"), "phase-shape", "whole number")

    def test_empty_outcome_fails(self):
        self.assertFails(GOOD.replace("- Outcome: only changed notes are uploaded.", "- Outcome:"),
                         "phase-shape", "empty 'Outcome:'")

    def test_missing_produces_fails(self):
        self.assertFails(GOOD.replace("  - Produces: `diff(old: Manifest, new: Manifest) -> list[str]`\n", ""),
                         "phase-shape", "'Produces:'")

    def test_directory_file_entry_fails(self):
        self.assertFails(GOOD.replace("| `src/sync/index.py:40-95` | Modify |", "| `src/handlers/` | Modify |")
                         .replace("  - Modify: `src/sync/index.py:40-95` — diffing", "  - Modify: `src/handlers/` — all"),
                         "sizing", "directory or glob")

    def test_renamed_plan_section_fails(self):
        self.assertFails(GOOD.replace("## 7. Implementation Plan", "## 7. Phases"), "sections", "Implementation Plan")

    def test_missing_matrix_is_one_fail(self):
        text = GOOD.split("## 9. Testing & Validation")[0] + "## 10. Open Questions" + GOOD.split("## 10. Open Questions")[1]
        self.assertFails(text, "traceability", "no traceability matrix")
        self.assertFalse([i for i in kinds(run(text), "traceability") if "missing from" in i[3]])

    # --- ledger (R11, R7) ---
    L2_ROW = "| L-2 | Decision | Use S3, not GCS | user statement | corrected |"

    def test_bold_ledger_id_is_checked(self):
        for lid in ("**L-2**", "`L-2`", "_L-2_"):
            with self.subTest(lid=lid):
                self.assertFails(GOOD.replace(self.L2_ROW, f"| {lid} | Decision | Use S3, not GCS | inferred | open |"),
                                 "ledger", "L-2 status")

    def test_ledger_id_not_first_cell_fails(self):
        self.assertFails(GOOD.replace(self.L2_ROW, "| 2 | L-2 | Decision | Use S3, not GCS | inferred | open |"),
                         "ledger", "does not start with its L-<n> ID")

    def test_missing_brief_fails(self):
        self.assertFails(GOOD.replace("## 0. Brief", "## 0. Kickoff"), "ledger", "no '0. Brief'")

    def test_word_user_does_not_close_a_decision(self):
        for basis in ("default picked to spare the user a prompt", "user said so", "`src/x.py:3`",
                      "probe 2026-12-10: GET https://api.example.com/v1/notes -> 200",
                      "https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html"):
            with self.subTest(basis=basis):
                self.assertFails(GOOD.replace("| user statement | corrected |", f"| {basis} | corrected |"),
                                 "ledger", "L-2 is a Decision")

    def test_decision_kind_spelling_is_checked(self):
        self.assertFails(GOOD.replace(self.L2_ROW, "| L-2 | **Decision** | Use S3, not GCS | `src/x.py:3` | corrected |"),
                         "ledger", "L-2 is a Decision")
        self.assertFails(GOOD.replace(self.L2_ROW, "| L-2 | Decision (scope) | Use S3, not GCS | `src/x.py:3` | corrected |"),
                         "ledger", "L-2 Kind")

    def test_basis_must_start_with_a_known_form(self):
        for basis in ("skimmed at 10:30", "10:30 skim", "`10:30`", "probe pending", "GET request planned",
                      "approval pending", "default picked to spare the user a prompt"):
            with self.subTest(basis=basis):
                self.assertFails(GOOD.replace("`src/store.py:12`", basis), "ledger", "L-1 basis")

    def test_taught_basis_forms_pass(self):
        assumption = ("`src/store.py:12` (`Store.root`)", "`src/server.ts:12`, skimmed", "`Makefile:12`",
                      "probe 2026-12-10: GET https://api.example.com/v1/notes -> 200",
                      "GET https://api.example.com/v1/notes returned 200 (2026-12-10)",
                      "https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html",
                      "[S3 PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)",
                      "user: notes live in notes/", "Approve 2026-12-10 (Phase 4 gate)")
        for basis in assumption:
            with self.subTest(basis=basis):
                rep = run(GOOD.replace("`src/store.py:12`", basis))
                self.assertFalse(rep.failed, rep.render())
        for basis in ("user: S3, not GCS", "User statement 2026-12-08 (interview)", "Approve 2026-12-10 (Phase 2 gate)",
                      "Adjust 2026-12-10: S3, not GCS", "**user statement**"):
            with self.subTest(basis=basis):
                rep = run(GOOD.replace("| user statement | corrected |", f"| {basis} | corrected |"))
                self.assertFalse(rep.failed, rep.render())
        for row in ("| **L-2** | **Decision** | Use S3, not GCS | user statement | **corrected** |",
                    "| `L-2` | Decision | Use S3, not GCS | user statement | corrected → DR-1 |"):
            with self.subTest(row=row):
                rep = run(GOOD.replace(self.L2_ROW, row))
                self.assertFalse(rep.failed, rep.render())
        self.assertFails(GOOD.replace(self.L2_ROW, "| L-2 | Decision | Use S3, not GCS | user statement | open → DR-1 |"),
                         "ledger", "L-2 status")

    # --- waiver blocks: (R1) ---
    def test_waiver_blocks_ungated_phase_fails(self):
        for blocks in ("blocks: Phase 1", "blocks: Phase 1, Phase 2", "**blocks:** Phase 1", "blocks: Phases 2 and 1"):
            with self.subTest(blocks=blocks):
                self.assertFails(gate_phase_2(GOOD).replace("blocks: Phase 2", blocks), "waiver", "Q-1 blocks Phase 1")

    def test_waiver_must_name_a_blocked_phase(self):
        for q in ("- Q-1: Which bucket?\n", "- Q-1: Which bucket? — blocks: FR-2\n",
                  "- Q-1: Which bucket? — blocks: the Diff phase\n", "- Q-1: Which bucket? — blocks Phase 2\n"):
            with self.subTest(q=q):
                self.assertFails(gate_phase_2(GOOD).replace("- Q-1: Which bucket? — blocks: Phase 2\n", q),
                                 "waiver", "names no phase")
        self.assertFails(gate_phase_2(GOOD).replace("blocks: Phase 2", "blocks: Phase 2, Phase 9"),
                         "waiver", "Phase 9, which §7 does not define")

    def test_waiver_blocks_forms_pass(self):
        for blocks in ("blocks: Phase 2 (FR-2)", "**blocks:** Phase 2"):
            with self.subTest(blocks=blocks):
                rep = run(gate_phase_2(GOOD).replace("blocks: Phase 2", blocks))
                self.assertFalse(rep.failed, rep.render())
        both = (gate_phase_2(GOOD).replace("- Depends on: none\n", "- Depends on: none\n- Gated on: Q-1\n")
                .replace("  - AC-1.", "  - [gated: Q-1] AC-1.")
                .replace("| 1 | 1 | one session | contract phase |\n", "")
                .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", ""))
        for blocks in ("blocks: Phases 1 and 2", "blocks: Phase 1, Phase 2", "blocks: Phase 1"):
            with self.subTest(blocks=blocks):
                rep = run(both.replace("blocks: Phase 2", blocks))
                self.assertFalse(rep.failed, rep.render())

    # --- Open Questions tables (R9) ---
    def test_question_table_with_risk_column_fails(self):
        self.assertFails(GOOD.replace("Open Questions\nNone.", "Open Questions\n| Question | Risk if unanswered |\n"
                                      "|---|---|\n| Q-1: Which bucket? | Unresolved |\n\nNone."),
                         "open-questions", "table row")
        self.assertFails(GOOD.replace("Open Questions\nNone.", "Open Questions\n| Risks and questions | Status |\n"
                                      "|---|---|\n| Which bucket? | open |\n\nNone."),
                         "open-questions", "table row")

    def test_question_hidden_in_risk_table_fails(self):
        risk = "| Risk | Likelihood / Impact | Mitigation or contingency |\n|---|---|---|\n"
        for row, q in (("| Q-1: Which bucket? | Unresolved | ask |", "Q-1"), ("| Which bucket? (Q-2) | high | ask |", "Q-2"),
                       ("| bucket | `Q-1` | ask |", "Q-1")):
            with self.subTest(row=row):
                self.assertFails(GOOD.replace("Open Questions\nNone.", f"Open Questions\n{risk}{row}\n\nNone."),
                                 "open-questions", f"Risks row names {q}")
        rep = run(GOOD.replace("Open Questions\nNone.", f"Open Questions\n{risk}| Which bucket do we use? | high | ask |\n\nNone."))
        self.assertTrue([i for i in kinds(rep, "open-questions") if i[0] == "REVIEW"], rep.render())

    def test_risk_row_naming_waived_question_passes(self):
        text = gate_phase_2(GOOD).replace(
            "## 10. Open Questions\n", "## 10. Risks & Open Questions\n| Risk | Likelihood / Impact | Mitigation |\n"
            "|---|---|---|\n| Waived Q-1 resolves to B | low / med | Phase 2 re-reads Q-1 |\n\n")
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())
        self.assertFails(text.replace("Waived Q-1 resolves", "Q-3 resolves"), "open-questions", "Risks row names Q-3")

    # --- secrets (R4); token-shaped literals are assembled so no secret scanner flags this file ---
    OUTLINE = "- Outline: sync local notes to S3."

    def with_line(self, extra):
        return GOOD.replace(self.OUTLINE, f"{self.OUTLINE}\n- {extra}")

    def test_env_secret_from_dotenv_fails(self):
        self.assertFails(self.with_line("Default `DB_PASSWORD=hunter2`, from `.env:3`"), "secrets", "DB_PASSWORD")

    def test_secret_shapes_fail(self):
        for extra in ("key " + "AKIA" + "Z" * 16, "`-----BEGIN " + "RSA PRIVATE KEY-----`",
                      "-----BEGIN " + "OPENSSH PRIVATE KEY-----", "token " + "gh" + "p_" + "a1" * 18,
                      "github" + "_pat_" + "A1" * 12, "bot " + "xo" + "xb-1234567890-abcdef",
                      "sk" + "_live_" + "a1" * 10, "AI" + "za" + "B" * 35, "sk" + "-ant-api03-" + "x" * 30,
                      "DB `postgres://app:hunter2@db:5432/sync`", "`SYNC_API_KEY=\"abc123\"`",
                      "export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI", "`SECRET_KEY=hunter2`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_secret_exemptions_cannot_hide_a_value(self):
        for extra in ("`API_KEY=[redacted]hunter2`", "`API_KEY=env_hunter2`", "`API_KEY=settings-hunter2`",
                      "`DB_PASSWORD=$ecretPass1`", "`SYNC_API_KEY=<hunter2>`", "`API_KEY=...hunter2`",
                      "`API_KEY=${API_KEY:-hunter2}`", "`API_KEY=${API_KEY}hunter2`",
                      "`postgres://app:[redacted]x@db/sync`", "`postgres://app:<pw>@db/sync`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_redacted_and_referenced_values_pass(self):
        for extra in ("`DB_PASSWORD=[redacted]`, from `.env:3`", "`DB_PASSWORD=${DB_PASSWORD}`",
                      "`API_KEY = os.environ[\"SYNC_API_KEY\"]` at `src/config.py:4`", "`API_KEY = settings.api_key`",
                      "`API_KEY=***`", "`postgres://app:[redacted]@db:5432/sync`", "`postgres://app:${PGPASS}@db/sync`",
                      "`postgres://localhost:5432/sync`", "`SyncClient(token: str, api_key: str = \"\")`",
                      "`MAX_TOKENS=1024`", "`TOKEN_TTL=3600`", "`PASSWORD_MIN_LENGTH=12`",
                      "`POSTGRES_PASSWORD: ${{ secrets.CI_DB_PASSWORD }}`", "`git@github.com:org/repo.git`"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(rep.failed, rep.render())
                self.assertFalse(kinds(rep, "secrets"), rep.render())

    def test_example_payload_secret_is_review_only(self):
        rep = run(self.with_line("`POST /login {\"password\": \"correct horse\"}` returns 200"))
        self.assertFalse(rep.failed, rep.render())
        self.assertTrue(kinds(rep, "secrets"), rep.render())

    def test_template_outcome_fails(self):
        self.assertFails(GOOD.replace("- Outcome: only changed notes are uploaded.",
                                      "- Outcome: <one sentence: what is true when this phase is done>"),
                         "placeholder", "template token")

    def test_template_token_bypasses_fail(self):
        for old, new in (
                ("- Non-goals: deletes.", "- Non-goals: <what this phase deliberately leaves alone>"),
                ("then no put is issued (FR-2)", "then <observable, e.g. 404/empty> (FR-2)"),
                ("then no put is issued (FR-2)", "then **<observable>** (FR-2)"),
                ("- Outcome: only changed notes are uploaded.",
                 "- Outcome: only changed notes\n  are uploaded, <and what else>."),
                ("- Outcome: only changed notes are uploaded.", "- Outcome: <https: what is true when done>")):
            with self.subTest(new=new):
                self.assertFails(GOOD.replace(old, new), "placeholder", "template token")

    def test_code_comparisons_and_autolinks_in_criteria_pass(self):
        rep = run(GOOD.replace("then no put is issued (FR-2)",
                               "then `diff()` returns `list<str>` with count < limit and size > 0, "
                               "per <https://docs.example.com/put> (FR-2)"))
        self.assertFalse(rep.failed, rep.render())

    def test_bullet_manifest_fails(self):
        text = GOOD.replace("| File | Create / Modify | Responsibility |\n|---|---|---|\n"
                            "| `src/sync/client.py` | Create | S3 transport |\n"
                            "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n",
                            "- `src/sync/client.py` — S3 transport\n- `src/sync/retry.py` — backoff policy\n")
        self.assertFails(text, "manifest", "no file manifest")

    def test_manifest_bypasses_fail(self):
        for old, new, needle in (
                ("| File | Create / Modify | Responsibility |\n|---|---|---|\n"
                 "| `src/sync/client.py` | Create | S3 transport |\n"
                 "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n",
                 "| File | Responsibility |\n|---|---|\n| `src/sync/client.py` | S3 transport |\n"
                 "| `src/sync/index.py:40-95` | manifest diffing |\n", "no file manifest"),
                ("| `src/sync/index.py:40-95` | Modify |", "| `src/sync/index.py:40-95`, `src/sync/retry.py` | Modify |",
                 "`src/sync/retry.py` is owned by no phase"),
                ("| `src/sync/index.py:40-95` | Modify | manifest diffing |\n",
                 "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n|  | Create | backoff policy |\n",
                 "names no file"),
                ("| `src/sync/index.py:40-95` | Modify | manifest diffing |\n",
                 "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n"
                 "| `src/sync/retry.py` | Create | backoff policy |\n|---|---|---|\n",
                 "`src/sync/retry.py` is owned by no phase"),
                ("| `src/sync/index.py:40-95` | Modify | manifest diffing |\n",
                 "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n"
                 "| File `src/sync/retry.py` | Create | backoff policy |\n",
                 "`src/sync/retry.py` is owned by no phase")):
            with self.subTest(new=new):
                self.assertFails(GOOD.replace(old, new), "manifest", needle)

    def test_change_spec_manifest_table_passes(self):
        table = ("| File | Create / Modify / Delete | Responsibility |\n|---|---|---|\n"
                 "| `src/sync/client.py` | Create | S3 transport |\n"
                 "| `src/sync/index.py:40-95` (`diff`) | Modify | manifest diffing |\n")
        text = (GOOD.replace("## 4. Requirements", "## 2. Current Architecture\n- old\n\n## 4. Requirements")
                .replace("### File manifest\n| File | Create / Modify | Responsibility |\n|---|---|---|\n"
                         "| `src/sync/client.py` | Create | S3 transport |\n"
                         "| `src/sync/index.py:40-95` | Modify | manifest diffing |\n", "")
                .replace("## 7. Implementation Plan\n", "## 7. Implementation Plan\n" + table))
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())
        self.assertFalse(kinds(rep, "manifest"), rep.render())

    def test_loose_depends_on_fails(self):
        self.assertFails(GOOD.replace("- Depends on: Phase 1\n", "- Depends on: the Client phase\n"),
                         "phase-shape", "Depends on")

    def test_depends_on_bypasses_fail(self):
        for new in ("- Depends on: Phase 1 and the Client phase\n",
                    "- Depends on: Phase 1\n  and the Client phase\n",
                    "- **Depends on:** the Client phase\n",
                    "- Depends on: Phase 1\n- Depends on: Phase one\n"):
            with self.subTest(new=new):
                self.assertFails(GOOD.replace("- Depends on: Phase 1\n", new), "phase-shape", "Depends on")

    def test_taught_phase_ref_forms_parse(self):
        for value, want in (("none", set()), ("None.", set()), ("Phase 1", {1}), ("**Phase 1**", {1}),
                            ("`Phase 1`", {1}), ("Phases 1 and 2", {1, 2}), ("Phases 1, 2 and 4", {1, 2, 4}),
                            ("Phase 1, Phase 3", {1, 3}), ("Phases 1-3", {1, 2, 3})):
            self.assertEqual(cs.phase_refs(value), want, value)
        for value in ("the Diff phase", "Phase one", "Phase 1 (client)", ""):
            self.assertIsNone(cs.phase_refs(value), value)
        rep = run(GOOD.replace("- Depends on: Phase 1\n", "- Depends on: **Phase 1**.\n"))
        self.assertFalse(rep.failed, rep.render())

    def test_unbackticked_consumes_fails(self):
        self.assertFails(GOOD.replace("Consumes: `SyncClient.put`", "Consumes: SyncClient.put from src/sync/client.py"),
                         "interfaces", "outside backticks")

    def test_consumes_bypasses_fail(self):
        for new in ("Consumes: `SyncClient.put` and AuthError",
                    "Consumes:\n    - `SyncClient.put`\n    - AuthError from `src/sync/client.py`",
                    "Consumes: **SyncClient.put**", "Consumes: from Phase 1"):
            with self.subTest(new=new):
                self.assertFails(GOOD.replace("Consumes: `SyncClient.put`", new), "interfaces", "outside backticks")

    def test_taught_consumes_forms_pass(self):
        for new in ("Consumes: `SyncClient.put` from `src/sync/client.py`",
                    "Consumes:\n    - `SyncClient.put(key: str, body: bytes) -> ETag` from `src/sync/client.py`",
                    "Consumes: `from src.sync.client import SyncClient`"):
            with self.subTest(new=new):
                rep = run(GOOD.replace("Consumes: `SyncClient.put`", new))
                self.assertFalse(rep.failed, rep.render())

    def test_files_line_counts_every_path(self):
        many = " and ".join(f"`src/m{i}.py`" for i in range(11))
        self.assertFails(GOOD.replace("— diffing\n", "— diffing\n  - Modify: " + many + " — fan-out\n"),
                         "sizing", "touches 12 files")

    def test_files_line_bypasses_fail(self):
        shared = (GOOD.replace("Consumes: `SyncClient.put`", "Consumes: none")
                  .replace("- Depends on: Phase 1\n", "- Depends on: none\n")
                  .replace(WAVES, "| 1 | 1, 2 | parallel, one worktree each | both |\n"))
        for c1, c2 in (("`src/sync/client.py` and `src/shared.py`", "`src/sync/index.py:40-95` and `src/shared.py`"),
                       ("`src/sync/client.py`, `src/shared.py`", "`src/sync/index.py:40-95`, `src/shared.py`"),
                       ("src/sync/client.py, src/shared.py", "src/sync/index.py:40-95 & src/shared.py")):
            with self.subTest(c1=c1):
                text = (shared.replace("Create: `src/sync/client.py` — transport", f"Create: {c1} — transport")
                        .replace("Modify: `src/sync/index.py:40-95` — diffing", f"Modify: {c2} — diffing"))
                self.assertFails(text, "build-plan", "both change `src/shared.py`")
        self.assertFails(GOOD.replace("| Modify | manifest diffing |\n",
                                      "| Modify | manifest diffing |\n| `src/sync/retry.py` | Create | backoff |\n")
                         .replace("— diffing\n", "— diffing, and `src/sync/retry.py`\n"),
                         "manifest", "`src/sync/retry.py` is owned by no phase")

    def test_symbol_after_path_is_not_a_file(self):
        text = (GOOD.replace("  - Modify: `src/sync/index.py:40-95` — diffing",
                             "  - Modify: `src/sync/index.py:40-95` (`diff`) — diffing, see `SyncClient.put`"))
        rep = run(text)
        self.assertFalse(rep.failed or kinds(rep, "manifest"), rep.render())

    def test_required_phase_in_same_wave_fails(self):
        text = (GOOD.replace("Consumes: `SyncClient.put`", "Consumes: none")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n- Requires deployed: Phase 1\n")
                .replace(WAVES, "| 1 | 1, 2 | one session | both |\n"))
        self.assertFails(text, "build-plan", "put it in a later wave than Phase 1")

    def test_requires_deployed_bypasses_fail(self):
        base = (GOOD.replace("Consumes: `SyncClient.put`", "Consumes: none")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n- Requires deployed: Phase 1\n"))
        self.assertFails(base.replace(WAVES, "| 1 | 2 | one session | x |\n| 2 | 1 | one session | y |\n"),
                         "build-plan", "later wave than Phase 1")
        self.assertFails(base.replace("Requires deployed: Phase 1", "Requires deployed: **Phase 1**")
                         .replace(WAVES, "| 1 | 1, 2 | one session | both |\n"),
                         "build-plan", "later wave than Phase 1")
        gated = (base.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1.replace("Phase 2", "Phase 1"))
                 .replace("- Depends on: none\n- Outcome", "- Depends on: none\n- Gated on: Q-1\n- Outcome")
                 .replace("- Non-goals: retries.\n- Depends on: none\n", "- Non-goals: retries.\n- Depends on: none\n- Gated on: Q-1\n")
                 .replace("  - AC-1.", "  - [gated: Q-1] AC-1.")
                 .replace(WAVES, "| 1 | 2 | one session | x |\n")
                 .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", ""))
        self.assertFails(gated, "build-plan", "but Phase 1 is in no wave")
        self.assertFails(base.replace("Requires deployed: Phase 1", "Requires deployed: the Client phase"),
                         "phase-shape", "Requires deployed")
        self.assertFails(GOOD.replace("- Depends on: none\n", "- Depends on: none\n- Requires deployed: Phase 2\n"),
                         "phase-shape", "name an earlier phase")

    def test_start_here_runs_required_phase_fails(self):
        text = GOOD.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Requires deployed: Phase 1\n")
        self.assertFails(text, "build-plan", "Start here runs Phase 1 and Phase 2 in one command")

    def test_start_here_bypasses_fail(self):
        text = GOOD.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Requires deployed: Phase 1\n")
        for cmd in ("`/baton-runner` (phases 1-2 from §7).", "`/baton-runner` (phases 1-N from §7).",
                    "`/baton-runner` over §7 (stop before Phase 2).", "Run /baton-runner over §7.",
                    "`big-next-job` with this spec as the brief.",
                    "`/baton-runner docs/specs/sync.md` (phases 1 and 2)."):
            with self.subTest(cmd=cmd):
                self.assertFails(text.replace("`/baton-runner` over §7.", cmd), "build-plan", "in one command")

    def test_start_here_that_stops_passes(self):
        text = (GOOD.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Requires deployed: Phase 1\n")
                .replace("`/baton-runner` over §7.", "`/baton-runner` (phase 1 from §7). Stop there: Phase 2 "
                         "starts only once Phase 1 is live in production, then `/baton-runner` (phase 2 from §7)."))
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())

    def test_not_a_spec(self):
        with self.assertRaises(ValueError):
            run("# Notes\n\nnothing here\n")


class ChangeSpec(unittest.TestCase):
    def test_root_cause_must_reach_a_criterion(self):
        text = (GOOD.replace("## 4. Requirements", "## 2. Current Architecture\n- old\n\n"
                             "## 3. Root Cause Analysis\n### D1 — slow\n- Mechanism: x\n\n"
                             "### D2 — racy\n- Mechanism: y\n\n## 4. Requirements")
                .replace("| FR-1 | AC-1.1 |", "| D1, FR-1 | AC-1.1 |"))
        rep = run(text)
        fails = [i for i in kinds(rep, "traceability") if i[0] == "FAIL"]
        self.assertEqual([i[3] for i in fails], ["D2 reaches no acceptance criterion"], rep.render())

    def test_undefined_root_cause_cited_fails(self):
        text = (GOOD.replace("## 4. Requirements", "## 3. Root Cause Analysis\n### D1 — slow\n- Mechanism: x\n\n"
                             "## 4. Requirements")
                .replace("| FR-1 | AC-1.1 |", "| D1, D7, FR-1 | AC-1.1 |"))
        rep = run(text)
        self.assertTrue([i for i in kinds(rep, "traceability") if "D7 is cited" in i[3]], rep.render())


class Cli(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(cs.main(["x"]), 2)
        self.assertEqual(cs.main(["x", "/no/such/file.md"]), 2)


if __name__ == "__main__":
    unittest.main()
