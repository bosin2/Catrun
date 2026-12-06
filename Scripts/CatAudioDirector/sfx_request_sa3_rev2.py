"""Version A revision 2 (2026-11-30, second feedback round) with Stable Audio 3.

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev2.py \
        --rev1 Saved/CatAudioDirector/SFX_Request_20261129/A_Rev1 \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_Rev2

07 Armor_Grab: rattle layer of Rev1 alt2 only (no meow).
10 Door_Open: one continuous wooden squeal, no latch click at the start, no rattle.
12 Statue_Lock: two separate heavy hits ("deol" + "keok"), a dungeon pressure plate going down.
17 FinalGate_Move_Loop: low groan only, no rising pitch.
Top 3 picks per item are kept as <stem>_alt1..3.wav (alt1 = automatic pick); all raw candidates in candidates/.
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

SR = B.SR
P = A.P
DOOR = P + ("a single long continuous creak of an old wooden door slowly swinging open, one smooth uninterrupted "
            "high pitched squeal of old wood groaning, no latch, no click, no knock, no rattle")
PLATE = P + ("a heavy stone pressure plate in a dungeon pressed down by a heavy weight, two separate deep heavy clunks, "
             "the plate sinks then locks, heavy stone mechanism, dull, low, no ringing")
GATE = P + ("a huge heavy castle gate slowly opening, steady very low deep rumbling groan of thick timber and iron "
            "hinges, constant low pitch, no high creaks, no squeaks")


def env_db(x, win=0.02):
    return 20 * np.log10(A.envelope(x, win) + 1e-9)


def score_door(y):
    """One smooth squeal: tonal, no loud early burst (latch), no sharp transients, no gaps."""
    if y is None or len(y) < SR:
        return -1e9
    e = env_db(y)
    body = e[int(0.2 * SR):int(len(e) * 0.85)]
    early_burst = max(0.0, e[:int(0.15 * SR)].max() - np.percentile(body, 90))  # latch click at the start
    crest = A.envelope(y, 0.001).max() / (np.median(A.envelope(y, 0.02)) + 1e-9)
    dips = max(0.0, np.median(body) - np.percentile(body, 5) - 8)
    return -3 * A.flatness(y) - 0.3 * early_burst - 0.05 * crest - 0.3 * dips


def two_hits(y):
    """Onsets at least 0.07 s apart; the score wants exactly two, 0.1-0.6 s apart, the second not much weaker."""
    on, e = A.onsets(y, rel_db=-16, gap=0.07)
    return on, e


def score_plate(y):
    if y is None:
        return -1e9
    on, e = two_hits(y)
    s = -1.5 * abs(len(on) - 2) - A.flatness(y) * 2 - R1.centroid(y) / 1500
    if len(on) >= 2:
        dt = (on[1] - on[0]) / SR
        p1, p2 = (e[o:o + int(0.04 * SR)].max() for o in on[:2])
        s += 1.0 if 0.1 <= dt <= 0.6 else -1.0
        s -= 0.2 * max(0.0, 20 * np.log10(p1 / (p2 + 1e-9)) - 6)  # second hit within 6 dB of the first
    return s


def score_gate(y):
    """Low and steady: penalize spectral centroid and its drift (rising pitch) across the loop."""
    fr = int(0.25 * SR)
    cs = [R1.centroid(y[i:i + fr]) for i in range(0, len(y) - fr, fr // 2)]
    return -np.mean(cs) / 150 - np.std(cs) / 40


def compose_plate(out, report):
    """SA3 rarely gives exactly two hits, so build '덜'+'컥' from single hits cut out of the plate candidates:
    '덜' = darkest, softer-attack hit (the plate sinking), '컥' = sharpest low hit (the lock), 0.28 s later."""
    hits = []
    for p in sorted((out / "candidates").glob("SFX_Statue_Lock_cand*.wav")):
        raw, _ = sf.read(p)
        h = A.cut_oneshot(A.single_hit(raw, 0.1), 0.55)
        if h is None or len(h) < int(0.15 * SR):
            continue
        attack = A.envelope(h, 0.001)[:int(0.02 * SR)].max() / (np.mean(A.envelope(h, 0.02)) + 1e-9)
        hits.append({"name": p.stem.split("_")[-1], "x": h, "c": R1.centroid(h), "atk": attack})
    low = sorted(hits, key=lambda h: h["c"])[:6]  # the six darkest hits only
    deol = sorted(low, key=lambda h: h["atk"])  # softest attack first
    keok = sorted(low, key=lambda h: -h["atk"])  # sharpest attack first
    for k in range(3):
        d = deol[k]
        c = [h for h in keok if h is not d][k]  # a different '컥' for each alternative
        a, b = B.norm_peak(d["x"], -6), B.norm_peak(c["x"], -3)
        off = int(0.28 * SR)
        mix = np.zeros(off + len(b))
        mix[:len(a)] += a
        mix[off:] += b
        R1.write(out, f"SFX_Statue_Lock_combo{k + 1}.wav", B.fade(mix, 0.0, 0.1), -2, False, report,
                 f"'덜' {d['name']} + '컥' {c['name']} (0.28 s 뒤)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rev1", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--compose-only", action="store_true", help="only rebuild the 12 two-hit combos from candidates")
    args = ap.parse_args()
    rev1, out = Path(args.rev1), Path(args.out)
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)
    report, prompts = [], {}
    if args.compose_only:
        report = [e for e in json.loads((out / "qa.json").read_text(encoding="utf-8")) if "combo" not in e["file"]]
        compose_plate(out, report)
        (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report[-3:], ensure_ascii=False, indent=1))
        return

    raw, _ = sf.read(rev1 / "candidates" / "SFX_Armor_Grab_Rattle_cand06.wav")
    R1.write(out, "SFX_Armor_Grab_alt1.wav", A.cut_oneshot(raw, 0.8), -3, False, report,
             "Rev1 alt2 rattle layer (cand06) only, no meow")

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    sr_in = model.model.sample_rate

    print("[SFX_Door_Open]", flush=True)
    raws = R1.generate(model, sr_in, DOOR, 4.0, 12, args.seed, cand, "SFX_Door_Open")
    r = []
    for i, x in enumerate(raws, 1):
        y = A.cut_oneshot(x, 2.8)
        if y is not None:
            y = B.fade(y, 0.04, 0.25)  # soft start: no click at the door's first frame
        r.append((score_door(y), i, y))
    r = sorted([c for c in r if c[2] is not None], key=lambda c: c[0], reverse=True)
    prompts["SFX_Door_Open"] = {"prompt": DOOR, "ranked": [c[1] for c in r]}
    for k, (s, i, y) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_Door_Open_alt{k}.wav", y, -4, False, report, f"cand{i:02d}")

    print("[SFX_Statue_Lock]", flush=True)
    raws = R1.generate(model, sr_in, PLATE, 3.0, 12, args.seed + 200, cand, "SFX_Statue_Lock")
    r = sorted([(score_plate(y), i, y) for i, y in ((i, A.cut_oneshot(x, 1.4)) for i, x in enumerate(raws, 1))
                if y is not None], key=lambda c: c[0], reverse=True)
    prompts["SFX_Statue_Lock"] = {"prompt": PLATE, "ranked": [c[1] for c in r]}
    for k, (s, i, y) in enumerate(r[:3], 1):
        on, _ = two_hits(y)
        R1.write(out, f"SFX_Statue_Lock_alt{k}.wav", y, -2, False, report,
                 f"cand{i:02d}, hits at {[round(float(o) / SR, 2) for o in on]} s")
    compose_plate(out, report)

    print("[SFX_FinalGate_Move_Loop]", flush=True)
    raws = R1.generate(model, sr_in, GATE, 8.0, 8, args.seed + 400, cand, "SFX_FinalGate_Move_Loop")
    r = []
    for i, x in enumerate(raws, 1):
        y, s = R1.loop_from(B.filt(x, "lowpass", 1200), 3.0, 1.0)  # keep only the low groan
        if y is not None:
            r.append((s + score_gate(y), i, y))
    r.sort(key=lambda c: c[0], reverse=True)
    prompts["SFX_FinalGate_Move_Loop"] = {"prompt": GATE, "ranked": [c[1] for c in r]}
    for k, (s, i, y) in enumerate(r[:3], 1):
        R1.write(out, f"SFX_FinalGate_Move_Loop_alt{k}.wav", y, -4, True, report, f"cand{i:02d}, lowpass 1.2 kHz")

    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
