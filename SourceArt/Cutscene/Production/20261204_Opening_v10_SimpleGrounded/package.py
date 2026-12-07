from pathlib import Path
import json,hashlib,html
from PIL import Image
R=Path(__file__).parent
model=json.loads((R/'model_proof.json').read_text())
assert model['geometry_unchanged'] and model['geometry_before']==model['geometry_after']
source=Path(model['source'])
assert hashlib.sha256(source.read_bytes()).hexdigest()==model['source_sha256']
rows=[]
for p in sorted((R/'Opening').glob('*.png')):
 im=Image.open(p);assert im.size==(1672,941)
 rows.append({'file':'Opening/'+p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size':im.size})
assert len(rows)==2
(R/'manifest.json').write_text(json.dumps({'status':'CORRECTED_TWO_SHOTS_NOT_GAME_INTEGRATED','background_method':'Built-in image_gen editing','cat_method':'Original game mesh render, uniform compositing, pigment treatment only','source_model_sha256':model['source_sha256'],'geometry_hash':model['geometry_after'],'scope':['OP_03_Command','OP_04b_HeadsTurn'],'other_six_shots':'Not revised in this pass','files':rows},indent=2))
cards=''.join(f'<figure><img src="{row["file"]}"><figcaption>{html.escape(Path(row["file"]).stem)}</figcaption></figure>' for row in rows)
(R/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>오프닝 문제 컷 2장 수정</title><style>body{background:#29231d;color:#eadbc2;font:18px sans-serif;max-width:1500px;margin:30px auto}figure{margin:24px 0}img{width:100%}a{color:#eadbc2}</style><h1>갑옷 접지 · 팔 연결 · 고양이 가독성 수정</h1><p>수정 범위: 명령 / 모두 돌아봄 두 컷. 게임 미반영. 다른 6컷은 이번 수정 범위에 포함하지 않음.</p>'+cards+'<p><a href="prompts.json">사용 프롬프트</a> · <a href="model_proof.json">원본 모델 기록</a></p>',encoding='utf-8')
(R/'HANDOFF.md').write_text('''# 오프닝 문제 컷 2장 수정

- OP_03_Command: 마왕 전신, 단순한 팔 동작, 갑옷 두 명의 다리와 발 전체 표시.
- OP_04b_HeadsTurn: 마왕 양팔을 자연스럽게 내리고 고양이 쪽으로 고개를 돌림. 갑옷 발까지 표시.
- 묘사와 해칭을 줄이고 갈색 잉크 유지. 고양이 색 농도를 높이고 원본 모델의 면 정보 보존.
- 고양이: 원본 게임 메시/리그 렌더. 균일 축소만 사용. AI로 고양이를 다시 그리지 않음.
- 배경: built-in image_gen 편집. 프롬프트는 prompts.json.
- 두 최종 PNG 육안 확인. 원본 모델 해시 및 메시/리그 불변 검사 통과.
- 게임/시퀀스/영상은 수정하지 않음. 나머지 6컷까지 수정한 전체 패키지가 아님.
''',encoding='utf-8')
print(json.dumps({'outputs':len(rows),'original_model_unchanged':True,'geometry_unchanged':True,'gallery':str(R/'index.html')}))
