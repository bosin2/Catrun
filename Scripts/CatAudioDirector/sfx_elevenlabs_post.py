"""Shared "soft" post chain for ElevenLabs SFX takes (Catrun SFX, 2026-12-01).

Every delivered one-shot/loop goes through the SAME chain so the set shares one tone and one space:

  1. mono, 48 kHz
  2. trim leading silence (onset - 5 ms) and trailing silence (one-shots only)
  3. high-pass 60 Hz            -> no rumble, nothing boomy
  4. low-pass 4.5 kHz (order 2) -> rounds the transient: the "말랑" top end (little above ~4.5 kHz)
  5. one shared tiny room (tau 0.05 s, mix 0.06, 3.5 kHz damped) -> identical space for every file
  6. peak normalisation to the item's target

    python Scripts/CatAudioDirector/sfx_elevenlabs_post.py --in take.mp3 --out SFX_X.wav --peak -9
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_synth as B  # noqa: E402

SR = B.SR
HP_HZ, LP_HZ = 60, 4500
ROOM = dict(tau=0.05, mix=0.06, lp=3500)  # the one shared space; do not vary per file


def load48(path):
    x, sr = sf.read(path)
    x = x.mean(axis=1) if x.ndim == 2 else x
    g = np.gcd(SR, sr)
    return signal.resample_poly(x, SR // g, sr // g) if sr != SR else x


def soft_chain(x, peak_db, loop=False, seed=7):
    x = B.filt(x, "highpass", HP_HZ)
    if not loop:
        env = np.abs(x)
        on = int(np.argmax(env > env.max() * 10 ** (-30 / 20)))  # first sample within 30 dB of the peak
        x = x[max(0, on - int(0.005 * SR)):]
        x = B.fade(B.trim_tail(x, -55), 0.003, 0.03)
    x = B.filt(x, "lowpass", LP_HZ)
    if not loop:  # a loop must not get a reverb tail across its seam
        x = B.trim_tail(B.room(x, np.random.default_rng(seed), **ROOM), -58)
        x = B.fade(x, 0.0, 0.04)
    return np.clip(B.norm_peak(x, peak_db), -0.999, 0.999)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--peak", type=float, default=-6.0)
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    y = soft_chain(load48(args.src), args.peak, args.loop)
    sf.write(args.out, y.astype(np.float32), SR, subtype="PCM_16")
    f, p = signal.welch(y, SR, nperseg=min(2048, len(y)))
    print(args.out, f"{len(y) / SR:.3f}s", f"centroid {(f * p).sum() / p.sum():.0f} Hz", f">4k {p[f > 4000].sum() / p.sum():.3f}")


if __name__ == "__main__":
    main()
