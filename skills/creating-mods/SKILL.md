---
name: creating-mods
description: "Builds and debugs Claude Mods, plugins made of function hooks (register(on), ($, e, next)). Use when writing a mod hook, a hook never fires, or a mod worktree is added, split, merged or removed."
---

# Creating Claude Mods

**Author: z0rd0n88.** Rewritten from `claude-mods-skill` by BeLazy167 (MIT; the
notice is in [NOTICE.md](NOTICE.md)). For themes, use `creating-themes`.

A mod is a Claude Code plugin whose behavior is a TypeScript or JavaScript
module that runs inside Claude Code. One file exports `register(on)`. Each
hook is `($, e, next)`. It is not a shell command hook and reads no JSON on
stdin.

Mods are on by default in the terminal from Claude Code v2.1.287, and in the
Desktop app from v2.1.286. The old `CLAUDE_CODE_ENABLE_FUNCTION_HOOKS` is
ignored.

**Do not guess the API.** It changes between releases. The built-in
`plugin-authoring` skill is the source of truth for the running build: it
names the types file, where to write a session's mod, and the hot-reload
flow. Load it first with the Skill tool. This skill adds what it lacks: traps
seen on real builds, what Claude Desktop draws, and how to prove and ship a
mod.

## Workflow

1. **Load `plugin-authoring`.** Follow its "where to write it" for a
   throwaway mod. A mod that lives in a repo gets a folder in that repo,
   because Claude Code deletes a session's mods folder after
   `cleanupPeriodDays`.
2. **Pick the shape from the ask.** Its table maps "a pane", "a band", "a
   right-click row", "a slash command", "a tool the model calls", "a theme"
   and "a sound" to the hook that does it. Anything kept beside the chat is
   a pane mod, not a page.
3. **Copy the closest example** from `plugin-authoring`'s `examples/`
   (`pane.tsx`, `band.tsx`, `menu.tsx`, `tool-call.ts`, `look.ts`). More are
   listed in [references/examples.md](references/examples.md).
4. **Read the types for the event.** The engine writes them on every load
   into `<mod>/.claude-plugin/types/`, with a `tsconfig.json` that extends
   them. Before the first load use the file `plugin-authoring` names. Grep
   for `'tool.call'` or `Pane: {`. Never edit or commit the types folder.
5. **Write the hook.** One `on(event, matcher?, hook)` per event per module,
   or one per distinct matcher. Return without `next` to answer alone,
   `next(e)` to continue, `next({ ...e, ... })` to rewrite. A hook that can
   refuse something needs a `.catch` that fails closed.
6. **Place it for Desktop.** Read
   [references/desktop-slots.md](references/desktop-slots.md) before putting
   anything in the UI. Desktop draws fewer slots than the terminal.
7. **Validate, test, type-check.** `claude plugin validate <mod>`, then
   `claude plugin test <mod>` (no session, no network), then
   `npx -p typescript tsc -p <mod> --noEmit` once the engine has written the
   types.
8. **Prove it live** with `claude --plugin-dir <mod>`, or list the folder in
   `CLAUDE_CODE_PLUGIN_DIRS` in `~/.claude/settings.json`. That value is a
   colon-separated list that holds other mods too: add or change only this
   mod's entry, and keep the rest. Saving a file
   hot-reloads it. A failed hook prints one dim transcript line with the
   reason, and `claude --debug` has the full log. Prove a guard by its side
   effect, not by its message.
9. **Ship.** See Sharing.

## A guard, whole

From the official mods docs, "Guard or change a tool call". It refuses a
force push and, when the guard itself throws, refuses too:

```ts
import type { Register } from 'claude-code'

export const register: Register = on => {
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    if (/git push .*--force/.test(e.command)) {
      return { deny: 'Force pushes are not allowed here. Push to a new branch instead.' }
    }
    return next(e)
  }).catch(($, e, next) => (next.called ? next(e) : { deny: 'The push guard failed, so the call is refused.' }))
}
```

## Quick reference

