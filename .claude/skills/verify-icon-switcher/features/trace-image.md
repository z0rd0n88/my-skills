# Trace a reference image

The skill redraws a reference image in code (`references/tracing.md`) instead of copying pixels.

## Sub-features
- Right-half points, `mirror()`, Catmull-Rom `shape()`, cut-outs with `slit()`.
- Watermarks and background lines in the reference are left out.

## How to get to it (user POV)
The user passes an image path such as `/tmp/claude-1000/<project>/<session>/images/N.png`.

## Driving it with verify.py
Not automated: a correct trace needs a human look. Run an example from `skills/icon-switcher/references/examples/` (for instance `make_fawkes.py <out dir>`), then `Read` the PNG next to `reference-fawkes.png`. Proof: the silhouette and features match and the watermark is absent.

## Gotchas
- Features under about 10 units wide vanish at 16 and 32 px.
- On a white tile use the border, or the icon disappears on a light Desktop.
