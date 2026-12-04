"""3차: 헐떡임 B2(+2반음) 에코 줄이기. 추가 잔향 제거 + 숨 사이 방 울림을 다운워드 익스팬더로 누름.
사용: python -X utf8 process_r3.py <out_root>"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audiolib import SR, save
import process as P
import process_r2 as R2  # import 시 R2 본문이 실행되지 않게 가드됨

OUT = sys.argv[1]
R2.init(OUT)


def expander(x, thr_db, ratio, att=0.005, rel=0.08, floor_db=-30):
    """thr_db(최대 대비 dB) 아래를 ratio:1 로 더 줄인다. 숨 사이 잔향 꼬리 억제용."""
    n = int(0.01 * SR)
    p = np.convolve(x ** 2, np.ones(n) / n, mode='same')
    env = 10 * np.log10(p + 1e-12); env -= env.max()
    under = np.minimum(env - thr_db, 0)
    g_db = np.maximum(under * (ratio - 1), floor_db)
    # 공격/해제 평활(dB 영역)
    a_a, a_r = np.exp(-1 / (att * SR)), np.exp(-1 / (rel * SR))
    out = np.empty_like(g_db); s = 0.0
    for i, g in enumerate(g_db):
        c = a_a if g > s else a_r
        s = c * s + (1 - c) * g; out[i] = s
    return x * 10 ** (out / 20)


AF = R2.RB(1.12, 300)
V = [
 ('s', None, '[선택한 B2] 추가했던 방 잔향만 제거'),
 ('t', (-14, 2.0), '[선택한 B2] 잔향 제거 + 숨 사이 울림 약하게 누름'),
 ('u', (-10, 3.0), '[선택한 B2] 잔향 제거 + 숨 사이 울림 강하게 누름(가장 건조)'),
]
res = {}
for var, ex, note in V:
    x = R2.load_seg('95567', 0, 3.0, AF)
    if ex: x = expander(x, *ex)
    x = P.level(P.fades(x, 0.05, 0.4), -22)
    fn = f'panting_female_r3b2{var}_fs95567.wav'
    save(os.path.join(OUT, 'panting_female', fn), x)
    proc = [f'breathing_female.wav 구간 0~3.0s 필터[{AF}]', '추가 잔향 없음']
    if ex: proc.append(f'다운워드 익스팬더 임계 {ex[0]} dB(최대 대비), 비율 {ex[1]}:1, 최대 감쇠 30 dB')
    proc.append('페이드 in 0.05s / out 0.4s, 레벨 -22 dBFS(최대 0.4초 RMS), 피크 -1 dBFS 제한')
    res.setdefault('panting_female', []).append({'file': f'panting_female/{fn}', 'variant': 'r3b2' + var, 'round': 3,
        'note_ko': note, 'duration_s': round(len(x) / SR, 2), 'channels': 1, 'loop': False,
        'sources': [R2.src_info('95567')], 'processing': proc})
    print(fn, round(len(x) / SR, 2))
json.dump(res, open(os.path.join(OUT, '_processed_r3.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
