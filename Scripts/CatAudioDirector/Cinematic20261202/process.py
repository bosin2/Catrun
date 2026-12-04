"""오프닝·엔딩 시네마틱 SFX 후보 가공. 원본(_raw)은 건드리지 않고 항목별 폴더에 WAV(48k/16bit)를 쓴다.
사용: python -X utf8 process.py <out_root>"""
import sys, os, json, subprocess, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audiolib import SR, save
rng = np.random.default_rng(20261202)


def seg(src, ss=0, t=None, af=None, ch=1):
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(ss)]
    if t: cmd += ['-t', str(t)]
    cmd += ['-i', os.path.join(RAW, src + '.mp3')]
    # 먼저 48k로 맞춰야 asetrate=48000*k 가 정확히 k배 음높이가 된다
    cmd += ['-af', 'aresample=48000' + (',' + af if af else '')]
    cmd += ['-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-']
    a = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(np.float64)
    a = a.reshape(-1, ch) if ch > 1 else a
    if af and 'vibrato' in af: a = a[int(0.012 * SR):]  # vibrato 시작 과도 클릭 제거
    return a


def lp_fft(x, fc):
    X = np.fft.rfft(x, axis=0); f = np.fft.rfftfreq(x.shape[0], 1 / SR)
    g = 1 / np.sqrt(1 + (f / fc) ** 4)
    return np.fft.irfft(X * (g[:, None] if x.ndim > 1 else g), n=x.shape[0], axis=0)


def ir(kind, ch):
    rt, pre, fc = {'hall': (1.8, 0.025, 4500), 'far': (1.3, 0.04, 2500), 'room': (0.6, 0.008, 6000)}[kind]
    n = int(SR * rt * 1.2); t = np.arange(n) / SR
    outs = []
    for _ in range(ch):
        h = rng.standard_normal(n) * np.exp(-6.9 * t / rt)
        h = lp_fft(h, fc); h = np.concatenate([np.zeros(int(pre * SR)), h]); h /= np.sqrt((h ** 2).sum())
        outs.append(h)
    return np.stack(outs, 1) if ch > 1 else outs[0]


def conv(x, h):
    n = x.shape[0] + h.shape[0] - 1; N = 1 << int(np.ceil(np.log2(n)))
    if x.ndim == 1: return np.fft.irfft(np.fft.rfft(x, N) * np.fft.rfft(h, N), N)[:n]
    return np.stack([np.fft.irfft(np.fft.rfft(x[:, c], N) * np.fft.rfft(h[:, c], N), N)[:n] for c in range(x.shape[1])], 1)


def reverb(x, kind, wet):
    ch = 1 if x.ndim == 1 else x.shape[1]
    w = conv(x, ir(kind, ch))
    d = np.zeros_like(w); d[:x.shape[0]] = x
    return d * (1 - wet * 0.5) + w * wet * 0.6


