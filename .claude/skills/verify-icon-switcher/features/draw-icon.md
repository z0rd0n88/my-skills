# Draw a multi-size icon

Turns drawing calls into `<name>.png` (1024) and `<name>.ico` (six sizes).

## Sub-features
- Tile with optional border, smooth shapes, strokes, slits (`scripts/icon_lib.py`).
- `save_icon()` creates the output folder and prints both paths.

## How to get to it (user POV)
The user describes an icon or gives an image; the skill writes a drawing script that imports `icon_lib` and saves to a named folder under `/home/alex/`.

## Driving it with verify.py
`verify.py run` imports `icon_lib`, draws a test icon and calls `save_icon`. Proof: the `.ico` reports sizes 256, 128, 64, 48, 32, 16, and `verify-icon.png` in the evidence folder looks like a teal tile with a cream shape and an eye-slit.

## Gotchas
- `from icon_lib import *` also imports `S`, `K`, `U`; do not reuse those names.
- Output goes to a durable folder, never the scratchpad.
