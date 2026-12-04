"""_processed.json + 재사용 후보 + BGM 조사 결과로 manifest.json 과 청취용 index.html 을 만든다.
사용: python -X utf8 build_page.py <out_root>"""
import sys, os, json, html, hashlib, glob
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1]
items = json.load(open(os.path.join(OUT, '_processed.json'), encoding='utf-8'))
oga = json.load(open(os.path.join(HERE, 'oga_bgm.json'), encoding='utf-8'))
r2p = os.path.join(OUT, '_processed_r2.json')
R2 = json.load(open(r2p, encoding='utf-8')) if os.path.exists(r2p) else {}
r3p = os.path.join(OUT, '_processed_r3.json')
R3 = json.load(open(r3p, encoding='utf-8')) if os.path.exists(r3p) else {}
sel1p = os.path.join(OUT, 'selection_final.json')
SEL1 = json.load(open(sel1p, encoding='utf-8')) if os.path.exists(sel1p) else {'pick': {}, 'memo': {}}
SEL1.setdefault('deferred', {})

ORDER = [
 ('rain_loop', '빗소리 루프', '오프닝 0~10초(검정에서 페이드인 → 풀밭 → 성문 홀에서 감소), I6 잠듦의 잔잔한 빗소리'),
 ('thunder_distant', '천둥(먼)', '오프닝 0~2초 검정, 1.2초에 시작'),
 ('cat_meow_small', '고양이 작고 떨리는 울음', '오프닝 2~3초 검정 속'),
 ('lightning', '번개', '오프닝 4.2초'),
 ('footsteps_grass', '풀 밟는 발소리(사람)', '오프닝 5~6초 마왕 접근(점점 커지게 처리)'),
 ('cat_hiss', '하악', '오프닝 6~7.5초 손 내밂에 하악질·앞발'),
 ('cloak_swish', '망토 스침', '오프닝 7.5~9초 망토로 감싸 안고 일어남'),
 ('door_creak_open', '큰 나무문 삐걱 열림', '오프닝 9~10초 성문 열림 / 엔딩 E1 0~2초 최종 성문'),
 ('door_close_thud', '문 닫힘 쿵', '오프닝 10~11초(수채화 전환과 함께)'),
 ('armor_clank', '갑옷 철컥', '일러스트 I2 목덜미 잡혀 돌아오는 고양이'),
 ('bell_small', '방울(소박하게)', 'I4b 딸랑 하드컷, E1 2~4초 걸음, E3-A 0~1초 문턱'),
 ('wildcat_meow_distant', '들고양이 울음(창밖 거리감)', 'I5 달밤 창가, LS_Tutorial 3초 창밖, 에필로그 A'),
 ('wind_gate', '바람(성문 밖 빛)', '엔딩 E1 0~2초 문 열리며, E2 대기 중 지속 가능'),
 ('footsteps_run_stone', '홀 돌바닥 달리는 발소리', '엔딩 E1 4~5.5초 뒤에서 들림, 5.5~8.5초 달려와 멈춤'),
 ('dress_rustle', '드레스 끌림', '엔딩 E1 5.5~8.5초'),
 ('panting_female', '헐떡임(여성, 대사 없음)', '엔딩 E1 8.5~11.5초 무릎 짚고 숨 고르기'),
 ('cat_purr', '고양이 그르릉', '엔딩 E3-B 4~7초 볼 비비기'),
]
REUSE = {
 'bell_small': [
  {'file': 'bell_small/bell_small_reuse1_round3f4_fs452379.wav', 'variant': 'reuse1',
   'note_ko': '[기존 재사용] 팀 SFX 3차 후보 f4 "작은 종 한 번 띵(가장 소박)"', 'origin': 'Saved/CatAudioDirector/TeamSFX_20261202/round3/SFX_Cat_Bell_Shake__f4.wav',
   'sources': [{'type': 'freesound', 'id': '452379', 'title': 'Small Bell #2', 'author': 'steffcaffrey', 'url': 'https://freesound.org/people/steffcaffrey/sounds/452379/', 'license': 'CC0 1.0'}]},
  {'file': 'bell_small/bell_small_reuse2_round3f3_fs255102.wav', 'variant': 'reuse2',
   'note_ko': '[기존 재사용] 팀 SFX 3차 후보 f3 "작은 징글벨 한 번"', 'origin': 'Saved/CatAudioDirector/TeamSFX_20261202/round3/SFX_Cat_Bell_Shake__f3.wav',
   'sources': [{'type': 'freesound', 'id': '255102', 'title': 'jingle3', 'author': 'soneproject', 'url': 'https://freesound.org/s/255102/', 'license': 'CC0 1.0'}]},
 ],
 'armor_clank': [
  {'file': 'armor_clank/armor_clank_reuse1_TeamSFX_C_ArmorMove.wav', 'variant': 'reuse1',
   'note_ko': '[기존 재사용] 1차 청음에서 채택된 갑옷 움직임(C, Kenney 동전 −9반음 + 가죽)', 'origin': 'Saved/CatAudioDirector/TeamSFX_20261202/candidates_c_raw/SFX_Armor_Move.wav',
   'sources': [{'type': 'kenney', 'title': 'RPG Audio handleCoins/beltHandle1', 'author': 'Kenney', 'url': 'https://kenney.nl/assets/rpg-audio', 'license': 'CC0 1.0'}]},
 ],
}
REUSE_REF = {
 'door_creak_open': '게임용 SFX_Door_Open 3차 후보 f1~f3(TeamSFX_20261202/round3, 사용자 판단 보류 중)도 같은 계열. 게임 문과 성문을 통일하려면 그쪽 선택을 따라도 된다.',
 'bell_small': '현재 게임 방울(팀원 A의 SFX_Cat_Bell_Shake, /Game/Audio/Player/BlackCat/S_CatBell_Test)은 1차 청음에서 "너무 화려함"으로 탈락해 후보에서 뺐다. 게임 방울을 3차에서 고르면 시네마틱도 같은 소리로 맞추는 것을 권장.',
 'armor_clank': '게임 갑옷 발소리(1차 채택 C, Kenney 철판)와 같은 질감을 원하면 reuse1.',
 'cat_purr': '프로젝트에 기존 그르릉 소리 없음.',
}
GAPS = {
 'dress_rustle': '2차는 실크·얇은 천·리본 스침으로 다시 찾아 고음 위주로 가볍게 만들었다. CC0 실크 녹음 자체가 적어 부족하면 직접 녹음(얇은 천 흔들기) 권장.',
 'footsteps_run_stone': '"달려와 미끄러지듯 멈춤"의 미끄러짐 끝음은 별도 후보 없음(달리기만). 필요하면 신발 끌림 하나 추가.',
 'panting_female': '성우 연기만큼 캐릭터성(애니풍 귀여움)은 없다. 최종은 성우/직접 녹음 대체 가능.',
 'cat_meow_small': '1차 A~C는 새끼 목소리+비브라토 가공(탈락). 2차 D~G는 성묘 울음, 가공 떨림 없음.',
}

