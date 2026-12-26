---
name: baton-runner
description: Builds an ordered list of specs, PRDs or issues phase by phase in this session, with tests, dw-review, finding-fixer and a draft PR for each phase. Use to drive multi-phase builds. User-invoked.
---

# baton-runner

## `-h` / `--help`

If the argument text (trimmed, case-insensitive) is exactly `-h`, `--help`, or
`help`, output only the block below and stop — do not run any other step in this
skill.

> **⚠️ Commits, pushes, opens draft PRs, and spawns many subagents** — each phase
> becomes a stacked draft PR, and a full run can use up to 75 units (subagents plus
> review and fix workflows). This is a long, resource-heavy run, not a quick
> one-shot. It merges nothing.

Builds an ordered list of specs, PRDs or issues one phase at a time, in a fresh
worktree. For each phase a subagent writes the tests and code, and another runs
the fast gate and checks the acceptance criteria. This session then runs
`dw-review`, `finding-fixer` and the full gate, and a last subagent writes the
review record. It asks for your signoff before the first phase, pauses when it
needs you, and resumes from `STATE.md`. Not for a single quick edit.

| Option | Values | Default | Effect |
|---|---|---|---|
| `<phase list>` | ordered specs/PRDs/issues (required) | — | The phases to build, in order. A spec path can be narrowed, e.g. `(phases 1, 2 from §7)`. |
| Run model | model name | `opus` | Used for every subagent and every agent in the review and fix workflows. |
| Work-unit agent | subagent name/type | `general-purpose` | Writes the code. Must support file edits, Bash and the `Skill` tool. Can differ per phase. |
| Global unit budget | integer | `75` | Units used across the run before it pauses to ask you. |
| Per-phase thrash alarm | integer | `20` | Units used in one phase before it pauses. |

There are no flags for these: say what you want when you start the run or at
signoff. The choices are kept in `STATE.md`.

Needs `scripts/gate.sh` on `origin/main`, and the skills `baton-pass`,
`addyosmani-test-driven-development`, `dw-review` and `finding-fixer`.

## What this is

Builds a list of phases one at a time. Subagents write and check the code; **the
steps a subagent cannot run — the `dw-review` fan-out, the `finding-fixer` pass
and the full gate — run in the manager session.**

You (the session running this skill) are the **manager**: a thin, restartable
scheduler. You never write product code, and you never open diffs, batons, or
gate logs. You spawn **units** (subagents), thread file *paths* between them,
commit, open a draft PR per phase, enforce budgets, log, and pause. All state
lives on disk (`baton-runner/<run-id>/`) so a fresh manager session resumes from
`STATE.md` indistinguishably.

> Correctness over speed — say that in every unit prompt; a session cannot set
> its own or a subagent's reasoning effort. Detail lives in
> [REFERENCE.md](REFERENCE.md); this file is the control flow.

## Why the manager runs these steps

Both of these held for the `maker-lab-3-5` run (VistaMarkets/vbe#615, #618, #619),
called **the reference run** below:

- **`Workflow` is blocked inside subagents** by the user-scope
  `nested-fanout-guard` hook, so a unit can run neither `dw-review`
  nor `finding-fixer` — both are Workflow skills.
- **The phase-closing gate outlasts a subagent.** `GATE_PROFILE=full
  scripts/gate.sh` runs 10–20 minutes; a subagent's foreground Bash caps at
  600 s, and its backgrounded task is killed the moment the unit returns
  (observed: `[killed]`, no verdict).

## Golden rules

1. **Model is a run parameter**, not a constant. Default `opus`; the user may
   override per run (this shape was proven on `fable`). Record it as `model:` in
   `STATE.md` and use the same value for every `Agent` spawn *and* every
   `agent()` call in both Workflows. Never mix models within a run.
2. **Manager stays lean, with three named exceptions.** Read only each unit's
   short return block (`STATUS`/`VERDICT`/`BATON`/`NOTES`); move *paths*, never
   contents. The three steps the manager now owns are the exceptions:
   - the `dw-review` Workflow's **structured result** — persist the whole JSON
     to `baton-runner/<run-id>/review-phase-<N>-dw.json` and read only the
     extractor's summary (verdict, per-lens counts, confirmed findings as
     `F<n> [SEVERITY] BEFORE-MERGE title (location)`, refuted titles, wrong
     claims, pending questions, the residual-risk count and the grouping hint);
   - the `finding-fixer` Workflow's **per-finding verdict lines**
     (`F<n>=<verdict>`), the script's `INCOMPLETE:`, `Discarded edits from`,
     `BLOCKED:`, `UNREPORTED:` and `ATTACK:` log lines, and the writer's
     `applied` / `skipped` ids — never the
     adjudicators' evidence or their proposed edits, which stay in the JSON;
   - the **`GATE:` verdict line and exit code** of a gate you ran — never the gate
     logs, which stay on disk for the closing unit.

   Nothing else — in particular the manager never reads a finding's body. Both
   Workflows are handed *pointers* into the persisted JSON and their own agents
   read it. The `NOTES` line is also manager input, not file contents, so
   comparing NOTES across returns is allowed (see "No progress").
