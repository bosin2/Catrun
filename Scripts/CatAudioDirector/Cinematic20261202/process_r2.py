"""2차 후보 가공(1차 청음 피드백 반영). 레이어 합성 + rubberband 음높이 보정.
사용: python -X utf8 process_r2.py <out_root>"""
import sys, os, json, shutil, hashlib, subprocess, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audiolib import SR, save
import process as P  # reverb, fades, level 재사용 (process.py 는 import 시 실행되지 않게 가드됨)

KSRC = r'C:\Users\whghk\Catrun\Saved\CatAudioDirector\KenneyCC0_20261202\src'
OUT = RAW = KRAW = prov = None


def init(out):
    global OUT, RAW, KRAW, prov
    OUT = out; RAW = os.path.join(OUT, '_raw', 'freesound'); KRAW = os.path.join(OUT, '_raw', 'kenney')
    prov = json.load(open(os.path.join(RAW, 'provenance.json'), encoding='utf-8'))
KPACK = {'impact': 'kenney_impact-sounds', 'rpg': 'kenney_rpg-audio'}


def path_of(src):
    if src.startswith('k:'):  # k:pack/name
        pack, name = src[2:].split('/')
        os.makedirs(KRAW, exist_ok=True)
        dst = os.path.join(KRAW, name + '.ogg')
        if not os.path.exists(dst): shutil.copy2(os.path.join(KSRC, KPACK[pack], 'Audio', name + '.ogg'), dst)
        return dst
    return os.path.join(RAW, src + '.mp3')


def load_seg(src, ss=0, t=None, af=None, ch=1):
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(ss)]
    if t: cmd += ['-t', str(t)]
    cmd += ['-i', path_of(src), '-af', 'aresample=48000' + (',' + af if af else ''),
            '-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-']
    a = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(np.float64)
    return a.reshape(-1, ch) if ch > 1 else a


def layer(parts, ch=1):
    """parts: [(src, ss, t, af, offset_s, gain_db)]"""
    segs = []
    for src, ss, t, af, off, g in parts:
        x = P.fades(load_seg(src, ss, t, af, ch), 0.002, 0.02) * 10 ** (g / 20)
        segs.append((int(off * SR), x))
    n = max(o + len(x) for o, x in segs)
    out = np.zeros((n, ch)) if ch > 1 else np.zeros(n)
    for o, x in segs: out[o:o + len(x)] += x
    return out


def src_info(src):
    if src.startswith('k:'):
        pack, name = src[2:].split('/')
        return {'type': 'kenney', 'title': f'{KPACK[pack]}/{name}.ogg', 'author': 'Kenney', 'url': f'https://kenney.nl/assets/{KPACK[pack][7:]}',
                'license': 'CC0 1.0', 'raw_file': f'_raw/kenney/{name}.ogg'}
    p = prov[src]
    return {'type': 'freesound', 'id': src, 'title': p['title'], 'author': p['author'], 'url': p['page'],
            'license': p['license'], 'raw_file': f'_raw/freesound/{src}.mp3', 'raw_sha256': p['sha256']}


