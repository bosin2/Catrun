"""Version A revision 5 (2026-11-30): item 10 door creak between Rev2 (too high) and Rev4 (too heavy).

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev5.py \
        --root Saved/CatAudioDirector/SFX_Request_20261129

Targets the geometric midpoint of the two rejected picks (main pitch 281/117 Hz -> ~181 Hz,
centroid 641/168 Hz -> ~328 Hz). Ranks 12 new candidates together with every earlier door candidate
(A_Rev2 + A_Rev4), keeps the same "one creak, no latch, no rattle" rules. Writes A_Rev5/SFX_Door_Open_alt1..3.wav.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_synth as B  # noqa: E402
import sfx_request_sa3 as A  # noqa: E402
import sfx_request_sa3_rev1 as R1  # noqa: E402
import sfx_request_sa3_rev2 as R2  # noqa: E402
import sfx_request_sa3_rev4 as R4  # noqa: E402

DOOR = A.P + ("a single long continuous creak of an old wooden door slowly swinging open, one smooth uninterrupted "
              "medium pitched groaning creak of old wood, mid tone, not too high, not too deep, no latch, no click, "
              "no knock, no rattle")
PITCH_T, CENT_T = float(np.sqrt(281 * 117)), float(np.sqrt(641 * 168))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True)
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    root = Path(args.root)
    out = root / "A_Rev5"
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    R1.generate(model, model.model.sample_rate, DOOR, 4.0, 12, args.seed, cand, "SFX_Door_Open")

    r = []
    for d in ("A_Rev2", "A_Rev4", "A_Rev5"):
        for p in sorted((root / d / "candidates").glob("SFX_Door_Open_cand*.wav")):
            x, _ = sf.read(p)
            y = A.cut_oneshot(x, 2.8)
            if y is None:
                continue
            y = B.fade(y, 0.04, 0.25)
            pitch, cent = R4.dominant_hz(y), R1.centroid(y)
            miss = abs(np.log2(pitch / PITCH_T)) + abs(np.log2(cent / CENT_T))  # octaves away from the middle
            r.append((R2.score_door(y) - 3 * miss, f"{d}/{p.stem[-6:]}", y, pitch, cent))
    r.sort(key=lambda c: c[0], reverse=True)
    report = []
    for k, (s, name, y, pitch, cent) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_Door_Open_alt{k}.wav", y, -4, False, report, f"{name}, main pitch {pitch:.0f} Hz")
    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps({"SFX_Door_Open": {
        "prompt": DOOR, "target": {"pitch_hz": round(PITCH_T), "centroid_hz": round(CENT_T)},
        "ranked": [c[1] for c in r]}}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