3. **Manager does all git/remote; units never do.**
4. **Verification is delegated** — "done" is the unit's `STATUS`, the closing
   unit's `VERDICT`, and the three objective signals in rule 2. Never your own
   reading of the code.
5. **Context crosses agents only through files** — batons, phase-exit digests,
   the persisted review JSON.
6. **Stop, don't guess** — user input needed, budget ceiling, or fatal error →
   PAUSE (write STATE, show the user, stop).

## Roles

| Term | Meaning |
|---|---|
| **work-unit** | Implements a phase's acceptance criteria via `addyosmani-test-driven-development`, recording the actual RED output as evidence. |
| **review-unit** | Independent of the implementer. Runs `GATE_PROFILE=fast scripts/gate.sh` in the **foreground** and verifies each criterion + the RED evidence against the diff. Runs **no** fan-out review and **no** `Workflow`. Emits `VERDICT: GATE-OK \| ISSUES`. |
| **dw-review** | The manager's own `Workflow` run of `dw-review` — three lanes picked from the diff plus a skeptic. A repo-tuned `<repo>-dw-review` variant wins when the worktree has one. Counts as one unit. |
| **finding-fixer** | The manager's own `Workflow` run of `finding-fixer` — read-only adjudicators rule each CONFIRMED finding against the sources that decide it, then one writer applies only what survives. One round, no re-review. Counts as one unit. |
| **fix-unit** | A subagent, used **only** for fast-gate and full-gate failures — never for review findings, which go through `finding-fixer`, or for an unmet criterion, which goes to a work-unit continuation. |
| **closing-unit** | Told the full gate's result and that it must not re-run it. Re-verifies each criterion after the fixes, writes the durable review record from the two persisted JSONs, writes the phase-exit digest. Emits `VERDICT: CLEAN \| ISSUES`. |
| **baton / digest** | `baton-pass` file carrying unit state (updated incrementally) / terse map of public surface + conventions threaded to later phases. |

## Pre-flight — before work unit 1

- [ ] **`scripts/gate.sh` present on `origin/main`.** Absent → stop and tell the
      user to merge the PR that introduces it first. This skill's
      `scripts/gate.sh` is a starting point for a Python repo that uses `uv`.
- [ ] **Good gate results** — read the repo's `scripts/gate.sh` and record in
      `STATE.md` what a passing run gives under each profile: `fast_ok` and
      `full_ok`, each an exit code plus a `GATE:` line. A script that ignores
      `GATE_PROFILE` gives the same result for both. Record `gate_slow: yes` if
      the fast gate takes longer than 600 s (REFERENCE → "The gates").
- [ ] **Fresh single worktree, run folders ignored.** Add `/baton-runner/` and
      `/baton-pass/` to the clone's `info/exclude` if the repo doesn't ignore them
      (REFERENCE → "Worktree & branches"). Then confirm `baton-pass`,
      `addyosmani-test-driven-development`, `dw-review` and
      `finding-fixer` resolve there.
      Do not substitute the user-scope `tdd` skill. In VBE, do not substitute the project's
      `kotlin-testing` skill — it teaches Kotest/MockK and this repo tests with
      `kotlin.test` (`@Test`, `assertEquals`, backtick names).
