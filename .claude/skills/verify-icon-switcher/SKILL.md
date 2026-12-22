---
name: verify-icon-switcher
description: Proves skills/icon-switcher works by drawing a test icon and building the apply and undo scripts end to end, WSL side only. Use after changing icon_lib.py, make_apply.py or the .ps1 template.
---

# Verify icon-switcher

Surface: Python scripts that write a `.ico` and two PowerShell files. There is no server and no UI. The check never runs PowerShell, `*.exe` or anything under `/mnt/c`; the skill under test must not either, because applying an icon is the user's step.

All commands use `${CLAUDE_SKILL_DIR}/scripts/verify.py`, which finds the repo root itself, so the working directory does not matter. It checks the worktree it sits in: run it from the one you are changing.

## Launch

Nothing to start. Needs Python 3 with Pillow and `wslpath` (WSL).

## Doctor (run first when anything looks off)

`python3 "${CLAUDE_SKILL_DIR}/scripts/verify.py" doctor`

Prints `ok: <scripts dir>` or one line per problem: a missing file, no `wslpath`, no Pillow. Exit 1 on any problem.

## Drive

`python3 "${CLAUDE_SKILL_DIR}/scripts/verify.py" run`

It draws a teal tile with a cream shape and an eye-slit using `icon_lib`, then calls `make_apply.py` with fake Windows paths and tag `verifyicon`, and asserts 12 things:

- the `.ico` holds sizes 256, 128, 64, 48, 32, 16;
- `make_apply.py` exits 0 and prints the one-line `-File "$(wslpath -w /tmp/verifyicon.ps1)"` form;
- the apply script doubles a curly apostrophe in the shortcut name, uses a `\\wsl...` source path and has mode 0600;
- the undo script uses the original icon as both source and destination;
- a re-run with the same tag works;
- a bad `--tag`, a newline in a path, a destination equal to the original, and a symlink at the script path are all refused.

Exit 0 only when all pass. What each feature's proof means, and what the check does not cover:

- [features/draw-icon.md](features/draw-icon.md): automated.
- [features/apply-command.md](features/apply-command.md): automated.
- [features/undo.md](features/undo.md): automated.
- [features/trace-image.md](features/trace-image.md): needs a human look; not automated.
- [features/apply-on-windows.md](features/apply-on-windows.md): the user's step; never driven.

## Evidence

Written to `/home/alex/icon-verify/<timestamp>/` (override with `--out`): `verify-icon.png`, `verify-icon.ico`, copies of the apply and undo `.ps1`, and `result.txt` with one PASS or FAIL line per check. Cleanup never touches this folder. `Read` the PNG: a blank or clipped icon passes the size check and still fails the user.

Proof standard: the check goes through the real entry points (`icon_lib`, `make_apply.py` as a subprocess), not internal functions, and it inspects the files they write.

## Cleanup

`python3 "${CLAUDE_SKILL_DIR}/scripts/verify.py" cleanup` removes only `/tmp/verifyicon.ps1`, `/tmp/verifyicon-undo.ps1` and `/tmp/verifyicon-target`. `run` calls it before and after. Never delete `/tmp/p.ps1` or other tags: they may be a pending apply command for the user.

## Not covered

Running the generated script on Windows (shortcut actually changes, Explorer cache). Say so in any report.
