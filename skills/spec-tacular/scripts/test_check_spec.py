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

- **Base commit** — `1a2b3c4`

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


PARTIAL_START = "`/baton-runner` (phases 1 from §7); Phase 2 is gated on Q-1."


def gate_phase_2(text, add_question=True):
    """Gate Phase 2 on a waived Q-1 and take it out of the Build Plan."""
    if add_question:
        text = text.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1)
    return (text.replace("- Depends on: Phase 1\n", "- Depends on: Phase 1\n- Gated on: Q-1\n")
            .replace("  - AC-2.1:", "  - [gated: Q-1] AC-2.1:")
            .replace("| 2 | 2 | one session | consumes 1 |\n", "")
            .replace("| 2 | addyosmani-test-driven-development | dw-review | logic |\n", "")
            .replace("`/baton-runner` over §7.", PARTIAL_START))


ALL_GATED_START = "Nothing to build yet: Phases 1 and 2 are gated on Q-1."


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
        rep = run(gate_phase_2(text, add_question=False).replace(PARTIAL_START, ALL_GATED_START))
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

    # --- phase edges and Start here commands (T1-T4) ---
    PHASE_3 = ("### Phase 3 — Export\n- Outcome: notes can be exported.\n- Files:\n"
               "  - Create: `src/sync/export.py` — export\n- Interfaces:\n  - Consumes: {consumes}\n"
               "  - Produces: none\n- Non-goals: anything else.\n- Depends on: {depends}\n{extra}"
               "- Acceptance criteria:\n  - AC-3.1: given a note, when export runs, then it is put; "
               "a failed put raises `AuthError` (FR-1)\n\n")

    def three_phases(self, consumes="`SyncClient.put`", depends="Phase 1.", extra="",
                     waves="| 2 | 2, 3 | parallel, one worktree each | both consume only wave 1 |\n"):
        """GOOD plus Phase 3; Phase 2 produces an unrelated `Index.put`."""
        return (GOOD.replace("## 9. Testing", self.PHASE_3.format(consumes=consumes, depends=depends, extra=extra)
                             + "## 9. Testing")
                .replace("  - Produces: `diff(old: Manifest, new: Manifest) -> list[str]`",
                         "  - Produces: `Index.put(note: Note) -> None`")
                .replace("| Modify | manifest diffing |\n", "| Modify | manifest diffing |\n"
                         "| `src/sync/export.py` | Create | export |\n")
                .replace("`tests/test_index.py::test_skip` |\n", "`tests/test_index.py::test_skip` |\n"
                         "| FR-1 | AC-3.1 | export puts | `tests/test_export.py::test_put` |\n")
                .replace("| dw-review | logic |\n", "| dw-review | logic |\n"
                         "| 3 | addyosmani-test-driven-development | dw-review | logic |\n")
                .replace("| 2 | 2 | one session | consumes 1 |\n", waves))

    def test_same_method_of_another_class_is_no_edge(self):
        for consumes in ("`SyncClient.put`", "`SyncClient.put(key: str, body: bytes) -> ETag` from `src/sync/client.py`",
                         "`src/sync/client.py::SyncClient.put`", "`from src.sync.client import SyncClient`"):
            with self.subTest(consumes=consumes):
                rep = run(self.three_phases(consumes))
                self.assertFalse(rep.failed, rep.render())
        gated = (gate_phase_2(self.three_phases(waves="| 2 | 2 | one session | consumes 1 |\n"))
                 .replace("| 1 | 1 | one session | contract phase |\n",
                          "| 1 | 1 | one session | contract phase |\n| 2 | 3 | one session | consumes 1 |\n")
                 .replace(PARTIAL_START, "`/baton-runner` (phases 1, 3 from §7); Phase 2 is gated on Q-1."))
        rep = run(gated)
        self.assertFalse(rep.failed, rep.render())

    def test_consumes_of_a_later_producer_still_links(self):
        for consumes in ("`Index.put`", "`Index.put(note: Note) -> None` from `src/sync/index.py`",
                         "`src/sync/index.py::Index.put`", "`from src.sync.index import Index`",
                         "`put`", "`index.put`"):
            with self.subTest(consumes=consumes):
                self.assertFails(self.three_phases(consumes), "build-plan", "Phase 3 builds on Phase 2")

    REQUIRES_2 = "- Depends on: Phase 1\n- Requires deployed: Phase 1\n"
    STOP_1 = "`/baton-runner` (phases 1 from §7); once Phase 1 is live in production, "

    def test_start_here_command_spellings_fail(self):
        text = GOOD.replace("- Depends on: Phase 1\n", self.REQUIRES_2)
        for cmd in ("`/my-skills:baton-runner` over §7.", "`/my-skills:baton-runner docs/specs/sync.md`",
                    "`my-skills:big-next-job` with this spec as the brief.", "Run baton-runner over every phase in §7.",
                    "Run big-next-job with this spec as the brief.", "`/spec-to-test-development docs/specs/sync.md`",
                    "`/spec-to-test-development docs/specs/sync.md (phases 1 from §7)`", "**/baton-runner** over §7.",
                    "`/baton-runner`   over §7", "`/baton-runner` (phases 1 and Phase 2 from §7)",
                    "`/baton-runner` (phases 1 from §7 and 2)", "`/baton-runner (phases 1, phase 2)`",
                    "`/baton-runner` (phases 1 from §7), then `/baton-runner` over §7."):
            with self.subTest(cmd=cmd):
                self.assertFails(text.replace("`/baton-runner` over §7.", cmd), "build-plan", "in one command")

    def test_taught_start_here_forms_pass(self):
        text = GOOD.replace("- Depends on: Phase 1\n", self.REQUIRES_2)
        for cmd in ("`/baton-runner (phases 1 from §7)`; once Phase 1 is live in production, "
                    "`/baton-runner (phases 2 from §7)`.",
                    "/baton-runner docs/specs/sync.md (phases 1 from §7); once Phase 1 is live in production, "
                    "/baton-runner docs/specs/sync.md (phases 2 from §7).",
                    "/baton-runner  (phases 1 from §7); once Phase 1 is live in production, /baton-runner  (phase 2).",
                    "`/my-skills:baton-runner` (phases 1 from §7); once Phase 1 is live in production, "
                    "`/my-skills:baton-runner` (phases 2 from §7).",
                    self.STOP_1 + "`/baton-runner` (phases 2 from §7).\n3. Checkpoint: AC-1.1 passes; see "
                    "`skills/baton-runner/SKILL.md`, `baton-pass` and `/baton-runner-v2`."):
            with self.subTest(cmd=cmd):
                rep = run(text.replace("`/baton-runner` over §7.", cmd))
                self.assertFalse(rep.failed, rep.render())

    def test_start_here_runs_gated_phase_fails(self):
        for cmd in ("`/baton-runner` over §7's phases.", "`/baton-runner` (phases 1, 2 from §7)",
                    "`/baton-runner` (phases 1-N from §7)", "`/spec-to-test-development docs/specs/sync.md`",
                    "`/big-next-job docs/specs/sync.md`", "**/baton-runner** (phases 2 from §7)",
                    "`/baton-runner` (phases 1 and Phase 2 from §7)",
                    "`/baton-runner` (phases 1 from §7), then `/baton-runner` (phase 2 from §7)"):
            with self.subTest(cmd=cmd):
                self.assertFails(gate_phase_2(GOOD).replace(PARTIAL_START, cmd + " Phase 2 is gated on Q-1."),
                                 "build-plan", "Phase 2, which is gated")
        rep = run(gate_phase_2(GOOD).replace(PARTIAL_START, "/baton-runner  (phases 1 from §7). Phase 2: gated on Q-1."))
        self.assertFalse(rep.failed, rep.render())

    def test_start_here_skips_a_phase_it_builds_on_fails(self):
        text = self.three_phases("`Index.put`", waves="| 2 | 2 | one session | consumes 1 |\n"
                                 "| 3 | 3 | one session | consumes 2 |\n")
        for cmd in ("`/baton-runner` (phases 1, 3 from §7).",
                    "`/baton-runner` (phases 3 from §7), then `/baton-runner` (phases 1, 2 from §7).",
                    "`/baton-runner (phases 1 from §7)`, then `/baton-runner (phases 3 from §7)`."):
            with self.subTest(cmd=cmd):
                self.assertFails(text.replace("`/baton-runner` over §7.", cmd), "build-plan",
                                 "Phase 3 before Phase 2, which it builds on")
        for cmd in ("`/baton-runner` (phases 1-3 from §7).", "`/baton-runner` over §7.",
                    "`/baton-runner` (phases 1, 2 from §7), then `/baton-runner` (phases 3 from §7)."):
            with self.subTest(cmd=cmd):
                rep = run(text.replace("`/baton-runner` over §7.", cmd))
                self.assertFalse(rep.failed, rep.render())

    def test_resume_without_a_command_fails(self):
        chain = self.three_phases("none", depends="Phase 2.", extra="- Requires deployed: Phase 2\n",
                                  waves="| 2 | 2 | one session | consumes 1 |\n| 3 | 3 | one session | after deploy |\n"
                                  ).replace("- Depends on: Phase 1\n", self.REQUIRES_2)
        for cmd, phase in (("`/baton-runner` (phases 1 from §7); resume with the rest once Phase 1 is live in production.", 2),
                           ("`/baton-runner` (phases 1 from §7); then run the remainder of §7 once it is live.", 2),
                           (self.STOP_1 + "continue with everything else.", 2),
                           (self.STOP_1 + "`/baton-runner` (phases 2 from §7); then the rest once Phase 2 is live.", 3),
                           ("`/baton-runner` (phases 2 from §7), then `/baton-runner` (phases 1 from §7).", 3)):
            with self.subTest(cmd=cmd):
                self.assertFails(chain.replace("`/baton-runner` over §7.", cmd), "build-plan",
                                 f"no Start here command runs Phase {phase}")
        self.assertFails(chain.replace("`/baton-runner` over §7.", "`/baton-runner` (phases 2 from §7), then "
                                       "`/baton-runner` (phases 1 from §7)."), "build-plan", "before any command runs Phase 1")
        linear = chain.replace("- Requires deployed: Phase 2\n", "")
        for text, cmd in ((chain, self.STOP_1 + "`/baton-runner` (phases 2 from §7); once Phase 2 is live in "
                           "production, `/baton-runner` (phases 3 from §7)."),
                          (linear, "`/baton-runner (phases 1 from §7)`, then once Phase 1 is live, "
                           "`/baton-runner (phases 2, 3 from §7)`.")):
            with self.subTest(cmd=cmd):
                rep = run(text.replace("`/baton-runner` over §7.", cmd))
                self.assertFalse(rep.failed, rep.render())

    def test_start_here_leaving_a_buildable_phase_out_fails(self):
        linear = self.three_phases("none", depends="Phase 2.", extra="",
                                   waves="| 2 | 2 | one session | consumes 1 |\n| 3 | 3 | one session | x |\n")
        for cmd, phase in (("`/baton-runner (phases 1 from §7)`.", 2),
                           ("`/baton-runner (phases 1, 2 from §7)`.", 3),
                           ("`/baton-runner (phases 1, 2 from §7)`, then `/baton-runner (phases 1 from §7)`.", 3),
                           ("`/my-skills:baton-runner` (phases 1 from §7); resume with Phase 3 later.", 2)):
            with self.subTest(cmd=cmd):
                self.assertFails(linear.replace("`/baton-runner` over §7.", cmd), "build-plan",
                                 f"no Start here command runs Phase {phase}")
        no_command = linear.replace("`/baton-runner` over §7.", "one worktree per phase with `Agent`.")
        rep = run(no_command)
        self.assertFalse(any("no Start here command runs" in f for f in rep.render().splitlines()), rep.render())
        rep = run(gate_phase_2(GOOD))
        self.assertFalse(rep.failed, rep.render())

    # --- parallel Start here steps and prose mentions (U1) ---
    AGENT = "one worktree per phase (`Agent` with `isolation: \"worktree\"`)"
    DEPLOY_3 = "; once Phase 1 is live in production, `/baton-runner (phases 3 from §7)`."

    def parallel_then_deployed(self):
        """Wave 1 runs Phases 1 and 2 in parallel; Phase 3 builds on 2 and requires Phase 1 deployed."""
        return (self.three_phases("none", depends="Phase 2.", extra="- Requires deployed: Phase 1\n",
                                  waves="| 2 | 3 | one session | after deploy |\n")
                .replace("Consumes: `SyncClient.put`", "Consumes: none")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n")
                .replace("| 1 | 1 | one session | contract phase |\n", "| 1 | 1, 2 | parallel | disjoint files |\n"))

    def test_taught_parallel_start_here_passes(self):
        text = self.parallel_then_deployed()
        for cmd in (self.AGENT + " for `(phases 1, 2 from §7)`, merged in wave order" + self.DEPLOY_3,
                    "one worktree per phase (`Agent` with `isolation: \"worktree\"`, or separate sessions via "
                    "`remote-session-orchestration`) for `(phases 1, 2 from §7)`, merged in wave order" + self.DEPLOY_3,
                    "separate sessions via `remote-session-orchestration` (phases 1, 2 from §7)" + self.DEPLOY_3,
                    "`Agent` (phases 1 from §7) and `Agent` (phases 2 from §7) in parallel" + self.DEPLOY_3,
                    self.AGENT + " for `(phases 1, 2 from §7)`.\n3. Once Phase 1 is live in production, "
                    "`/baton-runner (phases 3 from §7)`.\n4. Checkpoint after wave 1: AC-1.1 passes."):
            with self.subTest(cmd=cmd):
                rep = run(text.replace("`/baton-runner` over §7.", cmd))
                self.assertFalse(rep.failed, rep.render())

    def test_parallel_step_bypasses_fail(self):
        text = self.parallel_then_deployed()
        for cmd in (self.AGENT + ", merged in wave order" + self.DEPLOY_3,
                    "**`Agent`** worktrees for phases 1, 2" + self.DEPLOY_3,
                    "`Agent` (phases 1, 2) in parallel" + self.DEPLOY_3,
                    "`Agent` (phases 1, 2 from §7), then (phases 3 from §7)" + self.DEPLOY_3,
                    "`/my-skills:remote-session-orchestration` (phases 1-3 from §7)" + self.DEPLOY_3):
            with self.subTest(cmd=cmd):
                self.assertFails(text.replace("`/baton-runner` over §7.", cmd), "build-plan", "in one command")

    def test_parallel_step_running_gated_phase_fails(self):
        for cmd in (self.AGENT + ".", "`Agent` (phases 1, 2 from §7).", "`Agent(isolation=\"worktree\")` per phase.",
                    "`Agent` (phases 1 from §7), or `remote-session-orchestration` (phases 2 from §7).",
                    "`Agent` with `isolation: \"worktree\"`, or `remote-session-orchestration` (phases 1, 2 from §7).",
                    "`Agent` per phase; or later `remote-session-orchestration` (phases 1 from §7).",
                    "`/remote-session-orchestration` over §7."):
            with self.subTest(cmd=cmd):
                self.assertFails(gate_phase_2(GOOD).replace(PARTIAL_START, cmd + " Phase 2 is gated on Q-1."),
                                 "build-plan", "Phase 2, which is gated")

    def test_start_here_without_a_command_fails(self):
        for cmd in ("Build it.", "one worktree per phase with the Agent tool (phases 1 from §7).",
                    "run the baton runner over every phase.", "`/baton-runner-managed` over §7."):
            with self.subTest(cmd=cmd):
                self.assertFails(gate_phase_2(GOOD).replace(PARTIAL_START, cmd + " Phase 2 is gated on Q-1."),
                                 "build-plan", "no Start here command runs Phase 1")
                self.assertFails(GOOD.replace("`/baton-runner` over §7.", cmd), "build-plan",
                                 "no Start here command runs Phase 2")

    def test_retired_command_beside_a_valid_one_fails(self):
        for cmd in ("`/baton-runner-managed` over §7.", "/my-skills:baton-runner-managed (phases 1 from §7).",
                    "run baton-runner-managed.", "`baton-runner-managed` over §7."):
            with self.subTest(cmd=cmd):
                self.assertFails(GOOD.replace("`/baton-runner` over §7.", "`/baton-runner` over §7, then " + cmd),
                                 "build-plan", "/baton-runner-managed, which no longer exists")
        rep = run(GOOD.replace("`/baton-runner` over §7.", "`/baton-runner` over §7; see "
                               "`skills/baton-runner-managed/SKILL.md`, once named baton-runner-managed."))
        self.assertFalse(rep.failed, rep.render())

    def test_prose_mention_is_not_a_command(self):
        gated = gate_phase_2(GOOD)
        for text in (gated.replace(PARTIAL_START, PARTIAL_START + " baton-runner picks it up once Q-1 closes."),
                     gated.replace(PARTIAL_START, PARTIAL_START + "\n3. Once Q-1 is answered, rerun baton-runner for it."),
                     gated.replace(PARTIAL_START, PARTIAL_START + "\n3. Checkpoint after wave 1: AC-1.1 passes in "
                                   "baton-runner's per-phase review; see `skills/remote-session-orchestration/SKILL.md`, "
                                   "`AgentRunner` and `/baton-runner-v2`."),
                     GOOD.replace("- Depends on: Phase 1\n", self.REQUIRES_2).replace(
                         "`/baton-runner` over §7.", self.STOP_1 + "`/baton-runner` (phases 2 from §7).\n"
                         "3. Checkpoint after wave 1: AC-1.1 passes in baton-runner's per-phase review.")):
            with self.subTest(text=text[-200:]):
                rep = run(text)
                self.assertFalse(rep.failed, rep.render())

    def test_prose_exemption_cannot_hide_a_command(self):
        for cmd in ("then baton-runner over §7.", "Run baton-runner.", "**baton-runner** (phases 1, 2 from §7).",
                    "baton-runner docs/specs/sync.md.", "run `baton-runner`'s full pass.",
                    "big-next-job with this spec as the brief."):
            with self.subTest(cmd=cmd):
                self.assertFails(gate_phase_2(GOOD).replace(PARTIAL_START, cmd + " Phase 2 is gated on Q-1."),
                                 "build-plan", "Phase 2, which is gated")

    def test_every_taught_start_here_form_passes(self):
        gated = gate_phase_2(GOOD)
        for text in (GOOD.replace("`/baton-runner` over §7.", "/baton-runner  (phases 1-N from §7)"),
                     GOOD.replace("`/baton-runner` over §7.", "`/spec-to-test-development docs/specs/sync.md`"),
                     GOOD.replace("`/baton-runner` over §7.", self.AGENT + ", merged in wave order."),
                     GOOD.replace("`/baton-runner` over §7.", "separate sessions via `remote-session-orchestration`."),
                     GOOD.replace("`/baton-runner` over §7.", "`big-next-job` with this spec as the brief."),
                     gated.replace(PARTIAL_START, "`big-next-job` with this spec as the brief, scoped as "
                                   "`(phases 1 from §7)`; Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, "`/big-next-job docs/specs/sync.md (phases 1 from §7)`; "
                                   "Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, self.AGENT + " for `(phases 1 from §7)`; Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, "/baton-runner  (phases 1 from §7). Phase 2: gated on Q-1.")):
            with self.subTest(text=text[-160:]):
                rep = run(text)
                self.assertFalse(rep.failed, rep.render())

    # --- declaration words before a Produces or Consumes name (U2) ---
    def test_declaration_word_before_produced_name_still_links(self):
        for produces, consumes in (("`class Index` with `put(note: Note) -> None`", "`Index`"),
                                   ("`def put(note: Note) -> None`", "`put`"),
                                   ("`async def put(note: Note) -> None`", "`put`"),
                                   ("`export function put(note: Note): void`", "`put`"),
                                   ("`pub fn put(note: &Note)`", "`put`"),
                                   ("`export default class Index`", "`Index`"),
                                   ("`func (i *Index) Put(n Note) error`", "`Put`"),
                                   ("`Index.put(note: Note) -> None`", "`def put(note: Note) -> None`")):
            with self.subTest(produces=produces, consumes=consumes):
                text = self.three_phases(consumes).replace("`Index.put(note: Note) -> None`", produces)
                self.assertFails(text, "build-plan", "Phase 3 builds on Phase 2")

    def test_declaration_word_cannot_hide_a_gated_producer(self):
        base = (GOOD.replace("## 10. Open Questions\nNone.\n", WAIVED_Q1)
                .replace("- Depends on: none\n", "- Depends on: none\n- Gated on: Q-1\n")
                .replace("  - AC-1.", "  - [gated: Q-1] AC-1.")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n")
                .replace("| 1 | 1 | one session | contract phase |\n", "")
                .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", ""))
        for produces, consumes in (("`class SyncClient` with `put(key: str, body: bytes) -> ETag`",
                                    "`SyncClient` from `src/sync/client.py`"),
                                   ("`def put(key: str, body: bytes) -> ETag`", "`put`"),
                                   ("`export class SyncClient`", "`SyncClient.put`"),
                                   ("`pub(crate) struct SyncClient`", "`from src.sync.client import SyncClient`")):
            with self.subTest(produces=produces):
                text = (base.replace("Produces: `SyncClient.put(key: str, body: bytes) -> ETag`", "Produces: " + produces)
                        .replace("Consumes: `SyncClient.put`", "Consumes: " + consumes))
                self.assertFails(text, "gating", "Phase 2 builds on a phase gated on Q-1")

    def test_name_starting_with_a_declaration_word_is_kept(self):
        for name in ("classify", "define_put", "typed_put", "export_notes", "function_map", "constant_put", "deftly"):
            with self.subTest(name=name):
                text = self.three_phases(f"`from src.sync.index import {name}`").replace(
                    "`Index.put(note: Note) -> None`", f"`{name}(note: Note) -> None`")
                self.assertFails(text, "build-plan", "Phase 3 builds on Phase 2")
        rep = run(self.three_phases().replace("`Index.put(note: Note) -> None`",
                                              "`class Index` with `Index.put(note: Note) -> None`"))
        self.assertFalse(rep.failed, rep.render())

    # --- more secret shapes, and secret-manager references (U3) ---
    def test_more_secret_shapes_fail(self):
        for extra in ("`redis://:" + "Xk9pQ2mZ7vL4@cache.internal:6379/0`",
                      "`Authorization: Token " + "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b`",
                      "`export OPENAI_KEY=" + "abcd1234efgh5678ijkl`",
                      "`machine api.example.com login app password " + "Zq8vX1nM4kP7tR2w`",
                      "`//registry.npmjs.org/:_authToken=npm_" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789`",
                      "`AccountName=notes;AccountKey=" + "q8Zt1kV0bWmP3xYc7nR2sLhJ4dEeF9gA6uTiO5pQ+wB=`",
                      "alerts: https://hooks.slack.com/services/" + "T0A1B2C3D/B4E5F6G7H/AbCdEfGhIjKlMnOpQrStUvWx",
                      "mail key: SG." + "aBcDeFgHiJkLmNoPqRsTuV.wXyZaBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgHiJkLm",
                      "\n| Name | Value |\n|---|---|\n| `DATABASE_PASSWORD` | `9f8e7d6c" + "5b4a39281706aa` |"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_more_secret_shape_bypasses_fail(self):
        for extra in ("`amqp://:" + "Pq7rS2tU9vW4xY1z@mq:5672`", "authorization: token " + "9944b09199c62bcf9418ad84",
                      "`-H 'Authorization:Token " + "9944b09199c62bcf9418ad84'`", "`DB_PASS=hunter2`",
                      "`STRIPE_PWD: " + "abcd1234efgh5678`", "`OPENAI_KEY: \"" + "abcd1234efgh5678ijkl\"`",
                      "\n| Name | Value | Env |\n|---|---|---|\n| API_TOKEN | 9f8e7d6c" + "5b4a39281706aa | prod |",
                      "\n| Secret | Value |\n|---|---|\n| **db_password** | 9f8e7d6c" + "5b4a39281706aa |",
                      "`_authToken=1b4e28ba-" + "2fa1-11d2-883f-0016d3cca427`", "  password Zq8vX1nM" + "4kP7tR2w",
                      "`Endpoint=sb://ns.servicebus.windows.net/;SharedAccessKey=" + "q8Zt1kV0bWmP3xYc7nR2sLhJ4dE=`",
                      "`API_TOKEN=\"$API_TOKEN " + "abcd1234efgh5678\"`", "`DB_PASSWORD=${DB_PASSWORD:-hunter2realpass99}`",
                      "`DB_PASSWORD=$(echo " + "abcd1234efgh5678)`", "`API_KEY=vault:" + "abcd1234efgh5678ijkl`",
                      "`secret: projects/abc/secrets/x/versions/4" + "hunter2abc99`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_secret_references_and_near_misses_pass(self):
        for extra in ("`API_TOKEN=\"$API_TOKEN\" ./sync`", "`POSTGRES_PASSWORD=\"${POSTGRES_PASSWORD}\" docker compose up`",
                      "`POSTGRES_PASSWORD=${POSTGRES_PASSWORD:?set it}`",
                      "`DB_PASSWORD=$(aws secretsmanager get-secret-value --secret-id prod/db)`",
                      "`API_KEY=vault:secret/data/sync#api_key`",
                      "`secret: arn:aws:secretsmanager:us-east-1:123456789012:secret:prod/sync-AbCdEf`",
                      "`api_key: projects/123456/secrets/sync-key/versions/4`", "`redis://:${REDIS_PASSWORD}@cache:6379/0`",
                      "`redis://cache.internal:6379/0`", "`Authorization: Token [redacted]`", "`AccountKey=[redacted]`",
                      "`password $NETRC_PASSWORD`", "`SORT_KEY=updated_at`", "`S3_KEY=notes/2026/12/index.json`",
                      "`CACHE_KEY=notes:v2:2026`", "Token rotation runs every 90 days.",
                      "password reset links expire after 24 hours", "`npm_config_cache=/tmp/npm-cache-2026`",
                      "hooks.slack.com/services/T.../B.../...", "SG.example.com is the mail relay",
                      "\n| Field | Type | Notes |\n|---|---|---|\n| token | string | opaque, 32 bytes |\n"
                      "| password | bcrypt | cost 12 |"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(rep.failed, rep.render())

    # --- code-spanned prose mentions (G1), *_PASS settings (G2), lone-word passwords (G3) ---
    MENTION = ("\n4. Checkpoint after wave 1: AC-1.1 passes in `baton-runner`'s per-phase review, as in "
               "`big-next-job`’s runs and each `Agent`'s worktree; once Q-1 is answered, `baton-runner` picks up Phase 2.")

    def test_code_spanned_prose_mention_is_not_a_command(self):
        gated = gate_phase_2(GOOD)
        for text in (GOOD.replace("- Depends on: Phase 1\n", self.REQUIRES_2).replace(
                         "`/baton-runner` over §7.", self.STOP_1 + "`/baton-runner` (phases 2 from §7).\n"
                         "3. Checkpoint after wave 1: AC-1.1 passes in `baton-runner`'s per-phase review."),
                     gated.replace(PARTIAL_START, PARTIAL_START + "\n3. Once Q-1 is answered, `baton-runner` picks up Phase 2."),
                     gated.replace(PARTIAL_START, "`/baton-runner` (phases 1 from §7); Phase 2 is gated on Q-1: once Q-1 "
                                   "is answered, `baton-runner` picks up Phase 2."),
                     gated.replace(PARTIAL_START, PARTIAL_START + "\n3. Checkpoint: AC-1.1 passes, as `big-next-job` "
                                   "does, in `remote-session-orchestration`’s sessions.")):
            with self.subTest(text=text[-160:]):
                rep = run(text)
                self.assertFalse(rep.failed, rep.render())

    def test_code_spanned_command_bypasses_fail(self):
        for cmd in ("`baton-runner` over §7.", "**`baton-runner`** (phases 1, 2 from §7).", "`baton-runner docs/specs/sync.md`.",
                    "`my-skills:baton-runner`  over §7.", "Run `big-next-job`.", "`baton-runner (phases 1, 2 from §7)`.",
                    "then `baton-runner` with this spec.", "`big-next-job` `docs/specs/sync.md`.",
                    "`/baton-runner`'s full pass over §7.", "run `remote-session-orchestration`’s sessions.",
                    "`remote-session-orchestration` for each phase.", "`Agent` per phase."):
            with self.subTest(cmd=cmd):
                self.assertFails(gate_phase_2(GOOD).replace(PARTIAL_START, cmd + " Phase 2 is gated on Q-1."),
                                 "build-plan", "Phase 2, which is gated")

    def test_taught_start_here_forms_with_prose_mentions_pass(self):
        gated = gate_phase_2(GOOD)
        deployed = GOOD.replace("- Depends on: Phase 1\n", self.REQUIRES_2)
        for text in (GOOD, GOOD.replace("`/baton-runner` over §7.", "/baton-runner  (phases 1-N from §7)"),
                     GOOD.replace("`/baton-runner` over §7.", "`/spec-to-test-development docs/specs/sync.md`"),
                     GOOD.replace("`/baton-runner` over §7.", self.AGENT + ", merged in wave order."),
                     GOOD.replace("`/baton-runner` over §7.", "separate sessions via `remote-session-orchestration`."),
                     GOOD.replace("`/baton-runner` over §7.", "`big-next-job` with this spec as the brief."),
                     gated.replace(PARTIAL_START, "`big-next-job` with this spec as the brief, scoped as "
                                   "`(phases 1 from §7)`; Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, "`/big-next-job docs/specs/sync.md (phases 1 from §7)`; "
                                   "Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, self.AGENT + " for `(phases 1 from §7)`; Phase 2 is gated on Q-1."),
                     gated.replace(PARTIAL_START, "/baton-runner  (phases 1 from §7). Phase 2: gated on Q-1."), gated,
                     deployed.replace("`/baton-runner` over §7.", self.STOP_1 + "`/baton-runner` (phases 2 from §7)."),
                     deployed.replace("`/baton-runner` over §7.", "`/my-skills:baton-runner` (phases 1 from §7); once "
                                      "Phase 1 is live in production, `/my-skills:baton-runner` (phases 2 from §7)."),
                     self.parallel_then_deployed().replace(
                         "`/baton-runner` over §7.", "one worktree per phase (`Agent` with `isolation: \"worktree\"`, or "
                         "separate sessions via `remote-session-orchestration`) for `(phases 1, 2 from §7)`, merged in "
                         "wave order" + self.DEPLOY_3)):
            with self.subTest(text=text[-160:]):
                rep = run(text.replace("\n3. Checkpoint: AC-1.1 and AC-1.2 pass.", "\n3. Checkpoint: AC-1.1 and AC-1.2 "
                                       "pass." + self.MENTION))
                self.assertFalse(rep.failed, rep.render())

    def test_pass_setting_is_not_a_credential(self):
        for extra in ("`FIRST_PASS=enabled`", "`MULTI_PASS=3`", "`SKIP_PASS=1`", "`SECOND_PASS=true`", "`BYPASS=on`",
                      "`COMPASS=north`", "`export RENDER_PASS=shadow_map`", "`LINT_PASS = strict`"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(rep.failed, rep.render())

    def test_pass_credential_bypasses_fail(self):
        for extra in ("`DB_PASS=hunter2`", "`export SMTP_PASS=s3cr3tPw`", "`REDIS_PASS=\"Pa55word!\"`",
                      "`MYSQL_ROOT_PASS = r00tpass`", "**DB_PASS**=hunter2", "`DB_PASS: " + "abcd1234efgh5678`",
                      "`FIRST_PASS=" + "Tr0ub4dor&3`", "`DB_PASSWORD=enabled`", "`DB_PWD=hunter`",
                      "**Password:** " + "Hunter2-Prod-Db-9f8a", "**api_key**: " + "9f8a7c6e5d4b3a2f1e0d",
                      "\n| Name | Value |\n|---|---|\n| DB_PASS | 9f8e7d6c" + "5b4a39281706aa |"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")
        rep = run(self.with_line("`DB_PASS=swordfish`"))
        self.assertFalse(rep.failed, rep.render())
        self.assertTrue(kinds(rep, "secrets"), rep.render())

    def test_lone_word_password_is_review(self):
        for extra in ("password: correcthorsebatterystaple", "secret: swordfish", "`password: hunter22`",
                      "password:   correcthorse   ", "Password: Swordfish.", "db_password: correcthorse  # prod",
                      "**Password:** swordfish", "**secret**: swordfish", "password: changeme",
                      "\n| Setting | Value |\n|---|---|\n| config | `password: swordfish` |",
                      "password: example-Hunter", "password: required1", "password: DB_PASSWORDx"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(rep.failed, rep.render())
                self.assertTrue(kinds(rep, "secrets"), rep.render())

    def test_lone_word_near_misses_pass(self):
        for extra in ("password: required", "secret: see vault", "token: none", "**Password:** optional.",
                      "api_key: example", "token: placeholder", "password: [redacted]", "password: DB_PASSWORD",
                      "password: $DB_PASSWORD", "secret: AES-256-GCM, rotated every 90 days",
                      "token: base64url-encoded, 32 random bytes", "The password: changes every 90 days",
                      "`SyncClient(token: str, api_key: str = \"\")`", "secret: vault/sync/db",
                      "password reset links expire after 24 hours", "`api_key: settings.api_key`",
                      "**Token:** expires after 1 hour", "`**MAX_TOKENS**=1024`"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(kinds(rep, "secrets"), rep.render())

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
                .replace("| 1 | addyosmani-api-and-interface-design | dw-review | contract |\n", "")
                .replace(PARTIAL_START, ALL_GATED_START))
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

    # --- secrets in the forms a probe or config read yields (T5); literals assembled as above ---
    JWT = "ey" + "JhbGciOiJIUzI1NiJ9." + "ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    BASIC = "YWRtaW46cHJv" + "ZC1wYXNzd29yZA=="

    def test_probe_and_config_secrets_fail(self):
        for extra in (f"probe 2026-12-01: GET https://api.vendor.com/v1/items -H \"Authorization: Bearer {self.JWT}\"",
                      "probe 2026-12-01: GET https://acct.blob.core.windows.net/c/x?sv=2022-11-02&sig="
                      + "Zx9kQ2b7lP0aR8mT3vY6wC1nE4hJ5sD2fG7kL9pQ0rU%3D",
                      "password: " + "Hunter2-Prod-Db-9f8a", "api_key: " + "9f8a7c6e5d4b3a2f1e0d9c8b7a6f5e4d",
                      "DB_PASSWORD: " + "s3cr3t-pr0d-value", "client_secret = \"" + "c0ffee-real-secret-value-123\"",
                      f"Authorization: Basic {self.BASIC}"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_probe_and_config_secret_bypasses_fail(self):
        for extra in (f"`{{\"id_token\": \"{self.JWT}\"}}`", "authorization: bearer " + "abcDEF123ghiJKL456mnoPQR",
                      "`-H 'Authorization: Bearer " + "abcDEF123ghiJKL456mno'`",
                      "GET /cb?state=x&access_token=" + "ya29a0AfH6SMBx3k9", "?X-Amz-Signature=" + "3f9a8b7c6d5e4f3a2b1c",
                      "`X-Api-Key: " + "9f8a7c6e5d4b3a2f1e0d`", "X-Auth-Token: " + "7c6e5d4b3a2f1e0d9c8b",
                      "password = '" + "Hunter2-Prod-Db-9f8a'", "password:    " + "Hunter2-Prod-Db-9f8a",
                      "`{\"secret\": \"" + "9f8a7c6e5d4b3a2f\"}`", "token: [redacted], api_key: " + "9f8a7c6e5d4b3a2f1e0d",
                      "password: $" + "Hunter2-Prod-Db-9f8a", "api_key: [redacted]" + "9f8a7c6e5d4b3a2f"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_redacted_probe_and_prose_pass(self):
        for extra in ("probe 2026-12-01: GET https://api.vendor.com/v1/items -H \"Authorization: Bearer [redacted]\" "
                      "-> 200", "`Authorization: Bearer <token>`", "`Authorization: Bearer ${VENDOR_TOKEN}`",
                      "`Authorization: Bearer $VENDOR_TOKEN`", "`?sv=2022-11-02&sig=[redacted]`", "password: $DB_PASSWORD",
                      "password: [redacted], from `.env:3`", "secret: AES-256-GCM, rotated every 90 days",
                      "token: base64url-encoded, 32 random bytes", "admin API uses HTTP Basic authentication/authorization",
                      "wrapped in Bearer AuthenticationMiddleware", "`GET /objects?key=notes/2026-12-01/a.md`",
                      "`GET /items?page_token=Cg0xNzAxMjM0NTY3ODk`",
                      "`{\"next_token\": \"abc123def456ghi\"}` is page 2", "`api-version: 2024-05-01-preview`"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse(rep.failed, rep.render())

    # --- Base commit (T7) ---
    BASE = "- **Base commit** — `1a2b3c4`\n"

    def test_missing_base_commit_fails(self):
        self.assertFails(GOOD.replace(self.BASE, ""), "ledger", "Base commit")

    def test_base_commit_bypasses_fail(self):
        for line in ("- Base commit: HEAD\n", "- **Base commit** — the SHA (`git rev-parse HEAD`) the citations were read at\n",
                     "- Base commit: `main`\n", "- Base commit: `1a2b3c`\n", "- Base commit:\n",
                     "- Base commit: " + "1a2b3c4d5e" * 4 + "f\n", "- Outline: written at base commit 1a2b3c4.\n"):
            with self.subTest(line=line):
                self.assertFails(GOOD.replace(self.BASE, line), "ledger", "Base commit")
        moved = GOOD.replace(self.BASE, "").replace("### File manifest", "- Base commit: `1a2b3c4`\n\n### File manifest")
        self.assertFails(moved, "ledger", "Base commit")

    def test_base_commit_forms_pass(self):
        for line in ("- Base commit: " + "1a2b3c4d5e" * 4 + " (main)\n", "- **Base commit:** `1A2B3C4`\n",
                     "Base commit — 1a2b3c4\n", "  - Base commit: `1a2b3c4`\n", "- *Base commit* - 1a2b3c4\n"):
            with self.subTest(line=line):
                rep = run(GOOD.replace(self.BASE, line))
                self.assertFalse(rep.failed, rep.render())

    # --- non-functional requirements (T8) ---
    FR2 = "- FR-2: MUST NOT upload unchanged notes.\n"
    NFR_AC = "  - AC-2.2: given 10k notes, when sync runs, then it ends in under 30 s (NFR-1)\n"

    def with_nfr(self, block, ac=True, row="| NFR-1 | AC-2.2 | 10k notes in under 30 s | `bench/sync.py` |\n"):
        text = GOOD.replace(self.FR2, self.FR2 + block)
        if ac:
            text = text.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n" + self.NFR_AC)
            text = text.replace("| `tests/test_index.py::test_skip` |\n", "| `tests/test_index.py::test_skip` |\n" + row)
        return text

    def test_unnumbered_nfr_fails(self):
        self.assertFails(self.with_nfr("- Non-functional: a sync of 10k notes MUST finish in under 30 s, measured "
                                       "with `bench/sync.py`; tokens MUST be rate-limited to 5 req/s.\n", ac=False),
                         "traceability", "NFR-<n>")

    def test_nfr_reaching_no_criterion_fails(self):
        self.assertFails(self.with_nfr("- Non-functional:\n  - NFR-1: 10k notes sync in under 30 s.\n", ac=False),
                         "traceability", "NFR-1 reaches no acceptance criterion")

    def test_unnumbered_nfr_bypasses_fail(self):
        for block in ("- **Non-functional:** 10k notes in under 30 s\n",
                      "\n### Non-functional\n- 10k notes in under 30 s\n",
                      "\n### Non-functional requirements\n| Target | Method |\n|---|---|\n| 10k notes in 30 s | bench |\n",
                      "\n**Nonfunctional** — p95 under 200 ms\n",
                      "- Non-functional\n  - Performance\n    - 10k notes in 30 s\n",
                      "\n### 4.2 Non-functional\nA sync of 10k notes ends in 30 s.\n",
                      "\n### 4.2 Non-functional\n#### Latency\n- p95 under 200 ms\n",
                      "- Non-functional: none beyond FR-1, and 10k notes in 30 s\n",
                      "- Non-functional (measured on CI, 5 runs):\n  - NFR-1: 10k notes in under 30 s\n"):
            with self.subTest(block=block):
                self.assertFails(self.with_nfr(block), "traceability", "NFR-<n>")
        self.assertFails(self.with_nfr("- Non-functional: NFR-1 10k notes in 30 s\n", ac=False),
                         "traceability", "NFR-1 reaches no")
        self.assertFails(self.with_nfr("- Non-functional:\n  - NFR-1: 10k in 30 s.\n").replace("(NFR-1)", "(NFR-7)")
                         .replace("| NFR-1 |", "| NFR-7 |"), "traceability", "NFR-7 is cited but defined nowhere")

    def test_numbered_nfr_forms_pass(self):
        item = "  - NFR-1: a sync of 10k notes MUST finish in under 30 s, measured with `bench/sync.py` over 5 runs.\n"
        for block in ("- Non-functional:\n" + item,
                      "- **Non-functional** — performance, security, scale, accessibility, compliance.\n" + item,
                      "\n### Non-functional\n" + item.lstrip(),
                      "\n### Non-functional\n| ID | Target | Method |\n|---|---|---|\n| NFR-1 | 10k notes in 30 s | bench |\n",
                      "- **Non-functional**\n" + item + "    over a warm cache, 3 runs\n    - tool: `bench/sync.py --n 10000`\n",
                      "- NFR-1: 10k notes in under 30 s.\n",
                      "- **Non-functional** — performance, security, scale, accessibility, compliance,\n  each its own "
                      "`NFR-<n>:` item that a criterion cites, like an FR. Give numbers,\n  not adjectives.\n" + item,
                      "- **Imposed** — compatibility, performance budgets (each its own `NFR-<n>:` item\n"
                      "  that a criterion cites):\n" + item):
            with self.subTest(block=block):
                rep = run(self.with_nfr(block))
                self.assertFalse(rep.failed, rep.render())
        rep = run(self.with_nfr("- Non-functional: none.\n", ac=False))
        self.assertFalse(rep.failed, rep.render())

    def test_nfr_near_misses_pass(self):
        for text in (GOOD.replace(self.FR2, self.FR2 + "Non-functional requirements are covered in 2 later specs.\n"),
                     GOOD.replace("- Non-goals: deletes.", "- Non-goals: non-functional tuning of 3 knobs."),
                     GOOD.replace("MUST NOT upload unchanged notes.", "MUST NOT upload unchanged notes; "
                                  "non-functional: 3 retries.")):
            with self.subTest(text=text[:0]):
                rep = run(text)
                self.assertFalse(rep.failed, rep.render())
        # FR-<n> and NFR-<n> are different IDs: citing one does not reach the other
        self.assertFails(self.with_nfr("- FR-3: MAY log.\n- NFR-3: 10k notes in 30 s.\n", ac=False)
                         .replace("(FR-2)\n", "(FR-2, NFR-3)\n", 1), "traceability", "FR-3 reaches no")

    def test_cross_phase_marker_fails(self):
        self.assertFails(GOOD.replace("  - AC-2.1:", "  - [cross-phase] AC-2.1:"), "criteria", "cross-phase")

    def test_cross_phase_suffix_spellings_fail(self):
        for tail in (" [Cross Phase]", " `[cross_phase]`", " (**cross-phase**)", " — cross-phase:  later"):
            with self.subTest(tail=tail):
                self.assertFails(GOOD.replace("then no put is issued (FR-2)\n",
                                              f"then no put is issued (FR-2){tail}\n"), "criteria", "cross-phase")

    def test_bold_cross_phase_prefix_fails(self):
        self.assertFails(GOOD.replace("  - AC-2.1:", "  - **[cross-phase]** AC-2.1:"), "criteria", "cross-phase")

    def test_cross_phase_on_continuation_line_fails(self):
        self.assertFails(GOOD.replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2)\n"
                                      "    *Cross-phase: passes once Phase 3 lands.*\n"), "criteria", "cross-phase")

    def test_unknown_criterion_marker_fails(self):
        for tag in ("[deferred]", "[after Phase 3]", "[ ] [later]", "[constraint][xphase]", "[Constraint]"):
            with self.subTest(tag=tag):
                self.assertFails(GOOD.replace("  - AC-2.1:", f"  - {tag} AC-2.1:"), "criteria", "criterion markers")

    def test_known_criterion_markers_pass(self):
        gated = gate_phase_2(GOOD).replace("  - [gated: Q-1] AC-2.1:", "  - [gated:Q-1] [constraint] AC-2.1:")
        for text in (gated, GOOD.replace("  - AC-1.1:", "  - [ ] AC-1.1:").replace("  - AC-1.2:", "  - [x] AC-1.2:")):
            rep = run(text)
            self.assertFalse(kinds(rep, "criteria"), rep.render())

    def test_cross_phase_word_outside_criteria_passes(self):
        text = (GOOD.replace("Non-goals: deletes.", "Non-goals: cross-phase caching.")
                .replace("- Decision: S3\n", "- Decision: S3, a cross-phase choice\n")
                .replace("then no put is issued (FR-2)\n", "then no put is issued (FR-2), per "
                         "`tests/test_index.py::test_cross_phase_skip`\n"))
        rep = run(text)
        self.assertFalse(rep.failed, rep.render())

    def test_not_a_spec(self):
        with self.assertRaises(ValueError):
            run("# Notes\n\nnothing here\n")


class RoundFive(unittest.TestCase):
    """Round-5 HIGH findings: each test failed before its fix."""

    OUTLINE = "- Outline: sync local notes to S3."

    def assertFails(self, text, check, needle=""):
        rep = run(text)
        hits = [i for i in kinds(rep, check) if i[0] == "FAIL" and needle in i[3]]
        self.assertTrue(hits, f"expected FAIL {check} {needle!r}\n{rep.render()}")

    def with_line(self, extra):
        return GOOD.replace(self.OUTLINE, f"{self.OUTLINE}\n- {extra}")

    # PM-1: a range after 'blocks:' covers every phase in it
    def test_blocks_range_checks_each_phase(self):
        text = gate_phase_2(GOOD).replace("blocks: Phase 2", "blocks: Phases 0-2")
        self.assertFails(text, "waiver", "Q-1 blocks Phase 1")

    # PM-2: a phase number used twice, and a criterion id reused across phases
    def test_phase_number_twice_fails(self):
        text = (GOOD.replace("### Phase 2 — Diff", "### Phase 1 — Diff")
                .replace("  - AC-2.1:", "  - AC-1.3:").replace("| FR-2 | AC-2.1 |", "| FR-2 | AC-1.3 |")
                .replace("- Depends on: Phase 1\n", "- Depends on: none\n"))
        self.assertFails(text, "phase-shape", "Phase 1 defined twice")

    def test_criterion_id_reused_across_phases_fails(self):
        text = (GOOD.replace("### Phase 2 — Diff", "### Phase 1 — Diff")
                .replace("  - AC-2.1:", "  - AC-1.1:").replace("| FR-2 | AC-2.1 |", "| FR-2 | AC-1.1 |"))
        self.assertFails(text, "criteria", "AC-1.1 defined twice")

    # INV-1: consuming what only a later phase produces
    def test_consumes_from_a_later_phase_fails(self):
        text = (GOOD.replace("## 6. Decision Records",
                             "- Interfaces & contracts: `diff(old: Manifest, new: Manifest) -> list[str]`\n\n"
                             "## 6. Decision Records")
                .replace("  - Consumes: none\n", "  - Consumes: `diff`\n", 1))
        self.assertFails(text, "interfaces", "Phase 1 consumes `diff`, which only a later phase")

    def test_consumes_cited_existing_symbol_a_later_phase_reworks_passes(self):
        text = (GOOD.replace("## 6. Decision Records",
                             "- Interfaces & contracts: `diff(old: Manifest, new: Manifest) -> list[str]`\n\n"
                             "## 6. Decision Records")
                .replace("  - Consumes: none\n", "  - Consumes: `diff` from `src/sync/index.py:40`\n", 1))
        self.assertFalse(kinds(run(text), "interfaces"), run(text).render())

    def test_consumes_existing_code_still_passes(self):
        text = GOOD.replace("  - Consumes: none\n", "  - Consumes: `load_notes` from `src/store.py:12`\n", 1).replace(
            "| L-1 | Assumption | Notes live in `notes/` |", "| L-1 | Assumption | `load_notes` reads `notes/` |")
        self.assertFalse(kinds(run(text), "interfaces"), run(text).render())

    # INV-2: a second section, or items outside the right section, are not skipped
    def test_question_outside_open_questions_fails(self):
        text = GOOD.replace("## 11. Build Plan", "## 10b. Open Questions from the adversarial read\n"
                            "- Q-2: Which AWS region holds the bucket? — blocks: Phase 1\n\n## 11. Build Plan")
        self.assertFails(text, "open-questions", "Q-2")

    def test_question_item_in_another_section_fails(self):
        text = GOOD.replace("## 9. Testing & Validation",
                            "## 8. Risks\n- Q-2: Which AWS region? — blocks: Phase 1\n\n## 9. Testing & Validation")
        self.assertFails(text, "open-questions", "Q-2")

    def test_phase_outside_implementation_plan_fails(self):
        text = GOOD.replace("## 9. Testing & Validation", "## 8. Implementation Plan — part 2\n\n"
                            "### Phase 3 — Extra\n- Outcome: more.\n\n## 9. Testing & Validation")
        self.assertFails(text, "phase-shape", "Phase 3")

    def test_renamed_build_plan_with_start_here_fails(self):
        text = gate_phase_2(GOOD).replace("## 11. Build Plan", "## 11. Waves & routing").replace(
            PARTIAL_START, "`/baton-runner` over §7.")
        self.assertFails(text, "build-plan", "Build Plan")

    # INV-3 and the handover lead: secret shapes the scan missed
    def test_round_five_secret_shapes_fail(self):
        for extra in ("probe 2026-12-01: GET https://api.telegram.org/bot7123456789:" + "AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/getMe -> 200",
                      "`bot_token: 7123456789:" + "AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw`",
                      "`https://discord.com/api/webhooks/1187654321098765432/" + "kX9vQ2mZ7vL4pR8tY1wE3uI6oA5sD0fG`",
                      "\n```\n-----BEGIN PGP PRIVATE " + "KEY BLOCK-----\nlQOYBF...\n```",
                      "`PGPASSWORD=" + "hunter2abc99`", "`DBPASSWORD=" + "hunter2abc99`",
                      "`SECRETKEY=" + "hunter2abc99`", "`pgpassword: " + "Zq8vX1nM4kP7tR2w`",
                      "`slack_bot_token = \"" + "9f8e7d6c5b4a39281706f5e4d3c2b1aA\"`",
                      "`hf_token: hf_" + "AbCdEfGhIjKlMnOpQrStUvWxYz012345`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_round_five_near_misses_pass(self):
        for extra in ("`next_page_token: " + "CgAQ9f8e7d6c5bA1`", "`PGPASSWORD=$PGPASSWORD psql`",
                      "`passwordless: true`", "`pgpassword: [redacted]`", "`hashedPassword: \"$2b$12$abcdEFGH1234\"`"):
            with self.subTest(extra=extra):
                self.assertFalse([i for i in kinds(run(self.with_line(extra)), "secrets") if i[0] == "FAIL"],
                                 run(self.with_line(extra)).render())


class RoundSix(unittest.TestCase):
    """Round-6 HIGH findings, mostly near-forms of the round-5 fixes: each test failed before its fix."""

    OUTLINE = "- Outline: sync local notes to S3."
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    DIFF_IN_5 = ("- Interfaces & contracts: `diff(old: Manifest, new: Manifest) -> list[str]`\n\n"
                 "## 6. Decision Records")

    def assertFails(self, text, check, needle=""):
        rep = run(text)
        hits = [i for i in kinds(rep, check) if i[0] == "FAIL" and needle in i[3]]
        self.assertTrue(hits, f"expected FAIL {check} {needle!r}\n{rep.render()}")

    def with_line(self, extra):
        return GOOD.replace(self.OUTLINE, f"{self.OUTLINE}\n- {extra}")

    def consumes_1(self, consumes):
        """GOOD with `diff` named in §5 and Phase 1 consuming `consumes`."""
        return (GOOD.replace("## 6. Decision Records", self.DIFF_IN_5)
                .replace("| L-1 | Assumption | Notes live in `notes/` |", "| L-1 | Assumption | `load_notes` reads `notes/` |")
                .replace("  - Consumes: none\n", f"  - Consumes: {consumes}\n", 1))

    # the path:line escape covers only the name it is cited for
    def test_cite_covers_only_its_own_name(self):
        self.assertFails(self.consumes_1("`load_notes` from `src/store.py:12`, `diff` from `src/sync/index.py`"),
                         "interfaces", "Phase 1 consumes `diff`, which only a later phase")

    def test_cite_of_a_file_the_spec_creates_fails(self):
        self.assertFails(self.consumes_1("`diff` from `src/sync/client.py:1`"), "interfaces", "Create")

    def test_cite_on_a_wrapped_line_counts(self):
        rep = run(self.consumes_1("`diff`\n    from `src/sync/index.py:40`"))
        self.assertFalse(kinds(rep, "interfaces"), rep.render())

    # an earlier class does not stand in for a method only a later phase adds
    def test_earlier_class_does_not_cover_later_method(self):
        text = (self.three_phases(consumes="`SyncClient`")
                .replace("## 6. Decision Records", "- Interfaces & contracts: `SyncClient.delete(key: str) -> None`\n\n"
                         "## 6. Decision Records")
                .replace("`SyncClient.put(key: str, body: bytes) -> ETag`",
                         "`class SyncClient` with `put(key: str, body: bytes) -> ETag`")
                .replace("  - Produces: none\n", "  - Produces: `SyncClient.delete(key: str) -> None`\n")
                .replace("Consumes: `SyncClient.put`", "Consumes: `SyncClient.delete`", 1))
        self.assertFails(text, "interfaces", "Phase 2 consumes `SyncClient.delete`, which only a later phase")

    def test_later_member_does_not_make_the_class_later(self):
        text = (GOOD.replace("| L-1 | Assumption | Notes live in `notes/` |",
                             "| L-1 | Assumption | `NoteStore` reads `notes/` |")
                .replace("  - Consumes: none\n", "  - Consumes: `NoteStore` from `src/store.py`\n", 1)
                .replace("  - Produces: `diff(old: Manifest, new: Manifest) -> list[str]`",
                         "  - Produces: `NoteStore.mark_synced(key: str) -> None`"))
        rep = run(text)
        self.assertFalse(kinds(rep, "interfaces"), rep.render())

    # a Produces written `path::name` registers the name
    def test_produces_path_node_form_registers_name(self):
        text = self.consumes_1("`diff`").replace(
            "  - Produces: `diff(old: Manifest", "  - Produces: `src/sync/index.py::diff(old: Manifest")
        self.assertFails(text, "interfaces", "Phase 1 consumes `diff`, which only a later phase")

    # an open question outside Open Questions, in any list or table form
    def test_question_forms_outside_open_questions_fail(self):
        for item in ("- **Q-2:** Which AWS region? — blocks: Phase 1", "1. Q-2: Which AWS region? — blocks: Phase 1",
                     "- Q-2 — Which AWS region? blocks: Phase 1",
                     "| Q-2 | Which AWS region? | Phase 1 |"):
            with self.subTest(item=item):
                text = GOOD.replace("## 9. Testing & Validation", f"## 8. Risks\n{item}\n\n## 9. Testing & Validation")
                self.assertFails(text, "open-questions", "Q-2")

    # a 'blocks:' range in words covers every phase in it
    def test_blocks_range_in_words(self):
        for blocks in ("Phases 0 through 2", "Phases 0 to 2", "Phases 0—2", "Phases 0 thru 2"):
            with self.subTest(blocks=blocks):
                text = gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}")
                self.assertFails(text, "waiver", "Q-1 blocks Phase 1")

    def test_blocks_open_ended_fails(self):
        for blocks in ("Phase 2 onward", "Phase 2 and later", "Phase 2 onwards"):
            with self.subTest(blocks=blocks):
                text = gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}")
                self.assertFails(text, "waiver", "open-ended")

    # credential names glued or in camelCase
    def test_glued_and_camel_case_secret_names_fail(self):
        for extra in ("`clientSecret: \"aB3dE5fG7hJ9kL1mN3pQ\"`", "`accessToken: \"ya29x1a0AfB2Cd3Ef4Gh5Ij6\"`",
                      "`botToken = \"9f8e7d6c5b4a39281706f5e4d3c2b1aA\"`", "`{\"clientSecret\": \"GOCSPX-1a2B3c4D5e6F7g8H9i0J\"}`",
                      "`secretAccessKey: \"q9Zr2Lk7Vb3Xn8Tf1Hs6Pw4Jd0Gc5Ym\"`", "`CLIENTSECRET=Zq8vX1nM4kP7tR2w9`",
                      "`GITHUBTOKEN=Zq8vX1nM4kP7tR2w9`", "`webhookSecret: \"Zq8vX1nM4kP7tR2w9\"`",
                      "`https://discord.com/api/v10/webhooks/1187654321098765432/" + "kX9vQ2mZ7vL4pR8tY1wE3uI6oA5sD0fG`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_tokens_that_are_not_credentials_pass(self):
        for extra in ("`pageToken: \"CgAQ9f8e7d6c5bA1\"`", "`nextToken: CgAQ9f8e7d6c5bA1`",
                      "`{\"idempotency_token\": \"3f2a9c1e-7b4d-4e8a-9c2f-1a2b3c4d5e6f\"}`",
                      "`fencing_token: lock-0007-Epoch-0042`", "`client_token: req-2026-12-15-0001A`",
                      "`idempotencyToken: \"3f2a9c1e7b4dAe8a\"`", "`maxTokens: 4096`", "`secretName: sync-key`",
                      "`isSecret: true`"):
            with self.subTest(extra=extra):
                rep = run(self.with_line(extra))
                self.assertFalse([i for i in kinds(rep, "secrets") if i[0] == "FAIL"], rep.render())

    # smaller near-forms
    def test_phase_heading_at_other_levels_outside_plan_fails(self):
        for head in ("## Phase 3 — Export", "#### Phase 3 — Export"):
            with self.subTest(head=head):
                text = GOOD.replace("## 9. Testing & Validation",
                                    f"{head}\n- Outcome: more.\n\n## 9. Testing & Validation")
                self.assertFails(text, "phase-shape", "Phase 3")

    def test_start_here_heading_any_case(self):
        rep = run(GOOD.replace("### Start here", "### Start Here"))
        self.assertFalse(rep.failed, rep.render())


class RoundSeven(unittest.TestCase):
    """Round-7 HIGH findings: each test failed before its fix."""

    OUTLINE = RoundSix.OUTLINE
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    assertFails = RoundSix.assertFails
    with_line = RoundSix.with_line

    def no_fail(self, text, check=None):
        rep = run(text)
        hits = [i for i in rep.items if i[0] == "FAIL" and (check is None or i[1] == check)]
        self.assertFalse(hits, rep.render())

    # a credential name with a suffix after the credential word
    def test_suffixed_and_short_credential_names_fail(self):
        for extra in ("`DB_PASSWORD_PROD=Xy7pQ2mN9vR4kL`", "`OPENAI_API_KEY_2=Xy7pQ2mN9vR4kL8s`",
                      "`GITHUB_TOKEN_RO=Xy7pQ2mN9vR4kL8s`", "`STRIPE_SECRET_KEY_TEST=Xy7pQ2mN9vR4kL8s`",
                      "`password_prod: Xy7pQ2mN9vR4kL8s`", "`\"apiKeyProd\": \"Xy7pQ2mN9vR4kL8s\"`",
                      "`db_pwd: Xy7pQ2mN9vR4kL8s`", "`smtp_pass: Xy7pQ2mN9vR4kL8s`",
                      "`passphrase: Xy7pQ2mN9vR4kL8s`", "`signing_key: a8f7d6c5b4a3928170`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_settings_near_credential_names_pass(self):
        for extra in ("`PASSWORD_MIN_LENGTH=12`", "`TOKEN_TTL_SECONDS=3600`", "`sort_key: created_at`",
                      "`pass: true`", "`password_hash: bcrypt`"):
            with self.subTest(extra=extra):
                self.no_fail(self.with_line(extra), "secrets")

    # a page-token word only exempts a whole segment before 'token'
    def test_admin_token_is_a_credential(self):
        for extra in ("`adminToken: Xy7pQ2mN9vR4kL8s`", "`\"adminToken\": \"Xy7pQ2mN9vR4kL8s\"`",
                      "`superadminToken: Xy7pQ2mN9vR4kL8s`", "`cmsAdminToken=Xy7pQ2mN9vR4kL8s`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    # 'blocks:' ranges that repeat the word Phase, and open-ended words
    def test_blocks_range_repeating_phase(self):
        for blocks in ("Phase 0 to Phase 2", "Phase 0 – Phase 2", "Phases 0 through Phase 2"):
            with self.subTest(blocks=blocks):
                text = gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}")
                self.assertFails(text, "waiver", "Q-1 blocks Phase 1")

    def test_blocks_open_ended_words_fail(self):
        for blocks in ("Phase 2 and all later phases", "Phase 2 and every phase after it",
                       "Phase 2 and subsequent phases", "Phase 2+"):
            with self.subTest(blocks=blocks):
                text = gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}")
                self.assertFails(text, "waiver", "open-ended")

    def test_blocks_requirement_text_is_not_a_range(self):
        for blocks in ("Phase 2 (FR-1: C++ client)", "Phase 2 (Node 20+ only)"):
            with self.subTest(blocks=blocks):
                self.no_fail(gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}"))

    # a cited or other-class consume adds no edge by its method name alone
    def test_cited_or_other_class_consume_adds_no_edge(self):
        base = self.three_phases().replace("| L-1 | Assumption | Notes live in `notes/` |",
                                           "| L-1 | Assumption | `Store.put` writes `notes/` |")
        for consumes in ("`Store.put(key: str) -> None` from `src/store.py:12`", "`Store.put` from `src/store.py`"):
            with self.subTest(consumes=consumes):
                self.no_fail(base.replace("Consumes: `SyncClient.put`\n  - Produces: none",
                                          f"Consumes: {consumes}\n  - Produces: none"))

    # today's code a phase cites may not change under it in the same wave
    def test_cited_file_changed_in_the_same_wave_fails(self):
        text = (self.three_phases().replace("| L-1 | Assumption | Notes live in `notes/` |",
                                            "| L-1 | Assumption | `load_index` reads `notes/` |")
                .replace("Consumes: `SyncClient.put`\n  - Produces: none",
                         "Consumes: `load_index` from `src/sync/index.py:40`\n  - Produces: none"))
        self.assertFails(text, "build-plan", "src/sync/index.py")

    # a name kept only as a rejected alternative is not defined
    def test_rejected_alternative_does_not_define_a_name(self):
        text = (GOOD.replace("  - GCS — rejected because the team has no GCP account",
                             "  - one `S3Uploader` per note — rejected because it opens a connection per file")
                .replace("  - Consumes: `SyncClient.put`", "  - Consumes: `S3Uploader` from `src/sync/client.py`"))
        self.assertFails(text, "interfaces", "Phase 2 consumes `S3Uploader`, which no earlier")

    # a member written `def name(...) on Class`, and `::` paths
    def test_member_produced_on_a_class_registers(self):
        text = (self.three_phases(consumes="`SyncClient`")
                .replace("## 6. Decision Records", "- Interfaces & contracts: `SyncClient.delete(key: str) -> None`\n\n"
                         "## 6. Decision Records")
                .replace("`SyncClient.put(key: str, body: bytes) -> ETag`",
                         "`class SyncClient` with `put(key: str, body: bytes) -> ETag`")
                .replace("  - Produces: none\n", "  - Produces: `def delete(self, key: str) -> None` on SyncClient\n")
                .replace("Consumes: `SyncClient.put`", "Consumes: `SyncClient.delete`", 1))
        self.assertFails(text, "interfaces", "name it there as")

    def test_rust_paths_name_their_item(self):
        self.assertFails(GOOD.replace("  - Consumes: `SyncClient.put`",
                                      "  - Consumes: `crate::store::Nowhere::frob` from `src/store.rs`"),
                         "interfaces", "`Nowhere.frob`")
        self.no_fail(GOOD.replace("  - Consumes: `SyncClient.put`",
                                  "  - Consumes: `crate::sync::SyncClient::put` from `src/sync/client.rs`"), "interfaces")

    # question forms that are not list items
    def test_plain_question_lines_outside_open_questions_fail(self):
        for item in ("Q-3: Which bucket region? Blocks Phase 2.", "> Q-3: Which bucket region?",
                     "#### Q-3: Which bucket region?"):
            with self.subTest(item=item):
                text = GOOD.replace("## 9. Testing & Validation", f"## 8. Risks\n{item}\n\n## 9. Testing & Validation")
                self.assertFails(text, "open-questions", "Q-3")

    def test_base_commit_sha_label(self):
        self.no_fail(GOOD.replace("- **Base commit** — `1a2b3c4`", "- **Base commit SHA:** `1a2b3c4`"))


class RoundEight(unittest.TestCase):
    """Round-8 HIGH findings: each test failed before its fix."""

    OUTLINE = RoundSix.OUTLINE
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    assertFails = RoundSix.assertFails
    with_line = RoundSix.with_line
    no_fail = RoundSeven.no_fail

    def cite_3(self, consumes, runs_as="parallel, one worktree each"):
        """three_phases with Phase 3 consuming `consumes`; Phase 2 Modifies src/sync/index.py."""
        return (self.three_phases(waves=f"| 2 | 2, 3 | {runs_as} | both consume only wave 1 |\n")
                .replace("| L-1 | Assumption | Notes live in `notes/` |",
                         "| L-1 | Assumption | `load_index` reads `notes/` |")
                .replace("Consumes: `SyncClient.put`\n  - Produces: none", f"Consumes: {consumes}\n  - Produces: none"))

    # the template's `path:line` (`Symbol`) annotation is not a second consume
    def test_symbol_after_a_cite_is_not_a_consume(self):
        text = RoundSix.consumes_1(RoundSix, "`diff(old: Manifest, new: Manifest) -> list[str]` from "
                                   "`src/sync/index.py:52` (`Index`)")
        self.no_fail(text, "interfaces")

    # a credential after a prose label, in backticks, or in a labeled table row
    def test_labeled_credentials_fail(self):
        for extra in ("Staging DB password: `Xk29fLq83Zp1`", "API key: `3f9a1c7e2b8d4f60a5c9e1b7`",
                      "The prod DB password is `s3cr3tPassw0rd99`.", "Prod API key is Xk9mPq2vL8nR4tY7 (from the vault).",
                      "`DB_PASSWORD` → `s3cr3tPassw0rd99`", "OAuth client secret is `GOCSPX-1a2B3c4D5e6F7g8H9i0J`",
                      "Webhook: `whsec_5f3K9aQ2Lm8Zp1Xc7Vb4Nn6Rt0Yu`", "Vault: `hvs.CAESIJk2l8mN3pQ7rS1tU9vW4xY6zA0bC5dE`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")
        for row in ("| Prod DB password | `s3cr3tPassw0rd99` |", "| **DB password** | s3cr3tPassw0rd99 |"):
            with self.subTest(row=row):
                self.assertFails(GOOD.replace("## 6. Decision Records", f"| Setting | Value |\n|---|---|\n{row}\n\n"
                                              "## 6. Decision Records"), "secrets")

    def test_labels_with_plain_values_pass(self):
        for extra in ("API key: `OPENAI_API_KEY`", "The password is required.", "Token: `pageToken` from the list call",
                      "The token is valid for 1 hour.", "`SECRET_KEY` → `settings.py`", "`TOKEN_ENDPOINT=https://auth.example.com/token`",
                      "`PASSWORD_POLICY=strict`"):
            with self.subTest(extra=extra):
                self.no_fail(self.with_line(extra), "secrets")

    # any suffix after the credential word, but not a setting's
    def test_open_suffixes_fail(self):
        for extra in ("`DB_PASSWORD_EU=Xk29fLq83Zp1`", "`AUTH_TOKEN_EU=Xk29fLq83Zp1`", "`SECRET_KEY_BASE=8f3a9c2e7b1d4f60a5c9`",
                      "`ENCRYPTION_KEY_B64=Xk29fLq83Zp1Ab=`", "`dbPasswordEu: Xk29fLq83Zp1`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    # 'blocks:' lists phases and nothing else before its parentheses
    def test_blocks_with_extra_words_fails(self):
        for blocks in ("Phase 2 and the rest", "Phase 2 and the phases that follow", "Phase 2 and on",
                       "Phase 2, and the export phase"):
            with self.subTest(blocks=blocks):
                self.assertFails(gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}"),
                                 "waiver", "open-ended")

    def test_blocks_plain_forms_pass(self):
        for blocks in ("Phase 2", "**Phase 2**", "Phase 2.", "Phase 2 (FR-1: uploads)"):
            with self.subTest(blocks=blocks):
                self.no_fail(gate_phase_2(GOOD).replace("blocks: Phase 2", f"blocks: {blocks}"))

    # every wave of two or more phases runs them at once
    def test_cite_check_covers_any_wave_wording(self):
        for runs_as in ("separate sessions via `remote-session-orchestration`", "two sessions at once"):
            with self.subTest(runs_as=runs_as):
                self.assertFails(self.cite_3("`load_index` from `src/sync/index.py:40`", runs_as),
                                 "build-plan", "src/sync/index.py")

    def test_import_path_changed_in_the_same_wave_fails(self):
        self.assertFails(self.cite_3("`load_index` from `src/sync/index.py`"), "build-plan", "src/sync/index.py")

    # a cite into a file the spec deletes first
    def test_cite_into_a_deleted_file_fails(self):
        text = self.cite_3("`load_index` from `src/sync/index.py:40`",
                           ).replace("  - Modify: `src/sync/index.py:40-95` — diffing", "  - Delete: `src/sync/index.py`")
        text = text.replace("| `src/sync/index.py:40-95` | Modify |", "| `src/sync/index.py` | Delete |")
        self.assertFails(text, "interfaces", "Deletes")

    # smaller forms
    def test_decision_rejected_since_passes(self):
        self.no_fail(GOOD.replace("GCS — rejected because", "GCS — rejected since"), "decisions")

    def test_rejected_at_runtime_still_defines(self):
        text = (GOOD.replace("| L-1 | Assumption | Notes live in `notes/` |",
                             "| L-1 | Assumption | `Store.put` returns 409 when a write is rejected as stale |")
                .replace("  - Consumes: none\n", "  - Consumes: `Store.put` from `src/store.py:12`\n", 1))
        self.no_fail(text, "interfaces")

    def test_more_question_forms_outside_open_questions_fail(self):
        for item in ("Q-3. Which bucket region?", "Q-3) Which bucket region?", "- (Q-3) Which bucket region?"):
            with self.subTest(item=item):
                text = GOOD.replace("## 9. Testing & Validation", f"## 8. Risks\n{item}\n\n## 9. Testing & Validation")
                self.assertFails(text, "open-questions", "Q-3")

    def test_rust_module_paths_and_go_receivers(self):
        rust = (GOOD.replace("`SyncClient.put(key: str, body: bytes) -> ETag`", "`pub struct SyncClient` with `put`")
                .replace("  - Consumes: `SyncClient.put`", "  - Consumes: `crate::sync::SyncClient` from `src/sync/client.rs`"))
        self.no_fail(rust, "interfaces")
        go = (GOOD.replace("`SyncClient.put(key: str, body: bytes) -> ETag`", "`func (c *SyncClient) Put(key string) error`")
              .replace("  - Consumes: `SyncClient.put`", "  - Consumes: `SyncClient.Put` from `sync/client.go`"))
        self.no_fail(go, "interfaces")


class RoundNine(unittest.TestCase):
    """Round-9 HIGH findings: each test failed before its fix."""

    OUTLINE = RoundSix.OUTLINE
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    assertFails = RoundSix.assertFails
    with_line = RoundSix.with_line
    no_fail = RoundSeven.no_fail
    cite_3 = RoundEight.cite_3

    def diff_types(self, consumes):
        """Phase 2 Creates `src/sync/diff.py` and returns `DiffResult`; Phase 3, in the same wave, consumes `consumes`."""
        return (self.three_phases()
                .replace("  - Produces: `Index.put(note: Note) -> None`",
                         "  - Produces: `diff(old: Manifest, new: Manifest) -> DiffResult` in `src/sync/diff.py`")
                .replace("  - Modify: `src/sync/index.py:40-95` — diffing",
                         "  - Modify: `src/sync/index.py:40-95` — diffing\n  - Create: `src/sync/diff.py` — diff types")
                .replace("| `src/sync/export.py` | Create | export |\n",
                         "| `src/sync/export.py` | Create | export |\n| `src/sync/diff.py` | Create | diff types |\n")
                .replace("Consumes: `SyncClient.put`\n  - Produces: none", f"Consumes: {consumes}\n  - Produces: none"))

    # a type that only a Produces signature returns still links the phases
    def test_returned_type_links_phases(self):
        for consumes in ("`DiffResult` from `src/sync/diff.py`", "`DiffResult`", "`from src.sync.diff import DiffResult`"):
            with self.subTest(consumes=consumes):
                self.assertFails(self.diff_types(consumes), "build-plan", "builds on Phase 2")

    # `path:line` (`Symbol`) cites today's code for that symbol, never for the span before it
    def test_annotated_cite_does_not_cover_the_name_before_it(self):
        text = (self.three_phases(waves="| 2 | 2 | one session | consumes 1 |\n| 3 | 3 | one session | export |\n")
                .replace("  - Produces: none\n", "  - Produces: `Exporter.run() -> None`\n")
                .replace("| L-1 | Assumption | Notes live in `notes/` |",
                         "| L-1 | Assumption | `Exporter.run` exports `notes/`; `NoteStore` reads them |")
                .replace("  - Consumes: `SyncClient.put`\n  - Produces: `Index.put",
                         "  - Consumes: `SyncClient.put`, `Exporter.run`, `src/store.py:12` (`NoteStore`)\n"
                         "  - Produces: `Index.put"))
        self.assertFails(text, "interfaces", "Phase 2 consumes `Exporter.run`, which only a later phase")

    # a credential name keeps its strict check whatever the quoting; a path-shaped value is no exemption
    def test_slashed_secrets_fail(self):
        for extra in ("AWS_SECRET_ACCESS_KEY: `wJalrXUtnFEMI/K7MDENG/bPxRfiCY3XAMPLEK2Y`",
                      "JWT_SECRET: `q8XkTz7PmWvRn3LsYb/HcJdFgA+9tQ2pVw==`",
                      "The AWS secret access key is `wJalrXUtnFEMI/K7MDENG/bPxRfiCY3XAMPLEK2Y`."):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")
        self.assertFails(GOOD.replace("## 6. Decision Records", "| Setting | Value |\n|---|---|\n"
                                      "| JWT signing secret | `q8XkTz7PmWvRn3LsYb/HcJdFgA+9tQ2pVw==` |\n\n"
                                      "## 6. Decision Records"), "secrets")

    # a dash, or a few words, between the credential word and its value
    def test_dash_and_worded_labels_fail(self):
        for extra in ("`STRIPE_SECRET_KEY` — `q8XkTz7PmWvRn3LsYb`", "**Staging API key** — `q8XkTz7PmWvRn3LsYb`",
                      "Password (prod): `q8XkTz7PmWvRn3LsYb`", "API key for staging: `q8XkTz7PmWvRn3LsYb`",
                      "tls.key: LS0tLS1CRUdJTiBQUklWQVRFIEtFWS0tLS0t"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    def test_setting_values_pass(self):
        for extra in ("Secret name: `prod-db-2026-v3`", "Token issuer — `auth-svc-2026-v2`",
                      "API key for staging: `OPENAI_API_KEY`", "`JWT_TOKEN_ISSUER=auth-svc-2026-v2`",
                      "`TOKEN_AUDIENCE: billing-api-2026-v1`", "`SECRET_LABEL=prod-db-2026-v3`",
                      "Password (prod): kept at `vault:kv/prod/db`", "The secret lives at `secret/data/prod2/db3`."):
            with self.subTest(extra=extra):
                self.no_fail(self.with_line(extra), "secrets")

    # an import or node form of a file the other phase changes in the same wave
    def test_same_wave_import_forms_fail(self):
        for consumes in ("`from src.sync.index import load_index`", "`src/sync/index.py::load_index`"):
            with self.subTest(consumes=consumes):
                self.assertFails(self.cite_3(consumes), "build-plan", "same wave")


class RoundTen(unittest.TestCase):
    """Round-10 HIGH findings, most in the round-9 fixes: each test failed before its fix."""

    OUTLINE = RoundSix.OUTLINE
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    assertFails = RoundSix.assertFails
    with_line = RoundSix.with_line
    no_fail = RoundSeven.no_fail
    consumes_1 = RoundSix.consumes_1
    DIFF_IN_5 = RoundSix.DIFF_IN_5

    # a cite on its own sub-bullet is not the bullet above it
    def test_cite_on_its_own_bullet_stands_alone(self):
        text = self.three_phases().replace(
            "Consumes: `SyncClient.put`\n  - Produces: none",
            "Consumes:\n    - `Index.put`\n    - `src/sync/index.py:40` (`Index`)\n  - Produces: none")
        self.assertFails(text, "build-plan", "builds on Phase 2")

    # returning an existing type does not produce it
    def test_returned_existing_type_is_not_produced(self):
        text = self.consumes_1("`Manifest` from `src/sync/manifest.py`").replace(
            "  - Produces: `diff(old: Manifest, new: Manifest) -> list[str]`",
            "  - Produces: `diff(old: Manifest, new: Manifest) -> Manifest`")
        self.no_fail(text, "interfaces")

    # importing from a file only a later phase Creates
    def test_import_of_a_file_a_later_phase_creates_fails(self):
        text = (self.three_phases(waves="| 2 | 2 | one session | consumes 1 |\n| 3 | 3 | one session | export |\n")
                .replace("| L-1 | Assumption | Notes live in `notes/` |", "| L-1 | Assumption | `Exporter` exports `notes/` |")
                .replace("  - Consumes: `SyncClient.put`\n  - Produces: `Index.put",
                         "  - Consumes: `SyncClient.put`, `Exporter` from `src/sync/export.py`\n  - Produces: `Index.put"))
        self.assertFails(text, "interfaces", "Phase 3")

    # a credential with a colon or slash in it, or a qualifier before its separator
    def test_colon_and_qualified_secrets_fail(self):
        for extra in ("Staging DB password: `svc_sync:9f8e7d6c5b4a3928`",
                      "MAILGUN_API_KEY: `api:key-3ax6xnjp29jd6fds4gc373sgvjxteol0`",
                      "Prod DB password: `ops/7h2k9x4m1q8z`", "`DB_PASSWORD` (prod): `Tr0ub4dor3xK9pQ7`",
                      "**DB_PASSWORD** (prod): `Tr0ub4dor3xK9pQ7`", "DB_PASSWORD for prod: `Tr0ub4dor3xK9pQ7`",
                      "STRIPE_SECRET_KEY (live): `Tr0ub4dor3xK9pQ7`"):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    # an exact value in words is a setting, not a credential
    def test_worded_values_pass(self):
        for extra in ("Token budget — `max 4096 output, 200000 context`", "Password hashing — `argon2id m=65536 t=3 p=4`",
                      "**Password storage:** `argon2id, m=65536, t=3, p=4`", "Credentials cache — `30 min, max 1000 entries`",
                      "The secret lives at `secret/data/prod2/db3`.", "`TOKEN_ENDPOINT=https://auth.example.com/token`"):
            with self.subTest(extra=extra):
                self.no_fail(self.with_line(extra), "secrets")


class RoundEleven(unittest.TestCase):
    """The two round-10 regressions round 11 found: each test failed before its fix."""

    OUTLINE = RoundSix.OUTLINE
    PHASE_3 = Breaks.PHASE_3
    three_phases = Breaks.three_phases
    assertFails = RoundSix.assertFails
    with_line = RoundSix.with_line
    diff_types = RoundNine.diff_types

    # a value with a space in it is still a credential when a part of it looks like one
    def test_spaced_secrets_fail(self):
        for extra in ("Staging password: `Xk9pL2mQ7vR4 tW8zQ3nB5yH1`", "DB_PASSWORD → `Xk9mP2vQ7aZ3 (rotated)`",
                      "password: `deploy Xk9mP2vQ7aZ3Lm`", "`SECRET_KEY_BASE=\"Xk9mP2vQ7aZ3Lm 8f3k2l9d8s7a\"`",
                      "The prod DB password is `Tr0ub4dor3xK9 pQ7`."):
            with self.subTest(extra=extra):
                self.assertFails(self.with_line(extra), "secrets")

    # a new type the design section names still belongs to the phase that returns it
    def test_returned_type_named_in_design_still_links(self):
        text = self.diff_types("`DiffResult`").replace(
            "## 5. Architecture & Design\n", "## 5. Architecture & Design\n\n- `DiffResult` lists the notes to upload.\n", 1)
        self.assertFails(text, "build-plan", "builds on Phase 2")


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