- [ ] **Run id matches `^[a-z0-9][a-z0-9-]*$`.** It is interpolated into shell
      commands the manager runs; a space or quote in it reaches command position.
- [ ] **Gradle wrapper (Gradle repos only).** Create `<scratch>/gw.sh` with the **Write tool, never
      Bash** — any Bash command whose *text* contains `./gradlew` is intercepted
      by the context-mode hook and never runs, including the heredoc that would
      write the wrapper. Pass its absolute path in every unit prompt
      (REFERENCE → "Repo gotchas block").
- [ ] **Docker up (only if the full gate needs it, as in VBE)** — `docker info` green before unit 1.
      Docker Desktop stopped → launch it as a **backgrounded** Bash call (the
      interop launcher blocks) and poll `docker info`.
- [ ] **Parse + right-size** the phase list (≤ ~5 acceptance criteria / ~10 files
      each; split larger into ordered sub-units).
- [ ] **Spec readiness** per phase → `READY` / `THIN` / `BLOCKED` (draft proposed
      criteria for `THIN`; never invent silently).
- [ ] **Work-unit agent (optional)** — default `general-purpose`; any nominee
      must hold file edits + Bash + the `Skill` tool. Review, fix and closing
      units stay `general-purpose`.
- [ ] **House rules** — draft the `houseRules` block `finding-fixer` requires
      (the repo `AGENTS.md`, its ADRs, the numeric and safety invariants) once
      for the whole run, and save it to `baton-runner/<run-id>/house-rules.md`.
      The Workflow refuses to start without it, and it is the only thing
      stopping a writer from "improving" a deliberate constraint.
- [ ] **Model** — confirm the run model; record it in `STATE.md`.
- [ ] **Open questions + signoff** — surface ambiguities, proposed criteria, the
      agent and the model. **Do not spawn work unit 1 until the user signs off.**
- [ ] **Init** `baton-runner/<run-id>/` (`STATE.md` + `log.md` with budgets).
      TodoWrite: one todo per phase.

## Per-phase loop

