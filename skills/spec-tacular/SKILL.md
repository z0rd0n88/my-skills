---
name: spec-tacular
description: "User-invoked only; never auto-trigger. Code-grounded engineering spec through gated phases: recon, blueprint-approval gate, draft with decision records and per-phase acceptance criteria."
argument-hint: "<concept or feature idea...>"
disable-model-invocation: true
---

# Spec-tacular

## `-h` / `--help`

If the argument text (trimmed, case-insensitive) is exactly `-h`, `--help`, or
`help`, output only the block below and stop — do not run any other step in this
skill.

> **⚠️ Multi-phase, multi-agent run** — dispatches several exploration and
> adversarial-review subagents, writes a spec file under `docs/specs/`, and
> commits and pushes it; expect a token/agent budget well beyond a single one-shot call.

Turns a concept into a code-grounded implementation spec. It opens with a
kickoff brief: a short outline, a short interview, and a ledger of the
assumptions and decisions it is working from. Then come four gated phases:
reconnaissance, a blueprint-approval gate, a fully drafted
specification with decision records and acceptance criteria, and a
verification-and-handoff gate. It closes with a one-screen build plan:
which phases can run in parallel, and which skill or agent builds each. Reach for it instead of writing a plan by hand
when the deliverable needs `path:line`-grounded citations, decision records,
and acceptance criteria a downstream builder skill (`baton-runner`,
`spec-to-test-development`) can execute without follow-up
questions — not for evaluating an existing proposal or generating candidate
ideas, which are separate skills.

| Option | Values | Default | Effect |
|---|---|---|---|
| `<concept or feature idea>` | free text (required) | — | The idea to turn into a spec; becomes the Phase 1 problem statement. |
| output path | any file path (optional, stated in the request) | `docs/specs/<slug>.md` | Where the spec file is created in Phase 3; the skill confirms the path if none is given. |

Drive a concept from a vague idea to a specification an implementation team —
human or agent — can execute **without a single clarifying question**. Phases 0
through 5, in order. **Do not advance until the current phase is fully resolved.**
Two hard stops never move: no drafting before the user approves the Phase 2
blueprint, and no handoff while Open Questions holds an unwaived entry.

**Write for this reader:** a skilled engineer who knows nothing about this
codebase, this toolset, or this problem domain, who will build each phase in
**fresh context** without seeing the others, and who cannot ask you anything.
Every gap they hit, they fill by guessing. That reader model is what separates a
spec that builds from a spec that reads well.

## Ground rules

These hold in every phase; they are what makes the output *code-grounded* rather
than plausible-sounding.

1. **Cite or don't claim.** Every statement about code that already exists
   carries a `path:line` reference you actually read. No citation → either go
   read it, or restate it as a `- Q-<n>:` question under Open Questions. A
   citation proves the line exists, not that it is where the value is decided:
   for an in-repo default the declaration site is only corroboration, and the
   composition root that resolves the value is the authority. A parameter
   defaulting to `false` settles nothing if the caller passes `true`.
2. **Verify every version, API, and dependency.** Check the docs or the
   lockfile. A version you did not look up is a guess, and a guess in a spec
   becomes a bug in the build.
   - **An absence claim needs the authority, not a proxy.** An empty search
     answers "is this written down", never "does this exist". For a reachable
     third-party service the docs are corroboration and the live service is
     the authority — issue the request. Until you have, "X does not exist" is
     an Open Question, not a finding.
   - **Probe read-only:** GET, HEAD, OPTIONS, or a call its docs say is
     read-only or a dry-run, on a test account where one exists. Anything
     that could change state, send something, cost money, or use production
     credentials needs the user's yes first (`AskUserQuestion`); "needs a
     mutating call" is a valid stated cost; the absence claim stays an Open
     Question.
