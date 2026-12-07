"""Fire ambience WAVs from the chosen Freesound CC0 previews (2026-12-07 user pick).

fireplace = #836535 Hearthfire (Louder) / SilverIllusionist
torch     = #181563 Fire Crackling 01 / kingsrow
pops      = #188038 Fire Crackling / AntumDeluge (cut into single pops)
Output: Saved/CatAudioDirector/FireAmbience_20261207/Final/*.wav (mono 44.1 kHz 16-bit, loops crossfaded seamless).
Usage: python fire_ambience_20261207.py
"""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector/FireAmbience_20261207"
OUT = ROOT / "Final"
SR = 44100


def decode(mp3):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def highpass(x, hz=60.0):
    a = np.exp(-2 * np.pi * hz / SR); y = np.empty_like(x); prev_x = prev_y = 0.0
    for i, v in enumerate(x):
        prev_y = a * (prev_y + v - prev_x); prev_x = v; y[i] = prev_y
    return y


def steadiest(x, seconds):
    """Start of the window whose 1 s loudness varies least (no bumps or handling noise)."""
    n, hop = int(seconds * SR), SR // 2
    best, best_s = None, 0
    for s in range(0, len(x) - n - SR, hop):
        seg = x[s:s + n]
        frames = seg[: len(seg) // SR * SR].reshape(-1, SR)
        lv = 20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-12)
        score = lv.std() + 0.2 * max(0, lv.max() - np.median(lv) - 6)
        if best is None or score < best:
            best, best_s = score, s
    return best_s


def loop(x, seconds, xfade):
    s = steadiest(x, seconds + xfade)
    n, f = int(seconds * SR), int(xfade * SR)
    seg = x[s:s + n + f].copy()
    t = np.linspace(0, np.pi / 2, f)
    # equal-power: the tail fades out over the head fading in, so sample n wraps onto sample 0
    seg[:f] = seg[:f] * np.sin(t) + seg[n:n + f] * np.cos(t)
    return seg[:n], s / SR


def level(x, target_rms_db, peak_db=-3.0):
    g = 10 ** ((target_rms_db - rms_db(x)) / 20)
    y = x * g
    pk = np.abs(y).max()
    lim = 10 ** (peak_db / 20)
    if pk > lim:  # soft-limit the rare big crackle rather than lowering everything
        y = np.tanh(y / lim) * lim
    return y


def write(name, x):
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def pops(x, count=3, length=0.45):
    env = np.convolve(np.abs(x), np.ones(64) / 64, "same")
    onsets, i, gap = [], 0, int(0.25 * SR)
    order = np.argsort(env)[::-1]
    for idx in order:
        if all(abs(idx - o) > gap for o in onsets) and idx > 200 and idx + length * SR < len(x):
            onsets.append(idx)
        if len(onsets) == count:
            break
    out = []
    for o in sorted(onsets):
        s = max(0, o - 220); seg = x[s:s + int(length * SR)].copy()
        seg[:64] *= np.linspace(0, 1, 64)
        tail = int(0.2 * SR); seg[-tail:] *= np.linspace(1, 0, tail) ** 2
        out.append(level(seg, -20.0, -3.0))
    return out


def main():
    pv = ROOT / "previews"
    report = {}
    fire = highpass(decode(pv / "836535.mp3"))
    lp, start = loop(fire, 24.0, 2.0)
    write("AMB_Fire_Fireplace_Loop", level(lp, -22.0)); report["AMB_Fire_Fireplace_Loop"] = {"source": 836535, "start_s": start, "len_s": 24.0}
    torch = highpass(decode(pv / "181563.mp3"))
    lp, start = loop(torch, 16.0, 1.5)
    write("AMB_Fire_Torch_Loop", level(lp, -24.0)); report["AMB_Fire_Torch_Loop"] = {"source": 181563, "start_s": start, "len_s": 16.0}
    for i, p in enumerate(pops(highpass(decode(pv / "188038.mp3"))), 1):
        write(f"AMB_Fire_Pop_{i:02d}", p); report[f"AMB_Fire_Pop_{i:02d}"] = {"source": 188038}
    (OUT / "make_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
