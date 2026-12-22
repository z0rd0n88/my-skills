# Build the apply command

`make_apply.py` fills the PowerShell template into a no-argument script and prints the one-line command.

## Sub-features
- `.lnk` and `.url` branches in `scripts/apply-icon.ps1.template`.
- Quoting: single quotes and the curly quotes U+2018 to U+201B are doubled; control characters are refused.
- Script file: `/tmp/<tag>.ps1`, mode 0600, never through a symlink; `--tag` must be `[A-Za-z0-9_-]+`.

## How to get to it (user POV)
The skill's step 8 runs it and pastes the printed `! powershell.exe ... "$(wslpath -w /tmp/p.ps1)"` line for the user.

## Driving it with verify.py
`verify.py run` calls `make_apply.py` as a subprocess with a shortcut name containing a curly apostrophe and `; calc;`. Proof: exit 0, the one-line command on stdout, the doubled quote in the copied `.ps1` in the evidence folder, mode 0600, and refusals for a bad tag, a newline, a destination equal to the original, and a planted symlink.

## Gotchas
- Never run the printed command; it writes to the Windows side and is the user's step.
- Do not delete other `/tmp/*.ps1` files: another tag may be a pending command for the user.
