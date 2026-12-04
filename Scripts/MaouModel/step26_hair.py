# Step 26: 레퍼런스 "08 머리카락" — 발목까지 오는 긴 생머리(히메컷)
# VRoid 머리는 앞머리·정수리·볼 옆까지만 남기고, 그 아래는 두께 있는 다발(뒷머리 2겹 + 옆머리)로 새로 만듦.
# 다발은 머리·몸 바깥 윤곽 지도 위에 놓여 관통하지 않음. 끝은 뾰족, 뒤에서 보면 가운데가 가장 긴 V자.
# 사용: blender --background --python step26_hair.py
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, BLEND_DIR, toon_material, pose_apose
from mathutils import Vector

OUT = os.path.join(ROOT, r"Saved\MaouModel\step26"); os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_25_Hood.blend"))
arm = bpy.data.objects["Armature"]; aw = arm.matrix_world
face = bpy.data.objects["Face"]; hair = bpy.data.objects["Hair"]
sc = bpy.context.scene

FP = [face.matrix_world @ v.co for v in face.data.vertices]
HC = Vector((0, (min(p.y for p in FP) + max(p.y for p in FP)) / 2 + 0.01, (min(p.z for p in FP) + max(p.z for p in FP)) / 2))
CUT_Z = HC.z - 0.115          # 이 아래 VRoid 머리는 제거(턱 근처)


def ss(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t)


# ---- 1) VRoid 머리 아래쪽 제거 ----
bm = bmesh.new(); bm.from_mesh(hair.data)
mw = hair.matrix_world
kill = [v for v in bm.verts if (mw @ v.co).z < CUT_Z]
bmesh.ops.delete(bm, geom=kill, context='VERTS')
bm.to_mesh(hair.data); bm.free(); hair.data.update()
print("HAIR verts left", len(hair.data.vertices))

# ---- 2) 몸 바깥 윤곽 지도(A포즈 기준 — 팔이 내려온 상태에서 다발이 팔 바깥/뒤로) ----
pose_apose(arm); bpy.context.view_layer.update()
ZB, AB = 0.01, 3
EXT = {}
dg = bpy.context.evaluated_depsgraph_get()
ARMK = ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")
for n in ("Body", "Face", "Hair"):
    o = bpy.data.objects[n]; ev = o.evaluated_get(dg); m_ = ev.to_mesh()
    armg = {g.index for g in o.vertex_groups if any(k in g.name for k in ARMK)}
    src = o.data.vertices
    for v in m_.vertices:
        if armg and v.index < len(src) and sum(g.weight for g in src[v.index].groups if g.group in armg) > 0.4:
            continue  # 팔은 제외 → 옆머리가 팔 바깥이 아니라 팔 뒤/안쪽으로 떨어짐
        p = o.matrix_world @ v.co
        r = math.hypot(p.x, p.y - HC.y); th = math.atan2(p.x, -(p.y - HC.y)) % (2 * math.pi)
        k = (int(p.z / ZB), int(math.degrees(th) / AB))
        if r > EXT.get(k, 0):
            EXT[k] = r
    ev.to_mesh_clear()
NA_ = 360 // AB
def ext(z, th):
    kz = int(z / ZB); ka = int(math.degrees(th % (2 * math.pi)) / AB); best = 0.0
    for dz in range(-2, 3):
        for da in range(-2, 3):
            best = max(best, EXT.get((kz + dz, (ka + da) % NA_), 0.0))
    return best


# ---- 3) 다발 생성 ----
M_HAIR = toon_material("M_Maou_HairLock", (0.030, 0.034, 0.055), (0.007, 0.008, 0.015), 0.5)
bm = bmesh.new()
CONV = 0.40
W = 9   # 다발 폭 방향 칸 수


