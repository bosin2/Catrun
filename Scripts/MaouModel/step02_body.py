# Step 02 (v2): 귀 제거 + VRoid 몸 제거 + MPFB(CC0) 몸 이식.
# 비율은 MPFB 몸을 기준으로 하고, VRM 골격/머리를 MPFB 관절 위치로 옮긴다(시트의 긴 목·8등신).
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector, Matrix

OUT = os.path.join(ROOT, r"Saved\MaouModel\step02")
os.makedirs(OUT, exist_ok=True)
HEAD_SCALE = 1.0       # VRoid 머리 크기 배율 (애니 7~7.5등신)
TOTAL_H = 1.73         # 정수리 기준 키 (뿔 제외)
HEAD_W_CUT = 0.45     # MPFB head 가중치가 이보다 크면 삭제(실사 얼굴 제거)
NECK_SLIM = 0.08      # 목 굵기 축소 비율
NECK_CUT = 1.25        # MPFB 목 남길 높이 비율 (neck_01 머리 → head 관절, 1 이상이면 턱 안쪽까지)

# ---- 변형(후보) 설정: blender ... -- <config.json> ----
import json, importlib, anime_reshape
importlib.reload(anime_reshape)
CFG = {}
if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1:
    CFG = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
VARIANT = CFG.get("name", "")
if VARIANT:
    OUT = os.path.join(ROOT, r"Saved\MaouModelody_variants", VARIANT); os.makedirs(OUT, exist_ok=True)
HEAD_SCALE = CFG.get("head_scale", HEAD_SCALE)
anime_reshape.P.update(CFG.get("P", {}))

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_00_BaseImport.blend"))
import addon_utils
addon_utils.enable("bl_ext.blender_org.mpfb", default_set=True)
from bl_ext.blender_org.mpfb.services.humanservice import HumanService

vrm_arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]; face = bpy.data.objects["Face"]; hair = bpy.data.objects["Hair001"]
vw = vrm_arm.matrix_world

# ---------- 1. 귀 제거 ----------
fw = face.matrix_world
bm = bmesh.new(); bm.from_mesh(face.data)
skin_idx = {i for i, m in enumerate(face.data.materials) if m and m.name.endswith("Face_00_SKIN")}
ear = [f for f in bm.faces if abs((fw @ f.calc_center_median()).x) > (0.072 if f.material_index in skin_idx else 0.078) and 1.50 < (fw @ f.calc_center_median()).z < 1.66]
bmesh.ops.delete(bm, geom=ear, context='FACES'); bm.to_mesh(face.data); bm.free()

# ---------- 2. VRoid 몸 제거(뒷머리 캡만 유지) ----------
bm = bmesh.new(); bm.from_mesh(body.data)
kill = [f for f in bm.faces if "HairBack" not in body.data.materials[f.material_index].name]
bmesh.ops.delete(bm, geom=kill, context='FACES'); bm.to_mesh(body.data); bm.free()
body.name = "HairBackCap"

# ---------- 3. MPFB 몸 ----------
BODY_TARGETS = {
    "measure-waist-circ-decr": 1.0, "measure-underbust-circ-decr": 0.5, "stomach-pregnant-decr": 0.6,
    "breast-trans-up": 0.6, "measure-shoulder-dist-decr": 0.4, "measure-neck-circ-decr": 0.3,
}
macro = {"gender": 0.0, "age": 0.5, "muscle": 0.2, "weight": 0.32, "proportions": 1.0,
         "height": 0.75, "cupsize": 1.0, "firmness": 1.0,
         "race": {"asian": 0.6, "caucasian": 0.4, "african": 0.0}}
BODY_TARGETS.update(CFG.get("targets", {}))
macro.update(CFG.get("macro", {}))
hm = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                               feet_on_ground=True, scale=0.1, macro_detail_dict=macro)
hm.name = "MaouBody"
# 시트 비율 가이드(애니 체형)에 맞춘 세부 타깃
from bl_ext.blender_org.mpfb.services.targetservice import TargetService
for tname, w in BODY_TARGETS.items():
    path = TargetService.target_full_path(tname)
    if path:
        TargetService.load_target(hm, path, weight=w, name=tname)
    else:
        print("MISSING TARGET", tname)
bpy.context.view_layer.update()
rig = HumanService.add_builtin_rig(hm, "game_engine", import_weights=True)
bpy.context.view_layer.objects.active = hm
if hm.data.shape_keys:
    bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
for m in list(hm.modifiers):
    if m.type == 'MASK':
        bpy.ops.object.modifier_apply(modifier=m.name)

l_sign = 1 if (rig.matrix_world @ rig.data.bones["upperarm_l"].head_local).x > 0 else -1
vl_sign = 1 if (vw @ vrm_arm.data.bones["J_Bip_L_UpperArm"].head_local).x > 0 else -1
SIDE = {"l": "L", "r": "R"} if l_sign == vl_sign else {"l": "R", "r": "L"}

