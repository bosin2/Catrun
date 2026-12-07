"""E2 fix pass 2 (user, 2026-12-07): the first clean pass applied the same denoise + tail cut to everything.
This pass follows the user's note for each sound instead (notes quoted in NOTES below).

In:  Saved/CatAudioDirector/SFX_Request_20261129/E2_Final/*.wav   (originals extracted from the assets)
     Saved/CatAudioDirector/SFX_Swap_20261207/previews/<id>.mp3   (CC0 picks)
Out: Saved/CatAudioDirector/SFX_Request_20261129/E2_Fix/<asset>.wav + fix_report.json
Each output keeps the original's peak level unless the note asks for louder (asset volume handles the rest).
Mark_Apply / Mark_Remove / Portal_Enter wait for the user's pick from new candidates (swap round 2).
"""
import json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "Saved/CatAudioDirector"
SRC = ROOT / "SFX_Request_20261129/E2_Final"
SWAP = ROOT / "SFX_Swap_20261207/previews"
OUT = ROOT / "SFX_Request_20261129/E2_Fix"
SR = 44100
rng = np.random.default_rng(7)

NOTES = {
    "S_CatBell_Test": "너무 교회 종소리같음",
    "SFX_Armor_Crouch": "너무 절그럭함; 갑옷이 앉으려면 한번철컥하는게나을듯",
    "SFX_Armor_Lift": "소리가너무작고 불일치함 철컥하는쇠갑옷소리여야함",
    "SFX_Armor_Grab": "그릇 달그락소리같음",
    "SFX_Door_Slam": "웅장하지않음 소리에 노이즈 껴있는느낌",
    "SFX_Statue_Push_Loop": "좀더 드르륵소리가나야함 음질이 깨끗하지않음",
    "SFX_Statue_Lock": "좀더 크고 살짝 길어야함 돌이 누름판에 딱맞는소리",
    "SFX_Portcullis_Lower_Loop": "철창내려가는소리가 깨끗하지않음 귀아픔",
    "SFX_Chain_Pull": "너무 무겁지않고 가벼운 소리임 사슬당기고 끝에 철컥 마무리음",
    "SFX_Lock_Release": "소리가 울림, 노이즈낀거같음, 선명하지않음",
    "SFX_FinalGate_Move_Loop": "좀더 웅장하게 열리는 소리여야함 너무작음",
    "SFX_FinalGate_Stop": "좀 더 웅장해야함",
    "SFX_Portal_Depart": "소리가 너무 김. 약간 퐁 하는소리여야함",
    "SFX_Portal_Arrive": "좀 더 길고 신비로운느낌 (#880773 고름)",
    "SFX_Portal_Enter": "좀 더 길고 신비로운느낌 (2차 #877981 고름)",
    "SFX_Portal_Close": "좀 더 뽁! 폽 팝 이런느낌으로 닫혀야함",
    "SFX_Basket_Enter": "부드러운 천 소리 (#320144 고름)",
    "SFX_Basket_Exit": "부드러운 천 소리 (#320144 고름)",
    "SFX_UI_Select": "음이 거슬림 (#528561 고름)",
    "SFX_UI_Confirm": "너무 게임과 안 어울리는 소리",
    "SFX_UI_Cancel": "바꿔야됨",
    "SFX_UI_Invalid": "바꿔야됨",
}


# ---------- helpers ----------
def ff(args, data=None):
    return subprocess.run(["ffmpeg", "-v", "error", *args], input=data, capture_output=True, check=True).stdout


