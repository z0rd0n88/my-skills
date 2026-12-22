import sys
from PIL import Image, ImageDraw

out = sys.argv[1]
K = 2                      # supersample factor
S = 1024 * K
BG = (255, 255, 255, 255)
BORDER = (214, 218, 224, 255)
BLACK = (14, 14, 16, 255)


def sc(p):
    return (p[0] * K, p[1] * K)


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


def mirror(right):
    return right + [(1024 - x, y) for x, y in reversed(right[1:-1])]


def bez(p0, p1, p2, n=30):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in [i / n for i in range(n + 1)]]


img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)


def stroke(pts, w, fill):
    sp = [sc(p) for p in pts]
    d.line(sp, fill=fill, width=int(w * K), joint="curve")
    r = w * K / 2
    for x, y in (sp[0], sp[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


d.rounded_rectangle((32 * K, 32 * K, S - 32 * K, S - 32 * K), radius=200 * K, fill=BG, outline=BORDER, width=8 * K)

# hood
hood = [(512, 60), (640, 130), (730, 260), (780, 430), (770, 620), (700, 810), (590, 925), (512, 950)]
d.polygon([sc(p) for p in catmull(mirror(hood))], fill=BLACK)

# mask face
face = [(512, 240), (610, 262), (672, 360), (668, 490), (630, 610), (572, 710), (512, 790)]
d.polygon([sc(p) for p in catmull(mirror(face))], fill=BG)

# thin hood highlight line (right side)
stroke(bez((690, 600), (700, 760), (600, 880)), 14, BG)

# brows, eyes
stroke([(385, 385), (440, 360), (490, 372)], 16, BLACK)
stroke([(1024 - 385, 385), (1024 - 440, 360), (1024 - 490, 372)], 16, BLACK)
for cx in (440, 584):
    d.ellipse(sc((cx - 28, 415)) + sc((cx + 28, 447)), fill=BLACK)

# cheek lines
stroke(bez((385, 470), (375, 520), (400, 560)), 10, BLACK)
stroke(bez((639, 470), (649, 520), (624, 560)), 10, BLACK)

# moustache (curled ends)
stroke(bez((512, 565), (450, 600), (405, 560)) + bez((405, 560), (390, 545), (388, 520))[1:], 26, BLACK)
stroke(bez((512, 565), (574, 600), (619, 560)) + bez((619, 560), (634, 545), (636, 520))[1:], 26, BLACK)

# smile
stroke(bez((415, 620), (512, 700), (609, 620)), 12, BLACK)

# goatee
stroke([(512, 700), (512, 765)], 20, BLACK)

img = img.resize((1024, 1024), Image.LANCZOS)
img.save(f"{out}/claude-personal-fawkes.png")
img.save(f"{out}/claude-personal-fawkes.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("ok")
