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
