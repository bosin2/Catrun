# Step 03: 머리 재채색 + 나선 양뿔 + 긴 웨이브 머리 (모두 별도 오브젝트)
import bpy, bmesh, sys, os, math, random
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector, Matrix

OUT = os.path.join(ROOT, r"Saved\MaouModel\step03")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_01_Body.blend"))
arm = bpy.data.objects["Armature"]
face = bpy.data.objects["Face"]; hair = bpy.data.objects["Hair001"]; cap = bpy.data.objects["HairBackCap"]
body = bpy.data.objects["MaouBody"]
aw = arm.matrix_world
head_j = aw @ arm.data.bones["J_Bip_C_Head"].head_local
fmn, fmx = mesh_bbox([face, hair])
HC = Vector(((fmn.x + fmx.x) / 2, (fmn.y + fmx.y) / 2 + 0.01, (fmn.z + fmx.z) / 2))  # 머리 중심
HR = (fmx.z - fmn.z) / 2
print("head center", HC, "half", HR)

def bind_bone(ob, bone):
    ob.parent = arm; ob.parent_type = 'BONE'; ob.parent_bone = bone
    ob.matrix_parent_inverse = (aw @ Matrix.Translation(arm.data.bones[bone].tail_local)).inverted()

def bind_weights(ob, groups):
    """groups: callable(world_pos)->dict(bone->w)"""
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        for b, w in groups(p).items():
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            g.add([v.index], w, 'REPLACE')
    ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
    m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm

# ---------------- 재질 ----------------
M_HAIR = toon_material("M_Maou_Hair", (0.13, 0.09, 0.17), (0.05, 0.035, 0.07), 0.3)
M_HORN = toon_material("M_Maou_Horn", (0.20, 0.15, 0.22), (0.07, 0.05, 0.08), 0.35)
for ob in (hair, cap):
    ob.data.materials.clear(); ob.data.materials.append(M_HAIR)

# ---------------- 튜브 스윕 유틸 ----------------
def sweep(name, pts, radii, seg=14, ridge=None):
    bm = bmesh.new()
    n = len(pts)
    prev_n = None; rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev_n is None:
            ref = Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 0, 1))
            nn = (ref - t * ref.dot(t)).normalized()
        else:
            nn = (prev_n - t * prev_n.dot(t)).normalized()
        prev_n = nn; bb = t.cross(nn)
        r = radii[i]
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            rr = r * (1 + (ridge(i, a) if ridge else 0))
            ring.append(bm.verts.new(p + (nn * math.cos(a) + bb * math.sin(a)) * rr))
        rings.append(ring)
    for i in range(n - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    bm.faces.new(list(reversed(rings[0])))
    tip = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1])
    for k in range(seg):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % seg], tip))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob

# ---------------- 양뿔 ----------------
HORN = dict(base_up=0.62, base_side=0.70, base_fwd=-0.05, R0=0.070, R1=0.022, turns=1.15,
            out_drift=0.045, thick0=0.030, thick1=0.004, tilt_deg=12)
for side in (1, -1):
    B = HC + Vector((side * HR * HORN["base_side"], HR * HORN["base_fwd"], HR * HORN["base_up"]))
    N = 180
    phi0 = math.radians(-15); phi1 = phi0 + 2 * math.pi * HORN["turns"]
    # 나선 중심: 시작점이 phi0 에서 B 가 되도록
    def local(phi, r):  # (u=뒤 +Y, v=위 +Z)
        return Vector((0, -math.cos(phi) * r, math.sin(phi) * r))
    C = B - local(phi0, HORN["R0"])
    tilt = Matrix.Rotation(math.radians(HORN["tilt_deg"]) * side, 3, 'Y')
    pts, radii = [], []
    for i in range(N):
        t = i / (N - 1)
        phi = phi0 + (phi1 - phi0) * t
        r = HORN["R0"] + (HORN["R1"] - HORN["R0"]) * t
        p = C + tilt @ local(phi, r) + Vector((side * HORN["out_drift"] * t, 0, 0))
        pts.append(p)
        radii.append(HORN["thick0"] + (HORN["thick1"] - HORN["thick0"]) * (t ** 0.8))
    ob = sweep("Horn_" + ("L" if side > 0 else "R"), pts, radii, seg=16,
               ridge=lambda i, a: 0.07 * max(0.0, math.sin(i * 0.9)) * (1 - i / N))
    ob.data.materials.append(M_HORN)
    bind_weights(ob, lambda p: {"J_Bip_C_Head": 1.0})

# ---------------- 긴 웨이브 머리 (두께 있는 다발) ----------------
random.seed(7)
sh_z = (aw @ arm.data.bones["J_Bip_L_UpperArm"].head_local).z
hip_z = (aw @ arm.data.bones["J_Bip_C_Hips"].head_local).z
chest_y = max((body.matrix_world @ v.co).y for v in body.data.vertices if abs((body.matrix_world @ v.co).z - sh_z + 0.05) < 0.03)
bm = bmesh.new()