def fades(x, fi=0.005, fo=0.02):
    x = x.copy(); n = x.shape[0]
    a = min(int(fi * SR), n // 2); b = min(int(fo * SR), n // 2)
    if a:
        r = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
        x[:a] *= r[:, None] if x.ndim > 1 else r
    if b:
        r = np.cos(np.linspace(0, np.pi / 2, b)) ** 2
        x[-b:] *= r[:, None] if x.ndim > 1 else r
    return x


def make_loop(x, L, X):
    """길이 L초 루프. 끝 X초 구간을 처음에 등전력 크로스페이드."""
    l, xn = int(L * SR), int(X * SR)
    out = x[:l].copy(); th = np.linspace(0, np.pi / 2, xn)
    fi, fo = np.sin(th), np.cos(th)
    if x.ndim > 1: fi, fo = fi[:, None], fo[:, None]
    out[:xn] = x[:xn] * fi + x[l:l + xn] * fo
    return out


def level(x, target_db, mode='peakrms'):
    m = x.mean(1) if x.ndim > 1 else x
    if mode == 'rms':
        cur = 20 * np.log10(np.sqrt((m ** 2).mean()) + 1e-12)
    else:
        w = int(0.4 * SR)
        if len(m) <= w:
            cur = 20 * np.log10(np.sqrt((m ** 2).mean()) + 1e-12)
        else:
            c = np.concatenate([[0], np.cumsum(m ** 2)])
            cur = 10 * np.log10(((c[w:] - c[:-w]) / w).max() + 1e-12)
    y = x * 10 ** ((target_db - cur) / 20)
    pk = np.abs(y).max()
    if pk > 10 ** (-1 / 20): y *= 10 ** (-1 / 20) / pk
    return y


def ramp_gain(x, g0, g1):
    g = np.linspace(g0, g1, x.shape[0])
    return x * (g[:, None] if x.ndim > 1 else g)


FAR = 'highpass=f=350,lowpass=f=2800'
# (item, var, src, ss, t, af, ch, reverb, wet, fade_in, fade_out, target_dB, extra, note)
R = [
 ('rain_loop', 'a', '177479', 5, 22, None, 2, None, 0, 0, 0, -28, {'loop': (20, 2), 'mode': 'rms'}, '고른 빗소리, 잔잔함. 20초 무봉합 루프'),
 ('rain_loop', 'b', '667775', 5, 22, None, 2, None, 0, 0, 0, -28, {'loop': (20, 2), 'mode': 'rms'}, '숲·잎 위에 떨어지는 밤비(풀밭 장면용). 20초 루프'),
 ('rain_loop', 'c', '704395', 10, 22, None, 2, None, 0, 0, 0, -28, {'loop': (20, 2), 'mode': 'rms'}, '중간 세기 밤비, 처마 물방울 포함. 20초 루프'),
 ('rain_loop', 'd', '501243', 5, 22, 'lowpass=f=1100', 2, None, 0, 0, 0, -30, {'loop': (20, 2), 'mode': 'rms'}, '실내에서 듣는 먹먹한 비(문 닫힌 뒤·I6 잠듦용). 20초 루프'),

 ('thunder_distant', 'a', '581124', 0, None, 'lowpass=f=2500', 2, None, 0, 0.05, 0.8, -22, {}, '짧고 낮게 구르는 먼 천둥 8초'),
 ('thunder_distant', 'b', '347562', 0, 9, 'lowpass=f=2200', 2, None, 0, 0.05, 2.0, -22, {}, '서서히 커졌다 사라지는 천둥 9초'),
 ('thunder_distant', 'c', '195522', 0, 8, 'lowpass=f=1800', 2, None, 0, 0.3, 2.0, -22, {}, '아주 멀리서 웅웅 울리는 천둥 8초'),

 ('lightning', 'a', '475094', 0, 3.5, None, 2, None, 0, 0.003, 0.8, -14, {}, '짧은 쾅 + 짧은 여운 3.5초'),
 ('lightning', 'b', '188767', 0, 3.0, None, 2, None, 0, 0.003, 0.6, -14, {}, '실제 근거리 낙뢰 녹음, 찢어지는 질감 3초'),
 ('lightning', 'c', '743447', 0, 3.5, None, 2, None, 0, 0.003, 1.2, -14, {}, '단단한 한 방 + 깔끔한 감쇠 3.5초'),

 ('cat_meow_small', 'a', '448084', 0, None, 'vibrato=f=7:d=0.25', 1, 'far', 0.08, 0.005, 0.05, -22, {}, '아기 고양이 짧은 울음 + 약한 떨림'),
 ('cat_meow_small', 'b', '479272', 0, None, 'vibrato=f=6:d=0.35,lowpass=f=6000', 1, 'far', 0.08, 0.005, 0.08, -22, {}, '가늘고 조금 긴 울음, 떨림 강하게'),
 ('cat_meow_small', 'c', '64015', 0, None, 'asetrate=48000*1.06,aresample=48000,vibrato=f=6.5:d=0.3', 1, 'far', 0.08, 0.005, 0.06, -23, {}, '새끼 울음(음 약간 올림) + 떨림'),

 ('cat_hiss', 'a', '146963', 0, None, None, 1, None, 0, 0.01, 0.1, -18, {}, '길게 끄는 하악 1.5초'),
 ('cat_hiss', 'b', '485952', 0, None, None, 1, None, 0, 0.005, 0.08, -18, {}, '짧고 날카로운 하악 0.7초'),
 ('cat_hiss', 'c', '819958', 1.4, 1.4, None, 1, None, 0, 0.01, 0.15, -18, {}, '확 내뱉는 하악 1.4초'),

 ('footsteps_grass', 'a', '521587', 0, 2.2, None, 1, None, 0, 0.01, 0.2, -20, {'ramp': (0.45, 1.0)}, '부츠로 풀 밟는 또렷한 걸음 3보, 다가오며 커짐'),
 ('footsteps_grass', 'b', '740145', 0, 2.2, None, 1, None, 0, 0.01, 0.2, -20, {'ramp': (0.5, 1.0)}, '밤 풀밭 조심스러운 걸음'),
 ('footsteps_grass', 'c', '398685', 1.5, 2.2, None, 1, None, 0, 0.05, 0.2, -20, {'ramp': (0.5, 1.0)}, '수풀·잎 바스락이 많은 걸음'),

 ('cloak_swish', 'a', '718668', 1.6, 1.5, None, 1, None, 0, 0.02, 0.2, -22, {}, '천으로 감싸는 소리 1.5초'),
 ('cloak_swish', 'b', '163164', 0, None, None, 1, None, 0, 0.005, 0.2, -22, {}, '두꺼운 천 펄럭임 1.7초'),
 ('cloak_swish', 'c', '320144', 0, None, 'asetrate=48000*0.85,aresample=48000', 1, None, 0, 0.01, 0.15, -22, {}, '담요 스침을 낮춰 무겁게 1.4초'),

 ('door_creak_open', 'a', '273466', 0.8, 3.0, None, 1, 'hall', 0.25, 0.02, 0.6, -18, {}, '큰 문 긴 삐걱 + 홀 잔향'),
 ('door_creak_open', 'b', '456763', 2.7, 2.8, None, 1, 'hall', 0.2, 0.05, 0.5, -18, {}, '성문(도개교형) 나무 삐걱 열림 + 홀 잔향'),
 ('door_creak_open', 'c', '407305', 0, 2.6, None, 1, 'hall', 0.2, 0.01, 0.5, -18, {}, '오래된 성 나무문 걸쇠 풀림 + 짧은 삐걱'),

 ('door_close_thud', 'a', '372877', 0, None, None, 1, 'hall', 0.35, 0.002, 0.3, -14, {}, '쇠 덧댄 나무문 쾅 + 홀 잔향'),
 ('door_close_thud', 'b', '159553', 0, None, None, 1, None, 0, 0.002, 0.2, -14, {}, '성문 닫힘, 안뜰 메아리가 녹음에 포함'),
 ('door_close_thud', 'c', '216879', 0.6, 0.62, 'asetrate=48000*0.75,aresample=48000,lowpass=f=5000', 1, 'hall', 0.4, 0.002, 0.1, -14, {}, '단단한 나무문 닫힘을 낮춰 무겁게 + 홀 잔향'),

 ('armor_clank', 'a', '443746', 0, 2.0, None, 1, None, 0, 0.005, 0.15, -17, {}, '갑옷 움직임 철컥 두 번'),
 ('armor_clank', 'b', '523745', 0, 1.2, None, 1, None, 0, 0.002, 0.3, -17, {}, '갑옷 한 번 쩔그렁 + 울림'),
 ('armor_clank', 'c', '363173', 0, None, None, 1, None, 0, 0.002, 0.15, -17, {}, '흉갑 집어드는 짧은 철컥'),

 ('bell_small', 'a', '791511', 0, None, None, 1, None, 0, 0.001, 0.1, -22, {}, '구슬방울(그렐로) 하나 — 고양이 목방울과 가장 가까운 형태'),
 ('bell_small', 'b', '360948', 0, 1.2, None, 1, None, 0, 0.001, 0.3, -22, {}, '작은 종 한 번 딸랑'),
 ('bell_small', 'c', '531031', 0, 1.0, 'highpass=f=500', 1, None, 0, 0.001, 0.3, -22, {}, '맑은 작은 방울 짧게'),

 ('wildcat_meow_distant', 'a', '406613', 0, None, FAR, 1, 'far', 0.55, 0.02, 0.3, -28, {}, '멀리서 길게 우는 들고양이(원래도 먼 녹음) + 거리 처리'),
 ('wildcat_meow_distant', 'b', '682083', 0, None, FAR, 1, 'far', 0.5, 0.02, 0.3, -28, {}, '먼 고양이 울부짖음 짧게'),
 ('wildcat_meow_distant', 'c', '220019', 0, None, FAR, 1, 'far', 0.6, 0.02, 0.3, -28, {}, '또렷한 울음을 창밖 거리로 밀어냄'),

 ('footsteps_run_stone', 'a', '118984', 0.5, 3.0, None, 1, 'hall', 0.3, 0.02, 0.3, -18, {'ramp': (0.6, 1.0)}, '여성 대리석 바닥 달리기 + 홀 잔향'),
 ('footsteps_run_stone', 'b', '448856', 0, 3.0, 'lowpass=f=7000', 1, 'hall', 0.3, 0.02, 0.3, -19, {'ramp': (0.6, 1.0)}, '굽 신발 다다닥(또각 성향) + 홀 잔향'),
 ('footsteps_run_stone', 'c', '397333', 0.4, 3.0, None, 1, 'hall', 0.3, 0.02, 0.3, -18, {'ramp': (0.6, 1.0)}, '맨발에 가까운 부드러운 홀 달리기'),

 ('dress_rustle', 'a', '556711', 0, 3.0, None, 1, None, 0, 0.05, 0.3, -24, {}, '천 바스락 연속 3초'),
 ('dress_rustle', 'b', '864644', 0.3, 3.0, 'lowpass=f=6000', 1, None, 0, 0.05, 0.3, -24, {}, '부드러운 천 쓸림 3초'),
 ('dress_rustle', 'c', '389417', 4.9, 3.0, None, 1, None, 0, 0.05, 0.3, -24, {}, '두꺼운 천이 쓸고 지나감 3초'),

 ('panting_female', 'a', '151215', 0, 3.3, None, 1, 'room', 0.1, 0.02, 0.3, -22, {}, '여성 숨 몰아쉼 4회'),
 ('panting_female', 'b', '95567', 0, 3.0, None, 1, 'room', 0.1, 0.05, 0.4, -22, {}, '빠르고 얕은 헐떡임'),
 ('panting_female', 'c', '346213', 0.3, 3.0, None, 1, 'room', 0.1, 0.02, 0.3, -22, {}, '숨 크게 들이켜고 내쉬기(간격 넓음)'),

 ('wind_gate', 'a', '734663', 0, 8.5, None, 2, None, 0, 0.6, 1.5, -24, {}, '부드러운 산들바람, 서서히 들어옴 8.5초'),
 ('wind_gate', 'b', '146932', 0, 7.7, None, 2, None, 0, 0.2, 1.5, -24, {}, '문 열리며 훅 들어오는 돌풍 7.7초'),
 ('wind_gate', 'c', '459977', 22, 8, None, 2, None, 0, 1.5, 1.5, -24, {}, '잔잔한 지속 바람 8초(E2 대기 중에도 가능)'),

 ('cat_purr', 'a', '130968', 5, 6, None, 1, None, 0, 0.4, 0.8, -24, {}, '낮고 고른 그르릉 6초'),
 ('cat_purr', 'b', '508688', 0, 6, None, 1, None, 0, 0.4, 0.8, -24, {}, '가깝고 또렷한 그르릉 6초'),
 ('cat_purr', 'c', '86756', 2, 6, None, 1, None, 0, 0.4, 0.8, -24, {}, '숨소리 섞인 따뜻한 그르릉 6초'),
]

if __name__ == '__main__':
    OUT = sys.argv[1]; RAW = os.path.join(OUT, '_raw', 'freesound')
    prov = json.load(open(os.path.join(RAW, 'provenance.json'), encoding='utf-8'))
    out_items = {}
    for item, var, src, ss, t, af, ch, rv, wet, fi, fo, tgt, ex, note in R:
        x = seg(src, ss, t, af, ch)
        if 'loop' in ex: x = make_loop(x, *ex['loop'])
        if 'ramp' in ex: x = ramp_gain(x, *ex['ramp'])
        if 'loop' not in ex: x = fades(x, fi, fo)  # 잔향 전에 건조음 페이드(끝이 뚝 끊기지 않게)
        if rv: x = fades(reverb(x, rv, wet), 0, 0.05)
        x = level(x, tgt, ex.get('mode', 'peakrms'))
        fn = f'{item}_{var}_fs{src}.wav'
        save(os.path.join(OUT, item, fn), x)
        p = prov[src]
        proc = []
        if ss or t: proc.append(f'구간 {ss}s~{(ss + t) if t else "끝"}s')
        if af: proc.append(f'ffmpeg 필터 {af}')
        if 'loop' in ex: proc.append(f'{ex["loop"][0]}초 무봉합 루프(끝 {ex["loop"][1]}초 등전력 크로스페이드)')
        if 'ramp' in ex: proc.append(f'접근감 음량 램프 {ex["ramp"][0]}→{ex["ramp"][1]}')
        if rv: proc.append(f'합성 IR 잔향 {rv}(wet {wet})')
        proc.append('루프라 페이드 없음' if 'loop' in ex else f'페이드 in {fi}s / out {fo}s')
        proc.append(f'레벨 {tgt} dBFS({"전체 RMS" if ex.get("mode") == "rms" else "최대 0.4초 RMS"}), 피크 -1 dBFS 제한')
        out_items.setdefault(item, []).append({
            'file': f'{item}/{fn}', 'variant': var, 'note_ko': note, 'duration_s': round(x.shape[0] / SR, 2),
            'channels': ch, 'loop': 'loop' in ex,
            'sources': [{'type': 'freesound', 'id': src, 'title': p['title'], 'author': p['author'], 'url': p['page'],
                         'license': p['license'], 'raw_file': f'_raw/freesound/{src}.mp3', 'raw_sha256': p['sha256']}],
            'processing': proc})
        print(fn, round(x.shape[0] / SR, 2))
    json.dump(out_items, open(os.path.join(OUT, '_processed.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
