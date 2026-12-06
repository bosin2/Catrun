"""Revision 6 (2026-12-01): item 02 cat bell was too harsh (centroid 3.2 kHz, 15% of energy above 4 kHz).

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev6.py \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_Rev6

Writes SFX_Cat_Bell_Shake_soft1..3.wav (procedural, same shake pattern as the old bell but a lower base pitch,
no strike click, rounded attack, weaker upper partials, low-passed) and SFX_Cat_Bell_Shake_sa3_1..3.wav
(Stable Audio 3, "soft/warm" prompt, three darkest clean candidates). Peak is -6 dBFS so the level stays comfortable.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_synth as B  # noqa: E402
import sfx_request_sa3 as A  # noqa: E402
import sfx_request_sa3_rev1 as R1  # noqa: E402

SR = B.SR
HITS = [(0.0, 1.0), (0.06, 0.6), (0.115, 0.75), (0.185, 0.45), (0.24, 0.5), (0.32, 0.3), (0.40, 0.22), (0.5, 0.12)]
# name, base Hz, partial weights (ratio, weight, tau), lowpass Hz, attack s, tail tau
SOFT = [
    ("soft1", 2100.0, [(1.0, 1.0, 0.30), (1.006, 0.6, 0.28), (1.52, 0.30, 0.18), (2.17, 0.16, 0.12)], 4200, 0.003, 0.14),
    ("soft2", 1700.0, [(1.0, 1.0, 0.34), (1.005, 0.6, 0.32), (1.50, 0.22, 0.20), (2.10, 0.10, 0.12)], 3400, 0.004, 0.16),
    ("soft3", 2400.0, [(1.0, 1.0, 0.28), (1.007, 0.5, 0.26), (1.55, 0.2, 0.16)], 3000, 0.005, 0.12),
]
PROMPT = A.P + ("a small soft cat collar bell gently shaken once, warm mellow low tinkling, rounded and gentle, "
                "no sharp attack, no high pitched ringing, close-mic")


def soft_bell(seed, base, ratios, lp, attack, tail):
    rng = np.random.default_rng(seed)
    tr = np.zeros(int(1.2 * SR))
    for t0, a in HITS:
        detune = rng.uniform(0.996, 1.004)
        modes = [(base * r * detune, w * 0.22, tau) for r, w, tau in ratios]
        hit = B.modal(modes, 0.8, rng, strike=0.0)  # strike=0: no 1.5 kHz+ click
        hit = B.fade(hit, attack, 0.05)  # rounded attack instead of the 0.8 ms edge
        B.place(tr, a * hit, t0 + rng.uniform(-0.004, 0.004))
    tr = B.filt(tr, "highpass", 500)
    tr = B.filt(tr, "lowpass", lp, order=4)
    return B.trim_tail(B.room(tr, rng, tau=tail, mix=0.14, lp=3500), -58)


def spectrum(y):
    f, p = signal.welch(y, SR, nperseg=min(4096, len(y)))
    return float((f * p).sum() / p.sum()), float(p[f > 4000].sum() / p.sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261205)
    args = ap.parse_args()
    out = Path(args.out)
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)
    report = []

    for k, (name, base, ratios, lp, att, tail) in enumerate(SOFT):
        y = soft_bell(args.seed + k, base, ratios, lp, att, tail)
        R1.write(out, f"SFX_Cat_Bell_Shake_{name}.wav", y, -6, False, report, f"procedural base {base:.0f} Hz, lowpass {lp} Hz")

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    raws = R1.generate(model, model.model.sample_rate, PROMPT, 3.0, 12, args.seed + 100, cand, "SFX_Cat_Bell_Shake")
    scored = []
    for i, x in enumerate(raws, 1):
        y = A.cut_oneshot(x, 1.2)
        if y is None or A.flatness(y) > 0.2:
            continue
        cent, hi = spectrum(y)
        scored.append((cent + 4000 * hi, i, y))  # darkest, least high-frequency energy first
    scored.sort(key=lambda c: c[0])
    for k, (s, i, y) in enumerate(scored[:3], 1):
        R1.write(out, f"SFX_Cat_Bell_Shake_sa3_{k}.wav", y, -6, False, report, f"Stable Audio 3 cand{i:02d}")

    for e in report:
        y, _ = sf.read(out / e["file"])
        e["centroid_hz"], hi = spectrum(y)
        e["centroid_hz"], e["above_4k"] = round(e["centroid_hz"]), round(hi, 3)
    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps({"sa3_prompt": PROMPT}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
