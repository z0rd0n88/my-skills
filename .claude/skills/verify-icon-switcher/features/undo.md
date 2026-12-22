# Undo

`--original 'C:\path\old.ico,0'` also writes `/tmp/<tag>-undo.ps1`, which points the shortcut back at the old icon.

## Sub-features
- Undo reuses the template with source equal to destination, so it skips the copy and only repoints the shortcut.

## How to get to it (user POV)
The skill gives the user the undo command next to the apply command, after recording the original `IconLocation`.

## Driving it with verify.py
`verify.py run` passes `--original`. Proof: the copied `verifyicon-undo.ps1` has `$src` and `$dst` both set to the original icon path.

## Gotchas
- The index after the comma is dropped, so the undo always uses index 0 even if the original had another.
- `--dest` equal to the original is refused, so a shared icon file is never overwritten.
