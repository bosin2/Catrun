"""SFX swap round 1 (2026-12-07): trim + level-match the CC0 previews so they can be compared side by side.
In:  Saved/CatAudioDirector/SFX_Swap_20261207/{shortlist.json,previews/}
Out: Saved/CatAudioDirector/Listen_20261207/swap/<Item>__<id>.wav + swap.json (page data)."""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector"
SRC = ROOT / "SFX_Swap_20261207"; OUT = ROOT / "Listen_20261207/swap"; SR = 44100
MAXLEN = {"CatBell": 1.8, "Basket_Enter": 1.0, "Basket_Exit": 1.0, "Armor_Crouch": 1.0, "Armor_Lift": 1.4, "Armor_Grab": .9,
          "Door_Slam": 2.8, "Statue_Push_Loop": 6, "Statue_Lock": 1.8, "Portcullis_Lower_Loop": 6, "Chain_Pull": 1.8,
          "Lock_Release": 1.2, "FinalGate_Move_Loop": 7, "FinalGate_Stop": 3, "Mark_Apply": .8, "Mark_Remove": 1.0,
          "Portal_Depart": .6, "Portal_Enter": 4, "Portal_Arrive": 4, "Portal_Close": .6, "UI_Select": .3,
          "UI_Confirm": 1.0, "UI_Cancel": .7, "UI_Invalid": .6}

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

OUT.mkdir(parents=True, exist_ok=True)
sl = json.load(open(SRC / "shortlist.json")); prov = json.load(open(SRC / "previews/provenance.json", encoding="utf-8"))
page = {}
for item, ids in sl.items():
    page[item] = []
    for i in ids:
        x = prep(decode(SRC / f"previews/{i}.mp3"), MAXLEN[item]); write(OUT / f"{item}__{i}.wav", x)
        p = prov[i]; page[item].append({"id": i, "file": f"{item}__{i}.wav", "title": p["title"], "author": p["author"], "dur": round(len(x) / SR, 2)})
    if item == "Mark_Apply":  # reversed apply candidates as remove candidates (user liked the reverse idea)
        for i in ids:
            x = prep(decode(SRC / f"previews/{i}.mp3"), MAXLEN["Mark_Remove"], rev=True); write(OUT / f"Mark_Remove__{i}r.wav", x)
            p = prov[i]; page.setdefault("Mark_Remove_rev", []).append({"id": i + "r", "file": f"Mark_Remove__{i}r.wav", "title": p["title"] + " (역재생)", "author": p["author"], "dur": round(len(x) / SR, 2)})
page["Mark_Remove"] += page.pop("Mark_Remove_rev")
(OUT / "swap.json").write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
print(sum(len(v) for v in page.values()), "candidates")