3. **Persist before you polish.** The spec file exists on disk from the moment
   the blueprint is approved (Phase 3, step 1). A spec that lives only in the
   conversation is lost to compaction. Handoff pushes it, so never copy a
   value from a secret or gitignored file into it: write the variable name,
   not its value. Redact any credential, probe output included.
4. **Recommend, then ask.** On a real roadblock, stop — but never with a bare
   question. Give your professional recommendation, the reasoning, and the full
   option set. Prefer `AskUserQuestion` when the options are crisp.
5. **Write for the machine too.** The finished spec is fed to `baton-runner`
   or `spec-to-test-development`. Meet
   [`references/handoff-contract.md`](references/handoff-contract.md) — it is a
   hard requirement, not a nicety.

## Phase 0 — Kickoff

Two steps before any deep exploration: calibrate, then brief and interview.
Neither is a gate on its own, but the interview waits for the user's answers.

### 0a. Calibrate

Three cheap decisions, each stated to the user in one line.

- **Shape.** Is this net-new capability, or a change to something that already
  runs?
  - Net-new → [`references/spec-template.md`](references/spec-template.md)
  - Change / rewrite / fix to existing code →
    [`references/change-spec-template.md`](references/change-spec-template.md)
  - Genuinely both → change-spec shape, with a Target Design section that
    stands alone.
- **Depth.** Size the spec to the work: how many implementation phases, roughly
  how many files. One vertical slice touching ~3 files does not need ten
  sections — say so, and collapse the template accordingly. Dropping a section
  that does not apply is correct; leaving it as a placeholder is not. Never
  drop or rename Brief, Implementation Plan, Open Questions, or a change
  spec's Root Cause Analysis, nor drop the file manifest or the traceability
  matrix: the checker looks for them.
- **Scope.** If the concept spans multiple independent subsystems, propose
  splitting it into one spec per subsystem, each producing working, testable
  software on its own. A spec covering three subsystems interleaves phases
  across boundaries no reviewer can gate. Pin each interface the split specs
  share in one of them; the others restate it verbatim in their own design
  section, name that spec's path, and build after it.

If the concept is too vague to calibrate, that is the interview's first
question.

### 0b. Brief, interview, ledger

Show the user, in one short message, what you think they are asking for and
what you are taking for granted, then ask about it. A skim is allowed first —
README, top-level layout, the obvious entry point — so you don't ask what the
repo already answers. Save the deep reading for Phase 1.

1. **Concise outline.** At most 6 bullets, one line each: the problem, who it
   is for, what gets built, what is out of scope, how "done" is judged, and the
   shape and depth from 0a. This is a working outline, not the Phase 2 section
   map.
2. **Assumptions & decisions ledger.** One table, numbered `L-<n>`. List each
   thing you are taking as given that the user did not say, one line per row:

   | ID | Kind | Statement | Basis | Status |
   |---|---|---|---|---|
   | L-1 | Assumption | Runs in the existing API service | `src/server.ts:12`, skimmed | open |
   | L-2 | Decision | Spec covers the backend only; UI is a later spec | scope split from 0a | open |

   - An **assumption** is something you believe is true. A **decision** is a
     choice you made for the user, such as a default, a scope cut, or a split.
   - **Basis** is a `path:line` you read, a probe you ran, a docs URL, a
     statement from the user, or "inferred" (allowed here, not in the spec).
   - **Status** starts as `open`. Each row later becomes `confirmed` (the user
     agreed, or code, a probe or docs prove an Assumption) or `corrected`
     (rewrite the statement to the corrected version and keep the row). Only
     the user closes a Decision row.
3. **Interview.** One round of at most 5 questions, using `AskUserQuestion`
   when the options are crisp. Ask about decisions only. Look up facts in
   Phase 1 (Ground rule 2, and the fact-vs-decision triage below). Each
   question names the ledger row it settles, your recommendation, and the
   options (Ground rule 4). Put the questions that change the most of the spec
   first. A question whose answer depends on another open question waits for
   the next round. "Sounds good" or "whatever you think" does not settle a
   row; ask again as a choice between two options. If the answers open new forks, you may run one more round of at
   most 3 questions. After that, anything still unclear moves to Phase 1's
   Clarify step.

