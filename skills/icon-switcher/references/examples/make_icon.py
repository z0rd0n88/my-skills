import sys
from PIL import Image, ImageDraw

out = sys.argv[1]
S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

TEAL = (18, 120, 126, 255)
CREAM = (250, 240, 220, 255)
DARK = (60, 45, 35, 255)
ORANGE = (232, 118, 52, 255)
AMBER = (255, 196, 54, 255)

# background
d.rounded_rectangle((32, 32, S - 32, S - 32), radius=220, fill=TEAL)

# handle
d.rounded_rectangle((372, 250, 652, 400), radius=50, outline=CREAM, width=40)

# body
d.rounded_rectangle((180, 340, 844, 780), radius=70, fill=CREAM)

# seam band
d.rectangle((180, 520, 844, 556), fill=DARK)

# clasp
d.rounded_rectangle((452, 490, 572, 590), radius=24, fill=ORANGE)
d.ellipse((494, 524, 530, 560), fill=DARK)

# 4-point spark, top right
cx, cy, r, w = 800, 230, 120, 26
d.polygon([(cx, cy - r), (cx + w, cy - w), (cx + r, cy), (cx + w, cy + w),
           (cx, cy + r), (cx - w, cy + w), (cx - r, cy), (cx - w, cy - w)], fill=AMBER)

img.save(f"{out}/claude-work.png")
img.save(f"{out}/claude-work.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("ok")
