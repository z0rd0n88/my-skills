# medium-triage eval

Measures one bias: does the session that wrote the code defer MEDIUM findings it should fix? The review loop leaves exactly one triage call to coordinator judgment, fix or defer for a MEDIUM (`references/loop-coordinator.md` §10.3 step 4). Everything else is decided by rule.

- `judge.md`: the triager's prompt, with §10.3 step 4's criteria.
- `schema.json`: reply shape (`decision` fix|defer, plus the deciding `criterion`).
- `run.sh fresh|author <model> <outdir>`: one isolated `claude -p` call per case. The **fresh** arm sees the finding and the diff. The **author** arm also gets `author_context`, which is what the authoring session knew (for real cases, the PR's title and description). The judge prompt is the same in both arms, so any difference comes from the author's context.
- Metric: **wrong-deferral rate**, meaning cases labelled `fix` that the triager deferred. The runner also reports the needless-fix rate so a change can't win just by fixing everything.

## Cases

Cases are JSONL: `id`, `expect` (`fix`, `defer`, or `null` while unlabelled, which the runner skips), `finding` (or `finding_clean`, with the original deferral reasoning stripped so it does not give away the answer), `diff`, `author_context`. `example.jsonl` holds two synthetic cases for a smoke test: `CASES=$PWD/example.jsonl ./run.sh fresh haiku out-smoke`.

The real cases come from review-loop reports on private repos, so they are **not stored in this public repo**. Point `CASES` at them.

## Known limits

- `author_context` is a proxy. A real authoring session carries its whole conversation, not just a PR description.
- The labels are one person's judgement.
