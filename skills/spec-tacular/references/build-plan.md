# Phase 5 — Build Plan

How to write the spec's closing **Build Plan** section. It runs once the
handoff gate has cleared. Keep it to one screen: a builder reads it to start
work, and the spec above it holds the detail.

## Contents
- What it holds
- Waves: what can run in parallel
- Routing: which skill or agent builds each phase
- Start here
- Rules

## What it holds

Append it to the spec as its last section:

```
## Build Plan

### Waves
| Wave | Phases | Runs as | Why this grouping |
|---|---|---|---|
| 1 | 1 | one session | contract phase: defines `SyncClient` that 2 and 3 consume |
| 2 | 2, 3 | parallel, one worktree each | disjoint files, both consume only wave 1 |
| 3 | 4 | one session | consumes 2 and 3; owns the migration |

### Routing
| Phase | Build with | Review with | Why |
|---|---|---|---|
| 1 | addyosmani-api-and-interface-design | dw-review | public contract other phases consume |
| 2 | addyosmani-test-driven-development | dw-review | plain logic |

### Start here
1. <branch or worktree to create>
2. <the command that starts wave 1, and any scoped resume command (see Waves)>
3. Checkpoint after wave 1: <the criteria that must pass before wave 2 starts>
```

## Waves: what can run in parallel

Build the waves from §7's `Consumes` / `Produces` and `Depends on` lines, not
from guesswork:

- A phase joins the earliest wave that comes after every phase it consumes
  from or depends on.
- Two phases in the same wave run in parallel only if **all** of these hold:
  - their file sets in the manifest are disjoint;
  - neither runs a migration, or changes shared state or config the other
    reads;
  - neither consumes the other, nor imports from or cites (`path:line`) a
    file that the other changes.
  If any of these fails, put them in consecutive waves and say which rule
  forced it.
- **Contract first.** When several phases share an interface, the phase that
  `Produces` it goes in an earlier wave, alone if it has to be. Its dependents
  can then run in parallel against a fixed signature.
- **Risk early.** Among phases that could go in the same wave, put the one
  carrying the top row of the Risks table first. If it fails, it fails before
  the cheap work piles up on top of it.
- A phase with a `Requires deployed:` line goes in a later wave than every
  phase it names. Start here's command names only the phases in waves before
  the first such phase, written right after the command as
  `(phases <list> from §7)`, and the same step gives a later command, scoped the same way, whose list includes each such phase, run once the phases its `Requires deployed:` line names are live in production, not only merged (`/baton-runner (phases 1 from §7)`, then once Phase 1 is live, `/baton-runner (phases 2, 3 from §7)`), never prose such as "resume with the rest". Together the commands name every buildable phase in §7.
- A strictly linear spec has one phase per wave. Say so in one line. Don't
  invent parallelism.

## Routing: which skill or agent builds each phase

Name only skills and agents that are **installed in this session**: check the
skill list and agent types you were given. For each phase, pick the first row
that matches. If its skill is missing, write the fallback rule into the Why
column instead.

| Phase is… | Build with | Fallback rule |
|---|---|---|
| a public API, endpoint, or module boundary | `addyosmani-api-and-interface-design` | contract first, explicit error shapes |
| UI | `addyosmani-frontend-ui-engineering` | accessible, responsive, design tokens |
| code that must match library docs | `addyosmani-source-driven-development` | cite the docs or installed source |
| auth, money, migrations, irreversible ops | `addyosmani-doubt-driven-development`, plus `addyosmani-security-and-hardening` where input is untrusted | fresh-context cross-examination before it stands |
| schema or migration | `backend-design:review-migration` or the `backend-design:schema-reviewer` agent | expand → migrate → contract |
| anything else | `addyosmani-test-driven-development` | red, green, refactor |

Review every phase with `dw-review` when it is installed, otherwise
`multi-agent-review`. Fix what the review finds with `finding-fixer`.

**Orchestration**, one line in Start here:

- All waves single-phase → `/baton-runner` over §7's phases, named as
  `(phases <list> from §7)` when a gated phase is left out (see Rules) or a
  `Requires deployed:` phase stops the list (see Waves): a command with no
  list, and `spec-to-test-development` always, builds every phase.
- A wave with parallel phases → one worktree per phase (`Agent` with
  `isolation: "worktree"`, or separate sessions via
  `remote-session-orchestration`) for `(phases <list> from §7)`, listed on the
  same terms as `/baton-runner`, merged in wave order. A later wave starts
  only after the earlier wave is merged and its checkpoint passes; a
  `Requires deployed:` phase still gets its scoped `/baton-runner` command.
- Unattended multi-session run → `big-next-job` with this spec as the brief,
  scoped as `(phases <list> from §7)` on the same terms as `/baton-runner`.

## Start here

Three steps at most: where to work, the command that starts wave 1, and the
checkpoint that gates wave 2. Name its criteria by `AC-<phase>.<n>` IDs.

## Rules

- The Build Plan adds no requirement, criterion, or decision. If drawing the
  waves shows that a phase should be split or merged, change §7 and re-run the
  Phase 4 checks. Don't paper over it here.
- No placeholders: every skill named is installed, and every command runs as
  written.
- In a **partial** spec, a phase gated on a waived question, directly or
  through `Consumes` / `Depends on` (see SKILL.md, "Unanswered questions
  block the handoff"), joins no wave and no Start here command's phase list.
  List it under Start here as `gated on Q-<n>`.