def clump(th0, z_root, z_end, width, thick, off, sway=0.0, phase=0.0, outward=0.0, prongs=2, prong_d=0.10, fan=0.0, bulge=0.0):
    """애니 머리 다발: 가운데 능선이 도톰하고 가장자리가 얇은 단면, 끝은 prongs 갈래로 갈라짐.
    중심선은 위에서부터 몸 윤곽+off 의 누적 최대(관통 없음)."""
    NS = 200
    cs = []; cur = 0.0
    for i in range(NS + 1):
        t = i / NS
        z = z_root + (z_end - z_root) * t
        th = th0 + sway * math.sin(t * math.pi * 1.6 + phase) * t + fan * math.sin(math.pi * min(1.0, t * 1.5))
        if abs(th0) > math.pi / 2:
            th += (math.pi - th) * CONV * ss(0.50, 1.0, t)
        e = ext(z, th)
        # 머리 뒤에서 수직으로 떨어지되, 몸에서 너무 뜨지 않게 천천히 안쪽으로 붙음
        cur = max(e + off + outward * t, cur - (0.30 * (z_root - z_end) / NS if z > 0.95 else 0.0)) if i else e * 0.92 + off
        rr = cur + bulge * math.sin(math.pi * min(1.0, t * 1.05)) ** 0.8   # 가운데가 부푼 볼륨
        cs.append((Vector((math.sin(th) * rr, HC.y - math.cos(th) * rr, z)), th))
    def cen(t):
        f = min(NS - 1e-4, max(0.0, t * NS)); i = int(f); u = f - i
        (p0, a0), (p1, a1) = cs[i], cs[i + 1]
        return p0.lerp(p1, u), a0 + (a1 - a0) * u
    n = max(16, int((z_root - z_end) / 0.018))
    top, bot = [], []
    for i in range(n + 1):
        ti = i / n; rt, rb = [], []
        for k in range(W):
            kk = -1 + 2 * k / (W - 1)
            prong = abs(math.sin(math.pi * prongs * (kk + 1) / 2))
            L = (1 - prong_d) + prong_d * prong          # 칸별 길이 → 끝이 갈라짐
            t = ti * L
            c, th = cen(t)
            radial = Vector((math.sin(th), -math.cos(th), 0)); tang = Vector((math.cos(th), math.sin(th), 0))
            wf = (0.80 + 0.35 * math.sin(math.pi * min(1.0, t * 1.15))) * (1 - ss(0.70, 1.0, t)) ** 0.7 * (0.35 + 0.65 * ss(0.0, 0.07, t)) + 0.015
            tf = (1 - ss(0.60, 1.0, t)) * 0.85 + 0.15
            x = tang * (kk * width * 0.5 * wf)
            ridge = (1 - abs(kk)) ** 0.75
            rt.append(bm.verts.new(c + x + radial * (thick * ridge * tf)))
            rb.append(rt[-1] if k in (0, W - 1) else bm.verts.new(c + x - radial * (thick * 0.30 * (1 - kk * kk) * tf)))
        top.append(rt); bot.append(rb)
    for i in range(n):
        for k in range(W - 1):
            bm.faces.new((top[i][k], top[i + 1][k], top[i + 1][k + 1], top[i][k + 1]))
            f = [bot[i][k], bot[i][k + 1], bot[i + 1][k + 1], bot[i + 1][k]]
            if len(set(f)) == 4:
                bm.faces.new(f)
            else:
                ff = []
                for v in f:
                    if v not in ff:
                        ff.append(v)
                if len(ff) == 3:
                    bm.faces.new(ff)
    for (ring_t, ring_b) in ((top[0], bot[0]), (top[-1], bot[-1])):
        for k in range(1, W - 2):
            bm.faces.new((ring_t[k], ring_t[k + 1], ring_b[k + 1], ring_b[k]))
        bm.faces.new((ring_t[0], ring_t[1], ring_b[1]))
        bm.faces.new((ring_t[W - 2], ring_t[W - 1], ring_b[W - 2]))


import random
random.seed(7)
CROWN = max((hair.matrix_world @ v.co).z for v in hair.data.vertices)
Z_ROOT = CROWN - 0.012
# 레퍼런스 08: 큰 다발 몇 개 + 물방울 볼륨 + 뒤 V자 + 끝은 한 갈래로 깔끔하게
# 1층(안쪽) 9다발
for i in range(9):
    f = i / 8 * 2 - 1
    clump(math.pi + f * math.radians(62), Z_ROOT, 0.10 + 0.46 * abs(f) ** 1.3 + random.uniform(-0.02, 0.02),
          width=0.110, thick=0.024, off=0.014, sway=0.02 * f, phase=i, prongs=random.choice((1, 1, 2)), prong_d=0.06,
          fan=math.radians(10) * f, bulge=0.010 + 0.050 * abs(f))
# 2층 7다발(사이사이)
for i in range(7):
    f = (i + 0.5) / 7 * 2 - 1
    clump(math.pi + f * math.radians(58), Z_ROOT - 0.004, 0.16 + 0.44 * abs(f) ** 1.25 + random.uniform(-0.03, 0.03),
          width=0.120, thick=0.026, off=0.032, sway=-0.02 * f, phase=i * 1.7, prongs=random.choice((1, 2)), prong_d=0.06,
          fan=math.radians(9) * f, bulge=0.015 + 0.055 * abs(f))
# 3층(겉): 큰 겹 다발 4개 — 엉덩이~허벅지에서 끝나 층이 보이게
for i in range(4):
    f = (i + 0.5) / 4 * 2 - 1
    clump(math.pi + f * math.radians(52), Z_ROOT - 0.008, 0.50 + 0.25 * abs(f) + random.uniform(-0.04, 0.04),
          width=0.13, thick=0.026, off=0.050, sway=0.025 * f, phase=i * 2.3, prongs=1, prong_d=0.05,
          fan=math.radians(12) * f, bulge=0.020 + 0.040 * abs(f))
# 옆머리: 얼굴 옆에서 시작해 바깥으로 S자로 휘며 허리까지 — 굵은 한 가닥 + 뒤쪽 보조 한 가닥
for s_ in (1, -1):
    clump(s_ * math.radians(44), HC.z + 0.01, 0.92, width=0.075, thick=0.018, off=0.010,
          sway=0.05 * s_, phase=0.6, prongs=1, prong_d=0.05, bulge=0.015)
    clump(s_ * math.radians(64), HC.z + 0.02, 0.78, width=0.085, thick=0.020, off=0.016,
          sway=0.05 * s_, phase=1.4, prongs=1, prong_d=0.05, bulge=0.025)

