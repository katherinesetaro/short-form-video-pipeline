"""KANSIQ cover / thumbnail. Margins follow PLATFORM_SPECS.md.

VERTICAL (default, for Shorts / Reels / TikTok / Facebook Reels covers): 1080x1920.
    python thumbnail.py "ONE FOLLOW-UP IS *NOT* A STRATEGY" out.png
LONG-FORM YouTube (only when asked): 1280x720 JPG under 2 MB.
    python thumbnail.py "HOW TO WIN *BIGGER* CLIENTS" out.jpg --wide
*word* = gold. The KANSIQ wordmark appears ONCE (top). Do not make wide thumbnails for vertical videos.
"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if a != "--wide"]
WIDE = "--wide" in sys.argv
text, out = args[0], args[1]
import json
BRAND = json.load(open(os.environ.get("BRAND_JSON", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "brand.example.json")), encoding="utf-8"))
BG, WHITE, GOLD = (tuple(BRAND["colors"][k]) for k in ("bg", "text", "accent"))
GLOW = tuple(BRAND["colors"]["glow"])
MARK = " ".join(BRAND["wordmark"].replace(" ", "  "))

def font(size):
    f = ImageFont.truetype(HERE + "/PlusJakartaSans.ttf", size)
    try: f.set_variation_by_axes([800])
    except Exception: pass
    return f

if WIDE:
    W, H = 1280, 720
    # 5% margin top/left, and keep the bottom-right ~12% clear (YouTube duration badge); 8% bottom
    box = (64, 40, W - 64, H - 58)
    maxsize, wm_y = 130, None
else:
    W, H = 1080, 1920
    # universal vertical safe zone: top 270, bottom 670, sides 150 (also inside the 3:4 grid crop)
    box = (150, 270, W - 150, H - 670)
    maxsize, wm_y = 150, 270 + 10

bg = Image.new("RGB", (W, H), BG)
cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
r = int(min(W, H) * 0.42)
glow = Image.new("RGB", (W, H), (0, 0, 0))
ImageDraw.Draw(glow).ellipse((cx - r, cy - r, cx + r, cy + r), fill=GLOW)
glow = glow.filter(ImageFilter.GaussianBlur(int(min(W, H) * 0.2)))
img = Image.fromarray(np.clip(np.asarray(bg, dtype="int16") + np.asarray(glow, dtype="int16"), 0, 255).astype("uint8"))
d = ImageDraw.Draw(img)

words = [(w.replace("*", "").replace("_", " ").upper(), "*" in w) for w in text.split()]  # "_" joins words that must stay together
avail_w = box[2] - box[0]
avail_h = (box[3] - box[1]) - (110 if not WIDE else 0)   # room for the wordmark on vertical
for size in range(maxsize, 40, -4):
    F = font(size); lh = int(size * 1.17); sp = d.textlength(" ", font=F)
    lines, cur, cw = [], [], 0
    for w, g in words:
        wl = d.textlength(w, font=F)
        if cur and cw + sp + wl > avail_w:
            lines.append(cur); cur, cw = [], 0
        cw += (sp if cur else 0) + wl; cur.append((w, g, wl))
    lines.append(cur)
    widest = max(sum(x[2] for x in ln) + sp * (len(ln) - 1) for ln in lines)
    if widest <= avail_w and len(lines) * lh <= avail_h:
        break

top = box[1] + (110 if not WIDE else 0)
y = top + (avail_h - len(lines) * lh) / 2
for ln in lines:
    lw = sum(x[2] for x in ln) + sp * (len(ln) - 1)
    x = (W - lw) / 2
    for w, g, wl in ln:
        d.text((x, y), w, font=F, fill=GOLD if g else WHITE); x += wl + sp
    y += lh
if not WIDE:
    FS = font(46); mark = MARK
    d.text(((W - d.textlength(mark, font=FS)) / 2, wm_y), mark, font=FS, fill=GOLD)
    d.rounded_rectangle((W / 2 - 70, y + 24, W / 2 + 70, y + 34), radius=5, fill=GOLD)
if WIDE:
    img = img.convert("RGB"); img.save(out, quality=92, optimize=True)
else:
    img.save(out)
print("saved", out, os.path.getsize(out), "bytes")
