"""Build a KANSIQ vertical Short from a script file + voiceover audio.

python build_auto.py script.txt voice.mp3 out.mp4
Run from the work folder that contains words.json (made by transcribe.py).

Script file format (blank line = new scene):
  *word*            gold highlight
  [1/3] ...         scene shows "FOLLOW-UP 1 OF 3" with progress dots
  |pill=kansiq.com|say=Find it at Kahnzeek dot com.     (last scene only; the pill appears when the
                    'say' words are spoken; the say words are not shown as text)
"""
import difflib, json, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
SCRIPT, AUDIO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS = 1080, 1920, 30
BRAND = json.load(open(__import__("os").environ.get("BRAND_JSON", __import__("os").path.join(HERE, "..", "examples", "brand.example.json")), encoding="utf-8"))
_c = BRAND["colors"]
BG, WHITE, DIM, GOLD, NAVY_TXT = (tuple(_c[k]) for k in ("bg", "text", "dim", "accent", "on_accent"))
GLOW = tuple(_c["glow"])
WORDMARK = BRAND["wordmark"]
STEP_LABEL = BRAND.get("step_label", "STEP")
BRAND_SPOKEN = BRAND["spoken"]

data = json.load(open("words.json"))
DUR = data["duration"]
tok = []
for w in data["words"]:
    if w["w"].startswith("-") and tok:
        tok[-1]["e"] = w["e"]
    else:
        tok.append(dict(w))

def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower().split("-")[0])

# ---- parse script into scenes ----
scenes = []
for block in re.split(r"\n\s*\n", open(SCRIPT, encoding="utf-8").read().strip()):
    block = " ".join(block.split())
    pill = say = label = None
    m = re.search(r"\|\s*pill=(.*?)\s*(\|\s*say=(.*))?$", block)
    if m:
        pill, say = m.group(1).strip(), (m.group(3) or "").strip()
        block = block[:m.start()].strip()
    m = re.match(r"\[(\d+)/(\d+)(?::([^\]]+))?\]\s*", block)
    if m:
        label = (int(m.group(1)), int(m.group(2)), (m.group(3) or STEP_LABEL).upper())
        block = block[m.end():]
    words, gold = [], set()
    for raw in block.split(" "):
        g = raw.startswith("*") or raw.endswith("*") or ("*" in raw)
        words.append(raw.replace("*", ""))
        if g:
            gold.add(len(words) - 1)
    scenes.append(dict(words=words, gold=gold, label=label, pill=pill, say=say.split() if say else []))

# ---- align script words to whisper tokens ----
seq = []  # (scene index, word index or 'say', normalized spoken word)
for si, sc in enumerate(scenes):
    for wi, wd in enumerate(sc["words"]):
        bare = re.sub(r"[^A-Za-z]", "", wd)
        spoken = next((v for k, v in BRAND_SPOKEN.items() if bare.upper() == k.upper()), wd)
        seq.append((si, wi, norm(spoken)))
    for wd in sc["say"]:
        seq.append((si, "say", norm(wd)))
a = [x[2] for x in seq]
b = [norm(t["w"]) for t in tok]
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
start = [None] * len(a)
for blk in sm.get_matching_blocks():
    for k in range(blk.size):
        start[blk.a + k] = tok[blk.b + k]["s"]
known = [i for i, s in enumerate(start) if s is not None]
if not known:
    raise SystemExit("could not align script to audio")
first_t, last_t = tok[0]["s"], tok[-1]["s"]
for i in range(len(a)):
    if start[i] is not None:
        continue
    lo = max((k for k in known if k < i), default=None)
    hi = min((k for k in known if k > i), default=None)
    t0, i0 = (start[lo], lo) if lo is not None else (first_t, -1)
    t1, i1 = (start[hi], hi) if hi is not None else (last_t, len(a))
    start[i] = t0 + (t1 - t0) * (i - i0) / (i1 - i0)
for sc in scenes:
    sc["ts"], sc["say_ts"] = [], []
for (si, wi, _), s in zip(seq, start):
    (scenes[si]["say_ts"] if wi == "say" else scenes[si]["ts"]).append(s)
print("aligned", len(known), "of", len(a), "words exactly")

# ---- drawing ----
def font(size, wght=800):
    f = ImageFont.truetype(HERE + "/PlusJakartaSans.ttf", size)
    try:
        f.set_variation_by_axes([wght])
    except Exception:
        pass
    return f
F_MAIN, F_LABEL, F_MARK, F_PILL = font(108), font(40), font(38), font(76)

bg = Image.new("RGB", (W, H), BG)
glow = Image.new("RGB", (W, H), (0, 0, 0))
ImageDraw.Draw(glow).ellipse((140, 560, 940, 1360), fill=tuple(int(v * 0.8) for v in GLOW))
glow = glow.filter(ImageFilter.GaussianBlur(220))
bg = Image.fromarray(np.clip(np.asarray(bg, dtype="int16") + np.asarray(glow, dtype="int16"), 0, 255).astype("uint8"))

