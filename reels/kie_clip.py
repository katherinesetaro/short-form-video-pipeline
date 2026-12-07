"""Make image-to-video clips on Kie from REAL store photos, in parallel, from one command.

Key: env var KIE_API_KEY (never in a file).
Docs read 2026-10-16: docs.kie.ai/market/kling/image-to-video (POST /api/v1/jobs/createTask,
model "kling-2.6/image-to-video", input {prompt, image_urls, sound, duration}),
docs.kie.ai/file-upload-api/upload-file-stream (free upload, files deleted after 24 h).

Usage:
    python kie_clip.py shots.json
shots.json (paths relative to the json file):
{"clips": [{"name": "c1", "image": "product/store4.webp", "crop": "9:16", "focus_x": 0.42,
            "prompt": "Locked-off static camera ...", "duration": "5"}, ...]}
- "crop": "9:16" cuts a vertical frame around focus_x (0..1) BEFORE upload, so the clip comes back vertical.
- All clips are submitted at once, then polled; each lands in clips/<name>.mp4 with a 1 fps sheet clips/<name>_sheet.jpg.
- Hard cap: 8 clips per run; no automatic retries (look at the sheets, then re-run only the bad one).
Prints credits before/after so the report can state the real cost.
"""
import json, os, sys, time, subprocess, urllib.request
from PIL import Image

API = "https://api.kie.ai/api/v1"
UPLOAD = "https://kieai.redpandaai.co/api/file-stream-upload"
KEY = os.environ.get("KIE_API_KEY") or sys.exit("KIE_API_KEY not set")
H = {"Authorization": f"Bearer {KEY}"}


def req(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={**H, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=60))


def credits():
    return req("GET", API + "/chat/credit").get("data")


def upload(path):
    out = subprocess.run(["curl", "-s", UPLOAD, "-H", f"Authorization: Bearer {KEY}", "-F", f"file=@{path}",
                          "-F", "uploadPath=bf/reels", "-F", f"fileName={os.path.basename(path)}"],
                         capture_output=True, text=True).stdout
    j = json.loads(out)
    if not j.get("success"):
        sys.exit("upload failed: " + out[:300])
    return j["data"]["downloadUrl"]


