import json, sys, subprocess
import numpy as np
from faster_whisper import WhisperModel

audio = sys.argv[1]
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                     capture_output=True, check=True).stdout
pcm = np.frombuffer(raw, dtype=np.float32)
model = WhisperModel("base.en", device="cpu", compute_type="int8")
segments, info = model.transcribe(pcm, word_timestamps=True, language="en", vad_filter=False)
words = []
for seg in segments:
    for w in seg.words:
        words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)})
json.dump({"duration": len(pcm) / 16000, "words": words}, open("words.json", "w"), indent=1)
print(len(pcm) / 16000, len(words))
print(" ".join(f"{x['w']}@{x['s']}" for x in words))
