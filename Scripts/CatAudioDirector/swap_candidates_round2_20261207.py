"""SFX swap round 2 (2026-12-07): new CC0 candidates for 촛불 표식 (Mark_Apply/Remove) and Portal_Enter.
Mark_Remove also gets reversed Mark_Apply candidates (the user liked the reversed idea of the old one).
In:  SFX_Swap_20261207/round2/{shortlist.json,res*.json} + previews/<id>.mp3
Out: Listen_20261207/swap2/<Item>__<id>[r].wav + swap2.json"""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector"
SRC = ROOT / "SFX_Swap_20261207"; OUT = ROOT / "Listen_20261207/swap"; SR = 44100

def decode(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, 2)

def prep(x, maxlen, rev=False):
    if rev: x = x[::-1]
    env = np.abs(x).max(1); thr = env.max() * 0.03
    on = np.argmax(env > thr); s = max(0, on - int(.008 * SR))
    x = x[s:s + int(maxlen * SR)].copy()
    tail = min(len(x) // 3, int(.12 * SR)); x[-tail:] *= np.linspace(1, 0, tail)[:, None] ** 2
    x[:32] *= np.linspace(0, 1, 32)[:, None]
    return x / (np.abs(x).max() + 1e-9) * 10 ** (-3 / 20)

def write(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


import sys
RN = sys.argv[1] if len(sys.argv) > 1 else "2"  # round number: round<N>/ -> Listen swap<N>/
OUT = SRC.parent / f"Listen_20261207/swap{RN}"; R2 = SRC / f"round{RN}"
MAXLEN = {"Mark_Apply": .9, "Mark_Remove": 1.0, "Portal_Enter": 4.5}
meta = {}
for f in [p.name for p in R2.glob("res*.json")]:
    for d in json.load(open(R2 / f, encoding="utf-8")).values():
        for l in d.values():
            for r in (l if isinstance(l, list) else []): meta[r["id"]] = r
OUT.mkdir(parents=True, exist_ok=True)
sl = json.load(open(R2 / "shortlist.json")); page = {}
for item, ids in sl.items():
    page[item] = []
    for i in ids:
        x = prep(decode(SRC / f"previews/{i}.mp3"), MAXLEN[item]); write(OUT / f"{item}__{i}.wav", x)
        page[item].append({"id": i, "file": f"{item}__{i}.wav", "title": meta[i]["title"], "author": meta[i]["user"], "dur": round(len(x) / 44100, 2)})
for i in sl["Mark_Apply"]:
    x = prep(decode(SRC / f"previews/{i}.mp3"), MAXLEN["Mark_Remove"], rev=True); write(OUT / f"Mark_Remove__{i}r.wav", x)
    page["Mark_Remove"].append({"id": i + "r", "file": f"Mark_Remove__{i}r.wav", "title": meta[i]["title"] + " (역재생)", "author": meta[i]["user"], "dur": round(len(x) / 44100, 2)})
json.dump(page, open(OUT / f"swap{RN}.json", "w", encoding="utf-8"), ensure_ascii=False)
print({k: len(v) for k, v in page.items()})
