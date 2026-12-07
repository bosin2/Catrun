from pathlib import Path
import json,hashlib,shutil
from PIL import Image
root=Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v8_ModelDoodle")
p=json.loads((root/"model_proof.json").read_text())
src=Path(p["source"])
assert hashlib.sha256(src.read_bytes()).hexdigest()==p["source_sha256"]
assert p["geometry_before"]==p["geometry_after"]
assert len(p["shots"])==8
assert all(s["geometry_hash"]==p["geometry_before"] for s in p["shots"])
p["method"]="Same original mesh and rest rig in all eight renders. Existing animation actions; OP02 carries a rotation-only pose override on original rig. Camera/material/ink rendering changed. No generative redraw of final cat."
p["rig_pose_overrides"]={"OP_02_Caught":{"armature_x_degrees":-65,"head_counter_x_degrees":65,"upperarms_x_degrees":60,"thighs_x_degrees":45,"bone_scaling":False,"rest_bone_edits":False}}
(root/"model_proof.json").write_text(json.dumps(p,indent=2))
c=json.loads((root/"composite_proof.json").read_text())
assert len(c)==8
assert all(r["original_projection_alpha_sha256"]==r["saved_projection_alpha_sha256"] for r in c)
shutil.copy2(src,root/"OriginalGameCat.blend")
shutil.copy2(Path(r"D:/Catrun/Scripts/CineSets/OpeningInk20261204/render_model.py"),root/"render_model.py")
shutil.copy2(Path(r"D:/Catrun/Scripts/CineSets/OpeningInk20261204/composite_ink.py"),root/"composite_ink.py")
rows=[]
for f in sorted((root/"Opening").glob("*.png")):
 im=Image.open(f);assert im.size==(1672,941)
 rows.append({"file":"Opening/"+f.name,"size":list(im.size),"sha256":hashlib.sha256(f.read_bytes()).hexdigest()})
assert len(rows)==8
manifest={"status":"Artwork candidate complete; visually inspected; no game integration or user approval claimed","cat_pipeline":"Original .blend -> existing rig poses/camera -> semantic flat render + Freestyle -> deterministic brown ink composite. Cat never passed to generative model after render.","same_source_mesh_all_8":True,"source_preserved":True,"source_sha256":p["source_sha256"],"geometry_hash":p["geometry_before"],"vertices":p["shots"][0]["vertices"],"triangles":p["shots"][0]["triangles"],"projection_masks_preserved":True,"background_pipeline":"Built-in imagegen, sparse doodle background plates without cats","images":rows}
(root/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
cards=[]
for r in rows:
 id=Path(r["file"]).stem
 cards.append('<article><h2>'+id+'</h2><a href="'+r["file"]+'"><img class="scene" src="'+r["file"]+'"></a><details><summary>원본 모델 렌더 → 잉크 처리 비교</summary><div class="compare"><figure><img src="CatRenders/'+id+'.png"><figcaption>같은 원본 메시에서 직접 렌더</figcaption></figure><figure><img src="CatInk/'+id+'.png"><figcaption>형태를 재생성하지 않고 잉크만 적용</figcaption></figure></div></details></article>')
page='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>원본 모델 · 낙서풍 잉크</title><style>body{background:#f1e4cd;color:#65482c;font:16px system-ui;margin:24px auto;max-width:1500px;padding:0 24px}h1{font-size:28px}h2{font-size:16px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}.scene{width:100%;display:block}.compare{display:flex;background:#e5d4b7}.compare figure{width:50%;margin:8px}.compare img{width:100%;object-fit:contain;height:280px}details{margin-top:8px}summary{cursor:pointer}a{color:#795627}@media(max-width:850px){.grid{grid-template-columns:1fr}}</style><h1>원본 고양이 모델 · 낙서풍 갈색 잉크</h1><p>8컷 모두 동일한 원본 .blend의 메시·리그 사용. 카메라와 자세를 잡은 뒤 잉크 처리만 적용했습니다. 고양이 재생성 없음.</p><p>게임 미반영. 각 컷 아래에서 원본 모델 렌더와 잉크 처리 결과를 비교할 수 있습니다.</p><p><a href="model_proof.json">원본 메시 보존 기록</a> · <a href="composite_proof.json">렌더 윤곽 보존 기록</a> · <a href="background_prompts.json">배경 생성 프롬프트</a></p><main class="grid">'''+''.join(cards)+'</main></html>'
(root/"index.html").write_text(page,encoding="utf-8")
(root/"HANDOFF.md").write_text("""# Opening v8: original game model + sparse doodle ink
This supersedes generated-cat v7. The user explicitly requires actual game-model geometry, not reference-image regeneration, plus simpler doodle treatment.

Use Opening/ eight PNGs as one set. Cat is NOT generated: same original SK_BlackCat_Final.blend (snapshot OriginalGameCat.blend) is rendered for every shot. Existing rig actions and cameras vary; OP02 uses a rotation-only carried pose on original bones. No vertex/remesh/rest-bone or bone-scale edits. Geometry hash before/after and all eight shots matches; source file hash unchanged. Material-only deterministic ink preserves projected regions; uniformly fit to layout with a foreground-hand occlusion in OP00. Bell/collar hidden via material/line filtering before OP04a. See model_proof.json and composite_proof.json.

Backgrounds ONLY use built-in imagegen, simplified sparse brown doodles, no cats. CatInk and CatRenders preserve reproducible intermediate layers. Final composite is never fed back to imagegen. Reproduce through render_model.py (Blender 5.2) and composite_ink.py (Pillow/Numpy/Scipy). Source script provenance: Scripts/CineSets/OpeningInk20261204.
Freestyle API reference used for render-only face filtering: https://docs.blender.org/manual/sl/5.3/render/freestyle/view_layer/line_set.html

Claude owns integration. Update eight opening inputs together, including OP06 end image and MenuMatchedImage together; preserve newer 3D/motion/audio. No movie, Unreal or source-game integration performed. Final transition alignment is not verified here. This file is a handoff, not confirmed CCCC delivery.
""",encoding="utf-8")
old=root.parent/"20261204_Opening_v7_AbsorbedInk"/"HANDOFF.md"
old.write_text("SUPERSEDED: Latest is ../20261204_Opening_v8_ModelDoodle/HANDOFF.md (actual model rendered, no generated cat).\n\n"+old.read_text(encoding="utf-8"),encoding="utf-8")
print(json.dumps({"images":len(rows),"same_source_and_geometry":True,"projection_masks":len(c),"vertices":manifest["vertices"],"triangles":manifest["triangles"],"game_integrated":False}))

