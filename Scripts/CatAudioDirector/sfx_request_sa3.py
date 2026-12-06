"""Version A: generate the 2026-11-25 SFX request with Stable Audio 3 Small-SFX.

Runs inside the Stable Audio 3 venv (C:/Users/PC/Tools/stable-audio-3/.venv):

    <sa3>/.venv/Scripts/python.exe Scripts/CatAudioDirector/sfx_request_sa3.py \
        --out Saved/CatAudioDirector/SFX_Request_20261129/A_StableAudio3

For every request item several candidates are generated (all kept in candidates/),
one is picked automatically by simple signal heuristics (single clean onset for
one-shots, steadiness for loops), then trimmed, resampled to 48 kHz mono, faded,
loop-crossfaded and level-matched with the same rules as Version B.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_request_synth as B  # noqa: E402  (shared post-processing + file list)

SR = B.SR
P = "TrackType: SFX, "

# stem, request no., use, loop, peak dB, prompt, gen seconds, max output seconds, candidates
ITEMS = [
    ("SFX_Cat_Footstep", "01", "고양이 발소리 변주(걷기·달리기 공용, 한 발)", False, -9,
     P + "a single soft cat paw step on a stone floor, close-mic, the soft fleshy paw pad lands with a tiny squishy "
         "'chup' sound, very short, quiet and cute, dry", 1.0, 0.3, 12),
    ("SFX_Cat_Bell_Shake", "02", "방울 한 차례 흔들기", False, -3,
     P + "a small brass cat collar jingle bell shaken once, bright clear tinkling, close-mic, short", 1.5, 1.2, 4),
    ("SFX_Basket_Enter", "03", "바구니 들어가기(천 바스락)", False, -6,
     P + "a cat squeezing into a wicker basket covered with a cloth, soft fabric rustle and light wicker creak, "
         "short, close-mic", 1.5, 1.1, 4),
    ("SFX_Basket_Exit", "04", "바구니 나오기(천 들춤 + 착지)", False, -6,
     P + "a cat pushing a cloth aside and hopping out of a wicker basket, quick fabric flap rustle then a soft landing, "
         "short, close-mic", 1.5, 1.0, 4),
    ("SFX_Armor_Footstep", "05", "갑옷 금속 발소리 변주(걷기·달리기 공용, 한 발)", False, -3,
     # measured: asking for "one step" gives clipped hits; slow, far-apart steps isolate cleanly (12/12 >= 0.44 s)
     P + "heavy medieval plate armor footsteps, slow walking on stone, metallic clank on every step, far apart steps",
     3.0, 0.8, 12),
    ("SFX_Armor_Move", "06", "갑옷 관절 철컥임(반응·돌아보기 등 재사용)", False, -6,
     P + "plate armor joints clinking as a standing knight turns his head, short small metallic rattle", 1.0, 0.7, 8),
    ("SFX_Armor_Grab", "07", "갑옷이 고양이를 붙잡음", False, -3,
     P + "an armored knight quickly grabbing with a metal gauntlet, arm swing with plate armor rattle and a gauntlet "
         "clank", 1.5, 1.2, 4),
    ("SFX_Mark_Apply", "08", "촛불 발견, 표식이 처음 붙음", False, -4,
     P + "short magical spell sting, rising sparkly chime with a slightly ominous undertone, fantasy game, a curse "
         "mark appears", 1.5, 1.5, 4),
    ("SFX_Mark_Remove", "09", "바구니에 숨어 표식 해제", False, -6,
     P + "soft magical sparkle dissolving and fading away, gentle descending shimmer, fantasy game", 1.5, 1.5, 4),
    ("SFX_Door_Open", "10", "일반 문 열기(경첩·문짝, 약 2.7초 OpenDuration 기준)", False, -4,
     P + "an old wooden castle door opening slowly, latch click then creaking iron hinges", 3.0, 3.0, 4),
    ("SFX_Statue_Push_Loop", "11", "동상 미는 동안 돌 마찰(멈추면 정지)", True, -5,
     P + "heavy stone statue being pushed and dragged across a stone floor, continuous steady grinding and scraping",
     5.0, 2.0, 4),
    ("SFX_Statue_Lock", "12", "동상 안착 + 발판 눌림 '덜컥'", False, -2,
     P + "a heavy stone block locking into place and a stone pressure plate sinking with a deep clunk", 1.5, 1.4, 4),
    ("SFX_Portcullis_Lower_Loop", "13", "철창이 바닥 아래로 내려가는 동안", True, -5,
     P + "an iron portcullis lowering, continuous chain mechanism and ratchet gears clanking with metal scraping, "
         "steady", 5.0, 2.0, 4),
    ("SFX_Portcullis_Stop", "14", "철창 완전 하강 순간 충격", False, -2,
     P + "a heavy iron gate stops on a stone floor, single short heavy metal impact", 2.0, 2.0, 4),
    ("SFX_Chain_Pull", "15", "Stage3 봉쇄 장치 고리·체인 당김(3개 공용)", False, -4,
     P + "pulling an iron ring attached to a metal chain, chain links rattling and sliding, short", 1.5, 1.4, 4),
    ("SFX_Lock_Release", "16", "Stage3 봉쇄 해제 '철컥'(3개 공용)", False, -3,
     P + "a heavy iron lock mechanism unlocking, the bolt slides and clicks open with one clack", 1.2, 1.1, 4),
    ("SFX_FinalGate_Move_Loop", "17", "최종 대문 열리는 동안(무거운 경첩·목재·금속)", True, -4,
     P + "a huge heavy wooden castle gate slowly swinging open, deep continuous creaking groan of massive iron hinges "
         "and timber", 6.0, 3.0, 4),
    ("SFX_FinalGate_Stop", "18", "대문 완전 개방 순간 낮은 충격", False, -1.5,
     P + "a massive wooden castle gate hits its stop with a deep low heavy boom", 3.0, 3.0, 4),
    ("SFX_Portal_Depart", "19", "포털 출발(고양이 사라짐)", False, -4,
     P + "magic portal teleport whoosh, swirling energy rising then vanishing, fantasy game", 1.5, 1.5, 4),
    ("SFX_Portal_Arrive", "19", "포털 도착(고양이 나타남)", False, -4,
     P + "magic portal arrival, a sparkling burst appears then a settling shimmer, fantasy game", 1.5, 1.5, 4),
    ("SFX_UI_Select", "20", "UI 메뉴 이동", False, -8,
     P + "soft short cute UI menu cursor tick, game interface, clean", 0.5, 0.15, 4),
    ("SFX_UI_Confirm", "20", "UI 버튼 실행(확인)", False, -6,
     P + "cute game UI confirm button sound, bright positive two-note chime", 0.8, 0.6, 4),
    ("SFX_UI_Cancel", "20", "UI 뒤로 가기(취소)", False, -7,
     P + "cute game UI cancel back button sound, soft descending two-note", 0.8, 0.5, 4),
    ("SFX_UI_Invalid", "20", "UI 실행할 수 없는 입력", False, -8,
     P + "game UI error buzz, short low denied sound", 0.6, 0.35, 4),
]
MIN_GEN_S = 3.0  # measured: small-sfx returns broadband noise below ~2 s (flatness 0.4-0.5)
VARIANTS = {"SFX_Cat_Footstep": 5, "SFX_Armor_Footstep": 5, "SFX_Armor_Move": 3}


def to48_mono(audio, sr_in):
    x = audio.mean(axis=0) if audio.ndim == 2 else audio
    g = np.gcd(SR, sr_in)
    return signal.resample_poly(x, SR // g, sr_in // g)


def flatness(x):
    fr, p = signal.welch(x, SR, nperseg=2048)
    p = p[(fr > 100) & (fr < 16000)] + 1e-20
    return float(np.exp(np.mean(np.log(p))) / np.mean(p))


def envelope(x, win=0.005):
    n = max(1, int(win * SR))
    return np.sqrt(np.convolve(x ** 2, np.ones(n) / n, mode="same"))


def onsets(x, rel_db=-14, gap=0.08):
    e = envelope(x)
    thr = e.max() * 10 ** (rel_db / 20)
    above = np.where((e[1:] >= thr) & (e[:-1] < thr))[0]
    out = []
    for i in above:
        if not out or (i - out[-1]) > gap * SR:
            out.append(i)
    return out, e


def cut_oneshot(x, max_s):
    """Start a few ms before the first onset, keep at most max_s, then fade/trim."""
    x = B.filt(x, "highpass", 30)
    e = envelope(x)
    if e.max() < 1e-5:
        return None
    start = np.argmax(e > e.max() * 10 ** (-40 / 20))
    start = max(0, start - int(0.004 * SR))
    y = x[start:start + int(max_s * SR)]
    return B.trim_tail(B.fade(y, 0.002, min(0.08, max_s / 5)), -55)


def single_hit(x, gap):
    """Footstep variants hold exactly one step: from the loudest impact to just before the next one."""
    x = B.filt(x, "highpass", 30)
    on, e = onsets(x, rel_db=-12, gap=gap)
    if not on:
        return x
    loud = max(range(len(on)), key=lambda i: e[on[i]:on[i] + int(0.05 * SR)].max())
    start = max(0, on[loud] - int(0.01 * SR))
    end = on[loud + 1] - int(0.005 * SR) if loud + 1 < len(on) else len(x)
    return B.fade(x[start:end], 0.0, 0.03)


def score_oneshot(x, single):
    if x is None or len(x) < int(0.03 * SR):
        return -1e9
    on, e = onsets(x)
    early = e[: max(1, len(e) // 3)].sum() / (e.sum() + 1e-12)  # energy should sit up front
    s = early * 2 + min(1, e.max() / (np.mean(e) + 1e-12) / 10)
    s -= 4 * max(0.0, flatness(x) - 0.2)  # reject white-noise-like outputs
    if single:
        s -= 0.6 * abs(len(on) - 1)  # footsteps: exactly one hit
    return s


def cut_loop(x, loop_s, xf):
    x = B.filt(x, "highpass", 30)
    need = int(loop_s * SR) + int(xf * SR)  # same rounding as make_loop
    if len(x) < need + int(0.4 * SR):
        return None, -1e9
    # choose the steadiest window (lowest RMS fluctuation), away from start/end
    hop = int(0.05 * SR)
    best, best_s = None, 1e9
    for i in range(int(0.3 * SR), len(x) - need - int(0.1 * SR), hop):
        e = envelope(x[i:i + need], 0.05)
        s = np.std(20 * np.log10(e[int(0.05 * SR):-int(0.05 * SR)] + 1e-9))
        if s < best_s:
            best, best_s = i, s
    if best is None:
        return None, -1e9
    seg = x[best:best + need]
    return B.make_loop(seg, loop_s, xf), -best_s - 20 * max(0.0, flatness(seg) - 0.2)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261129)
    ap.add_argument("--only", nargs="*", help="limit to these stems")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "candidates").mkdir(parents=True, exist_ok=True)

    import torch
    from stable_audio_3 import StableAudioModel
    model = StableAudioModel.from_pretrained("small-sfx", device="cuda" if torch.cuda.is_available() else "cpu")
    sr_in = model.model.sample_rate

    rendered, prompts = {}, {}
    for k, (stem, no, use, loop, peak, prompt, gen_s, max_s, ncand) in enumerate(ITEMS):
        if args.only and stem not in args.only:
            continue
        print(f"[{stem}] generating {ncand} candidates", flush=True)
        cands = []
        for b in range(0, ncand, 4):
            bs = min(4, ncand - b)
            audio = model.generate(prompt=prompt, duration=max(gen_s, MIN_GEN_S), batch_size=bs, seed=args.seed + k * 101 + b)
            audio = audio.detach().float().cpu().numpy()
            for j in range(bs):
                raw = to48_mono(audio[j], sr_in)
                idx = len(cands) + 1
                sf.write(out / "candidates" / f"{stem}_cand{idx:02d}.wav", raw.astype(np.float32), SR,
                         subtype="PCM_16")
                if loop:
                    xf = 0.4 if max_s >= 3 else 0.3
                    y, s = cut_loop(raw, max_s, xf)
                else:
                    src = single_hit(raw, 0.12 if "Cat" in stem else 0.15) if stem in VARIANTS else raw
                    y = cut_oneshot(src, max_s)
                    s = score_oneshot(y, stem in VARIANTS)
                    if y is not None and stem in VARIANTS and len(y) < 0.6 * max_s * SR:
                        s -= 2  # clipped before its natural decay
                cands.append((s, idx, y))
        cands.sort(key=lambda c: c[0], reverse=True)
        n_keep = VARIANTS.get(stem, 1)
        picked = [c for c in cands if c[2] is not None][:n_keep]
        prompts[stem] = {"prompt": prompt, "picked_candidates": [c[1] for c in picked],
                         "scores": {c[1]: round(float(c[0]), 3) for c in cands}}
        if n_keep > 1:
            ys = B.norm_set([c[2] for c in picked], peak)
            for i, y in enumerate(ys):
                rendered[f"{stem}_{i + 1:02d}"] = (y, no, use, loop)
        else:
            rendered[stem] = (B.norm_peak(picked[0][2], peak), no, use, loop)

    report = []
    for stem, (x, no, use, loop) in rendered.items():
        x = np.clip(x, -0.999, 0.999)
        sf.write(out / f"{stem}.wav", x.astype(np.float32), SR, subtype="PCM_16")
        e = {"file": f"{stem}.wav", "request": no, "use": use, "loop": loop, "seconds": round(len(x) / SR, 3),
             "peak_dbfs": round(20 * np.log10(np.max(np.abs(x))), 2), "rms_dbfs": round(B.rms_db(x), 2)}
        if loop:
            e["seam_ratio"] = round(B.loop_seam_db(x), 2)
        report.append(e)
    (out / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8")
    B.write_filelist(out, report, "A — Stable Audio 3 Small-SFX 생성",
                     "Stability AI `stable-audio-3-small-sfx`(로컬 RTX 4060)로 항목마다 후보를 여러 개 생성하고, "
                     "신호 기준(단일 어택·앞쪽 에너지·루프 안정성)으로 자동 선택 후 B와 같은 규칙으로 후처리.\n"
                     "모든 후보는 `candidates/`, 프롬프트·선택 결과는 `prompts.json`에 있다. "
                     "라이선스: Stability AI Community License(연 매출 100만 달러 미만 상업 이용 무료).")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
