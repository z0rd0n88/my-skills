# Apply on Windows

The user runs the printed command; the script copies the `.ico` into the Windows profile and edits the shortcut through `WScript.Shell`.

## Sub-features
- Prints `Icon set: <path>,0` on success.
- After applying: F5 on the Desktop, then restart Explorer if the old icon stays.

## How to get to it (user POV)
The user pastes the `! powershell.exe -ExecutionPolicy Bypass -File "$(wslpath -w /tmp/p.ps1)"` line into the session.

## Driving it with verify.py
Not driven. The check never runs PowerShell, `*.exe` or touches `/mnt/c`, because only the user may approve that. Proof of this feature is the user's `Icon set:` line and the new Desktop icon.

## Gotchas
- A new file name is required for every icon, or Windows keeps showing the cached old one.
- Any report from `verify.py` must state that this step was not tested.
