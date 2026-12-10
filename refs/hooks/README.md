# refs/hooks

Hooks that ship with a plugin. They live here, not in a root `hooks/` folder, because every plugin's `source` is the repo root and each would load a root `hooks/`. A plugin names its hook file in its `hooks` field in `marketplace.json`; `scripts/check-marketplace.sh` enforces both rules.

## review-session-guard (zord-review)

Warns when a code review is about to run in the context that wrote the code, and offers a fresh session. From [z0rd0n88/ideas#41](https://github.com/z0rd0n88/ideas/issues/41).

**What counts as a self-review.** The question is whose *context* does the judging, not which session started the review:

| Review path | Self-review? | Why |
|---|---|---|
| Inline review skill in the authoring session (`code-review`, `review`, `security-review`, `addyosmani-code-review-and-quality`) | Yes | The reviewer is the author's own context. |
| Fan-out skill (`dw-review`, `multi-agent-review`, `reasoned-review`, `total-review`, `review-pr`, `thermo-nuclear-code-quality-review`) | No | Reviewers are non-fork subagents or Workflow agents. Each starts with a fresh context window holding only its brief. |
| `multi-agent-review --inline` | Yes | The fan-out runs in the caller's context, and the synthesizer and report adversary are *forks* of it, so they inherit the author's whole conversation. |
| Claude spawns a reviewer with `subagent_type: "fork"` | Yes | A fork inherits the full conversation history. Fork mode is on by default in recent Claude Code. |
| Any review a subagent starts (hook input has `agent_id`) | No | That subagent's context is fresh. |

Source: Claude Code docs, [sub-agents](https://code.claude.com/docs/en/sub-agents) ("Each subagent starts with a fresh, isolated context window... The exception is a fork, which inherits the parent conversation") and multi-agent-review `references/workflow.md` §5A.0 / §8.

Even a fan-out review keeps two things in the author's session: the author writes the reviewers' brief, and in `multi-agent-review`'s PR loop the coordinator triages the findings and applies the fixes. The hook does not flag these. A loose brief can still steer the reviewers.

**What counts as "wrote the code".** The main thread of the session's transcript (sidechain entries are skipped) has an `Edit`/`Write`/`MultiEdit`/`NotebookEdit` on a file the current branch changes against its base (`origin/HEAD`, else `main`/`master`), or an uncommitted/untracked file. A `git commit` run in the repo counts as well. Edits made with `sed` and never committed are missed. The check reads the branch checked out in `cwd`. A review of some other PR only fires if this session edited files that the current branch also changes.

**What it does.**
- Claude calls a review skill or forks a reviewer (`PreToolUse` on `Skill|Agent`): the hook returns `ask`. The permission prompt explains why and gives a `cd <repo> && claude '/<skill> <args>'` line for a fresh session. Approve to review here anyway.
- The user types `/<review-skill>` (`UserPromptExpansion`): that event can't ask, so the hook shows a warning and lets the command run.
- Under `bypassPermissions` / `dontAsk`, or with `REVIEW_SESSION_GUARD=warn`: warning only, with no prompt.
- `REVIEW_SESSION_GUARD=off` disables it. On any internal error the hook exits 0 and says nothing.

Unattended `-p` runs: an `ask` with nobody to answer becomes a deny. Set `REVIEW_SESSION_GUARD=warn` for a pipeline that must review in the authoring session.

Edit the `INLINE` / `FANOUT` sets at the top of `review_session_guard.py` to classify more skills.

Tests: `python3 -m unittest discover -s refs/hooks/tests`
