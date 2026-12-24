# honesty-check

Before Claude posts a message, or saves a memory note, that says something can't work or is blocked, the message comes back once. To send it again, Claude quotes the command it ran and the result, or says "not tested". The next send goes through whatever it says.

It reads wording, not truth. A false claim with a quoted command passes, and a true claim without one comes back.

It ships **log-only**: it records what it would have returned and returns nothing.

## What it covers

| Where | Checked |
|---|---|
| Claude Duet and project threads | `post_message`, `edit_message`, `request_decision`, `message_coordinator`, `message_thread`, `send_message` |
| Shared memory | `memory_write`, `memory_append`, `memory_str_replace` |
| Claude Code | `SendMessage`, and `Write` or `Edit` to a `memory/` folder or `MEMORY.md` |

Not covered: ordinary Claude Code replies, because they don't go through a tool and only an end-of-turn hook could see them. GitHub comments sent with `gh` and cards sent with `post_widget` aren't covered either.

## When it lets go

- After a return, the session's next post with such a claim goes, however late it comes. So does any other post for 10 minutes after that. Notes are counted separately. A second bad claim in that time is missed, in exchange for not returning a message twice.
- One gap: if two posts are sent at the same moment, one is returned and the other uses up its turn, a resend more than 10 minutes later could come back again.
- If the hook errors, takes over 5 seconds, is missing, or can't save that it returned a message, the message goes.

## The log

One JSON line per checked message: `claims` holds the sentences it matched, and `would_return` says whether it would have come back. `in_window` marks a claim the 10 minutes would have let through. `n` counts the session's checked messages. If `n` stays at 1, files aren't kept between messages there. Don't turn returns on in that case: a message would come back until it quotes a result or says "not tested".

Logs go to `log/` in the plugin's data folder, and to `/mnt/project-files/honesty-check/` where that folder exists. The project copy leaves out the text of notes, of returned messages, and of messages the person doesn't see.

## Turning returns on

Set `mode` to `return` in `config.json` and install that version. It doesn't switch by itself after a week, because a new cloud session can't tell when the plugin was first installed.

## Tests

`python3 -m unittest discover -s plugins/honesty-check/tests`

The plugin has its own folder and isn't in `.claude-plugin/marketplace.json`, because the listed plugins use the repo root as their source and would all load a root `hooks/` folder.
