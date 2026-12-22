---
name: icon-switcher
description: Draws a new .ico from a description or image and prints a one-line command that sets it on a Windows shortcut. Use when asked to change or redraw a Desktop shortcut's icon. Never applies it.
metadata:
  author: z0rd0n88
---

# Icon switcher

Input: (a) a description of the icon, or an image path; (b) the thing to re-icon: a shortcut name (`Claude (Work)`), a `.lnk`/`.url` path, or an existing `.ico` path.
Output: a new `.ico` in a durable folder plus one paste-ready command. This skill never applies the icon; the user runs the command.

All work stays on the WSL side. Writing to `/mnt/c`, running `*.exe` or PowerShell is the user's step. Reading under `/mnt/c` is fine.

## What it does well and badly

Say this up front so the user knows what to expect.

- Good: flat geometric icons and one-colour silhouettes (tile plus a few shapes, masks, logos).
- Poor: photorealism, gradients, detailed illustration. Offer a flat simplification instead.

## Steps

1. **Find the shortcut, read-only.** `ls /mnt/c/Users/<user>/Desktop`, then `strings -el "<name>.lnk"`. It shows the target, arguments, description and icon path. Shortcuts differ (one used `wscript.exe` plus `launch.vbs`, one `explorer.exe shell:AppsFolder\...`, one `wslg.exe`). A hotkey is binary and invisible to `strings`. For a bare `.ico` input, scan the Desktop `.lnk` files for that path to learn which shortcut uses it, and ask if several do.
2. **Protect shared icons.** Several shortcuts can point at one `.ico`. Never overwrite it. Only the target shortcut's `IconLocation` changes.
3. **Record the original** `IconLocation` (the `.ico` path plus index) and put it in the reply; it is the undo.
4. **Look at the reference.** For an image, `Read` it. Trace the shape in your own code (see `references/tracing.md`); never copy pixels. Leave out watermarks and background lines.
5. **Draw** with `scripts/icon_lib.py` (Pillow, 2x supersample, LANCZOS downscale, sizes 256/128/64/48/32/16). Copy the nearest script in `references/examples/` as a starting point. Write it to a named folder under `/home/alex/` such as `/home/alex/icons/`, because the scratchpad gets wiped. Say the full output path.
6. **Look before handing over.** `Read` the PNG. For an image reference, compare it with the reference. For a description with no reference, show the draft and wait for the user's "looks good" before step 7.
7. **Name the file new:** `<thing>-<variant>.ico`, never the old name. Windows caches icons by path, so reusing a name keeps showing the old one. Keep the old file for undo.
8. **Make the command:**

   ```
   python3 scripts/make_apply.py --ico /home/alex/icons/work-mask.ico \
     --dest 'C:\Users\<user>\<folder of old icon>\work-mask.ico' \
     --shortcut 'C:\Users\<user>\Desktop\Claude (Work).lnk' \
     --original 'C:\Users\<user>\<folder>\claude.ico,0' --tag p
   ```

   It writes `/tmp/p.ps1` (no arguments, filled in) and `/tmp/p-undo.ps1`, and prints the commands. Give the user exactly this form, on one line:

   `! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w /tmp/p.ps1)"`

   Why this form. Each of these failed before: a multi-line paste split the path; bash double quotes turn `\\wsl.localhost\...` into `\wsl.localhost\...`, so `wslpath -w` builds the path; a script that took positional arguments was re-run from history without them. So: one fixed script per shortcut, no arguments, a short `/tmp` path. The `!` runs it in the session. Success prints `Icon set: <path>,0`.
9. **Tell the user what follows:** press F5 on the Desktop; if the old icon stays, restart Explorer. Undo is the `-undo.ps1` command, or set `IconLocation` back to the recorded original.

## Worked example

One session, three shortcuts, files in `references/examples/`.

| Shortcut | Icon | Source |
|---|---|---|
| Claude (Work) | teal tile, cream briefcase, amber spark | `references/examples/make_icon.py` (description only; user approved the draft) |
| Claude (Work), second pass | black balaclava on white | `references/examples/make_mask.py`, traced from `references/examples/reference-balaclava.png` |
| Claude (Personal) | hooded Guy Fawkes mask | `references/examples/make_fawkes.py`, traced from `references/examples/reference-fawkes.png` (watermark left out) |

Work shortcut launched through `wscript.exe` + `launch.vbs` and shared `claude.ico` with the others, so only its own `IconLocation` was repointed to a new file. Each script takes an output directory as `argv[1]`. They are standalone and predate `scripts/icon_lib.py`; new work should import the library.

The old apply scripts took the icon path as arguments or hard-coded paths. `scripts/make_apply.py` replaces both.
