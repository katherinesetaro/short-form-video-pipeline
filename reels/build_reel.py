"""One-command vertical reel builder (BF Beauty Studio look; any brand via the spec colors).

Replaces hand-written ffmpeg by the builder agent (2026-10-16: that step took 33 of 47 minutes).
Usage:
    python build_reel.py reel.json            # build reel.mp4, cover.png, contact.png, report.json
    python build_reel.py --sheet clip.mp4     # 1 frame/s contact sheet of one clip (for label checks)

reel.json (paths relative to the json file's folder):
{
  "cards":  [["line 1", "line 2", 2], ...],            # one card per shot; 3rd value = line the accent rule sits under
  "shots":  [{"src": "clips/c1.mp4", "ss": 0, "dur": 4.0,
              "speed": 1.0,          # >1 = slow-mo (source seconds used = dur / speed)
              "layout": "band",      # "full" (9:16 clip, full bleed) or "band" (square/landscape on blurred fill)
              "crop": "1204:1204:200:0",   # optional ffmpeg crop w:h:x:y applied to the source first
              "zoom": false,         # slow 1.0 -> 1.15 push-in (end cards)
              "hold": 0,             # seconds to freeze the last frame
              "blur": [[x, y, w, h]] # source-pixel boxes to blur (garbled small print on AI labels)
             }, ...],
  "logo_card": 5, "cover_t": 2.5,
  "font": "fonts/bodoni.ttf", "logo": "BF_circle_512.png"
}
Hard gates (the build stops if any fails): every card's panel and ink inside x165-915, y270-1250;
card count == shot count; output 1080x1920 30 fps H.264 + AAC. Nothing is uploaded or posted.
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

SAFE = (165, 270, 915, 1250)  # inside the universal box x150-930 / y270-1250 with margin
INK, COPPER, IVORY = (32, 26, 26), (165, 108, 99), (247, 242, 238)


def ff(args):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg failed:\n" + r.stderr[-2000:])


def sheet(clip, out, fps="1", cols=5):
    ff(["-i", clip, "-vf", f"fps={fps},scale=270:-1,tile={cols}x4", "-frames:v", "1", out])


def make_card(path, i, l1, l2, acc, font_path, logo_path, with_logo):
    if not l1 and not l2 and not with_logo:  # ["", "", 0] = no card on this shot (e.g. a clean product end shot)
        Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)).save(path)
        print(f"CARD {i}: none")
        return {"card": i, "font": 0, "box": None}
    def font(sz):
        f = ImageFont.truetype(font_path, sz)
        try:
            f.set_variation_by_name("SemiBold")
        except Exception:
            pass
        return f
    sz = 76
    while True:
        f = font(sz)
        w = max(f.getlength(l1), f.getlength(l2))
        if w <= 636 or sz <= 40:
            break
        sz -= 2
    padx, pady, lh, rule_h, rule_gap = 56, 44, int(sz * 1.28), 5, 14
    H = pady + 2 * lh + rule_h + rule_gap + pady - 10 + (96 + 22 if with_logo else 0)
    PW = min(int(w + 2 * padx), 750)
    px, py = 540 - PW // 2, 285
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((px, py, px + PW, py + H), 34, fill=IVORY + (217,))
    y = py + pady
    for n, line in enumerate((l1, l2), 1):
        x = 540 - f.getlength(line) / 2
        d.text((x, y), line, font=f, fill=INK + (255,))
        bb = d.textbbox((x, y), line, font=f)
        y += lh
        if n == acc:
            ry = bb[3] + 14
            d.rectangle((455, ry, 625, ry + rule_h), fill=COPPER + (255,))
            y += rule_h + rule_gap
    if with_logo:
        lg = Image.open(logo_path).convert("RGBA").resize((96, 96), Image.LANCZOS)
        img.alpha_composite(lg, (492, py + H - 120))
    a = img.getchannel("A").getbbox()
    ok = SAFE[0] <= a[0] and SAFE[1] <= a[1] and a[2] <= SAFE[2] and a[3] <= SAFE[3]
    print(f"CARD {i}: {sz}px  box {a}  inside safe box: {ok}")
    if not ok:
        sys.exit(f"STOP: card {i} leaves the safe box {SAFE}. Shorten the line.")
    img.save(path)
    return {"card": i, "font": sz, "box": a}


def feather(path):
    m = Image.new("L", (1080, 1080), 255)
    d = ImageDraw.Draw(m)
    for k in range(80):
        v = int(255 * k / 80)
        d.line((0, k, 1080, k), fill=v)
        d.line((0, 1079 - k, 1080, 1079 - k), fill=v)
    m.save(path)


def segment(tmp, n, s, base, card_png, feather_png):
    src = os.path.join(base, s["src"])
    speed = float(s.get("speed", 1.0))
    dur = float(s["dur"])
    hold = float(s.get("hold", 0))
    t_in = (dur - hold) / speed + 0.1
    pre = ""
    for k, (x, y, w, h) in enumerate(s.get("blur", [])):  # blur boxes in source pixels
        t = f"{n}_{k}"
        pre += f"split[m{t}][s{t}];[s{t}]crop={w}:{h}:{x}:{y},gblur=sigma=6[b{t}];[m{t}][b{t}]overlay={x}:{y},"
    pre += f"setpts={speed}*PTS,fps=30,"
    if hold:
        pre += f"tpad=stop_mode=clone:stop_duration={hold},"
    if s.get("crop"):
        pre += f"crop={s['crop']},"
    out = os.path.join(tmp, f"seg{n}.mp4")
    if s.get("layout", "band") == "full":
        vf = (f"[0:v]{pre}scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1[v];"
              f"[v][1:v]overlay=0:0,format=yuv420p[o]")
        ins = ["-ss", str(s.get("ss", 0)), "-t", str(t_in), "-i", src, "-i", card_png]
    else:
        bg = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30,eq=brightness=-0.1"
        if s.get("zoom"):
            fg = ("scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,scale=1920:1920,"
                  "zoompan=z='1+0.15*on/(30*%s)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1080:fps=30" % dur)
        else:
            fg = "scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080"
        vf = (f"[0:v]{pre}split[a][b];[a]{bg}[bg];[b]{fg},format=rgba[f];[2:v]format=gray[m];"
              f"[f][m]alphamerge[fa];[bg][fa]overlay=0:600,setsar=1[v];[v][1:v]overlay=0:0,format=yuv420p[o]")
        ins = ["-ss", str(s.get("ss", 0)), "-t", str(t_in), "-i", src, "-i", card_png, "-loop", "1", "-i", feather_png]
    ff(ins + ["-filter_complex", vf, "-map", "[o]", "-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p",
              "-crf", "16", "-preset", "medium", "-r", "30", out])
    return out


def build(spec_path):
    base = os.path.dirname(os.path.abspath(spec_path))
    spec = json.load(open(spec_path, encoding="utf-8"))
    cards, shots = spec["cards"], spec["shots"]
    if len(cards) != len(shots):
        sys.exit("STOP: need one card per shot")
    tmp = tempfile.mkdtemp(prefix="reel_")
    fpng = os.path.join(tmp, "feather.png")
    feather(fpng)
    report = []
    segs = []
    for n, (c, s) in enumerate(zip(cards, shots), 1):
        cp = os.path.join(tmp, f"card{n}.png")
        report.append(make_card(cp, n, c[0], c[1], c[2], os.path.join(base, spec.get("font", "fonts/bodoni.ttf")),
                                os.path.join(base, spec.get("logo", "BF_circle_512.png")), n == spec.get("logo_card", len(cards))))
        segs.append(segment(tmp, n, s, base, cp, fpng))
        print(f"shot {n} rendered")
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p.replace(os.sep, '/')}'\n" for p in segs))
    reel = os.path.join(base, "reel.mp4")
    ff(["-f", "concat", "-safe", "0", "-i", lst, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v",
        "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-r", "30", "-c:a", "aac", "-b:a", "64k",
        "-shortest", "-movflags", "+faststart", reel])
    ff(["-ss", str(spec.get("cover_t", 2.5)), "-i", reel, "-frames:v", "1", os.path.join(base, "cover.png")])
    sheet(reel, os.path.join(base, "contact.png"))
    json.dump({"cards": report, "seconds": sum(float(s["dur"]) for s in shots)}, open(os.path.join(base, "report.json"), "w"), indent=1)
    print("DONE:", reel)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--sheet":
        out = os.path.splitext(sys.argv[2])[0] + "_sheet.jpg"
        sheet(sys.argv[2], out)
        print(out)
    elif len(sys.argv) == 2:
        build(sys.argv[1])
    else:
        print(__doc__)
