from pathlib import Path
import json,hashlib,shutil
from PIL import Image
root=Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v9_ReferenceComposition")
proof=json.loads((root/"model_proof.json").read_text())
source=Path(proof["source"])
assert hashlib.sha256(source.read_bytes()).hexdigest()==proof["source_sha256"]
assert proof["geometry_before"]==proof["geometry_after"]
assert len(proof["shots"])==8 and all(s["geometry_hash"]==proof["geometry_before"] for s in proof["shots"])
proof["method"]="Original mesh/rest rig, camera/pose changes, existing action samples plus OP02 rotation-only carried pose. Directional material tone, Freestyle outlines, deterministic absorbed brown ink. No AI after cat render."
proof["source_preserved"]=True
(root/"model_proof.json").write_text(json.dumps(proof,indent=2))
comp=json.loads((root/"composite_proof.json").read_text())
assert len(comp)==8 and all(r["original_projection_alpha_sha256"]==r["saved_projection_alpha_sha256"] for r in comp)
shutil.copy2(source,root/"OriginalGameCat.blend")
rows=[]
for p in sorted((root/"Opening").glob("*.png")):
 assert Image.open(p).size==(1672,941)
 rows.append({"file":"Opening/"+p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"size":[1672,941]})
assert len(rows)==8
manifest={"status":"Artwork revision, visually inspected, NOT game integrated/user approved","style_authority":"User attachment preserved as StyleReference.png","scope":"Return to attached brown-ink parchment style; restore Maou identity from actual model and recompose opening scenes","cat":"Same original geometry all 8, tone/hatching only; pose and camera vary","source_preserved":True,"model_geometry_before_after_equal":True,"images":rows}
(root/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
cards=[]
for r in rows:
 id=Path(r["file"]).stem
 cards.append('<article><h2>'+id+'</h2><a href="'+r["file"]+'"><img src="'+r["file"]+'"></a></article>')
(root/"index.html").write_text('''<!doctype html><html lang="ko"><meta charset="utf-8"><title>오프닝 · 첨부 그림체와 새 구도</title><style>body{background:#efdfc2;color:#644326;font:16px system-ui;max-width:1600px;margin:24px auto;padding:0 24px}h1{font-size:26px}h2{font-size:16px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}img{width:100%;display:block}a{color:#765333}@media(max-width:850px){.grid{grid-template-columns:1fr}}</style><h1>첨부 그림체 · 오프닝 구도 재구성</h1><p>마왕의 뿔·베일·의상을 복원하고, 앞뒤 거리와 시점이 다른 구도로 바꿨습니다. 고양이는 동일한 원본 메시를 사용합니다. 게임 미반영.</p><p><a href="StyleReference.png">사용자 첨부 기준 그림</a> · <a href="model_proof.json">원본 모델 보존 기록</a> · <a href="background_prompts.json">배경 생성·수정 프롬프트</a></p><main class="grid">'''+''.join(cards)+'</main></html>',encoding="utf-8")
(root/"HANDOFF.md").write_text("""# Current opening artwork v9: user reference style and new compositions
Latest user rejects v8 crude doodle treatment and changed Maou appearance, chooses attached v7-like brown-ink parchment example. Exact supplied reference is StyleReference.png. Restore finer ink/wash and actual Maou curled horns, eye veil, long hair/veil, diamond costume. New scene compositions: queen left cradling cat right (OP00); oblique deep window (OP01); close three-quarter guard carrying cat (OP02); queen shoulder foreground and staggered guards (OP03); oblique hands (OP04a); low cat foreground toward staggered armor (OP04b); close oblique rear window (OP05). OP06 retains main room landmarks but softer framing.

Original game cat geometry remains fixed: original .blend directly rendered, native actions/rig poses and camera only; deterministic directional-tone + paper/ink composite. 7485 vertices,14910 triangles, same geometry hash all8; source .blend preserved. Backgrounds only generated with built-in imagegen. No AI receives final cat. OriginalGameCat.blend, CatRenders, model_proof.json and composite_proof.json preserve evidence.

Claude integration owner. Adopt eight illustrations as one set; preserve newer 3D/motion/audio. Because latest user requested new composition, OP00 3D-to-illustration and OP06-to-menu transitions must be realigned/verified before publication. Update OP06 movie endpoint and MenuMatchedImage together. No game/movie integration or runtime approval claimed here. File handoff only, no confirmed CCCC delivery.
""",encoding="utf-8")
old=root.parent/"20261204_Opening_v8_ModelDoodle"/"HANDOFF.md"
old.write_text("SUPERSEDED: Latest user chose attached style and new compositions; see ../20261204_Opening_v9_ReferenceComposition/HANDOFF.md.\n\n"+old.read_text(encoding="utf-8"),encoding="utf-8")
print(json.dumps({"images":8,"geometry_preserved":True,"source_preserved":True,"all_sizes":[1672,941],"game_integrated":False}))

