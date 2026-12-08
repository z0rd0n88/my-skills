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


class Cli(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(cs.main(["x"]), 2)
        self.assertEqual(cs.main(["x", "/no/such/file.md"]), 2)


if __name__ == "__main__":
    unittest.main()
