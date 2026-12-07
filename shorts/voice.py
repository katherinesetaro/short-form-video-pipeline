"""Voiceover for a KANSIQ Short.

python voice.py script.txt out.mp3

Provider order (automatic):
 1. Fish Audio (your cloned voice) if FISH_API_KEY and FISH_VOICE_ID are set AND the account has API credit.
 2. Free Microsoft neural voice via edge-tts (no key, no credit) otherwise.
Force one with VOICE_PROVIDER=fish or VOICE_PROVIDER=edge. Edge voice: EDGE_VOICE (default en-US-AvaNeural).
The key is only read from environment variables, never from files.
"""
import asyncio, os, re, subprocess, sys, tempfile

import json
script, out = sys.argv[1], sys.argv[2]
SPOKEN = json.load(open(os.environ.get("BRAND_JSON", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "brand.example.json")), encoding="utf-8"))["spoken"]
scenes = []
for block in re.split(r"\n\s*\n", open(script, encoding="utf-8").read().strip()):
    block = " ".join(block.split())
    say = ""
    m = re.search(r"\|\s*pill=(.*?)\s*(\|\s*say=(.*))?$", block)
    if m:
        say = (m.group(3) or "").strip()
        block = block[:m.start()].strip()
    block = re.sub(r"^\[\d+/\d+(?::[^\]]+)?\]\s*", "", block).replace("*", "")
    for k, v in SPOKEN.items():
        block = re.sub(r"\b" + re.escape(k) + r"\b", v, block)
    scenes.append((block + " " + say).strip())

def fish():
    import requests
    key, voice = os.environ.get("FISH_API_KEY"), os.environ.get("FISH_VOICE_ID")
    if not key or not voice:
        return False, "FISH_API_KEY / FISH_VOICE_ID not set"
    sep = "\n\n[pause]\n\n" if os.environ.get("VOICE_TAGS") == "1" else "\n\n"
    r = requests.post("https://api.fish.audio/v1/tts",
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                               "model": os.environ.get("FISH_MODEL", "s2.1-pro")},
                      json={"text": sep.join(scenes), "reference_id": voice, "format": "mp3",
                            "sample_rate": 44100, "mp3_bitrate": 192}, stream=True, timeout=300)
    if r.status_code != 200:
        return False, f"Fish Audio error {r.status_code}"
    with open(out, "wb") as f:
        for chunk in r.iter_content(65536):
            f.write(chunk)
    return True, "fish"

def edge():
    import edge_tts
    voice = os.environ.get("EDGE_VOICE", "en-US-AvaNeural")
    tmp = tempfile.mkdtemp()
    parts = []
    gap = os.path.join(tmp, "gap.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.45", gap], check=True)

    async def run():
        for i, text in enumerate(scenes):
            mp3 = os.path.join(tmp, f"s{i}.mp3")
            await edge_tts.Communicate(text, voice, rate="-4%").save(mp3)
            wav = os.path.join(tmp, f"s{i}.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-ar", "44100", "-ac", "1", wav], check=True)
            parts.extend([wav, gap])
    asyncio.run(run())
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for p in parts[:-1]:
            f.write("file '" + p.replace("\\", "/") + "'\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c:a", "libmp3lame", "-b:a", "192k", out], check=True)
    return True, "edge:" + voice

prov = os.environ.get("VOICE_PROVIDER", "auto")
ok, info = (False, "")
if prov in ("auto", "fish"):
    try:
        ok, info = fish()
    except Exception as e:
        ok, info = False, f"fish failed: {e}"
    if not ok:
        print("Fish Audio not used:", info)
if not ok and prov != "fish":
    ok, info = edge()
if not ok:
    raise SystemExit("voice failed: " + info)
print("voice ok via", info, "->", out)