For each phase in order, on branch `feat/<run-id>/phase-N`, with fresh context
(this phase's spec + the accumulated phase-exit digests only). Steps the
**manager** performs are marked M.

1. **WORK unit.** `INCOMPLETE` → spawn a continuation seeded only with its baton
   path, until `COMPLETE`. `NEEDS_USER`/`FATAL` → PAUSE.
2. **M — commit.** Run both from the worktree root. The tree was clean before the
   unit ran, so everything the first prints is that unit's work:

   ```bash
   git status --porcelain -uall -- . ':!baton-runner' ':!baton-pass'
   git status --porcelain -unormal --ignored -- . ':!baton-runner' ':!baton-pass' | grep '^!!'
   ```

   `git add` each path the first prints, by name. A path that can't be part of the
   work (build output, a secret) → PAUSE. The second lists what the repo ignores,
   often as whole folders.
   Caches, dependencies and build output are expected there. A source, test or
   config file is not: the unit wrote it and the PR would lose it, so add it with
   `git add -f`, and add any ignored file the unit's NOTES name. Add files by name,
   never a folder: list a folder's files first if you can't tell what is in it.
   Not sure, or it may hold a secret → PAUSE. After the commit the
   first command must print nothing. **Commit this way after every unit and after `finding-fixer`:** the
   gate runs on the working tree, so a file you miss still passes the gate and
   then isn't in the PR. Run-state
   files need `git add -f` (REFERENCE → "Audit trail"). One commit per unit:
   `feat(phase-N): <what>` for work, `fix(phase-N): <what>` for a fix unit or
   `finding-fixer`. Transient red is fine.
3. **REVIEW unit (fast gate + criteria).** Foreground
   `GATE_PROFILE=fast scripts/gate.sh baton-runner/<run-id>/gate-phase-<N>-iter-<k>/`.
   A result that matches `fast_ok` is green; in VBE that is exit 2 /
   `GATE: PARTIAL profile=fast`, never exit 0. With `gate_slow: yes`, run this
   gate yourself first and hand the unit its result (REFERENCE → "The gates").
   On `VERDICT: ISSUES` the NOTES say which kind, and the kind picks the unit:
   - `issues=gate` → fix unit scoped to the gate failures;
   - `issues=criteria` → work-unit continuation seeded with the review baton.

   Then commit and re-spawn the review unit. The per-phase thrash alarm bounds
   that loop; it did not fire on the reference run.
4. **M — check the tree.** `dw-review` reviews **committed work
   only**, so step 2's first command must print nothing before step 5. It leaves
   out the run folders on purpose: `log.md` changes with every action. Never commit
   gate logs or batons, and never delete them.
5. **M — run `dw-review` yourself** via the `Workflow` tool. Three lanes
   chosen from the diff + the skeptic; `model` = the run
   model and `effort: 'high'` on **every** `agent()` call. Diff three-dot
   against **the phase base branch**, which is stacked: phase 2 diffs against
   phase 1, not `origin/main`. Persist the whole result to
   `baton-runner/<run-id>/review-phase-<N>-dw.json` and print only the
   extractor's summary — the extractor stamps `F1..Fn` on the confirmed
   findings, and those ids are how step 6 addresses them. Template + extractor:
   REFERENCE → "The dw-review Workflow".
   Skeptic verdict `BLOCK` → PAUSE. Pending questions don't pause the phase:
   list each one in the draft PR body for the user.
   `confirmed: 0` → nothing to fix, so skip steps 6 and 7. That includes
   `NO-FINDINGS`, but only once the scope check in REFERENCE → "Persisting and
   reading the result" passes.
6. **M — run `finding-fixer` yourself** via the `Workflow` tool, over **every**
   CONFIRMED finding. Group the `F<n>` ids by the path prefix in their
   `location` (2–4 groups); each group's `findings` is a *pointer* — the ids
   plus the path to the persisted review JSON — so the adjudicators read the
   bodies and you never do. `verify` is the fast gate, or a shorter command
   with `gate_slow: yes`. `houseRules` is the
   pre-flight block **plus any judgement call you have already decided** (the
   reference run chose allowlist over denylist for an environment fix), stated
   as decided so no adjudicator re-opens it. Persist the result to
   `baton-runner/<run-id>/fixer-phase-<N>.json`. Skip `finding-fixer`'s own
   Step 4: reading the diff is not yours — step 8's full gate and step 9's
   closing unit are that check. Args + grouping: REFERENCE → "The finding-fixer
   Workflow".
   Every **before-merge** finding must end **closed**: ruled `refuted` or
   `already-handled`, or ruled `fix-here` and in the writer's `applied` list with
   no `BLOCKED:`, `UNREPORTED:` or `ATTACK:` line naming it. Any that isn't →
   PAUSE. For other findings, log those lines and carry on; the closing unit
   records them as open.
7. **M — commit the fix**, as in step 2.
8. **M — run the full gate** as your own `run_in_background: true` Bash with
   `timeout: 3600000`, and read **only** the `GATE:` line and the exit code
   (REFERENCE → "Full gate"). A result that isn't `full_ok` → fix unit →
   commit → re-run the gate, bounded by the thrash alarm. **No `exit=` line means
   the gate was killed, not that it failed:** re-run it, with no fix unit.
9. **CLOSING unit.** Told the gate's result at this HEAD and that it must
   **not** re-run it. Re-verifies each criterion after the fixes, **writes** the
   durable review record `docs/reviews/YYYY-MM-DD-dw-review-<slug>.md` from the
   review JSON + the fixer JSON (if step 6 ran) — the exact sha named, every confirmed finding
   dispositioned — then writes `baton-runner/<run-id>/digest-phase-<N>.md`
   (≤40 lines) and a closing baton. `VERDICT: ISSUES` → PAUSE. Its NOTES carries
   `dispositions=<n>`; that number ≠ the extractor's `confirmed:` count → PAUSE,
   since the unit's own completeness clause is the author checking itself.
10. **M — close the phase.** Commit the closing artifacts, push, open the draft
    PR stacked on the previous phase branch, then fold the `STATE.md`/`log.md`
    updates into a final commit and push. Progress line, update `STATE.md`, cut
    `feat/<run-id>/phase-(N+1)` from this tip, advance.

Clean-path budget: **3 Agent spawns + 2 Workflows per phase** (5 units) — work,
review, closing, plus the two Workflow steps. A work continuation, a fix unit or
a repeated review unit adds one each. The reference run spent 16 units on 3
phases against a 75 ceiling, on the older shape that fixed findings in a unit.

When all phases are `CLEAN` or waived by the user, and PR'd: set `STATE = DONE` and summarize (draft PRs,
stacked-merge order, any waivers).