# ---------- 4. MPFB 팔을 T포즈로 ----------
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='POSE')
rw = rig.matrix_world
def align_pose(name, target_dir):
    pb = rig.pose.bones[name]
    bpy.context.view_layer.update()
    cur = (rw @ pb.matrix)
    d = (cur.to_3x3() @ Vector((0, 1, 0))).normalized()
    q = d.rotation_difference(target_dir.normalized())
    newm = Matrix.Translation(cur.translation) @ (q.to_matrix() @ cur.to_3x3()).to_4x4()
    pb.matrix = rw.inverted() @ newm
    bpy.context.view_layer.update()
for s in "lr":
    sx = l_sign if s == "l" else -l_sign
    for b in (f"upperarm_{s}", f"lowerarm_{s}", f"hand_{s}"):
        align_pose(b, Vector((sx, 0, 0)))
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.objects.active = hm
for m in list(hm.modifiers):
    if m.type == 'ARMATURE':
        bpy.ops.object.modifier_apply(modifier=m.name)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode='OBJECT')

# ---------- 5. MPFB 전체 스케일: 머리 관절 높이 맞추기 ----------
crown = max(max((ob.matrix_world @ Vector(c)).z for c in ob.bound_box) for ob in (hair, face))
vhead = vw @ vrm_arm.data.bones["J_Bip_C_Head"].head_local
head_h = crown - vhead.z
target_head_z = TOTAL_H - head_h * HEAD_SCALE
mz = (rig.matrix_world @ rig.data.bones["head"].head_local).z
k = target_head_z / mz
mwk = hm.matrix_world.copy(); hm.parent = None; hm.matrix_world = mwk
for ob in (rig, hm):
    ob.matrix_world = Matrix.Scale(k, 4) @ ob.matrix_world
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); hm.select_set(True); bpy.context.view_layer.objects.active = rig
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
print("MPFB scale", k, "head_h", head_h)
rw = rig.matrix_world

anime_reshape.reshape(hm, rig, TOTAL_H)
rw = rig.matrix_world
def mp_head(n): return rw @ rig.data.bones[n].head_local
def mp_tail(n): return rw @ rig.data.bones[n].tail_local

MAP = {"pelvis": "J_Bip_C_Hips", "spine_01": "J_Bip_C_Spine", "spine_02": "J_Bip_C_Chest",
       "spine_03": "J_Bip_C_UpperChest", "neck_01": "J_Bip_C_Neck", "head": "J_Bip_C_Head"}
for s in "lr":
    S = SIDE[s]
    MAP.update({f"clavicle_{s}": f"J_Bip_{S}_Shoulder", f"upperarm_{s}": f"J_Bip_{S}_UpperArm",
                f"lowerarm_{s}": f"J_Bip_{S}_LowerArm", f"hand_{s}": f"J_Bip_{S}_Hand",
                f"thigh_{s}": f"J_Bip_{S}_UpperLeg", f"calf_{s}": f"J_Bip_{S}_LowerLeg",
                f"foot_{s}": f"J_Bip_{S}_Foot", f"ball_{s}": f"J_Bip_{S}_ToeBase"})
    for fm, FV in (("thumb", "Thumb"), ("index", "Index"), ("middle", "Middle"), ("ring", "Ring"), ("pinky", "Little")):
        for i in (1, 2, 3):
            MAP[f"{fm}_0{i}_{s}"] = f"J_Bip_{S}_{FV}{i}"
INV = {v: k_ for k_, v in MAP.items()}

# ---------- 6. VRM 골격 레스트를 MPFB 관절로 이동 ----------
old_head = vhead.copy()
new_head = mp_head("head")
def head_xf(p):
    return new_head + (p - old_head) * HEAD_SCALE

bpy.ops.object.select_all(action='DESELECT')
vrm_arm.select_set(True); bpy.context.view_layer.objects.active = vrm_arm
bpy.ops.object.mode_set(mode='EDIT')
ebs = vrm_arm.data.edit_bones
vwi = vw.inverted()
old = {eb.name: (vw @ eb.head, vw @ eb.tail) for eb in ebs}
def under_head(eb):
    p = eb.parent
    while p:
        if p.name == "J_Bip_C_Head":
            return True
        p = p.parent
    return False
for eb in ebs:
    eb.use_connect = False
delta_of = {}
for eb in ebs:
    n = eb.name
    if n in INV:
        if n == "J_Bip_C_Head":
            h = new_head; t = head_xf(old[n][1])
        else:
            h = mp_head(INV[n]); t = mp_tail(INV[n])
        eb.head = vwi @ h; eb.tail = vwi @ t
        delta_of[n] = h - old[n][0]
for eb in ebs:
    n = eb.name
    if n in INV:
        continue
    if under_head(eb):
        eb.head = vwi @ head_xf(old[n][0]); eb.tail = vwi @ head_xf(old[n][1])
    else:
        p = eb.parent; d = Vector()
        while p:
            if p.name in delta_of:
                d = delta_of[p.name]; break
            p = p.parent
        eb.head = vwi @ (old[n][0] + d); eb.tail = vwi @ (old[n][1] + d)