| Need | Write |
|---|---|
| Block a tool call | `return { deny: 'reason' }` before calling `next` |
| Fail closed when a guard throws | `.catch(($, e, next) => next.called ? next(e) : { deny: 'why' })` |
| Change a call | `return next({ ...e, command: rewritten })` |
| Change the result | `const r = await next(e); return { result: { ...r.result, stdout } }` |
| Answer a call without running the tool | `return { result: 'text' }` |
| Transcript line, status, toast | `$.ui.log(text)`, `$.ui.status(text)`, `$.ui.toast(text)` |
| Draw in a slot | `on('ui.render', { component: 'AbovePrompt' }, ...)`; elements from `$.ui.resolve(e)` |
| Open a pane | `$.ui.open({ id, title })` plus a `ui.render` hook on `{ component: 'Pane', requestId: id }` |
| Right-click row (Desktop) | `ui.render` on `{ component: 'ContextMenu' }` returning `Button` or `Link` |
| Change the system prompt | `on('prompt.compose', ...)`; add a section with `scope: 'session'` |
| Play a sound | `$.audio.play({ asset })` |
| Values a drawing reads | `atom`, `read($, atom)`, `update($, atom, fn)` from `'claude-code'`, declared in `types/index.d.ts` |
| Persist across sessions | `$.store.get`, `$.store.set`, `$.store.delete` |
| Timer that outlives a dispatch | start it in `session.start`, use `$.clock.every` |
| Run a host command | `$.process.run(['git', 'status'])` (argv, no shell) |
| Run a slash command | `$.command.run({ command: 'compact' })`, not `$.prompt.submit` |
| A theme | see `creating-themes` |
| Every event | `on('*', ...)`; a namespace: `on('tool.*', ...)` |

## Rules the loader enforces

- Write `$` calls in full: `$.noun.verb(...)`. Never assign, destructure or
  computed-index `$` or a noun. You may pass `$` to a function declared at
  the top level of the same file, and to `read` and `update`. Not to an inner
  or imported function.
- Imports: relative files of the plugin and `claude-code`. No Node, no npm,
  no `require`, no dynamic `import()`. Every file is an ES module.
- The event name in `on()` is a string literal. The matcher is a plain object
  literal.
- Do not redeclare `on` inside `register`.
- Two plain hooks on one event in one module fail. Merge them or give each a
  matcher.
- A `deny` after `next` keeps the result from Claude and undoes nothing the
  tool did.
- A `ui.render` hook runs for every mod's element on that slot. Check
  `e.props` (or `$.plugin.name`) and `return next(e)` for anyone else's. An
  `AbovePrompt` hook must `await next(e)` and render the result, or every
  other mod's band disappears.
- A plugin name must not start with `claude-`, `anthropic-`, `anthropics-` or
  `cc-plugin-`.

## Developing in claude-mod-ity

Set the mod's entry in `CLAUDE_CODE_PLUGIN_DIRS` to `<worktree>/mods/<mod>`
and start a session. The engine writes `.claude-plugin/types/` there (gitignore it, keep
the root `tsconfig.json`). A copy under `~/.claude/dev-mods/` drifts from the
repo, so edit the worktree only. The repo's own `scripts/check.sh` runs
validate, test and tsc for every mod and theme, and CI runs the same script.

Whenever you create, split, stack, merge or remove a mod's worktree:

1. In that same piece of work, point the mod's entry at the worktree whose
   branch holds everything the person wants to try. For a stack, that is the
   top branch. Once merged, remove the entry. Before removing a worktree,
   check whether any entry points into it.
2. Run `claude plugin list` and read the `Path` under `<mod>@inline`. Check
   the path itself, not only that it loaded: the marketplace copy
   `<mod>@z0rd0nlander` can be enabled at the same time.
3. The change takes effect in the next new session. If you cannot make it
   in this turn, ask the person with a button. Do not end the turn with a
   note that tells them to repoint it themselves.

## Sharing

1. Keep the mod in a repo you own.
2. Add `.claude-plugin/marketplace.json` beside `plugin.json`, with one entry
   whose `source` is `"./"`. `claude plugin validate .` checks both.
3. README install line: `/plugin install <mod> --marketplace <owner>/<repo>`,
   or `claude plugin marketplace add <owner>/<repo>` then
   `claude plugin install <mod>@<marketplace-name>`. The marketplace name is
   the `name` in marketplace.json, not the repo name.
4. **Bump `version` in `plugin.json` on every release.** Installed copies are
   cached by version, and without a bump `plugin update` ships nothing.
5. Say in the README which Claude Code version you tested with.

## Common mistakes

[references/gotchas.md](references/gotchas.md) has the full table. The top
four: `hooks/hooks.json` missing; a guard without `.catch` that fails open; a
reserved plugin name; a `ui.render` hook that forgets `next(e)`.

Evaluation scenarios for this skill: [evals/evals.json](evals/evals.json).
