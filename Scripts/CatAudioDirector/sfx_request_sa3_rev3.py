"""Version A revision 3 (2026-11-30): heavier portcullis (13 lowering loop, 14 stop) with the prompts the user approved.

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev3.py \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_Rev3

Top 3 picks per item as <stem>_alt1..3.wav (alt1 = automatic pick); raw candidates in candidates/.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_sa3 as A  # noqa: E402
import sfx_request_sa3_rev1 as R1  # noqa: E402
import sfx_request_sa3_rev2 as R2  # noqa: E402

P = A.P
LOWER = P + ("a massive heavy iron portcullis slowly lowering, deep low rumbling grind of thick iron bars sliding in "
             "stone grooves, heavy chain and huge gears turning slowly, low frequency, weighty, continuous, no pauses")
STOP = P + ("a massive heavy iron portcullis slamming down onto a stone floor, one deep low heavy metal thud with a "
            "short low rumble, very weighty, no high ringing")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261202)
    args = ap.parse_args()
    out = Path(args.out)
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    sr_in = model.model.sample_rate
    report, prompts = [], {}

    print("[SFX_Portcullis_Lower_Loop]", flush=True)
    raws = R1.generate(model, sr_in, LOWER, 8.0, 8, args.seed, cand, "SFX_Portcullis_Lower_Loop")
    r = []
    for i, x in enumerate(raws, 1):
        y, s = R1.loop_from(x, 3.0, 0.6)
        if y is not None:
            r.append((s + R2.score_gate(y), i, y))  # steady, continuous and low
    r.sort(key=lambda c: c[0], reverse=True)
    prompts["SFX_Portcullis_Lower_Loop"] = {"prompt": LOWER, "ranked": [c[1] for c in r]}
    for k, (s, i, y) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_Portcullis_Lower_Loop_alt{k}.wav", y, -5, True, report, f"cand{i:02d}")

    print("[SFX_Portcullis_Stop]", flush=True)
    raws = R1.generate(model, sr_in, STOP, 3.0, 8, args.seed + 300, cand, "SFX_Portcullis_Stop")
    r = R1.ranked_oneshots(raws, 2.0, 1.0)  # prefer the darker, heavier hits
    prompts["SFX_Portcullis_Stop"] = {"prompt": STOP, "ranked": [c[1] for c in r]}
    for k, (s, i, y) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_Portcullis_Stop_alt{k}.wav", y, -2, False, report, f"cand{i:02d}")

    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
