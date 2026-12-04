# Step 33: 마무리 — 굽 높이만큼 전체를 올려 발바닥을 z=0에 맞추고, 최종 .blend 저장 + UE용 FBX 내보내기
# 사용: blender --background --python step33_final.py
import bpy, bmesh, sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32c_Rig.blend"))
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]
lift = float(sc.get("maou_lift", 0.0))
get_mats()      # 재질을 현재 라이브러리 값으로 다시 맞춤

# 0) 새로 만든 옷·장식·베일에 박스 UV(실크 결 텍스처용). VRoid 원본(Body/Face/Hair)의 UV는 그대로 둔다.
for o in sc.objects:
    if o.type == 'MESH' and o.name not in ("Body", "Face", "Hair", "Hair_Bangs"):
        box_uv(o)

# 1) 전체를 lift만큼 올리고 적용(레스트 포즈·메시 모두)
meshes = [o for o in sc.objects if o.type == 'MESH']
for o in sc.objects:
    o.select_set(False)
for o in meshes:
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
for o in [arm] + meshes:
    o.location.z += lift
    o.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in meshes:
    o.parent = arm
    o.matrix_parent_inverse.identity()
sc["maou_lift"] = 0.0
bpy.context.view_layer.update()

# 2) 정리: 컬렉션 하나로, 이름·통계
stats = {}
dg = bpy.context.evaluated_depsgraph_get()
zmin = 1e9
zmax = -1e9
for o in meshes:
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    stats[o.name] = {"base_verts": len(o.data.vertices), "final_tris": sum(len(p.vertices) - 2 for p in me.polygons),
                     "materials": [m.name for m in o.data.materials if m]}
    for v in me.vertices:
        z = (o.matrix_world @ v.co).z
        zmin = min(zmin, z)
        zmax = max(zmax, z)
    ev.to_mesh_clear()
print("FINAL zmin", round(zmin, 4), "zmax", round(zmax, 4))
print("FINAL tris total (with outline hulls)", sum(s["final_tris"] for s in stats.values()))
out_blend = os.path.join(BLEND_DIR, "Maou_33_Final.blend")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)

# 3) FBX(UE용): 외곽선 껍질/MToon 외곽선 노드는 끄고, 서브디비전·두께는 적용해서 내보냄
exp_dir = os.path.join(ROOT, r"SourceArt\Maou\Export")
os.makedirs(exp_dir, exist_ok=True)
for o in meshes:
    for m in o.modifiers:
        if m.name.startswith("Outline") or m.type == 'NODES':
            m.show_viewport = False
            m.show_render = False
for o in sc.objects:
    o.select_set(o.type in ('MESH', 'ARMATURE'))
bpy.context.view_layer.objects.active = arm
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
tris = 0
for o in meshes:
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    t = sum(len(p.vertices) - 2 for p in me.polygons)
    stats[o.name]["export_tris"] = t
    tris += t
    ev.to_mesh_clear()
print("FINAL export tris", tris)
fbx = os.path.join(exp_dir, "SK_Maou_v3.fbx")
bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         use_mesh_modifiers=True, mesh_smooth_type='FACE', add_leaf_bones=False,
                         bake_anim=False, path_mode='COPY', embed_textures=False, use_armature_deform_only=False,
                         axis_forward='-Z', axis_up='Y')
with open(os.path.join(exp_dir, "SK_Maou_v3_stats.json"), "w", encoding="utf-8") as f:
    ue = {
        "note": "FBX에는 색·광택이 실리지 않는다. UE에서 아래 값으로 재질을 만든다.",
        "silk_textures": [os.path.join(TEX_DIR, "T_Maou_Silk_N.png"), os.path.join(TEX_DIR, "T_Maou_Silk_M.png")],
        "uv": "옷·베일은 박스 UV(1 UV = 0.16 m), 세로가 실 방향",
        "materials": {m.name: {"base_hex": m.get("maou_hex"), "opacity": m.get("maou_alpha", 1.0)}
                      for m in bpy.data.materials if m.get("maou_hex")},
        "silk_hint": "M_Maou_Cloth/Cloth2/Veil: Roughness 0.35~0.45, Specular 0.5, Anisotropy 0.4~0.6(세로), 노멀 강도 0.3",
        "veil_hint": "M_Maou_Veil(1층) 0.90 · M_Maou_VeilSheer(2층) 0.82 · M_Maou_VeilFront(얼굴 가림막) 0.95 — Translucent, Two Sided. 같은 색이라 정렬 순서는 티가 나지 않는다",
    }
    json.dump({"height_m": round(zmax - zmin, 4), "export_tris": tris, "ue_materials": ue, "objects": stats}, f, ensure_ascii=False, indent=1)
print("FBX", fbx, os.path.getsize(fbx))
print("STEP33_DONE")
