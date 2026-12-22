import sys
from PIL import Image, ImageDraw

out = sys.argv[1]
S = 1024
BG = (255, 255, 255, 255)
BORDER = (214, 218, 224, 255)
BLACK = (14, 14, 16, 255)

# right-half outline, top centre -> bottom centre
right = [(512, 70), (640, 95), (735, 190), (775, 330), (770, 470), (742, 590),
         (700, 680), (676, 745), (712, 810), (800, 855), (850, 905), (790, 950), (512, 965)]
pts = right + [(1024 - x, y) for x, y in reversed(right[1:-1])]


def catmull(p, n=24):
    res = []
    m = len(p)
    for i in range(m):
        p0, p1, p2, p3 = p[(i - 1) % m], p[i], p[(i + 1) % m], p[(i + 2) % m]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            res.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t +
                                    (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return res


img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((32, 32, S - 32, S - 32), radius=200, fill=BG, outline=BORDER, width=8)
d.polygon(catmull(pts), fill=BLACK)


def slit(cx, cy, w, h, angle):
    layer = Image.new("L", (S, S), 0)
    ImageDraw.Draw(layer).ellipse((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), fill=255)
    layer = layer.rotate(angle, center=(cx, cy), resample=Image.BICUBIC)
    img.paste(BG, (0, 0), layer)


slit(385, 440, 150, 70, 10)    # left eye, inner end lower
slit(639, 440, 150, 70, -10)   # right eye
slit(512, 600, 110, 55, 0)     # mouth

img.save(f"{out}/claude-work-mask.png")
img.save(f"{out}/claude-work-mask.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("ok")