entries = []
for key, name, scene in ORDER:
    cands = R3.get(key, []) + R2.get(key, []) + items.get(key, []) + REUSE.get(key, [])
    for c in cands:
        p = os.path.join(OUT, c['file'])
        c['sha256'] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
        c.setdefault('format', 'WAV 48kHz PCM16')
    entries.append({'id': key, 'name_ko': name, 'scene': scene, 'candidates': cands,
                    'last_selection': {'pick': SEL1['pick'].get(key), 'memo': SEL1['memo'].get(key), 'deferred': SEL1['deferred'].get(key)},
                    'existing_reuse_note': REUSE_REF.get(key), 'gap_note': GAPS.get(key)})

BGM = {
 'note': '다운로드하지 않았다. 후보 출처 목록만. 라이선스는 2026-12-02 각 페이지에서 확인.',
 'opening': {'mood': '비 오는 밤 → 발견 → 따뜻한 성 안. 오르골/피아노/하프 소편성, 약 26초(일러스트 구간 11~24초 위주)',
   'candidates': [
     {'title': 'Moonlit Lullaby for the Lost', 'author': oga['moonlit-lullaby-for-the-lost']['author'], 'url': oga['moonlit-lullaby-for-the-lost']['url'], 'license': 'CC0', 'why': '달밤·랜턴 설명의 자장가. I5 창가·I6 잠듦과 맞음'},
     {'title': '4 Music Box Tracks', 'author': oga['4-music-box-tracks']['author'], 'url': oga['4-music-box-tracks']['url'], 'license': 'CC0', 'why': '분위기별 오르골 4곡 — 방울/고양이 테마와 잘 어울림'},
     {'title': 'Goodbye Lullaby - Day 4', 'author': oga['goodbye-lullaby-day-4']['author'], 'url': oga['goodbye-lullaby-day-4']['url'], 'license': 'CC0', 'why': '잠드는 자장가'},
     {'title': 'Prologue Theme', 'author': oga['prologue-theme']['author'], 'url': oga['prologue-theme']['url'], 'license': 'CC0', 'why': 'RPG 컷신 도입부용'},
     {'title': 'Music Box Lullaby Clip (Freesound #163644)', 'author': 'AudioBitsAndBytes', 'url': 'https://freesound.org/s/163644/', 'license': 'CC0', 'why': '45초 오르골 클립'},
     {'title': 'Field recording Brahms lullaby music box (Freesound #416384)', 'author': 'Garuda1982', 'url': 'https://freesound.org/s/416384/', 'license': 'CC0 (곡 자체도 퍼블릭 도메인)', 'why': '실제 오르골 녹음, 소박함'},
   ]},
 'ending': {'mood': 'E1 18초부터 시작, E2 선택 대기 루프 → 에필로그·크레딧. 쓸쓸하지만 따뜻한 피아노/현악. 루프 가능해야 함',
   'candidates': [
     {'title': 'Snowfall', 'author': oga['snowfall']['author'], 'url': oga['snowfall']['url'], 'license': 'CC0', 'why': '무봉합 루프 버전 제공 — E2 대기에 바로 사용 가능'},
     {'title': 'Small Things', 'author': oga['small-things']['author'], 'url': oga['small-things']['url'], 'license': 'CC0', 'why': '쓸쓸한 순간용 배경'},
     {'title': 'Goodbye to Friends', 'author': oga['goodbye-to-friends']['author'], 'url': oga['goodbye-to-friends']['url'], 'license': 'CC0', 'why': '게임 후일담(afterward) 의도로 작곡 — 에필로그 A'},
     {'title': 'End Credits Theme ("Farewell")', 'author': oga['end-credits-theme']['author'], 'url': oga['end-credits-theme']['url'], 'license': 'CC0', 'why': '크레딧용'},
     {'title': 'Meadow Thoughts', 'author': oga['meadow-thoughts']['author'], 'url': oga['meadow-thoughts']['url'], 'license': 'CC0', 'why': '낮 풀밭(E3-A 풀밭 샷) 분위기'},
     {'title': 'Emotional piano loop', 'author': oga['emotional-piano-loop']['author'], 'url': oga['emotional-piano-loop']['url'], 'license': 'CC0', 'why': '짧은 피아노 루프'},
     {'title': 'Sad orchestral theme', 'author': oga['sad-orchestral-theme']['author'], 'url': oga['sad-orchestral-theme']['url'], 'license': 'CC0', 'why': '무손실 WAV 제공'},
   ]},
 'other_sources': [
   {'name': 'OpenGameArt (CC0 필터)', 'url': 'https://opengameart.org/art-search-advanced', 'license': 'CC0 필터 가능, 곡마다 확인'},
   {'name': 'FreePD', 'url': 'https://freepd.com/', 'license': '퍼블릭 도메인(CC0) 표기, 곡마다 확인'},
   {'name': 'incompetech (Kevin MacLeod)', 'url': 'https://incompetech.com/music/royalty-free/', 'license': 'CC BY 4.0 — 크레딧 표기 필수'},
   {'name': 'Suno (프로젝트 Cat Audio Director 파이프라인)', 'url': 'https://api.suno.com/mcp', 'license': '유료 생성 — 로그인·크레딧 사용 전 구체 배치에 대한 사용자 승인 필요(AGENTS.md). 현재 연결 안 됨'},
 ],
}

