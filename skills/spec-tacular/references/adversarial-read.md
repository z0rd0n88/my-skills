# Phase 4b — Adversarial read

The full protocol behind SKILL.md's Phase 4b. Read it when you reach Phase 4b.

## Contents
- Why it exists
- Why it runs where it does
- Dispatch
- The seven attacks
- How to act on it
- Bounds

Run this **after every Phase 4 check passes**, and **before** the handoff
gate. One fresh subagent; SKILL.md's Phase 4b says when one more may run.

## Why it exists

Every Phase 4 check compares the spec **to itself** — symbols
resolve, criteria trace to requirements, nothing is left `TBD`. None of them can
ask the only question that matters at handoff:

> Can this spec pass all of its own checks and still cause the wrong thing to be
> built?

It can, easily. Perfect `FR-<n>` → `AC-<phase>.<n>` traceability where the
criteria measure the wrong thing is *fully consistent and fully wrong*. That gap
is structural, not an oversight in the list — a self-comparison cannot detect it,
so it needs a reader whose job is to attack the document rather than verify it.

## Why it runs where it does


- **Not before the mechanical checks.** They are cheap and catch stale names,
  placeholders, and orphan criteria. An adversary reading an unfiltered spec
  spends its attention on noise a grep would have caught for free.
- **Not after the handoff gate.** Phase 4 loops — a mechanical failure sends you
  back to fix and re-run, an unresolved question goes back to the user. An audit
  placed after the gate would judge a document that is still changing.
- **So: last thing inside Phase 4.** The spec it reads is already internally
  consistent, and its output feeds the gate decision instead of arriving after it.

## Dispatch

One fresh subagent with **no prior context** — that is the whole
point. You wrote the spec, so you share the blind spots that produced its gaps;
re-reading your own work reliably confirms it. Give the subagent the spec path
and the Phase 1 problem statement, and **no other context** — no file list, no
summary of what you already checked, no restating the spec's conclusions.
Enumerating what to check tells it what *not* to check, converting an
independent read into a consistency check against your own evidence set. Tell
it to **verify against primary sources** — read the code, query the live
service — not merely flag what looks doubtful. Paste SKILL.md's Ground rule 2
"Probe read-only" bullet into its brief, and tell it to report any probe that
bullet needs the user's yes for as a cost instead of sending it. Ask for the
seven attacks below, answered by number, in this order.

## The seven attacks

| # | What it attacks |
|---|---|
| 1 | **Passes-but-wrong.** Satisfy every acceptance criterion exactly as written — is the Phase 1 problem actually solved? Name any criterion that measures the wrong thing. |
| 2 | **Guessable gaps.** What must an implementer decide that this spec does not decide for them? Each one is a decision deferred to someone who cannot ask you. |
| 3 | **Strawman decisions.** Does each `DR-<n>`'s rejected alternative name something a competent engineer would genuinely have considered — or a placeholder chosen to satisfy the rule? Phase 4 only tests that an alternative *exists*. |
| 4 | **Composition failure.** Phases individually sound but not composing: an ordering hazard, a phase whose `Consumes` is satisfied only by a later phase, a seam that leaves the system unbuildable mid-sequence. |
| 5 | **Intent drift.** Where does the spec contradict what was approved in Phases 0–2 (§0's Approved blueprint and the kickoff answers in its ledger) without §0 recording the user's Approve or Adjust for the change? |
| 6 | **The missing top risk.** Not "is the Risks table populated" but "is the single largest risk in it at all?" |
| 7 | **Unverified capability claims.** Any assertion that a library, API, or platform does something — or **lacks** a capability — presented as fact without evidence. An absence claim needs a recorded probe attempt against the authority, or the concrete cost of attempting one; a search that found nothing is not evidence. |

## How to act on it

Triage each item exactly as Phase 4 triages its own
failures: a **mechanical** gap you fix and re-run; a **decision-shaped** gap goes
to the user as an Open Question, which then blocks the handoff (SKILL.md,
"Unanswered questions block the handoff"). Items 1, 5, and 6 are almost always decision-shaped — do not resolve them
yourself.

## Bounds

The adversary advises; it does not rewrite. Do not let it edit the
spec, and do not audit the auditor: no loop, and no re-run beyond the one
SKILL.md's Phase 4b allows. The adversary has failed if it errors or does not
answer all seven attacks by number; then triage the answers it did give, and
show the user its raw output with the spec. A failure does not block the handoff; a
failed advisory check must not consume a finished spec. What it *cannot* do is
be skipped silently: if it did not run, say so when presenting the spec.