def decode(path):
    raw = ff(["-i", str(path), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"])
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, 2)


def af(x, chain, sr_in=SR):
    """Run an ffmpeg audio filter chain over a stereo float array."""
    out = ff(["-f", "f32le", "-ac", "2", "-ar", str(sr_in), "-i", "-", "-af", chain, "-ar", str(SR), "-f", "f32le", "-"],
             x.astype(np.float32).tobytes())
    return np.frombuffer(out, np.float32).astype(np.float64).reshape(-1, 2)


def denoise(x, nr=14):
    return af(x, f"highpass=f=45,afftdn=nr={nr}:nf=-48:tn=1")[: len(x)]


def pitch(x, semis):
    """Tape-style pitch shift: lower = slower, longer and heavier (what 'grand' needs)."""
    return af(x, f"asetrate={SR * 2 ** (semis / 12):.1f},aresample={SR}")


def seg(x, t0, t1, fade_in=.004, fade_out=.06):
    y = x[int(t0 * SR):int(t1 * SR)].copy()
    a = max(1, int(fade_in * SR)); b = max(1, min(len(y) // 2, int(fade_out * SR)))
    y[:a] *= np.linspace(0, 1, a)[:, None]; y[-b:] *= (np.linspace(1, 0, b) ** 2)[:, None]
    return y


def env_db(x, win=.02):
    n = int(win * SR); p = (x ** 2).mean(1)
    return 20 * np.log10(np.sqrt(np.convolve(p, np.ones(n) / n, "same")) + 1e-9)


def dry(x, floor_db=-38.0, cap=None):
    e = env_db(x); pk = e.max()
    on = max(0, int(np.argmax(e > pk - 40)) - int(.006 * SR))
    live = np.nonzero(e > pk + floor_db)[0]
    end = min(len(x), live[-1] + int(.05 * SR)) if len(live) else len(x)
    if cap: end = min(end, on + int(cap * SR))
    return seg(x, on / SR, end / SR, .0005, .08)


def decay(x, tau):
    t = np.arange(len(x)) / SR
    return x * np.exp(-t / tau)[:, None]


def thump(freq, dur, tau, drop=.35):
    """Low sine hit with a slight downward pitch bend: adds weight under a slam/lock."""
    t = np.arange(int(dur * SR)) / SR
    f = freq * (1 + drop * np.exp(-t / .04))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / tau)
    y[:64] *= np.linspace(0, 1, 64)
    return np.stack([y, y], 1)


def mix(*parts):
    """parts: (array, start_seconds, gain)"""
    n = max(int(s * SR) + len(a) for a, s, g in parts)
    y = np.zeros((n, 2))
    for a, s, g in parts:
        i = int(s * SR); y[i:i + len(a)] += a * g
    return y


def norm(y, peak):
    return y / (np.abs(y).max() + 1e-9) * peak


def loop_fx(x, chain):
    """Apply a filter to a loop without breaking its seam: process 3 copies, keep the middle."""
    y = af(np.concatenate([x, x, x]), chain)
    n = len(y) // 3
    return y[n:2 * n]


def periodic_noise(n, lo, hi):
    """Band-limited noise that loops exactly over n samples (built in the frequency domain)."""
    f = np.fft.rfftfreq(n, 1 / SR); spec = np.zeros(len(f), complex)
    band = (f >= lo) & (f <= hi)
    spec[band] = np.exp(2j * np.pi * rng.random(band.sum()))
    y = np.fft.irfft(spec, n); y /= np.abs(y).max()
    return np.stack([y, np.roll(y, n // 7)], 1)


def periodic_judder(n, rate):
    """Irregular grinding pulses ('드르륵') that repeat exactly every n samples."""
    g = np.zeros(n); k = int(n / SR * rate)
    pos = (np.arange(k) + rng.uniform(-.3, .3, k)) / k * n
    t = np.arange(int(.09 * SR)) / SR
    pulse = np.minimum(t / .008, 1) * np.exp(-t / .03)
    for p, a in zip(pos.astype(int), rng.uniform(.5, 1, k)):
        idx = (p + np.arange(len(pulse))) % n
        g[idx] += a * pulse
    return .45 + .55 * g / g.max()


def pong(f0, f1, dur, tau, sweep=.05, harm=.25):
    t = np.arange(int(dur * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t / sweep)
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = (np.sin(ph) + harm * np.sin(2 * ph)) * np.exp(-t / tau)
    y[:48] *= np.linspace(0, 1, 48)
    return np.stack([y, y], 1)


def write(name, y):
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


def orig(name):
    return decode(SRC / f"{'CatBell_Test' if name == 'S_CatBell_Test' else name}.wav")


def pick(fid, floor=-45, cap=None):
    return dry(denoise(decode(SWAP / f"{fid}.mp3")), floor_db=floor, cap=cap)


# ---------- per-sound recipes (each follows the user's note) ----------
def bell(x):
    # church bell -> one small collar bell: first ring only, low partials cut, pitched up, short decay, no ring-out
    y = seg(x, .50, 1.0, .001, .05)
    y = af(y, "highpass=f=1200,equalizer=f=6000:t=o:w=1:g=3")
    y = pitch(y, 5)
    return dry(decay(y, .09), -40)


def armor_crouch(x):
    # rattling -> one clank: keep only the loudest hit (0.50 s), give it a little body
    y = denoise(seg(x, .44, .78, .002, .12))
    return decay(af(y, "equalizer=f=220:t=o:w=1.2:g=3"), .16)


def armor_lift(x):
    # too small, should be an iron-armour clank: the clean first hit, brighter and compressed so it reads
    y = denoise(seg(x, .38, .74, .002, .12))
    y = af(y, "equalizer=f=2600:t=o:w=1.2:g=4,equalizer=f=180:t=o:w=1:g=3,acompressor=threshold=-20dB:ratio=4:attack=2:release=80:makeup=2")
    return decay(y, .2)


def armor_grab(x):
    # sounds like dishes: lower and duller, one gauntlet grab instead of a plate rattle
    y = denoise(seg(x, .18, .62, .002, .12))
    y = pitch(y, -5)
    return af(y, "lowpass=f=3200,equalizer=f=170:t=o:w=1:g=5")


def door_slam(x):
    # not grand + noisy: strong denoise, pitched down, low shelf, sub thump under the hit, keep a natural decay
    y = pitch(denoise(x, 22), -3)
    y = af(y, "highpass=f=35,lowshelf=f=140:g=6,acompressor=threshold=-18dB:ratio=3:attack=5:release=150:makeup=2")
    hit = float(np.argmax(np.abs(y).max(1))) / SR
    y = mix((y, 0, 1), (thump(46, 1.0, .32), max(0, hit - .01), .55 * np.abs(y).max()))
    return dry(y, -48)


def statue_push(x):
    # needs more '드르륵' + cleaner: denoise, cut harsh top, then an irregular grinding judder that loops exactly
    y = loop_fx(x, "highpass=f=50,afftdn=nr=18:nf=-48:tn=1,lowpass=f=6500,equalizer=f=450:t=o:w=1.5:g=3")
    return y * periodic_judder(len(y), 15)[:, None]


def statue_lock(x):
    # louder, slightly longer, stone seating into the plate: pitched down a little, low thump, longer natural tail
    y = pitch(denoise(x, 18), -2)
    y = af(y, "lowshelf=f=150:g=5,acompressor=threshold=-18dB:ratio=3:attack=3:release=200:makeup=2")
    y = mix((y, 0, 1), (thump(62, .9, .26), 0, .6 * np.abs(y).max()))
    return dry(y, -58)


def portcullis(x):
    # not clean, hurts the ears: stronger denoise and tame the 3-8 kHz region, seam kept
    return loop_fx(x, "highpass=f=50,afftdn=nr=20:nf=-48:tn=1,equalizer=f=3200:t=o:w=1.3:g=-7,"
                      "equalizer=f=7000:t=o:w=1:g=-6,lowpass=f=9000")


def chain_pull(x):
    # too light; pull then a '철컥' at the end: pitched down + low shelf, and a lowered lock clank as the ending
    y = pitch(denoise(x, 16), -3)
    y = af(y, "lowshelf=f=160:g=5")
    clank = pitch(denoise(seg(orig("SFX_Lock_Release"), 0, .3, .001, .08), 16), -4)
    clank = af(clank, "lowshelf=f=180:g=4")
    end = len(y) / SR - .08
    return dry(mix((y, 0, 1), (clank, end, 1.1 * np.abs(y).max() / np.abs(clank).max())), -45)


def lock_release(x):
    # ringing + noisy + not crisp: heavy denoise, tail cut, presence lift
    y = denoise(x, 24)
    y = af(y, "highpass=f=140,equalizer=f=3000:t=o:w=1:g=3,equalizer=f=500:t=o:w=1:g=-3")
    return dry(y, -32)


def gate_move(x):
    # grander + louder: whole loop pitched down (seam kept), low shelf, plus a looping sub rumble layer
    n0 = len(x)
    y3 = pitch(np.concatenate([x, x, x]), -3); n = len(y3) // 3
    y = y3[n:2 * n]
    y = af(np.concatenate([y, y, y]), "lowshelf=f=120:g=6")[n:2 * n]
    rum = periodic_noise(len(y), 28, 90)
    y = y + rum * .35 * np.abs(y).max()
    return loop_fx(y, "acompressor=threshold=-20dB:ratio=3:attack=20:release=300:makeup=2")


def gate_stop(x):
    # grander: pitched down, low shelf, deep thump, longer tail
    y = pitch(denoise(x, 16), -3)
    y = af(y, "lowshelf=f=130:g=6,acompressor=threshold=-18dB:ratio=3:attack=4:release=200:makeup=2")
    hit = float(np.argmax(np.abs(y).max(1))) / SR
    y = mix((y, 0, 1), (thump(40, 1.4, .45), max(0, hit - .01), .6 * np.abs(y).max()))
    return dry(y, -50)


def portal_depart(x):
    # too long, should be a little '퐁': a soft rising pong with a breath of the original sparkle on top
    p = pong(430, 780, .34, .085, sweep=.04)
    tex = af(seg(denoise(x), .10, .30, .002, .1), "highpass=f=2500")
    return mix((p, 0, 1), (tex, .005, .25))


def portal_close(x):
    # should close with a '뽁/폽/팝': fast downward pop + tiny click
    p = pong(1150, 240, .16, .03, sweep=.018, harm=.15)
    click = rng.normal(0, 1, (int(.004 * SR), 2)) * np.linspace(1, 0, int(.004 * SR))[:, None]
    click = af(click, "highpass=f=3000")
    return mix((p, 0, 1), (click, 0, .35))


UI_SOFT = "lowpass=f=2600,highshelf=f=3500:g=-6,equalizer=f=4500:t=o:w=1.5:g=-6"  # user: UI too piercing ("쨍하고 귀아픔")
UI_LEVEL = .7  # and a bit quieter than the old peaks


def ui_family(base):
    # Confirm/Cancel/Invalid built from the picked soft click so the menu sounds like one set.
    # Confirm is one sound (user: "소리 하나로"), slightly higher than Select.
    confirm = pitch(base, 3)
    cancel = pitch(base, -4)
    low = pitch(base, -8)
    invalid = mix((low, 0, 1), (low, .095, .9))
    return confirm, cancel, invalid


# 2026-12-07 user: bell, Portal_Depart, Portal_Close stay as the originals ("전 유지") -> restored from the asset backup, not rebuilt here.
RECIPES = {"SFX_Armor_Crouch": armor_crouch, "SFX_Armor_Lift": armor_lift,
           "SFX_Armor_Grab": armor_grab, "SFX_Door_Slam": door_slam, "SFX_Statue_Push_Loop": statue_push,
           "SFX_Statue_Lock": statue_lock, "SFX_Portcullis_Lower_Loop": portcullis, "SFX_Chain_Pull": chain_pull,
           "SFX_Lock_Release": lock_release, "SFX_FinalGate_Move_Loop": gate_move, "SFX_FinalGate_Stop": gate_stop,
           }
DONE = {  # one line per sound for the page / report
    "S_CatBell_Test": "첫 울림 하나만, 저음 빼고 음 높여 짧게 — 목걸이 방울 쪽으로",
    "SFX_Armor_Crouch": "가장 큰 철컥 한 번만 남김",
    "SFX_Armor_Lift": "깨끗한 첫 철컥만, 쇳소리 밝게 + 압축으로 크게",
    "SFX_Armor_Grab": "음 낮추고 고음 깎아 그릇 느낌 제거, 한 번 잡는 소리",
    "SFX_Door_Slam": "노이즈 강하게 제거, 음 낮춤 + 저음 + 묵직한 쿵, 잔향은 자연스럽게 유지",
    "SFX_Statue_Push_Loop": "노이즈·쏘는 고음 정리 후 드르륵 끊기는 결 추가 (루프 이음매 유지)",
    "SFX_Statue_Lock": "음 살짝 낮춤 + 쿵 받침, 더 크게, 꼬리 더 길게",
    "SFX_Portcullis_Lower_Loop": "노이즈 제거 + 귀 아픈 3~8 kHz 깎음 (루프 유지)",
    "SFX_Chain_Pull": "음 낮춰 무겁게 + 끝에 철컥 마무리 추가",
    "SFX_Lock_Release": "노이즈·울림 강하게 제거, 또렷하게",
    "SFX_FinalGate_Move_Loop": "음 낮추고 저음 + 낮은 우르릉 층 추가, 더 크게 (루프 유지)",
    "SFX_FinalGate_Stop": "음 낮추고 깊은 쿵 추가, 꼬리 길게",
    "SFX_Portal_Depart": "짧은 '퐁' 하나 + 원래 반짝임 살짝",
    "SFX_Portal_Close": "짧은 '뽁' 팝으로 새로 만듦",
    "SFX_Portal_Arrive": "#880773 꼬리를 자르지 않고 길게",
    "SFX_Basket_Enter": "#320144 그대로",
    "SFX_Basket_Exit": "#320144 그대로",
    "SFX_UI_Select": "#528561, 쨍한 고음 깎고 조금 작게",
    "SFX_Portal_Enter": "#877981 Whoosh Magic Sparkle, 길게",
    "SFX_UI_Confirm": "고른 클릭을 조금 높게 한 번 (한 음), 고음 깎음",
    "SFX_UI_Cancel": "고른 클릭을 낮고 부드럽게 한 번, 고음 깎음",
    "SFX_UI_Invalid": "고른 클릭을 낮게 두 번 '둑둑', 고음 깎음",
}
LOUDER = {"SFX_Armor_Lift", "SFX_Statue_Lock", "SFX_FinalGate_Move_Loop", "SFX_FinalGate_Stop", "SFX_Door_Slam"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.wav"): old.unlink()
    rep = {}

    def put(asset, y, ref, frm):
        if asset.startswith("SFX_UI_"):
            y = norm(af(y, UI_SOFT), UI_LEVEL * np.abs(ref).max())
        else:
            y = norm(y, .98 if asset in LOUDER else np.abs(ref).max())
        write(asset, y)
        rep[asset] = {"note": NOTES[asset], "done": DONE[asset], "from": frm,
                      "before_s": round(len(ref) / SR, 2), "after_s": round(len(y) / SR, 2)}

    for asset, fn in RECIPES.items():
        x = orig(asset); put(asset, fn(x), x, "E2_Final")
    put("SFX_Portal_Enter", pick("877981", floor=-58, cap=4.6), orig("SFX_Portal_Enter"), "freesound #877981 (CC0)")
    put("SFX_Portal_Arrive", pick("880773", floor=-58), orig("SFX_Portal_Arrive"), "freesound #880773 (CC0)")
    for a in ("SFX_Basket_Enter", "SFX_Basket_Exit"):
        put(a, pick("320144", cap=1.0), orig(a), "freesound #320144 (CC0)")
    sel = pick("528561", cap=.3)
    put("SFX_UI_Select", sel, orig("SFX_UI_Select"), "freesound #528561 (CC0)")
    c, k, i = ui_family(sel)
    put("SFX_UI_Confirm", c, orig("SFX_UI_Confirm"), "#528561 가공")
    put("SFX_UI_Cancel", k, orig("SFX_UI_Cancel"), "#528561 가공")
    put("SFX_UI_Invalid", i, orig("SFX_UI_Invalid"), "#528561 가공")
    (OUT / "fix_report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    for k_, v in rep.items(): print(f"{k_:28s} {v['before_s']:>5} -> {v['after_s']:>5}s  {v['done']}")


if __name__ == "__main__":
    main()