bpy.ops.object.mode_set(mode='OBJECT')

# ---------- 7. 머리 메시 이동/축소 (셰이프키 포함) ----------
xf = Matrix.Translation(new_head) @ Matrix.Scale(HEAD_SCALE, 4) @ Matrix.Translation(-old_head)
for ob in (face, hair, body):
    loc = ob.matrix_world.inverted() @ xf @ ob.matrix_world
    if ob.data.shape_keys:
        for kb in ob.data.shape_keys.key_blocks:
            for pt in kb.data:
                pt.co = loc @ pt.co
        ob.data.vertices.foreach_set("co", [c for v in ob.data.shape_keys.reference_key.data for c in v.co])
    else:
        ob.data.transform(loc)
    ob.data.update()

# ---------- 8. 목 위 제거, VRM 아마추어로 재바인딩 ----------
nz0 = mp_head("neck_01").z; nz1 = new_head.z
cut_z = nz0 + (nz1 - nz0) * NECK_CUT
bm = bmesh.new(); bm.from_mesh(hm.data)
dl = bm.verts.layers.deform.verify()
hg = hm.vertex_groups["head"].index
dv = [v for v in bm.verts if (hm.matrix_world @ v.co).z > cut_z or v[dl].get(hg, 0.0) > HEAD_W_CUT]
bmesh.ops.delete(bm, geom=dv, context='VERTS')
# 목 가늘게: neck/head 가중치만큼 목 축 쪽으로 수평 축소
ng = hm.vertex_groups["neck_01"].index
n0 = mp_head("neck_01"); n1 = new_head
imw = hm.matrix_world.inverted()
for v in bm.verts:
    w = min(1.0, v[dl].get(ng, 0.0) + v[dl].get(hg, 0.0))
    if w <= 0:
        continue
    p = hm.matrix_world @ v.co
    t = max(0.0, min(1.0, (p.z - n0.z) / max(1e-4, n1.z - n0.z)))
    axis = n0.lerp(n1, t)
    f = 1.0 - NECK_SLIM * w
    p.x = axis.x + (p.x - axis.x) * f
    p.y = axis.y + (p.y - axis.y) * f
    v.co = imw @ p
bm.to_mesh(hm.data); bm.free()
for vg in hm.vertex_groups:
    if vg.name in MAP:
        vg.name = MAP[vg.name]
for m in list(hm.modifiers):
    hm.modifiers.remove(m)
bpy.data.objects.remove(rig, do_unlink=True)
mw = hm.matrix_world.copy(); hm.parent = vrm_arm; hm.matrix_world = mw
mod = hm.modifiers.new("Armature", 'ARMATURE'); mod.object = vrm_arm
sub = hm.modifiers.new("Subsurf", 'SUBSURF'); sub.levels = 1; sub.render_levels = 1
for p in hm.data.polygons:
    p.use_smooth = True

# ---------- 9. 임시 피부 재질 ----------
mat = bpy.data.materials.new("M_Maou_Skin_Temp")
nt = mat.node_tree; nt.nodes.clear()
o = nt.nodes.new("ShaderNodeOutputMaterial")
d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (1.0, 0.85, 0.83, 1)
s2r = nt.nodes.new("ShaderNodeShaderToRGB")
ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = 'CONSTANT'
ramp.color_ramp.elements[0].color = (0.86, 0.66, 0.68, 1)
ramp.color_ramp.elements[1].position = 0.25; ramp.color_ramp.elements[1].color = (1.0, 0.90, 0.88, 1)
em = nt.nodes.new("ShaderNodeEmission")
nt.links.new(d.outputs[0], s2r.inputs[0]); nt.links.new(s2r.outputs[0], ramp.inputs[0])
nt.links.new(ramp.outputs[0], em.inputs[0]); nt.links.new(em.outputs[0], o.inputs[0])
hm.data.materials.clear(); hm.data.materials.append(mat)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, f"Maou_01_Body{'_' + VARIANT if VARIANT else ''}.blend"))
setup_render()
render_views(OUT)
render_closeup(os.path.join(OUT, "neck_front.png"), Vector((0, 0, new_head.z - 0.05)), 0.55, ang=25)
render_closeup(os.path.join(OUT, "neck_side.png"), Vector((0, 0, new_head.z - 0.05)), 0.55, ang=-90)
# 시트 비교용: 몸만(머리카락 숨김) 정면/측면, A포즈
for n in ("Hair001", "HairBackCap"):
    bpy.data.objects[n].hide_render = True
pose_apose(vrm_arm, down_deg=72)
render_views(OUT, {"cmp_front": 0, "cmp_side": 90})
mn_, mx_ = mesh_bbox([o for o in bpy.data.objects if o.type == 'MESH'])
print("LANDMARKS total", mx_.z, "crotch", min((hm.matrix_world @ v.co).z for v in hm.data.vertices if abs((hm.matrix_world @ v.co).x) < 0.01 and 0.6 < (hm.matrix_world @ v.co).z < 1.1))
print("STEP02_DONE")
