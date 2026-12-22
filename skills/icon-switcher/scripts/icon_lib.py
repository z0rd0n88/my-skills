"""Helpers for drawing flat icons with Pillow. Import from a drawing script:

    import sys; sys.path.insert(0, "<skill>/scripts")
    from icon_lib import *

Draw on a 1024-unit canvas. Everything is scaled by K (2x supersample) and
downscaled with LANCZOS in save_icon(), which is what keeps edges smooth.
"""
import os
from PIL import Image, ImageDraw

K = 2
U = 1024                      # drawing units
S = U * K                     # pixel canvas
SIZES = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
WHITE = (255, 255, 255, 255)
BORDER = (214, 218, 224, 255)  # thin grey edge for white tiles


def sc(p):
    return (p[0] * K, p[1] * K)


def new_canvas():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def tile(d, fill, radius=200, border=None):
    """Rounded-square tile. Pass border=BORDER when fill is white."""
    d.rounded_rectangle((32 * K, 32 * K, S - 32 * K, S - 32 * K), radius=radius * K,
                        fill=fill, outline=border, width=8 * K if border else 0)


def catmull(pts, n=24):
    """Closed Catmull-Rom spline through hand-placed points -> smooth outline."""
    res, m = [], len(pts)
    for i in range(m):
        p0, p1, p2, p3 = pts[(i - 1) % m], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            res.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t +
                                    (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return res


def mirror(right):
    """Right half, top centre -> bottom centre, to a full symmetric outline."""
    return right + [(U - x, y) for x, y in reversed(right[1:-1])]


def bez(p0, p1, p2, n=30):
    """Quadratic Bezier as a point list (for stroke())."""
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in [i / n for i in range(n + 1)]]


def shape(d, pts, fill):
    """Filled smooth silhouette through pts."""
    d.polygon([sc(p) for p in catmull(pts)], fill=fill)


def stroke(d, pts, w, fill):
    """Round-capped polyline."""
    sp = [sc(p) for p in pts]
    d.line(sp, fill=fill, width=int(w * K), joint="curve")
    r = w * K / 2
    for x, y in (sp[0], sp[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def slit(img, cx, cy, w, h, angle, bg):
    """Rotated ellipse pasted in the background colour (eye, mouth, cut-out)."""
    cx, cy, w, h = cx * K, cy * K, w * K, h * K
    layer = Image.new("L", (S, S), 0)
    ImageDraw.Draw(layer).ellipse((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), fill=255)
    layer = layer.rotate(angle, center=(cx, cy), resample=Image.BICUBIC)
    img.paste(bg, (0, 0), layer)


def save_icon(img, out_dir, name):
    """Write <out_dir>/<name>.png (1024) and <name>.ico (256,128,64,48,32,16). Prints both paths."""
    os.makedirs(out_dir, exist_ok=True)
    img = img.resize((U, U), Image.LANCZOS)
    png, ico = os.path.join(out_dir, name + ".png"), os.path.join(out_dir, name + ".ico")
    img.save(png)
    img.save(ico, sizes=SIZES)
    print(png)
    print(ico)