me = bpy.data.meshes.new("Hair_Long"); bm.to_mesh(me); bm.free()
hl = bpy.data.objects.new("Hair_Long", me); sc.collection.objects.link(hl)
for pl in me.polygons:
    pl.use_smooth = True
hl.data.materials.append(M_HAIR)
sm = hl.modifiers.new("Sub", 'SUBSURF'); sm.levels = 1; sm.render_levels = 1
# 외곽선: 뒤집은 껍질(inverted hull) — 애니 모델의 다발 경계선
M_LINE = bpy.data.materials.new("M_Maou_Outline"); M_LINE.use_backface_culling = True
_nt = M_LINE.node_tree; _nt.nodes.clear()
_em = _nt.nodes.new("ShaderNodeEmission"); _em.inputs[0].default_value = (0.002, 0.002, 0.006, 1)
_o = _nt.nodes.new("ShaderNodeOutputMaterial"); _nt.links.new(_em.outputs[0], _o.inputs[0])
def outline(ob, th=0.0025):
    if M_LINE.name not in [m.name for m in ob.data.materials if m]:
        ob.data.materials.append(M_LINE)
    md = ob.modifiers.new("Outline", 'SOLIDIFY'); md.thickness = th; md.offset = 1.0
    md.use_flip_normals = True; md.use_rim = False; md.material_offset = len(ob.data.materials) - 1
outline(hl)
# 남은 VRoid 머리(앞머리·정수리)도 같은 재질로 통일
hair.data.materials.clear(); hair.data.materials.append(M_HAIR); outline(hair, 0.0018)
for _n in ('Horn_L', 'Horn_R', 'Hood'):
    if _n in bpy.data.objects:
        outline(bpy.data.objects[_n], 0.0022)


# ---- 4) 바인딩: 머리 → 목 → 윗가슴 → 척추 → 골반 (높이 기준) ----
bones = [(HC.z - 0.06, "J_Bip_C_Head"), (HC.z - 0.17, "J_Bip_C_Neck"), (1.30, "J_Bip_C_UpperChest"),
         (1.15, "J_Bip_C_Chest"), (1.02, "J_Bip_C_Spine"), (0.90, "J_Bip_C_Hips")]
def wfn(p):
    if p.z >= bones[0][0]:
        return {bones[0][1]: 1.0}
    for (z0, b0), (z1, b1) in zip(bones, bones[1:]):
        if p.z >= z1:
            t = (z0 - p.z) / (z0 - z1); return {b0: 1 - t, b1: t}
    return {bones[-1][1]: 1.0}
for v in me.vertices:
    p = hl.matrix_world @ v.co
    for b, w in wfn(p).items():
        g = hl.vertex_groups.get(b) or hl.vertex_groups.new(name=b); g.add([v.index], w, 'REPLACE')
hl.parent = arm; hl.matrix_parent_inverse = aw.inverted()
am = hl.modifiers.new("Armature", 'ARMATURE'); am.object = arm
hl.modifiers.move(1, 0)

# 저장(레스트 포즈 기준 — 다발 형태는 A포즈에서 만든 상태 그대로)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE'); bpy.ops.pose.select_all(action='SELECT'); bpy.ops.pose.transforms_clear()
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_26_Hair.blend"))

# ---- 렌더(A포즈): 후드 있음 / 후드 숨김 ----
pose_apose(arm)
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True; nt = w.node_tree
bg = next((n for n in nt.nodes if n.type == 'BACKGROUND'), None) or nt.nodes.new("ShaderNodeBackground")
outn = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None) or nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(bg.outputs[0], outn.inputs[0]); bg.inputs[0].default_value = (0.62, 0.62, 0.64, 1)
sun = bpy.data.objects.new("SunH", bpy.data.lights.new("SunH", 'SUN')); sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(-25)); sc.collection.objects.link(sun)
cd = bpy.data.cameras.new("c"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
def shot(n, c, s, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res; cd.ortho_scale = s; r = math.radians(ang)
    pos = Vector((c.x + math.sin(r) * 6, c.y - math.cos(r) * 6, c.z))
    cam.location = pos; cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, n + ".png"); bpy.ops.render.render(write_still=True)
for n, ang in (("front", 0), ("side", 90), ("back", 180)):
    shot("hood_" + n, Vector((0, 0, 0.88)), 1.86, ang, (600, 1100))
for o in bpy.data.objects:
    if o.name.startswith(("Hood", "EyeVeil", "Trim_Hood")):
        o.hide_render = True
for n, ang in (("front", 0), ("side", 90), ("back", 180)):
    shot("nohood_" + n, Vector((0, 0, 0.88)), 1.86, ang, (600, 1100))
print("STEP26_DONE")