Wait for the answers. Then update the outline and ledger statuses and show
both again in a few lines before starting Phase 1. Add a row whenever you
start relying on something the user never said. Phase 3 writes the ledger
into the spec, and Phase 4 checks that no row is still `open`.

## Phase 1 — Reconnaissance & Alignment

Build a complete mental model *before* proposing anything.

- **Explore.** Read the relevant code and docs. Map the domain, the existing
  architecture, and the hard constraints. For multi-file traces, dispatch
  exploration agents on **distinct angles** — similar existing features,
  architecture and conventions, test patterns — rather than one generic pass;
  each angle a pass misses is a pattern the draft later invents instead of
  follows. Record `path:line` as you go.
  Two checks while exploring:
  - **Prior decisions.** Scan `docs/adr/`, prior specs, and `CONTEXT.md` for
    settled decisions the concept touches. A new spec that silently
    contradicts a standing decision ships that contradiction into the build.
  - **Real vs. mocked.** When citing an integration, confirm the cited path is
    live code, not a stub or fixture — specifying against a mock specifies
    behaviour that does not exist.
- **Identify.** Primary goal, target users, and success metrics.
- **Research.** Only where facts are missing — vendor MCP servers and
  project-local vendor skills **first**, then library docs, prior art
  (`gh search`), standards, feasibility. When the fact is load-bearing, probe
  the live API rather than reading about it.
- **Clarify.** Where intent or outcome is still ambiguous after the Phase 0
  interview, ask **targeted, specific** questions. Don't repeat ones the
  interview settled. Turn each `open` Assumption row into a cited `confirmed` or a
  `corrected` row as recon proves or disproves it. Resolve every gap here; an
  unresolved gap costs an order of magnitude more once it is baked into a
  draft.
  - **Triage fact vs. decision first.** A *fact* discoverable in code or docs
    gets looked up, never asked — asking pollutes Open Questions and Decision
    Records with guessed rationale for checkable things. A *decision* is the
    user's; put it to them and wait.
  - **Pin overloaded terms.** When a domain noun is ambiguous ("account" —
    Customer or User?), propose a canonical term and use only that form from
    then on. Each overloaded term that survives becomes a different concrete
    type in each phase that guesses it.

**Stopping rule.** Stop exploring when you can state the problem, the users, the
constraints, and the success metrics with no open unknowns — *not* when you have
read everything. If two more files would not change a single decision in the
spec, you are done. If you cannot reach that state by asking, the blocker is a
Phase 2 open question, not a reason to keep reading.

## Phase 2 — Strategic Blueprint (GATE)

Align on direction before writing the full spec. Present three things, then
**stop**:

1. **Executive summary** — the proposed solution in 2–4 sentences.
2. **Section map** — the spec's sections, one line each. Not prose.
3. **Load-bearing decisions** — the forks where a different choice produces a
   materially different spec. For each: the option you recommend, the leading
   alternative it kills, and the one-line reason. This is the part worth the
   user's attention; the section map alone shows none of the hard calls.

   Present them **in dependency order** — an upstream fork before every fork it
   gates. A decision settled before the one it depends on silently assumes a
   branch the user hasn't chosen yet, and the contradiction surfaces as
   incompatible phases in the draft.

Also list any open question you could not close in Phase 1, and say what each
one blocks. Then show, one line each, the ledger rows added or changed since
the kickoff or still `open`; Approve confirms each `open` row shown.

**Hard stop.** Ask the user to **Approve** or **Adjust** — `AskUserQuestion`
when the choices are crisp. Do not draft Phase 3 until they approve. If they
adjust, revise and re-ask. Silence is not approval; neither is a question about
something else.

