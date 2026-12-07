"""Stage2 -> Stage3 wooden lift sounds (user, 2026-12-07: the cinematic had no real lift sound, the provisional
synthesized foley from CAD_20261125 sounded strange). Built from Freesound CC0 recordings:
  ride loop  : #394222 Large rope pulley operated (mikewest) + #478667 Creaking Wooden Floor (DBlover)
  start      : #861827 Creaking Metal Wire of Wooden Gate (qubodup) + #449955 Wooden Thud (Breviceps)
  ring pull  : #405417 Pulling Chain (Mrthenoronha)
  dock       : #449955 Wooden Thud (Breviceps) + #126041 Gate Latch (mhtaylor67)
Out: Saved/CatAudioDirector/Elevator_20261207/*.wav (44.1 kHz stereo, clean and dry) + report.json"""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector"
PRE = ROOT / "SFX_Swap_20261207/previews"
OUT = ROOT / "Elevator_20261207"
SR = 44100


def ff(args, data=None):
    return subprocess.run(["ffmpeg", "-v", "error", *args], input=data, capture_output=True, check=True).stdout


def load(fid, chain="highpass=f=40,afftdn=nr=12:nf=-50:tn=1"):
    raw = ff(["-i", str(PRE / f"{fid}.mp3"), "-af", chain, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, 2)


def cut(x, t0, t1, fi=.01, fo=.08):
    y = x[int(t0 * SR):int(t1 * SR)].copy()
    a, b = int(fi * SR), int(fo * SR)
    y[:a] *= np.linspace(0, 1, a)[:, None]; y[-b:] *= np.linspace(1, 0, b)[:, None] ** 2
    return y


def xfade_join(a, b, sec):
    n = int(sec * SR); w = np.sin(np.linspace(0, np.pi / 2, n))[:, None]
    return np.concatenate([a[:-n], a[-n:] * w[::-1] + b[:n] * w, b[n:]])


def make_loop(x, sec):
    """Equal-power crossfade of the tail into the head, so the loop has no seam."""
    n = int(sec * SR); w = np.sin(np.linspace(0, np.pi / 2, n))[:, None]
    head = x[:n] * w + x[-n:] * w[::-1]
    return np.concatenate([head, x[n:-n]])


def rms_db(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)


def gain_to(x, db):
    return x * 10 ** ((db - rms_db(x)) / 20)


def norm(x, peak=.89):
    return x / (np.abs(x).max() + 1e-9) * peak


def mix(n, *parts):
    y = np.zeros((n, 2))
    for a, s, g in parts:
        i = int(s * SR); m = min(len(a), n - i); y[i:i + m] += a[:m] * g
    return y


def write(name, y):
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return round(len(y) / SR, 2)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {}
    # Ride loop: two busy stretches of the pulley recording, a soft wooden creak bed under them, seamless.
    pul = load("394222")
    ride = xfade_join(cut(pul, 1.3, 8.4, .05, .05), cut(pul, 12.0, 17.4, .05, .05), .6)
    ride = gain_to(ride, -20)
    creak = gain_to(cut(load("478667", "highpass=f=80,afftdn=nr=10:nf=-55:tn=1"), 2.0, 2.0 + len(ride) / SR, .05, .05), -27)
    ride = make_loop(ride + creak[:len(ride)], .8)
    ride = ff(["-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-af", "lowshelf=f=150:g=3,lowpass=f=9000", "-f", "f32le", "-"],
              np.concatenate([ride] * 3).astype(np.float32).tobytes())
    ride = np.frombuffer(ride, np.float32).astype(np.float64).reshape(-1, 2)
    n = len(ride) // 3; ride = ride[n:2 * n]
    rep["SFX_Lift_Ride_Loop"] = write("SFX_Lift_Ride_Loop", norm(ride, .7))
    # Start: loaded wire/wood creak with a wooden jolt under it.
    thud = cut(load("449955"), 0, .5, .001, .1)
    gate = cut(load("861827"), 0.15, 2.6, .01, .3)
    start = mix(int(2.6 * SR), (gate, 0, 1), (norm(thud, 1) * np.abs(gate).max() * 1.1, .05, 1))
    rep["SFX_Lift_Start"] = write("SFX_Lift_Start", norm(start))
    # Ring pull: a firm pull on the chain.
    rep["SFX_Lift_RingPull"] = write("SFX_Lift_RingPull", norm(cut(load("405417"), 0, 1.25, .002, .2)))
    # Dock: cabin thuds onto the stop, the latch clacks a moment later.
    latch = load("126041"); on = int(np.argmax(np.abs(latch).max(1) > .5 * np.abs(latch).max()))
    latch = cut(latch, max(0, on / SR - .02), on / SR + .6, .002, .15)
    dock = mix(int(.9 * SR), (norm(thud, 1), 0, 1), (norm(latch, .7), .09, 1))
    rep["SFX_Lift_Dock"] = write("SFX_Lift_Dock", norm(dock))
    (OUT / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(rep)


if __name__ == "__main__":
    main()
