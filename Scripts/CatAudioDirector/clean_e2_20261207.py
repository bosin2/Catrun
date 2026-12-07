"""E2 clean pass (user, 2026-12-07): the sounds the user checked get clean (denoised) and dry (reverb tail cut);
5 of them are replaced by the picked Freesound CC0 candidates. Originals stay in E2_Final for rollback.

In:  Saved/CatAudioDirector/SFX_Request_20261129/E2_Final/*.wav (extracted from the assets)
     Saved/CatAudioDirector/SFX_Swap_20261207/previews/<id>.mp3 (picked candidates)
Out: Saved/CatAudioDirector/SFX_Request_20261129/E2_Clean/<asset>.wav + clean_report.json
Each output keeps the original's peak level, so the asset volumes keep their meaning.
"""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector"
SRC = ROOT / "SFX_Request_20261129/E2_Final"
SWAP = ROOT / "SFX_Swap_20261207/previews"
OUT = ROOT / "SFX_Request_20261129/E2_Clean"
SR = 44100

# asset -> source file in E2_Final
CLEAN = {
    "S_CatBell_Test": "CatBell_Test", "SFX_Armor_Crouch": None, "SFX_Armor_Lift": None, "SFX_Armor_Grab": None,
    "SFX_Door_Slam": None, "SFX_Statue_Push_Loop": None, "SFX_Statue_Lock": None, "SFX_Portcullis_Lower_Loop": None,
    "SFX_Chain_Pull": None, "SFX_Lock_Release": None, "SFX_FinalGate_Move_Loop": None, "SFX_FinalGate_Stop": None,
    "SFX_Mark_Apply": None, "SFX_Mark_Remove": None, "SFX_Portal_Depart": None, "SFX_Portal_Close": None,
    "SFX_UI_Confirm": None, "SFX_UI_Cancel": None, "SFX_UI_Invalid": None,
}
# asset -> (freesound id, max seconds) picked by the user
PICKS = {"SFX_Basket_Enter": ("320144", 1.0), "SFX_Basket_Exit": ("320144", 1.0), "SFX_Portal_Enter": ("844398", 4.0),
         "SFX_Portal_Arrive": ("880773", 3.0), "SFX_UI_Select": ("528561", .3)}
# extra length caps from the user's notes ("too long")
# gentler tail cut where the user asked for length ("살짝 길게")
FLOOR = {"SFX_Statue_Lock": -55.0}
CAP = {"SFX_Mark_Apply": .55, "SFX_Portal_Depart": .45, "SFX_Portal_Close": .5, "S_CatBell_Test": 1.1}


def ff(args, data=None):
    return subprocess.run(["ffmpeg", "-v", "error", *args], input=data, capture_output=True, check=True).stdout


def decode(path):
    raw = ff(["-i", str(path), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, 2)


def denoise(x):
    """FFT noise reduction + rumble cut (ffmpeg afftdn, noise floor tracked)."""
    raw = x.astype(np.float32).tobytes()
    out = ff(["-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-af",
              "highpass=f=45,afftdn=nr=14:nf=-48:tn=1", "-f", "f32le", "-"], raw)
    return np.frombuffer(out, np.float32).astype(np.float64).reshape(-1, 2)[: len(x)]


def env_db(x, win=0.02):
    n = int(win * SR); p = (x ** 2).mean(1)
    e = np.sqrt(np.convolve(p, np.ones(n) / n, "same"))
    return 20 * np.log10(e + 1e-9)


def dry(x, floor_db=-38.0, cap=None):
    """Trim the lead-in and cut the reverb tail where the sound drops floor_db below its peak."""
    e = env_db(x); pk = e.max()
    on = max(0, int(np.argmax(e > pk - 40)) - int(.006 * SR))
    live = np.nonzero(e > pk + floor_db)[0]
    end = min(len(x), live[-1] + int(.05 * SR)) if len(live) else len(x)
    if cap: end = min(end, on + int(cap * SR))
    y = x[on:end].copy()
    f = min(len(y) // 3, int(.08 * SR)); y[-f:] *= (np.linspace(1, 0, f) ** 2)[:, None]
    y[:24] *= np.linspace(0, 1, 24)[:, None]
    return y


def clean_loop(x):
    """Denoise three copies back to back and keep the middle one, so the seam stays continuous."""
    y = denoise(np.concatenate([x, x, x]))
    return y[len(x):2 * len(x)]


def peak_like(y, ref):
    return y / (np.abs(y).max() + 1e-9) * np.abs(ref).max()


def write(name, y):
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {}
    for asset, src in CLEAN.items():
        x = decode(SRC / f"{src or asset}.wav")
        y = clean_loop(x) if asset.endswith("_Loop") else dry(denoise(x), floor_db=FLOOR.get(asset, -38.0), cap=CAP.get(asset))
        y = peak_like(y, x); write(asset, y)
        rep[asset] = {"from": f"E2_Final/{src or asset}.wav", "mode": "loop-denoise" if asset.endswith("_Loop") else "denoise+dry",
                      "before_s": round(len(x) / SR, 2), "after_s": round(len(y) / SR, 2)}
    for asset, (fid, cap) in PICKS.items():
        ref = decode(SRC / f"{asset}.wav")
        y = peak_like(dry(denoise(decode(SWAP / f"{fid}.mp3")), floor_db=-45, cap=cap), ref); write(asset, y)
        rep[asset] = {"from": f"freesound #{fid} (CC0)", "mode": "replace+denoise+dry", "before_s": round(len(ref) / SR, 2), "after_s": round(len(y) / SR, 2)}
    (OUT / "clean_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in rep.items(): print(f"{k:28s} {v['mode']:22s} {v['before_s']:>5} -> {v['after_s']:>5}s")


if __name__ == "__main__":
    main()