def prep(base, c):
    src = os.path.join(base, c["image"])
    im = Image.open(src).convert("RGB")
    if c.get("crop") == "9:16":
        w, h = im.size
        cw = min(w, int(h * 9 / 16))
        ch = int(cw * 16 / 9)
        cx = int(w * float(c.get("focus_x", 0.5)))
        x0 = max(0, min(w - cw, cx - cw // 2))
        y0 = max(0, (h - ch) // 2)
        im = im.crop((x0, y0, x0 + cw, y0 + ch))
    if max(im.size) < 1280:  # small store photos: upscale so the model has detail
        s = 1280 / max(im.size)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    os.makedirs(os.path.join(base, "clips"), exist_ok=True)
    out = os.path.join(base, "clips", c["name"] + "_in.jpg")
    im.save(out, quality=95)
    return out


# PRE-FLIGHT GATE (2026-10-22: "serious checks before these get drafted", several paid attempts per clip).
# Nothing is submitted (no money spent) unless every clip passes. Lessons from 10-16..10-22 HELD reels:
# small store photos upscaled = soft or redrawn labels; prompts with pours/cream/hands-on-product = fabricated product.
MIN_SRC_PX = 1000  # longest side of the SOURCE photo before any crop or upscale
BANNED_PRODUCT_WORDS = ["pour", "splash", "drip", "squeeze", "ooze", "liquid", "cream", "droplet", "drop of",
                        "needle", "open the", "opens", "pump", "apply", "applies", "spread", "melt", "swatch"]
REQUIRED_PRODUCT_WORDS = ["unchanged", "stays exactly", "does not change"]


def preflight(base, clips):
    problems = []
    for c in clips:
        n = c.get("name", "?")
        src = os.path.join(base, c.get("image", ""))
        if not os.path.exists(src):
            problems.append(f"{n}: image not found: {src}")
            continue
        w, h = Image.open(src).size
        if max(w, h) < MIN_SRC_PX and not c.get("allow_small"):
            problems.append(f"{n}: source photo is {w}x{h}; needs {MIN_SRC_PX}px+ on the long side (find a sharper store/brand photo)")
        p = c.get("prompt", "").lower()
        if c.get("kind", "product") == "product":
            bad = [b for b in BANNED_PRODUCT_WORDS if b in p]
            if bad:
                problems.append(f"{n}: product prompt asks for {bad}; motion must go around the product, never on it")
            if not any(r in p for r in REQUIRED_PRODUCT_WORDS):
                problems.append(f"{n}: product prompt must say the product stays unchanged (e.g. 'the bottle and label stay exactly unchanged')")
            if not c.get("store_photo"):
                problems.append(f"{n}: add \"store_photo\": the live-store image to compare the result against")
        if len(p) < 60:
            problems.append(f"{n}: prompt too short to control the shot; describe camera move, light, background, and what must not change")
    return problems


def compare_sheet(base, c):
    """Store photo next to 4 frames of the result, so the run can check label, cap, shape before building."""
    clip = os.path.join(base, "clips", c["name"] + ".mp4")
    out = os.path.join(base, "clips", c["name"] + "_vs_store.jpg")
    ref = os.path.join(base, c["store_photo"])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ref, "-i", clip, "-filter_complex",
                    "[0]scale=-2:640[r];[1]fps=0.8,scale=-2:640,tile=4x1[f];[r][f]hstack", "-frames:v", "1", out])
    return out


MAX_USD = 3.00  # 2026-10-17: hard cap per video, all runs and retries for one job folder combined
EST_USD = {"5": 0.28, "10": 0.55}  # Kling 2.6 no sound; other models are checked against real credits in the ledger


def main(spec_path):
    base = os.path.dirname(os.path.abspath(spec_path))
    clips = json.load(open(spec_path, encoding="utf-8"))["clips"]
    if len(clips) > 8:
        sys.exit("STOP: max 8 clips per run")
    probs = preflight(base, clips)
    if probs:
        sys.exit("STOP: pre-flight failed, nothing submitted, $0 spent:\n  " + "\n  ".join(probs))
    print("pre-flight: all clips pass")
    ledger = os.path.join(base, "kie_spend.json")  # spend so far for this video, survives re-runs
    spent = json.load(open(ledger)).get("usd", 0.0) if os.path.exists(ledger) else 0.0
    est = sum(EST_USD.get(str(c.get("duration", "5")), 0.55) for c in clips)
    if spent + est > MAX_USD:
        sys.exit(f"STOP: budget. Spent ${spent:.2f} + this run ~${est:.2f} > ${MAX_USD:.2f} cap per video. "
                 "Use fewer or 5 s clips, or finish with the clips you have.")
    before = credits()
    print("credits before:", before)
    tasks = {}
    for c in clips:
        url = upload(prep(base, c))
        body = {"model": c.get("model", "kling-2.6/image-to-video"),
                "input": {"prompt": c["prompt"], "image_urls": [url], "sound": False,
                          "duration": str(c.get("duration", "5"))}}
        j = req("POST", API + "/jobs/createTask", body)
        tid = (j.get("data") or {}).get("taskId")
        if not tid:
            print(c["name"], "REJECTED:", j)
            continue
        tasks[c["name"]] = tid
        print(c["name"], "submitted", tid)
    t0 = time.time()
    while tasks and time.time() - t0 < 900:  # 15 min hard stop
        time.sleep(15)
        for name, tid in list(tasks.items()):
            d = req("GET", f"{API}/jobs/recordInfo?taskId={tid}").get("data") or {}
            st = d.get("state")
            if st == "success":
                urls = json.loads(d.get("resultJson") or "{}").get("resultUrls") or []
                out = os.path.join(base, "clips", name + ".mp4")
                urllib.request.urlretrieve(urls[0], out)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "fps=1,scale=270:-1,tile=5x1",
                                "-frames:v", "1", os.path.join(base, "clips", name + "_sheet.jpg")])
                cc = next((x for x in clips if x["name"] == name), {})
                if cc.get("store_photo"):
                    print(name, "CHECK BEFORE USE:", compare_sheet(base, cc), "(store photo on the left: label, cap, shape must match)")
                print(name, "DONE", out)
                del tasks[name]
            elif st == "fail":
                print(name, "FAILED:", d.get("failMsg"))
                del tasks[name]
    for name in tasks:
        print(name, "TIMED OUT (15 min)")
    after = credits()
    used = (before - after) * 0.005
    json.dump({"usd": round(spent + used, 2)}, open(ledger, "w"))
    print(f"credits after: {after}  used: {before - after}  (~${used:.2f})  video total: ${spent + used:.2f} of ${MAX_USD:.2f}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--check":  # gate only (use before ANY paid generation, incl. RunComfy)
        b = os.path.dirname(os.path.abspath(sys.argv[2]))
        pr = preflight(b, json.load(open(sys.argv[2], encoding="utf-8"))["clips"])
        sys.exit("STOP:\n  " + "\n  ".join(pr)) if pr else print("pre-flight: all clips pass")
    elif len(sys.argv) == 2:
        main(sys.argv[1])
    else:
        print(__doc__)