## Phase 3 — Comprehensive Specification

Only after approval.

1. **Create the file first.** Write the approved section map to disk as a skeleton —
   `docs/specs/<slug>.md` by default, or the path the user named. Confirm the
   path if none was given; if a file exists there, ask (`AskUserQuestion`):
   resume it, pick a new path, or overwrite. Section 0 (Brief) goes in first,
   holding the current outline, the ledger, the Approved blueprint, and the
   base commit (template §0).
   Then fill it section by section with `Edit`. An
   interrupted run resumes from the file instead of restarting.
2. **Fill each section** per the chosen template. Detailed, concise, technical.
3. **Record every major decision** (template §6 says what counts as major).
   For each, write a Decision Record: what was chosen, the forces at play, why
   (risk, feasibility, practicality, correctness), **what else was considered
   and why it lost**, and the consequences accepted.
4. **Lock the decomposition before phasing.** Write the file manifest first —
   every file created, modified, or deleted, and what each is responsible for.
   In the net-new template this is §5's manifest table; in a change spec, the
   same table opens §7, before any phase is drawn. Either way the
   phases fall out of the manifest, not the reverse.
5. **Give every phase its interface block.** `Consumes` and `Produces`, with
   exact names, parameter types, and return types. A dependency edge without
   signatures is how phases stop composing.
6. **Number the acceptance criteria.** Each implementation phase carries its own
   `AC-<phase>.<n>` criteria, and every functional requirement maps to at least
   one. This is the handoff contract — see
   [`references/handoff-contract.md`](references/handoff-contract.md).
7. **Fact-check as you write**, per Ground rule 2. Never propose a capability
   you have not confirmed exists.

## Phase 4 — Verify & Hand Off (GATE)

Run the checks against **the written file**, not your memory of it. State the
result; do not claim completion without it.

Two stages, in order: the mechanical checks below, then the **Phase 4b**
adversarial read after they pass. The gate is not cleared until both have run.

This is the second hard stop. A failed check does not downgrade the spec to
"done with caveats". A mechanical failure — a stale name, a missing
restatement — you fix and re-run Phase 4; a decision-shaped failure goes back
to the user.

### Unanswered questions block the handoff

If Open Questions is non-empty, **the spec is not done and you do not present it
as done.** Stop and put the questions to the user — each one with what it
blocks, your recommendation, and the option set (Ground rule 4). Then loop:
answer lands → fold it into the spec → re-run Phase 4.

**Stated impossibility is an Open Question.** Any sentence asserting a
verification could not be performed — "no undocumented endpoint was probed, and
none could be without live credentials" — blocks the handoff until it names the
concrete cost of attempting it within Ground rule 2's limits: which request,
which credential, which account.
A justification for skipping a check is itself an untested claim, and because it
reads as diligence nobody else will audit it.

**The one escape: an explicit user waiver.** The user may deliberately defer a
question — it depends on something external, or they want to start anyway.
That is their call to make, not yours to assume. When they waive one:

1. Keep it in Open Questions as the template's waived `- Q-<n>:` item, with
   what it blocks and a `WAIVED <date> by user:` line.
2. Name the phases it blocks in §7: add `Gated on: Q-<n>` to each gated
   phase's block, and prefix that phase's criteria with `[gated: Q-<n>]` so
   the gate also survives the acceptance-criteria-block lift. A phase that
   `Consumes` from or `Depends on` a gated phase, even indirectly, is gated
   too; mark it the same way.
3. Report the spec as **partial**, not ready: state which phases are buildable
   now and which are gated on the waived question.

Never waive on the user's behalf, and never let a waiver quietly disappear from
the document — a downstream orchestrator grades an unresolvable ambiguity
`BLOCKED`, and the marked waiver is what makes that visible up front.

### Checks