### CLEAN

`CLEAN` iff **both**:

- the **full** gate's result matches `full_ok` at the phase HEAD, and
- the review verdict is `APPROVE` or `MERGE-WITH-FIXES`, or a `BLOCK` the user has
  already guided or waived, **and every before-merge item is closed** as step 6
  defines it; or the verdict is `NO-FINDINGS` and its scope check passed. The evidence check is the
  closing unit's record, which quotes each adjudicator verbatim; the manager
  never reads it.

A new `BLOCK`, a before-merge item that isn't closed, or a closing
`VERDICT: ISSUES` → PAUSE. Never waive on your own; waiving is the user's call at the pause
(REFERENCE → "Failure handling"). An adjudicator overturning a finding —
before-merge or not — is the workflow working: log it, carry on, and the
closing unit records it in the review record.

### Review policy: one round

Put every CONFIRMED finding through a single `finding-fixer` run and do **not**
re-review.
Rounds do not converge — measured across 10 real loop runs, ~0% of findings
carry from one round to the next while 22–56% of the *files* overlap, so an
extra round buys fresh noise rather than closure. A user who wants another
review can run `dw-review` on the draft PR.

### Detecting "no progress" without reading the baton

Every unit embeds a numeric progress token in `NOTES` (e.g. `progress=criteria
2/5; files 4`). Compare only that token, not the prose around it, across
consecutive `INCOMPLETE` returns from the same phase:

- unchanged across 3 consecutive `INCOMPLETE` returns → fatal, PAUSE with a
  failure baton;
- changed → spawn a continuation from the latest baton path.

## Spawning, budgets, pause

- **Spawn:** `subagent_type: general-purpose` (work units may use the phase's
  nominated agent), `model:` = the run model, `run_in_background: false`. Build
  prompts from the REFERENCE templates — always the spec/baton path, the
  worktree path, the **repo gotchas block**, the containment and return
  contracts, "correctness over speed", "return synchronously — never background
  a task, it is killed when you return", and the bail budget (≈50 tool calls /
  ≈10 files). Record the returned baton path in STATE first.
- **Budgets:** a progress line after every unit; global ceiling **75** units
  (pause → reauthorize); per-phase thrash alarm **20**. Each Workflow run counts
  as one unit. Tunable in STATE.
- **Containment:** units write only inside the worktree, never mutate
  git/remote, and declare rather than silently add dependencies. Out of bounds →
  PAUSE.
- **Pause/resume:** on any pause write `STATE = PAUSED` with the exact resume
  point and stop; re-invoking the skill reads `STATE.md` and continues. Never
  restart completed phases.
- **No `SendMessage` fallback.** If a unit returns early and cannot be
  continued, spawn a fresh unit seeded from its baton — do not assume the
  stopped agent is reachable.

## References

[REFERENCE.md](REFERENCE.md) — spec readiness, state schema, prompt templates, the repo gotchas
block, the dw-review Workflow template and JSON extractor, the finding-fixer
args, gate mechanics, branch/PR mechanics, the review record, audit trail,
budgets, failure handling.
Depends on `baton-pass`, `addyosmani-test-driven-development`,
`dw-review` and `finding-fixer`.
