# Tracing a reference image

Redraw the shape in code. Do not paste or filter the source pixels.

1. `Read` the image. Note the canvas, the symmetry, and anything to drop (watermark, background lines, text).
2. If the subject is symmetric, place points for the right half only, top centre to bottom centre. `mirror()` makes the whole outline.
3. Estimate 10 to 16 outline points on the 1024 canvas by eye: head, widest point, neck, shoulder, base. Pass them to `shape()` (Catmull-Rom spline), so the edge is smooth with few points.
4. Cut-outs (eyes, mouth, face panel) are drawn on top in the tile colour: `slit(img, cx, cy, w, h, angle, bg)` for rotated ellipses, `shape()` for larger panels. Tilt the inner end of eyes slightly for expression.
5. Thin features (brows, moustache, cheek lines) use `stroke()` with `bez()` curves; widths 10 to 26 units survive 32 px.
6. `save_icon()`, then `Read` the PNG next to the reference and fix the biggest mismatch first (usually outline width, then feature position). Two or three rounds is normal.
7. Check legibility: the 16 and 32 px sizes lose features under about 10 units wide. Drop or thicken them.

Tile: rounded square, radius about 200 of 1024. On a white tile pass `border=BORDER` so it does not vanish on a light Desktop.