**Retraction sweep before any re-run.** When a revision deletes or inverts a
decision record, every mention of the deleted design elsewhere becomes a
dangling pointer — that is a rename refactor, not an edit. Before re-running
the checks or re-dispatching a reviewer: grep every distinctive term of the
deleted design across all spec files, and open each disposition's named file to
confirm the claimed fix landed *there* and not in a sibling. A fix recorded as
applied is a claim like any other. This runs before the reviewer, not instead
of it.

**Run the checker first:**
`python3 "${CLAUDE_SKILL_DIR}/scripts/check-spec.py" <spec>`. It covers every
bullet marked *(script)* and part of those marked *(script, partly)*. Fix
each `FAIL`, or on exit 2 the error it prints, and re-run until it exits 0;
give each `REVIEW` line a disposition. Check the unmarked bullets by reading.

- *(script)* `grep -nE 'TBD|TODO|FIXME|\bXXX\b|<[A-Za-z][^<>]*>|\.\.\.' <spec>` — disposition
  every hit: a real placeholder to fill, a template token to remove, or a
  legitimate literal to keep (a generic like `Promise<void>`, an example
  payload like `{"error": "..."}`). Only the first two require action, and a
  `<...>` outside backticks in a phase's Outcome, Non-goals, or criteria is
  never a literal (the script fails it; autolinks aside); state which each hit is.
- *(script, partly)* **Semantic placeholders too**. The script flags the
  common phrasings; read for the rest: "add appropriate error handling",
  "handle edge cases", "similar to Phase N", "decide during implementation".
  Each is a decision deferred to someone who cannot ask you.
- *(script, partly: backticked `Consumes` names)* **Name and type
  consistency.** Every symbol a later phase `Consumes` matches what an earlier
  phase `Produces`, exactly. A function defined as `clear_layers()` in Phase 3 and called as
  `clearFullLayers()` in Phase 7 is a bug you shipped in the spec. Consuming what only a later
  phase produces fails; for today's code a later phase reworks, cite its `path:line` there.
- **Nothing referenced but undefined.** Every type, function, and config key
  named in a phase appears in the file manifest or an earlier phase's
  `Produces`.
- *(script)* Every `FR-<n>` and `NFR-<n>` (or `D<n>` in a change spec) appears in at least one
  acceptance criterion, and every file in the manifest table (required)
  appears in exactly one owning phase — the sanctioned exception being entries an
  expand → migrate → contract or prefactor phase group explicitly shares.
- *(script)* **Both directions.** Every `AC-<phase>.<n>` but a `[constraint]` one cites at least one FR, NFR or `D<n>` the spec defines —
  an orphan criterion is scope creep or a goal dressed as a check.
- **No phase contradicts a global constraint.** Read each phase's Files,
  Interfaces, and criteria against the Global Constraints block; symbols are
  covered by the type-consistency check, but a constraint violation (a version
  below the floor, a forbidden dependency) is not.
- Every DR's accepted negative consequence appears as a row in the Risks table.
- Every DR agrees with §0's Approved blueprint. One that contradicts it is
  decision-shaped: put it to the user for a fresh Approve or Adjust, and record
  their answer in §0's Approved blueprint.
- Every `AC-<phase>.<n>` is a check someone can run, phrased so it can come back
  PASS or FAIL — not a feeling, not "works correctly".
- *(script)* Every `DR-<n>` names at least one rejected alternative.
- *(script)* No implementation phase exceeds ~5 acceptance criteria (besides `[constraint]` ones) or ~10 files (split it
  if it does — `baton-runner` will otherwise re-split it, guessing at the
  seams).
- Every implementation phase carries at least one negative-path criterion —
  what must NOT happen and what the caller sees instead — and each criterion
  states its precondition (given <state>, when <action>, then <observable>).
- The traceability matrix restates each criterion's text, keeping the matrix
  self-contained if a consumer lifts it (the canonical extracted unit is the
  acceptance-criteria block).
