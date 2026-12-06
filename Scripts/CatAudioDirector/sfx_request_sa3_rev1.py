"""Version A revision 1 (2026-11-30 user feedback): regenerate the rejected items with Stable Audio 3.

Runs inside the Stable Audio 3 venv:

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3_rev1.py \
        --src Saved/CatAudioDirector/SFX_Request_20261129/A_StableAudio3 \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_Rev1

Every item keeps its top 3 picks as <stem>_alt1..3.wav (alt1 = automatic pick) plus all raw candidates.
Items 11 and 17 also re-cut the loop from the original Version A take the user liked (<stem>_recut.wav).
Items 13/14 are intentionally absent: their prompts await the user's approval.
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

SR = B.SR
P = A.P

# stem, prompt, gen s, max output s, peak dB, candidates, low-tone weight (prefer darker spectrum)
ONESHOTS = [
    ("SFX_Basket_Enter", P + "soft cloth fabric sliding smoothly, a gentle long swish of a blanket slowly pulled over, "
     "silky rustle, no clicks, close-mic", 3.0, 1.1, -6, 8, 0.0),
    ("SFX_Mark_Remove", P + "deep low magical dissolve, dark soft whoosh fading away, warm low humming shimmer "
     "descending, no high chimes, fantasy game", 3.0, 1.5, -6, 8, 1.0),
    ("SFX_Door_Open", P + "an old wooden door slowly opening, long high pitched creaking squeak of old dry wood "
     "groaning, no latch, no click, no metal", 4.0, 2.8, -4, 8, 0.0),
    ("SFX_Statue_Lock", P + "a heavy stone block dropping into place, deep dull muffled thud, low soft boom, "
     "no ringing, no metal", 3.0, 1.4, -2, 8, 1.0),
    ("SFX_UI_Select", P + "a single short soft click, game menu cursor move, one tick, clean, dry", 3.0, 0.12, -8, 8, 0.0),
    ("SFX_UI_Confirm", P + "a single short pleasant chime, game UI confirm button, one note, clean, dry", 3.0, 0.5, -6,
     8, 0.0),
    ("SFX_UI_Cancel", P + "a single short bright beep, game UI back button, one high blip, clean, dry", 3.0, 0.25, -7,
     8, -0.5),
]
# grab = cat meow layer + gauntlet rattle layer, mixed (user: "cat meowing sound + armor hand rattling")
GRAB_MEOW = P + "a single short startled cat meow, cute small cat, close-mic, dry"
GRAB_RATTLE = P + "a metal gauntlet hand grabbing quickly, plate armor glove fingers rattling and clinking, short"
LOOPS = [  # stem, prompt, loop s, crossfade s, peak dB, original candidate the user liked
    ("SFX_Statue_Push_Loop", P + "heavy stone statue pushed slowly across a stone floor, continuous uninterrupted "
     "steady grinding scrape with no pauses", 3.0, 0.6, -5, 2),
    ("SFX_FinalGate_Move_Loop", P + "a huge heavy wooden castle gate swinging open, continuous uninterrupted deep "
     "creaking groan of massive iron hinges and timber, steady, no pauses", 3.0, 1.0, -4, 4),
]


def centroid(x):
    fr, p = signal.welch(x, SR, nperseg=2048)
    return float((fr * p).sum() / (p.sum() + 1e-20))


def loop_from(raw, loop_s, xf):
    """Steadiest window that also has no deep dips (the loop must sound continuous)."""
    x = B.filt(raw, "highpass", 30)
    need = int(loop_s * SR) + int(xf * SR)
    lo, hi, hop = int(0.4 * SR), len(x) - need - int(0.3 * SR), int(0.05 * SR)  # skip the onset and the tail
    best = (None, -1e9)
    for i in range(lo, max(lo, hi), hop):
        e = 20 * np.log10(A.envelope(x[i:i + need], 0.05)[int(0.05 * SR):-int(0.05 * SR)] + 1e-9)
        s = -np.std(e) - 0.5 * max(0.0, np.median(e) - np.percentile(e, 3) - 6)
        if s > best[1]:
            best = (i, s)
    if best[0] is None:
        return None, -1e9
    seg = x[best[0]:best[0] + need]
    return B.make_loop(seg, loop_s, xf), best[1] - 20 * max(0.0, A.flatness(seg) - 0.2)


def generate(model, sr_in, prompt, gen_s, n, seed, cand_dir, stem):
    raws = []
    for b in range(0, n, 4):
        bs = min(4, n - b)
        audio = model.generate(prompt=prompt, duration=max(gen_s, A.MIN_GEN_S), batch_size=bs, seed=seed + b)
        audio = audio.detach().float().cpu().numpy()
        for j in range(bs):
            raw = A.to48_mono(audio[j], sr_in)
            raws.append(raw)
            sf.write(cand_dir / f"{stem}_cand{len(raws):02d}.wav", raw.astype(np.float32), SR, subtype="PCM_16")
    return raws


def ranked_oneshots(raws, max_s, low_w):
    out = []
    for idx, raw in enumerate(raws, 1):
        y = A.cut_oneshot(raw, max_s)
        s = A.score_oneshot(y, False)
        if y is not None:
            s -= low_w * centroid(y) / 2000  # low_w > 0 prefers darker, < 0 prefers brighter
        out.append((s, idx, y))
    return sorted([c for c in out if c[2] is not None], key=lambda c: c[0], reverse=True)


def write(out, name, x, peak, loop, report, note):
    x = np.clip(B.norm_peak(x, peak), -0.999, 0.999)
    sf.write(out / name, x.astype(np.float32), SR, subtype="PCM_16")
    e = {"file": name, "loop": loop, "seconds": round(len(x) / SR, 3), "rms_dbfs": round(B.rms_db(x), 2),
         "centroid_hz": round(centroid(x)), "note": note}
    if loop:
        e["seam_ratio"] = round(B.loop_seam_db(x), 2)
    report.append(e)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", required=True, help="original Version A folder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261130)
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    cand = out / "candidates"
    cand.mkdir(parents=True, exist_ok=True)

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    sr_in = model.model.sample_rate
    report, prompts = [], {}

    for k, (stem, prompt, gen_s, max_s, peak, n, low_w) in enumerate(ONESHOTS):
        print(f"[{stem}] {n} candidates", flush=True)
        r = ranked_oneshots(generate(model, sr_in, prompt, gen_s, n, args.seed + k * 101, cand, stem), max_s, low_w)
        prompts[stem] = {"prompt": prompt, "ranked": [c[1] for c in r]}
        for i, (s, idx, y) in enumerate(r[:3], 1):
            write(out, f"{stem}_alt{i}.wav", y, peak, False, report, f"cand{idx:02d}")

    print("[SFX_Armor_Grab] meow + rattle layers", flush=True)
    meows = ranked_oneshots(generate(model, sr_in, GRAB_MEOW, 3.0, 8, args.seed + 900, cand, "SFX_Armor_Grab_Meow"),
                            0.9, 0.0)
    rattles = ranked_oneshots(generate(model, sr_in, GRAB_RATTLE, 3.0, 8, args.seed + 950, cand,
                                       "SFX_Armor_Grab_Rattle"), 0.8, 0.0)
    prompts["SFX_Armor_Grab"] = {"meow": GRAB_MEOW, "rattle": GRAB_RATTLE,
                                 "meow_ranked": [c[1] for c in meows], "rattle_ranked": [c[1] for c in rattles]}
    for i in range(3):
        m, rt = B.norm_peak(meows[i][2], -3), B.norm_peak(rattles[i][2], -3)
        mix = np.zeros(max(len(rt), int(0.06 * SR) + len(m)))
        mix[:len(rt)] += rt
        mix[int(0.06 * SR):int(0.06 * SR) + len(m)] += 0.8 * m  # meow starts 60 ms after the grab clank
        write(out, f"SFX_Armor_Grab_alt{i + 1}.wav", mix, -3, False, report,
              f"meow cand{meows[i][1]:02d} + rattle cand{rattles[i][1]:02d}")

    for k, (stem, prompt, loop_s, xf, peak, orig) in enumerate(LOOPS):
        print(f"[{stem}] re-cut original + 8 new candidates", flush=True)
        raw0, sr0 = sf.read(src / "candidates" / f"{stem}_cand{orig:02d}.wav")
        y0, _ = loop_from(raw0, loop_s, xf)
        write(out, f"{stem}_recut.wav", y0, peak, True, report, f"original A cand{orig:02d}, middle only")
        raws = generate(model, sr_in, prompt, 8.0, 8, args.seed + 500 + k * 101, cand, stem)
        r = sorted([(s, i, y) for i, (y, s) in ((i, loop_from(x, loop_s, xf)) for i, x in enumerate(raws, 1))
                    if y is not None], key=lambda c: c[0], reverse=True)
        prompts[stem] = {"prompt": prompt, "ranked": [c[1] for c in r]}
        for i, (s, idx, y) in enumerate(r[:2], 1):
            write(out, f"{stem}_alt{i}.wav", y, peak, True, report, f"cand{idx:02d}")

    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
