# short-form-video-pipeline

Scripts that turn a short text script into a finished vertical video (1080x1920, 30 fps, H.264/AAC) for YouTube Shorts, Instagram Reels and TikTok, with gates that stop a bad or over-budget build before money or time is spent.

These are the production scripts behind the vertical videos for the KANSIQ, BF Beauty Studio and KNS Solutions brands. They are called by the agent team in [multi-agent-content-ops](https://github.com/katherinesetaro/multi-agent-content-ops), and they never upload or post anything.

**Generation stack these scripts sit in:** clips come from Higgsfield, RunComfy (Seedance, Veo, Kling), Kie (Kling 2.6, client included here), LTX on Modal and a self-hosted Wan2GP deployment on Modal; images, edits, music and voice come from the Claude Code video toolkit (FLUX.2, Qwen-Edit, ACE-Step) and Fish Audio. Each run uses the cheapest tool that meets the bar, with a spend cap per video. Everything is driven from Claude Code.

**Status:** in use since October 2026. Tested on Windows 11, Python 3.11+, FFmpeg on PATH.

## Two builders

### 1. `shorts/`: script to word-timed Short

```
script.txt --> voice.py --> voice.mp3 --> transcribe.py --> words.json --> build_auto.py --> short.mp4
                (TTS)                    (word timestamps)               (render frames + mux)
```

| File | What it does |
|---|---|
| `voice.py` | Text to speech. Uses Fish Audio when `FISH_API_KEY` and `FISH_VOICE_ID` are set and the account has API credit, otherwise falls back to a free Microsoft neural voice through edge-tts. Brand names are swapped for their spoken form from `brand.json` (for example how to pronounce a wordmark). Keys are read only from environment variables. |
| `transcribe.py` | faster-whisper (`base.en`, CPU, int8) with word timestamps, written to `words.json`. |
| `build_auto.py` | Aligns the script's words to the Whisper tokens (difflib), then renders each scene with Pillow: words appear as they are spoken, `*word*` is highlighted, `[1/3]` shows a step label with progress dots, and a call-to-action pill appears on the exact spoken words. Text is kept inside the platform safe zone. |
| `thumbnail.py` | Vertical 1080x1920 cover, or a 1280x720 long-form thumbnail with `--wide`. |
| `make-short.ps1` | Runs the three steps in order. |

Script format: plain text, blank line = new scene. See [`examples/script.example.txt`](examples/script.example.txt).

```powershell
pip install -r requirements.txt
# put PlusJakartaSans.ttf (Google Fonts, OFL) in shorts/
.\shorts\make-short.ps1 -Script examples\script.example.txt -BrandJson examples\brand.example.json
```

### 2. `reels/`: stock or generated clips to a branded reel

| File | What it does |
|---|---|
| `build_reel.py` | One JSON spec (`cards`, `shots`, logo card, cover time, font, logo) to `reel.mp4`, `cover.png`, a contact sheet and `report.json`. Shots can be full-bleed 9:16 or a band on a blurred fill, with crop, slow motion, push-in, freeze and blur boxes. Hard gates: every text panel inside x165-915 / y270-1250, card count equals shot count, output spec checked. It replaced hand-written FFmpeg by an agent; that step had taken 33 of 47 minutes of a run. |
| `kie_clip.py` | Image-to-video clips on [Kie](https://kie.ai) (Kling 2.6 image-to-video), submitted in parallel and polled. A pre-flight gate runs before any paid call: source photo at least 1000 px, product prompts may not ask for motion on the product (pours, cream, hands) and must say the product stays unchanged, and a store photo must be given for comparison. Spend is tracked in a per-video ledger with a hard cap; at most 8 clips per run and no automatic retries. Writes a 1 fps sheet and a store-photo-vs-result sheet for each clip. |
| `shot_site.py` | Playwright phone-view screenshot of a live page with prices stripped, for screen-recording scenes. |

## Why the gates exist

Each gate was added after a real failure: a generated clip that redrew a product label, a reel whose text ran outside the safe zone, retries that kept spending on the same bad prompt. The scripts stop and say why instead of producing something that has to be caught later.

## Third-party services and libraries

| Component | License / terms | Used for |
|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | word timestamps |
| [edge-tts](https://github.com/rany2/edge-tts) | LGPL-3.0 | free fallback voice |
| [Pillow](https://python-pillow.org) | HPND | frame rendering |
| [Playwright](https://playwright.dev) | Apache-2.0 | page screenshots |
| [FFmpeg](https://ffmpeg.org) | LGPL/GPL | encode and mux |
| [Fish Audio API](https://fish.audio) | service, your own key | voice |
| [Kie API](https://kie.ai) | service, your own key | image-to-video |
| Plus Jakarta Sans | SIL OFL 1.1 | font (not included; download it) |

## License

MIT for the code in this repository. See [LICENSE](LICENSE).
