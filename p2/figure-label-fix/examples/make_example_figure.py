#!/usr/bin/env python3
"""Draw a small EXAMPLE flowchart PNG with Pillow (labels with a typo, a symbol and an English term) so the
relabel workflow can be tried without any binary fixture. Usage: python3 make_example_figure.py out.png"""
import sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "scripts"))
import relabel
W, H = 1000, 420
im = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(im)
f = ImageFont.truetype(relabel.pick_font("Feature extraction")["file"], 26)
boxes = [(40, 150, 300, 250, "#cfe8f3", "Input image"), (370, 150, 630, 250, "#fde2c8", "Feature extracton"), (700, 150, 960, 250, "#e2f0d9", "Output map")]
for x0, y0, x1, y1, c, t in boxes:
    d.rounded_rectangle((x0, y0, x1, y1), 12, fill=c, outline="#333", width=2)
    tw = f.getlength(t)
    d.text(((x0 + x1 - tw) / 2, (y0 + y1) / 2 - 16), t, font=f, fill="black")
for xa, xb in ((300, 370), (630, 700)):
    d.line((xa + 4, 200, xb - 8, 200), fill="#333", width=3)
    d.polygon([(xb - 4, 200), (xb - 16, 192), (xb - 16, 208)], fill="#333")
g = ImageFont.truetype(relabel.pick_font("lambda = 0.5")["file"], 22)
d.text((420, 290), "lambda = 0.5", font=g, fill="#b00000")
im.save(sys.argv[1] if len(sys.argv) > 1 else "example.png", dpi=(150, 150))
print("EXAMPLE figure written")
