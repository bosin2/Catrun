"""Version A revision 4 (2026-11-30): item 10 door creak again — Rev2 pick was too high pitched.

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev4.py \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_Rev4

Same rules as Rev2 (one continuous creak, no latch click, no rattle) plus a pitch penalty: the dominant
partial and the spectral centroid must sit low. Top 3 as SFX_Door_Open_alt1..3.wav.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_synth as B  # noqa: E402
import sfx_request_sa3 as A  # noqa: E402
import sfx_request_sa3_rev1 as R1  # noqa: E402
import sfx_request_sa3_rev2 as R2  # noqa: E402

SR = B.SR
DOOR = A.P + ("a single long continuous low pitched creak of a heavy old wooden door slowly swinging open, one smooth "
              "uninterrupted deep groaning moan of old wood, low tone, no latch, no click, no knock, no rattle, "
              "no high squeak")


def dominant_hz(y):
    fr, p = signal.welch(y, SR, nperseg=4096)
    m = fr > 60
    return float(fr[m][np.argmax(p[m])])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261203)
    args = ap.parse_args()
    out = Path(args.out)
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    raws = R1.generate(model, model.model.sample_rate, DOOR, 4.0, 16, args.seed, cand, "SFX_Door_Open")
    r = []
    for i, x in enumerate(raws, 1):
        y = A.cut_oneshot(x, 2.8)
        if y is None:
            continue
        y = B.fade(y, 0.04, 0.25)
        s = R2.score_door(y) - R1.centroid(y) / 300 - dominant_hz(y) / 200  # lower pitch wins
        r.append((s, i, y))
    r.sort(key=lambda c: c[0], reverse=True)
    report = []
    for k, (s, i, y) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_Door_Open_alt{k}.wav", y, -4, False, report, f"cand{i:02d}, main pitch {dominant_hz(y):.0f} Hz")
    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps({"SFX_Door_Open": {"prompt": DOOR, "ranked": [c[1] for c in r]}},
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