def clump(path_fn, rows, w0, th0, seg=10):
    """path_fn(t) -> (center, side_dir, normal_dir)"""
    rings = []
    for i in range(rows):
        t = i / (rows - 1)
        c, sd, nd = path_fn(t)
        taper = (1 - t) ** 0.6 if t > 0.75 else 1.0
        taper = min(taper, 0.55 + t * 6) if t < 0.08 else taper
        w = w0 * (1 - 0.35 * t) * taper; th = th0 * (1 - 0.4 * t) * taper
        ring = [bm.verts.new(c + sd * math.cos(2 * math.pi * k / seg) * w + nd * math.sin(2 * math.pi * k / seg) * th)
                for k in range(seg)]
        rings.append(ring)
    for i in range(rows - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    bm.faces.new(list(reversed(rings[0])))
    tip = bm.verts.new(path_fn(1.0)[0])
    for k in range(seg):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % seg], tip))

def back_clump(ang, layer):
    dirv = Vector((math.sin(ang), math.cos(ang), 0)); tang = Vector((math.cos(ang), -math.sin(ang), 0))
    side = abs(math.sin(ang))
    root_z = HC.z + HR * (0.80 - 0.45 * side) + random.uniform(-0.02, 0.02)
    end_z = 0.22 + random.uniform(-0.05, 0.12) + 0.12 * side - 0.06 * layer
    phase = random.uniform(0, 6.28); amp = random.uniform(0.025, 0.045); freq = random.uniform(3.0, 3.8)
    def skull_r(z):
        dz = (z - HC.z) / HR
        return HR * 0.92 * math.sqrt(max(0.05, 1 - min(1, dz) ** 2 * 0.6)) + 0.012 * layer
    def path(t):
        z = root_z + (end_z - root_z) * t
        if z > sh_z:
            k = (HC.z - z) / max(1e-3, HC.z - sh_z) if z < HC.z else 0
            rad = skull_r(z) * (1 - k) + (0.10 + 0.11 * side + 0.015 * layer) * k
            if t < 0.12:  # 뿌리는 두피 안에서 시작
                rad *= 0.80 + 0.20 * (t / 0.12)
        else:
            k = (sh_z - z) / max(1e-3, sh_z - 0.2)
            rad = 0.10 + 0.11 * side + 0.015 * layer + (0.08 + 0.16 * side) * (k ** 1.3)
        ramp_ = min(1.0, max(0.0, (sh_z + 0.05 - z) / 0.25))
        wv = math.sin(t * freq * 2 * math.pi + phase) * amp * ramp_
        wr = math.cos(t * freq * 2 * math.pi + phase) * amp * 0.5 * ramp_
        c = Vector((HC.x, HC.y + 0.03 * (1 - side), z)) + dirv * (rad + wr) + tang * wv
        return c, tang, dirv
    clump(path, 70, random.uniform(0.035, 0.05), random.uniform(0.012, 0.018))

for layer in (0, 1):
    n = 30 if layer == 0 else 24
    for s_ in range(n):
        ang = math.radians(-125 + 250 * (s_ + 0.5 * layer + random.uniform(-0.25, 0.25)) / (n - 1))
        back_clump(ang, layer)

# 얼굴 옆 앞가닥: 관자놀이 → 어깨 앞 → 가슴 옆 → 골반
for sd in (1, -1):
    for j in range(4):
        x0 = sd * (HR * 0.80 + 0.006 * j); y0 = HC.y - HR * (0.15 - 0.08 * j)
        end_z = hip_z - 0.05 - 0.07 * j + random.uniform(-0.03, 0.03)
        phase = random.uniform(0, 6.28)
        def path(t, x0=x0, y0=y0, end_z=end_z, phase=phase, j=j, sd=sd):
            z = HC.z + 0.02 + (end_z - HC.z - 0.02) * t
            if z > sh_z:
                k = (HC.z - z) / (HC.z - sh_z)
                x = x0 + sd * (0.06 + 0.02 * j) * max(0, k) ** 1.5
                y = y0 + (-0.02 - 0.01 * j) * max(0, k)
            else:
                k = (sh_z - z) / (sh_z - end_z)
                x = x0 + sd * (0.06 + 0.02 * j) + sd * 0.07 * k
                y = y0 - 0.02 - 0.01 * j - (0.10 + 0.02 * j) * math.sin(min(1, k * 1.4) * math.pi * 0.5) * (1 - 0.6 * k)
            wv = math.sin(t * 3 * 2 * math.pi + phase) * 0.02 * min(1, t * 3)
            c = Vector((x + sd * wv, y, z))
            return c, Vector((0, 1, 0)), Vector((sd, 0, 0))
        clump(path, 50, 0.022, 0.010)

me = bpy.data.meshes.new("Hair_Long"); bm.to_mesh(me); bm.free()
hl = bpy.data.objects.new("Hair_Long", me); bpy.context.scene.collection.objects.link(hl)
for p in me.polygons:
    p.use_smooth = True
hl.data.materials.append(M_HAIR)
def hair_w(p):
    if p.z > sh_z + 0.03:
        return {"J_Bip_C_Head": 1.0}
    if p.z > hip_z:
        return {"J_Bip_C_UpperChest": 1.0}
    return {"J_Bip_C_Hips": 1.0}
bind_weights(hl, hair_w)
sub = hl.modifiers.new("Subsurf", 'SUBSURF'); sub.levels = 1; sub.render_levels = 1

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_02_HairHorn.blend"))
pose_apose(arm)
setup_render()
render_views(OUT)
render_closeup(os.path.join(OUT, "head_34.png"), HC + Vector((0, 0, 0.02)), 0.55, ang=35)
render_closeup(os.path.join(OUT, "head_side.png"), HC + Vector((0, 0, 0.02)), 0.55, ang=90)
print("STEP03_DONE")