RB = lambda k, hp: f'rubberband=pitch={k}:formant=shifted,highpass=f={hp}'
VLP = 'lowpass=f=1400'
# (item, var, parts, ch, reverb, wet, fi, fo, target_dB, note)
R = [
 # 고양이 울음: 성묘 톤, 떨림 가공 없음
 ('cat_meow_small', 'd', [('825631', 0, None, None, 0, 0)], 1, 'far', 0.05, 0.005, 0.08, -22, '부드럽게 낑— 하는 성묘 울음(가공 떨림 없음)'),
 ('cat_meow_small', 'e', [('618900', 0, None, None, 0, 0)], 1, 'far', 0.05, 0.005, 0.1, -22, '작게 우는 성묘 "냐아"'),
 ('cat_meow_small', 'f', [('814893', 0, None, None, 0, 0)], 1, 'far', 0.05, 0.005, 0.06, -23, '다 큰 암고양이 짧은 울음'),
 ('cat_meow_small', 'g', [('866536', 0, None, None, 0, 0)], 1, 'far', 0.05, 0.005, 0.1, -23, '조용하고 순한 울음'),
 # 번개: 선택된 a를 작게
 ('lightning', 'a2', [('475094', 0, 3.5, None, 0, 0)], 2, None, 0, 0.003, 0.8, -20, '[선택한 A를 6dB 작게]'),
 ('lightning', 'a3', [('475094', 0, 3.5, 'lowpass=f=6000', 0, 0)], 2, None, 0, 0.003, 0.8, -24, '[선택한 A를 10dB 작게 + 날카로움 조금 줄임]'),
 # 문 닫힘: A 기반으로 둔탁하게
 ('door_close_thud', 'd', [('372877', 0, None, 'asetrate=48000*0.88,aresample=48000,' + VLP, 0, 0)], 1, 'hall', 0.3, 0.002, 0.3, -14, 'A를 낮추고 고음 깎아 둔탁하게 + 홀 잔향'),
 ('door_close_thud', 'e', [('372877', 0, None, 'lowpass=f=1800', 0, 0), ('449955', 0, None, 'asetrate=48000*0.7,aresample=48000,lowpass=f=1200', 0, -2)], 1, 'hall', 0.3, 0.002, 0.3, -14, 'A + 낮은 나무 쿵을 겹쳐 묵직하게'),
 ('door_close_thud', 'f', [('367221', 0.2, 2.6, 'lowpass=f=2200', 0, 0)], 1, 'hall', 0.25, 0.01, 0.4, -14, '저택 무거운 나무문 닫힘(금속감 없음) + 홀 잔향'),
 # 갑옷 철컥: 재료 교체 (Freesound 금속 + Kenney 철판·쇠미늘 새 조합)
 ('armor_clank', 'd', [('k:impact/impactPlate_medium_001', 0, None, None, 0, 0), ('k:rpg/handleCoins', 0, None, 'asetrate=48000*0.67,aresample=48000', 0.04, -6)], 1, 'room', 0.15, 0.001, 0.2, -17, '철판 철컥 + 낮춘 쇠미늘 짤랑'),
 ('armor_clank', 'e', [('616492', 0, None, 'asetrate=48000*0.85,aresample=48000', 0, 0), ('k:rpg/metalLatch', 0, None, 'asetrate=48000*0.8,aresample=48000', 0.07, -4)], 1, 'room', 0.15, 0.001, 0.2, -17, '쇳덩이 철컥 + 이음쇠 걸림'),
 ('armor_clank', 'f', [('k:impact/impactMetal_light_002', 0, None, 'asetrate=48000*0.8,aresample=48000', 0, 0), ('k:impact/impactPlate_light_000', 0, None, None, 0.16, -2), ('k:rpg/handleCoins2', 0, None, 'asetrate=48000*0.6,aresample=48000', 0.02, -10)], 1, 'room', 0.15, 0.001, 0.2, -17, '철-컥 두 박자 + 은은한 쇠미늘'),
 # 방울: 단일 방울 하나, 약하게
 ('bell_small', 'd', [('691327', 0, 1.2, None, 0, 0)], 1, None, 0, 0.002, 0.3, -24, '방울 하나를 약하게 흔든 소리(녹음 제목: Weak - Smooth)'),
 ('bell_small', 'e', [('691327', 0, 0.55, None, 0, 0)], 1, None, 0, 0.002, 0.15, -24, '같은 방울, 딸랑 한 번만 짧게'),
 ('bell_small', 'f', [('629517', 2.0, 1.1, None, 0, 0)], 1, None, 0, 0.005, 0.3, -24, '애완동물 장난감 방울 한 번 흔듦'),
 # 드레스: 갸냘프게(가볍고 얇게, 고음 위주)
 ('dress_rustle', 'd', [('761018', 0, None, 'highpass=f=1200', 0, 0), ('761018', 0, None, 'highpass=f=1200,asetrate=48000*1.08,aresample=48000', 0.95, -3), ('761018', 0, None, 'highpass=f=1200', 1.9, -5)], 1, None, 0, 0.05, 0.4, -27, '가벼운 천이 사락사락 3초'),
 ('dress_rustle', 'e', [('841508', 0, None, 'highpass=f=1500', o, g) for o, g in [(0, -2), (0.42, 0), (0.85, -3), (1.3, -1), (1.72, -4), (2.15, -2), (2.55, -6)]], 1, None, 0, 0.02, 0.3, -27, '리본·얇은 천 스침을 달리는 박자로(약 0.43초 간격)'),
 ('dress_rustle', 'f', [('556711', 0, 3.0, 'highpass=f=2000', 0, 0)], 1, None, 0, 0.05, 0.3, -29, '1차 A를 고음만 남겨 얇게, 더 작게'),
 # 헐떡임: 선택한 B를 높고 얇게
 ('panting_female', 'b2', [('95567', 0, 3.0, RB(1.12, 300), 0, 0)], 1, 'room', 0.1, 0.05, 0.4, -22, '[선택한 B] 약 +2반음, 얇게'),
 ('panting_female', 'b3', [('95567', 0, 3.0, RB(1.19, 400), 0, 0)], 1, 'room', 0.1, 0.05, 0.4, -22, '[선택한 B] 약 +3반음, 더 얇게'),
 ('panting_female', 'b4', [('95567', 0, 3.0, RB(1.26, 500), 0, 0)], 1, 'room', 0.1, 0.05, 0.4, -22, '[선택한 B] 약 +4반음, 가장 가늘게'),
]

if __name__ == '__main__':
    init(sys.argv[1])
    res = {}
    for item, var, parts, ch, rv, wet, fi, fo, tgt, note in R:
        x = P.fades(layer(parts, ch), fi, fo)
        if rv: x = P.fades(P.reverb(x, rv, wet), 0, 0.05)
        x = P.level(x, tgt)
        tag = parts[0][0].split('/')[-1].replace('k:', 'k')
        fn = f'{item}_r2{var}_{"fs" + tag if not parts[0][0].startswith("k:") else "kenney"}.wav'
        save(os.path.join(OUT, item, fn), x)
        proc = []
        for src, ss, t, af, off, g in parts:
            d = f'{src_info(src)["title"]}'
            if ss or t: d += f' 구간 {ss}~{(ss + t) if t else "끝"}s'
            if af: d += f' 필터[{af}]'
            if off or g: d += f' @{off}s {g:+}dB'
            proc.append(d)
        if rv: proc.append(f'합성 IR 잔향 {rv}(wet {wet})')
        proc.append(f'페이드 in {fi}s / out {fo}s, 레벨 {tgt} dBFS(최대 0.4초 RMS), 피크 -1 dBFS 제한')
        srcs, seen = [], set()
        for p_ in parts:
            if p_[0] not in seen: seen.add(p_[0]); srcs.append(src_info(p_[0]))
        res.setdefault(item, []).append({'file': f'{item}/{fn}', 'variant': 'r2' + var, 'round': 2, 'note_ko': note,
            'duration_s': round(x.shape[0] / SR, 2), 'channels': ch, 'loop': False, 'sources': srcs, 'processing': proc})
        print(fn, round(x.shape[0] / SR, 2))
    json.dump(res, open(os.path.join(OUT, '_processed_r2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