- *(script)* Every phase carries a one-sentence Outcome and explicit non-goals — with the
  criteria themselves, the three hard requirements `baton-runner` grades on.
- *(script)* Every `WAIVED` open question names the phases it gates after `blocks:` (`Phase <n>`),
  and each of them carries a matching `Gated on: Q-<n>` line.
- *(script, partly)* **Ledger closed.** Every row in §0 is `confirmed` or `corrected`, and its
  Basis starts with a form template §0 lists (the user's word for a
  Decision row), never "inferred". A row nobody could settle becomes an Open
  Question. Every Decision row that is a major decision points to its `DR-<n>`.
  Every row added after Phase 2 has gone to the user, one line each, and its
  Basis records their Approve or Adjust. §0 names its Base commit SHA.
- *(script, partly)* No credential in the spec: a secret-shaped value
  fails; write `[redacted]` and cite where the value lives.
- Every dependency carries a version you verified.
- *(script)* **Open Questions is empty** — see "Unanswered questions block the
  handoff" above.
- *(script)* One Implementation Plan, one Open Questions and at most one Build Plan section, holding
  every `### Phase <n>` (each number once), Q-<n> item, Waves, Routing and Start here; nothing else is read.

### Phase 4b — Adversarial read

After every check above passes, and before you hand off, dispatch
**one fresh subagent** to attack the written spec. A later Phase 4 re-run
repeats the checks, not this read, unless a fix since the read changed a DR,
an FR or NFR (or `D<n>`), or a phase boundary; then dispatch a fresh one once more,
never a third time. The checks above only
compare the spec to itself. This read asks whether the spec can pass all of
them and still get the wrong thing built. Follow
[`references/adversarial-read.md`](references/adversarial-read.md) for what to
give the subagent (the spec path and the Phase 1 problem statement, no other
context), its seven attacks, and how to triage what it returns. Triage works like
Phase 4: fix mechanical gaps and re-run the checks; take decision-shaped gaps
to the user as Open Questions. The adversary advises and never edits. If it
fails (see the reference's "Bounds"), that does not block the handoff, but say
so when you present the spec.

## Phase 5 — Build Plan

Only once Open Questions is empty (or every entry is explicitly waived). Append
a one-screen **Build Plan** section to the spec, following
[`references/build-plan.md`](references/build-plan.md):

- **Waves.** Group §7's phases into waves from their `Consumes` / `Produces`
  lines. Phases in the same wave run in parallel only when their files are
  disjoint, they share no migration or state, and neither consumes the other
  (a `path:line` cite included). Contract phases first, riskiest phase early.
- **Routing.** For each phase, name the skill or agent that builds it and the
  one that reviews it, using only what is installed in this session.
- **Start here.** The worktree, the scoped commands that start the build (one
  per `Requires deployed:` boundary, none running a gated phase; see the reference), and the
  checkpoint criteria that gate wave 2.

The Build Plan adds no requirement or decision. If drawing the waves shows that
§7 is wrong, fix §7 and re-run Phase 4's checks. Run `scripts/check-spec.py` again once
the plan is in: it fails a buildable phase with no wave or no Routing row, a
gated phase placed in a wave, a `Requires deployed:` phase placed no later
than a phase it names, and a Start here that runs a gated phase, runs a phase before one it builds on or with or before one it requires deployed, or leaves a buildable phase out of every command.

### Handoff

Commit the spec file alone, on a new branch if HEAD is the default branch:
`git add <spec>`, then `git commit -m "<msg>" -- <spec>`. If
`git log HEAD --not --remotes` then lists any other commit, ask the user
(`AskUserQuestion`) before pushing it too; if they decline, put the spec commit
on a new branch from the default branch's remote head and push that. Either way, if any of those commits is §0's Base commit or an
ancestor of it, say the build waits until they reach the default branch. Push, then tell the user the spec
path, the commit SHA, the first wave, and the command that starts it. If
the commit is not on `origin/main`, or was not pushed, say so: a builder that
branches from `origin/main`, as `baton-runner` does, will not see the spec
until it lands there. See [`references/handoff-contract.md`](references/handoff-contract.md).

## Checklist

- [ ] Phase 0: shape, depth, and scope-split chosen and stated
- [ ] Phase 0: concise outline and `L-<n>` ledger shown; interview asked
      decisions only and got answers; ledger updated before Phase 1
- [ ] Phase 1: problem, users, constraints, metrics — all known
- [ ] Phase 1: claims about existing code carry `path:line`
- [ ] Phase 1: prior decisions scanned; cited integrations confirmed real;
      facts looked up, decisions asked; overloaded terms pinned
- [ ] Phase 2: exec summary + section map + load-bearing decisions presented
- [ ] Phase 2: user explicitly approved (not assumed)
- [ ] Phase 3: file written to disk before drafting prose
- [ ] Phase 3: file manifest written before phases were drawn
- [ ] Phase 3: every major decision has reasoning + rejected alternatives
- [ ] Phase 3: every phase has `Consumes`/`Produces` with exact signatures
- [ ] Phase 3: per-phase `AC-<phase>.<n>` criteria; every FR and NFR mapped
- [ ] Phase 4: `scripts/check-spec.py` exits 0, every `REVIEW` line dispositioned,
      and the unmarked checks done by reading
- [ ] Phase 4: names and types consistent across phase boundaries
- [ ] Phase 4: every phase has ≥1 negative-path criterion
- [ ] Phase 4b: adversarial read dispatched after the checks passed, its seven
      answers triaged (mechanical → fix and re-run; decision-shaped → Open
      Question), or its absence or failure stated; re-dispatched only as Phase 4b allows
- [ ] Phase 4: Open Questions empty — or every entry explicitly waived by the
      user, marked in the spec, and reported as partial
- [ ] Phase 5: Build Plan appended — waves drawn from `Consumes`/`Produces`,
      each phase routed to an installed skill or agent, a start-here command
- [ ] Handoff: spec committed and pushed, commit SHA reported

## Anti-patterns

- Skipping straight to drafting. Phases 1 and 2 are not optional.
- Skipping the kickoff interview, or using it to ask facts the repo answers.
- Relying on something the user never said without a ledger row for it, or
  handing off a spec with an `open` or "inferred" row.
- Treating the Phase 2 gate as a formality. Wait for real approval.
- Gating on the section map alone, hiding the hard calls inside Phase 3.
- Describing existing code from memory instead of reading it.
- Stating a version or capability you did not verify — including a capability
  you claim is *missing* on the strength of a search that came back empty.
- Listing a decision without its rejected alternatives.
- Acceptance criteria that read as goals ("performance is good") instead of
  checks ("p95 under 200 ms on the fixture in `bench/load.py:12`").
- Happy-path-only criteria — every failure branch then ships as the
  implementer's guess.
- Asking the user a question the codebase can answer, or answering a question
  only the user can.
- Phases wired by `Depends on:` alone, with no signatures — the implementer
  invents names and the phases don't compose.
- Signatures without their contract — no error modes, no invariants, no call
  ordering. The types compile; the behaviour is still a guess.
- Drawing phase boundaries before the file manifest exists.
- Deferring a decision into the spec ("add appropriate error handling") instead
  of making it. That is not concision; it is handing the call to someone with
  less context than you.
- Declaring the spec done without running Phase 4 against the file.
- Shipping a spec with live open questions, or answering one yourself to empty
  the section. Both defeat the gate; ask the user.
- Treating a waiver as something you can grant. Only the user waives, and it
  gets marked in the spec.
- Holding the whole spec in the conversation and writing it out at the end.
- Putting two phases in one wave when they share a file, a migration, or a
  contract that neither of them owns yet. Naming a skill in the Build Plan that
  isn't installed.