manifest = {
 'schema': 'catrun-cinematic-sfx-candidates/1', 'created': '2026-12-02',
 'purpose': '오프닝·엔딩 시네마틱 효과음 후보(Docs/Design/OpeningEnding.md 2-1, 4장, 6-7). 사용자 청음 선택용. 언리얼 미임포트.',
 'format': '항목별 하위 폴더, WAV 48kHz PCM16. 앰비언스(비·천둥·번개·바람)는 스테레오, 나머지 모노.',
 'source_quality_note': 'Freesound 원본은 공개 HQ 미리듣기 mp3(약 128kbps)를 사용했다. 최종 채택분은 Freesound 로그인 후 무손실 원본으로 같은 가공을 다시 적용하는 것을 권장.',
 'levels_note': '레벨은 장면 간 상대 균형을 위한 임시값(최대 0.4초 RMS 기준, 피크 -1 dBFS 제한). 최종 믹스에서 조정.',
 'raw_dir': '_raw/freesound (원본 mp3 + provenance.json, 각 소리 페이지에서 CC0 재확인)',
 'scripts': 'Scripts/CatAudioDirector/Cinematic20261202 (fs_search.py, fs_fetch.py, process.py, build_page.py)',
 'items': entries, 'bgm_research': BGM,
}
json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------------- HTML ----------------
E = html.escape
sec = []
for e in entries:
    rows = []
    for c in e['candidates']:
        s = c['sources'][0]
        src = '; '.join(f'<a href="{E(x["url"])}" target="_blank">{E(x.get("title", ""))}</a> — {E(x.get("author", ""))} ({E(x["license"])})' for x in c['sources'])
        reuse = c['variant'].startswith('reuse')
        r2 = c.get('round') == 2; r3 = c.get('round') == 3
        star = ' ★2차 선택' if e['last_selection']['pick'] == c['file'] else ''
        rows.append(f'''<label class="cand{' reuse' if reuse else ''}{' r2' if r2 else ''}{' r3' if r3 else ''}">
  <input type="radio" name="{e['id']}" value="{E(c['file'])}">
  <span class="tag">{E(c['variant'].upper())}</span>
  <span class="desc"><b>{E(c['note_ko'])}</b><span class="star">{star}</span><br><small>{c.get('duration_s', '')}{'초' if c.get('duration_s') else ''}{' · 루프' if c.get('loop') else ''} · {src}</small></span>
  <audio controls preload="none" {'loop' if c.get('loop') else ''} src="{E(c['file'])}"></audio>
</label>''')
    notes = ''.join(f'<p class="note">{E(n)}</p>' for n in (e['existing_reuse_note'], e['gap_note']) if n)
    r1 = e['last_selection']; pk = r1['pick']
    st1 = ('보류: ' + r1['deferred']) if r1['deferred'] and (not pk or pk == '__none__') else '선택 안 함' if not pk else ('전부 탈락' if pk == '__none__' else '선택: ' + pk.split('/')[-1])
    has2 = any(c.get('round') == 3 for c in e['candidates'])
    notes = f'<p class="r1">2차 결과 — {E(st1)}' + (f' · 메모 “{E(r1["memo"])}”' if r1['memo'] else '') + (' → <b>3차 후보 추가(청록 태그)</b>' if has2 else '') + '</p>' + notes
    sec.append(f'''<section id="{e['id']}"><h2>{E(e['name_ko'])} <code>{e['id']}</code></h2>
<p class="scene">장면: {E(e['scene'])}</p>{notes}
{''.join(rows)}
<label class="cand none"><input type="radio" name="{e['id']}" value="__none__"><span class="tag">X</span><span class="desc">전부 별로 — 다시 찾기</span></label>
<textarea data-item="{e['id']}" placeholder="메모 (예: 더 작게, 더 멀리)"></textarea></section>''')

