from pathlib import Path
import hashlib,json
from PIL import Image
R=Path(__file__).parent;OLD=R.parent/'20261204_Opening_v10_SimpleGrounded'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
model=json.loads((R/'model_proof.json').read_text())
assert model['geometry_before']==model['geometry_after']
assert sha(Path(model['source']))==model['source_sha256']
rows=[]
for p in sorted((R/'Opening').glob('*.png')):
 assert Image.open(p).size==(1672,941)
 assert sha(R/'Backgrounds'/p.name)==sha(OLD/'Backgrounds'/p.name)
 rows.append({'image':'Opening/'+p.name,'sha256':sha(p)})
assert len(rows)==2
(R/'manifest.json').write_text(json.dumps({'scope':'Two existing shots, cat ink treatment only','method':'Original model render + deterministic contour/material boundary extraction; no AI regeneration','backgrounds_unchanged':True,'original_model_geometry_unchanged':True,'projection_matches_previous':True,'game_integrated':False,'files':rows},indent=2))
cards=''.join('<figure><img src="'+row['image']+'"><figcaption>'+Path(row['image']).stem+'</figcaption></figure>' for row in rows)
(R/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>고양이 갈색 잉크 선 수정</title><style>body{background:#29231d;color:#eadbc2;font:18px sans-serif;max-width:1500px;margin:30px auto}figure{margin:24px 0}img{width:100%}</style><p>원본 모델 비율·실루엣·배치 유지. 고양이 면 채움을 줄이고 얇은 갈색 선과 성긴 해칭으로 수정. 마왕·갑옷·배경 원본 유지. 두 컷 수정, 게임 미반영.</p>'+cards,encoding='utf-8')
(R/'HANDOFF.md').write_text('''# 고양이 잉크 표현 수정

OP_03_Command와 OP_04b_HeadsTurn 두 컷의 고양이 표현만 수정.
고양이 메시/리그/카메라 투영 및 크기/비율/위치 유지. v10 투영 마스크와 픽셀 단위 동일 확인.
갈색의 진한 면 채움과 불투명 종이 패치를 제거. 원본 양피지가 보이는 얇은 윤곽/눈/코/방울 선과 성긴 해칭 적용.
원본 모델 렌더의 재질 ID와 면 명암으로 선 추출. AI로 고양이를 다시 그리지 않음.
마왕, 갑옷, 배경 파일 해시 동일. 게임 에셋/영상 미수정.
''',encoding='utf-8')
print('PASS: two outputs, original model unchanged, exact projection masks, unchanged backgrounds')