def lerp(x, y, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(x[i] + (y[i] - x[i]) * t) for i in range(3))
def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3

probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
# Universal vertical safe zone (see PLATFORM_SPECS.md): top 270, bottom 670, left/right 150 on a 1080x1920 canvas.
SAFE_TOP, SAFE_BOTTOM, SAFE_L, SAFE_R = 270, H - 670, 150, W - 150
MAXW = SAFE_R - SAFE_L
CA_TOP, CA_BOT = SAFE_TOP + 100, SAFE_BOTTOM   # wordmark lives in the first 100 px of the safe box
LABEL_H, PILL_BLOCK = 150, 190
for i, sc in enumerate(scenes):
    for size in range(100, 60, -4):
        F = font(size)
        lh = int(size * 1.28)
        space = probe.textlength(" ", font=F)
        lines, cur, curw = [], [], 0
        for wi, wd in enumerate(sc["words"]):
            wl = probe.textlength(wd, font=F)
            if cur and curw + space + wl > MAXW:
                lines.append(cur); cur, curw = [], 0
            curw += (space if cur else 0) + wl
            cur.append((wi, wd, wl))
        lines.append(cur)
        need = (LABEL_H if sc["label"] else 0) + len(lines) * lh + (PILL_BLOCK if sc["pill"] else 0)
        if need <= CA_BOT - CA_TOP and max(sum(x[2] for x in ln) + space * (len(ln) - 1) for ln in lines) <= MAXW:
            break
    sc["font"] = F
    y_start = CA_TOP + ((CA_BOT - CA_TOP) - need) / 2
    sc["label_y"] = y_start
    y0 = y_start + (LABEL_H if sc["label"] else 0)
    sc["y0"], sc["pos"] = y0, {}
    sc["pill_y"] = y0 + len(lines) * lh + 50
    for li, ln in enumerate(lines):
        lw = sum(x[2] for x in ln) + space * (len(ln) - 1)
        x = (W - lw) / 2
        for wi, wd, wl in ln:
            sc["pos"][wi] = (x, y0 + li * lh)
            x += wl + space
    sc["t0"] = sc["ts"][0] - 0.2
for i, sc in enumerate(scenes):
    sc["t1"] = scenes[i + 1]["t0"] if i + 1 < len(scenes) else DUR + 1

def centered(d, text, f, y, fill, spacing=0):
    tw = sum(d.textlength(c, font=f) for c in text) + spacing * (len(text) - 1) if spacing else d.textlength(text, font=f)
    x = (W - tw) / 2
    if spacing:
        for c in text:
            d.text((x, y), c, font=f, fill=fill); x += d.textlength(c, font=f) + spacing
    else:
        d.text((x, y), text, font=f, fill=fill)

def frame(t):
    img = bg.copy(); d = ImageDraw.Draw(img)
    centered(d, WORDMARK, F_MARK, SAFE_TOP + 15, lerp(BG, GOLD, 0.9), spacing=10)
    sc = next((s for s in scenes if s["t0"] <= t < s["t1"]), scenes[-1])
    fin = ease((t - sc["t0"]) / 0.3)
    fout = 1 - ease((t - (sc["t1"] - 0.15)) / 0.15) if sc is not scenes[-1] else 1
    vis, rise = min(fin, fout), (1 - fin) * 40
    if sc["label"]:
        n, m, word = sc["label"]
        centered(d, f"{word} {n} OF {m}", F_LABEL, sc["label_y"] + 5 + rise, lerp(BG, GOLD, vis), spacing=6)
        for k in range(m):
            cx = W / 2 + (k - (m - 1) / 2) * 54
            col = GOLD if k < n else (40, 58, 92)
            cy = sc["label_y"] + 100 + rise
            d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=lerp(BG, col, vis))
    for wi, wd in enumerate(sc["words"]):
        x, y = sc["pos"][wi]
        on = ease((t - (sc["ts"][wi] - 0.03)) / 0.14)
        col = lerp(BG, lerp(DIM, GOLD if wi in sc["gold"] else WHITE, on), vis)
        d.text((x, y + rise), wd, font=sc["font"], fill=col)
    if sc["pill"] and sc is scenes[-1]:
        pt = sc["say_ts"][0] if sc["say_ts"] else sc["ts"][-1]
        if t >= pt:
            pin = ease((t - pt) / 0.3)
            tw = d.textlength(sc["pill"], font=F_PILL)
            pw, ph = tw + 120, 140
            px, py = (W - pw) / 2, sc["pill_y"] + (1 - pin) * 40
            d.rounded_rectangle((px, py, px + pw, py + ph), radius=70, fill=lerp(BG, GOLD, pin))
            d.text((px + 60, py + 26), sc["pill"], font=F_PILL, fill=lerp(GOLD, NAVY_TXT, pin))
    return img

p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                      "-i", AUDIO, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                      "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{DUR:.3f}",
                      "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for i in range(int(DUR * FPS)):
    p.stdin.write(frame(i / FPS).tobytes())
p.stdin.close(); p.wait()
print("rendered ->", OUT)