def bgm_list(lst):
    return ''.join(f'<li><a href="{E(c["url"])}" target="_blank">{E(c["title"])}</a> — {E(c["author"] or "")} <span class="lic">{E(c["license"])}</span><br><small>{E(c["why"])}</small></li>' for c in lst)

page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>시네마틱 SFX 후보 청음 (2026-12-02)</title>
<style>
:root{{--bg:#16141a;--fg:#ece8f0;--mut:#9a93a6;--acc:#f0a050;--card:#221f28;--line:#34303c}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 "Malgun Gothic",system-ui,sans-serif;max-width:980px;margin:0 auto;padding:24px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:17px;margin:0 0 4px}} code{{color:var(--mut);font-size:12px}}
.top{{color:var(--mut);font-size:13px}} section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:14px 0}}
.scene{{color:var(--acc);margin:0 0 6px;font-size:13px}} .note{{color:var(--mut);font-size:12.5px;margin:2px 0 6px}}
.cand{{display:grid;grid-template-columns:22px 58px 1fr 300px;gap:8px;align-items:center;padding:6px 4px;border-top:1px solid var(--line);cursor:pointer}}
.cand.none{{grid-template-columns:22px 58px 1fr}} .cand.reuse .tag{{background:#3a5a3a}} .cand.r2 .tag{{background:#6a3fa0}} .cand.r3 .tag{{background:#1f7a80}}
.r1{{font-size:12.5px;margin:0 0 6px;color:#d8c8ff}} .star{{color:#ffd76a;font-size:12px;margin-left:6px}}
.cand:has(input:checked){{background:#2e2836}}
.tag{{background:#3b3546;border-radius:5px;text-align:center;font-size:12px;padding:2px 0}} audio{{width:300px;height:32px}}
small{{color:var(--mut)}} a{{color:#9cc4ff}} textarea{{width:100%;box-sizing:border-box;background:#1b1920;color:var(--fg);border:1px solid var(--line);border-radius:6px;margin-top:6px;min-height:32px}}
nav a{{display:inline-block;margin:2px 8px 2px 0;font-size:12.5px}} .bar{{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);z-index:2}}
button{{background:var(--acc);color:#1a1208;border:0;border-radius:6px;padding:6px 12px;font-weight:bold;cursor:pointer}} #out{{width:100%;min-height:90px;font-family:monospace;font-size:12px}}
.lic{{color:#8fd18f;font-size:12px}} ul{{padding-left:18px}} li{{margin:4px 0}}
</style></head><body>
<h1>《마왕님, 고양이가 도망갑니다》 오프닝·엔딩 효과음 후보</h1>
<p class="top"><b>3차 청음:</b> 2차까지 고른 항목은 미리 선택되어 있습니다(★). 청록 태그 = 3차 후보(헐떡임 에코 줄임), 보라 = 2차 후보. 방울은 보류 중. 항목마다 하나씩 고르세요(초록 태그 = 기존 프로젝트 소리 재사용). 선택은 이 브라우저에 자동 저장되고, 맨 아래 버튼으로 결과를 복사해 전달하면 됩니다.
모든 원본은 CC0(출처 링크 참고). 레벨은 임시값. 언리얼에는 아직 넣지 않았습니다.</p>
<div class="bar"><nav>{''.join(f'<a href="#{e["id"]}">{E(e["name_ko"])}</a>' for e in entries)}<a href="#bgm">BGM 후보</a></nav>
<label><input type="checkbox" id="solo" checked> 하나 재생 시 다른 소리 멈춤</label></div>
{''.join(sec)}
<section id="bgm"><h2>BGM 후보 출처 (내려받지 않음)</h2><p class="note">{E(BGM['note'])}</p>
<h3>오프닝</h3><p class="scene">{E(BGM['opening']['mood'])}</p><ul>{bgm_list(BGM['opening']['candidates'])}</ul>
<h3>엔딩</h3><p class="scene">{E(BGM['ending']['mood'])}</p><ul>{bgm_list(BGM['ending']['candidates'])}</ul>
<h3>그 밖의 출처</h3><ul>{''.join(f'<li><a href="{E(o["url"])}" target="_blank">{E(o["name"])}</a> <span class="lic">{E(o["license"])}</span></li>' for o in BGM['other_sources'])}</ul></section>
<section><h2>선택 결과</h2><button id="dump">선택 결과 JSON 만들기 + 복사</button> <span id="cnt" class="top"></span>
<textarea id="out" readonly></textarea></section>
<script>
const KEY='catrun_cine_sfx_20261202_r3';
const R1={json.dumps({k: v for k, v in SEL1['pick'].items() if v != '__none__'}, ensure_ascii=False)};
const st=JSON.parse(localStorage.getItem(KEY)||JSON.stringify({{pick:R1,memo:{{}}}}));
document.querySelectorAll('input[type=radio]').forEach(r=>{{ if(st.pick[r.name]===r.value) r.checked=true;
  r.addEventListener('change',()=>{{st.pick[r.name]=r.value;save();}}); }});
document.querySelectorAll('textarea[data-item]').forEach(t=>{{ t.value=st.memo[t.dataset.item]||'';
  t.addEventListener('input',()=>{{st.memo[t.dataset.item]=t.value;save();}}); }});
function save(){{localStorage.setItem(KEY,JSON.stringify(st));count();}}
function count(){{const n=document.querySelectorAll('section[id] input[type=radio]:checked').length;
  document.getElementById('cnt').textContent=n+' / {len(entries)} 항목 선택됨';}}
count();
document.addEventListener('play',e=>{{ if(!document.getElementById('solo').checked) return;
  document.querySelectorAll('audio').forEach(a=>{{ if(a!==e.target) a.pause(); }}); }},true);
document.getElementById('dump').onclick=()=>{{
  const res={{round:3,date:'2026-12-02',page:'SourceArt/Audio/Cinematic20261202/index.html',pick:st.pick,memo:st.memo}};
  const s=JSON.stringify(res,null,1); const o=document.getElementById('out'); o.value=s;
  navigator.clipboard&&navigator.clipboard.writeText(s).catch(()=>{{}}); o.select(); }};
</script></body></html>'''
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(page)
print('items', len(entries), 'candidates', sum(len(e['candidates']) for e in entries))
for e in entries: print(f"  {e['id']:22} {len(e['candidates'])}")
