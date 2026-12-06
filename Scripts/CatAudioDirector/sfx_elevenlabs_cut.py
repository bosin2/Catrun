"""Cut-only delivery for ElevenLabs SFX takes (user rule 2026-12-01: no re-processing, trimming only).

Keeps the generated audio untouched: same sample rate, same channels, same level, no filter/reverb/normalize.
Only: decode the MP3 to WAV PCM16, cut the silence before the sound (first point within --onset-db of the peak, default 30 dB, - 5 ms) and after it
(last point within 60 dB of the peak + 20 ms), with a 2 ms fade-in / 10 ms fade-out at the cut points so a cut never clicks.
Loops (--loop) are not cut at all — the model's loop mode already sets the seam.

    python Scripts/CatAudioDirector/sfx_elevenlabs_cut.py --in take.mp3 --out SFX_X.wav [--loop]
"""

import argparse

import numpy as np
import soundfile as sf


def cut(x, sr, pre=0.005, post=0.02, floor_db=-60, onset_db=-30):
    mono = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    w = max(1, int(0.005 * sr))
    env = np.convolve(mono, np.ones(w) / w, mode="same")
    peak = env.max()
    start = max(0, int(np.argmax(env > peak * 10 ** (onset_db / 20))) - int(pre * sr))
    above = np.where(env > peak * 10 ** (floor_db / 20))[0]
    end = min(len(x), int(above[-1]) + int(post * sr))
    y = x[start:end].copy()
    fi, fo = int(0.002 * sr), int(0.01 * sr)
    ramp_in, ramp_out = np.linspace(0, 1, fi), np.linspace(1, 0, fo)
    if y.ndim == 2:
        ramp_in, ramp_out = ramp_in[:, None], ramp_out[:, None]
    y[:fi] *= ramp_in
    y[-fo:] *= ramp_out
    return y, start / sr, end / sr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--onset-db", type=float, default=-30, help="start where the sound first reaches this level below its peak")
    args = ap.parse_args()
    x, sr = sf.read(args.src)
    if args.loop:
        y, a, b = x, 0.0, len(x) / sr
    else:
        y, a, b = cut(x, sr, onset_db=args.onset_db)
    sf.write(args.out, y, sr, subtype="PCM_16")
    print(f"{args.out}: kept {a:.3f}-{b:.3f}s of {len(x) / sr:.3f}s, {sr} Hz, {1 if y.ndim == 1 else y.shape[1]} ch")


if __name__ == "__main__":
    main()
