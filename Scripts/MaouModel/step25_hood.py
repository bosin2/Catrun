# Step 25: 레퍼런스 "02 베일" — 불투명 후드(뾰족 아치 얼굴 트임, 뒤는 V자 끝, 금테) + 눈가림 반투명 망사 패널
# 색: 푸른빛 도는 진한 검정(사용자 지시). 뿔은 충돌 제외 → 후드를 뚫고 나옴.
# 사용: blender --background --python step25_hood.py
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, BLEND_DIR, toon_material, pose_apose
from mathutils import Vector, kdtree

OUT = os.path.join(ROOT, r"Saved\MaouModel\step25"); os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_23_Horns_Final.blend"))
arm = bpy.data.objects["Armature"]; aw = arm.matrix_world
face = bpy.data.objects["Face"]; hair = bpy.data.objects["Hair"]
pose_apose(arm); bpy.context.view_layer.update()

FP = [face.matrix_world @ v.co for v in face.data.vertices]
HC = Vector((0, (min(p.y for p in FP) + max(p.y for p in FP)) / 2 + 0.01, (min(p.z for p in FP) + max(p.z for p in FP)) / 2))
crown = max((hair.matrix_world @ v.co).z for v in hair.data.vertices)
RCAP = crown - HC.z + 0.016
S_CAP = RCAP * math.pi / 2
print("HC", HC, "RCAP", RCAP)


def ss(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t)


# ---- 재질: 푸른빛 검정 ----
M_HOOD = toon_material("M_Maou_Hood", (0.016, 0.019, 0.030), (0.006, 0.007, 0.013), 0.35)
M_HOOD.use_backface_culling = False
M_SHEER = toon_material("M_Maou_EyeVeil", (0.020, 0.024, 0.036), (0.010, 0.012, 0.020), 0.3, alpha=0.62)
M_GOLD = toon_material("M_Maou_Gold", (0.55, 0.42, 0.22), (0.27, 0.18, 0.08), 0.35)

# ---- 머리카락·몸·얼굴의 바깥 윤곽(극좌표: 높이 1cm × 각도 3°) — 후드는 항상 이 바깥에 놓임(관통 방지) ----
ZB, AB = 0.01, 3
EXT = {}
dg = bpy.context.evaluated_depsgraph_get()
for n in ("Body", "Face", "Hair"):
    o = bpy.data.objects[n]; ev = o.evaluated_get(dg); m_ = ev.to_mesh()
    for v in m_.vertices:
        p = o.matrix_world @ v.co
        if p.z < HC.z - 0.55:
            continue
        dx, dy = p.x, p.y - HC.y
        r = math.hypot(dx, dy)
        th = math.atan2(dx, -dy) % (2 * math.pi)
        k = (int(p.z / ZB), int(math.degrees(th) / AB))
        if r > EXT.get(k, 0):
            EXT[k] = r
    ev.to_mesh_clear()
NA_ = 360 // AB
def ext(z, th):
    kz = int(z / ZB); ka = int(math.degrees(th % (2 * math.pi)) / AB)
    best = 0.0
    for dz in range(-2, 3):
        for da in range(-3, 4):
            best = max(best, EXT.get((kz + dz, (ka + da) % NA_), 0.0))
    return best

# ---- 후드 형태 파라미터 ----
S_TIP = 0.095                     # 아치 꼭지(이마 위)까지 정수리에서의 호 길이
ARCH_A = math.radians(60)         # 얼굴 트임 최대 반각
ARCH_L = 0.13                     # 꼭지 → 최대 폭까지 길이


def arch_half(s):  # 호 길이 s에서 트임 반각(뾰족 아치)
    return 0.0 if s <= S_TIP else ARCH_A * min(1.0, (s - S_TIP) / ARCH_L) ** 0.62


def u_end(th):  # 캡 아래 길이: 옆은 어깨, 뒤는 V자로 길게
    a_back = abs(((th - math.pi) + math.pi) % (2 * math.pi) - math.pi)
    return 0.21 + 0.17 * max(0.0, 1 - a_back / math.radians(80)) ** 1.15


def radius(u, th):  # 머리를 감싸다가 어깨 위로 퍼짐
    return RCAP + 0.008 + 0.13 * ss(0.05, 0.26, u) + 0.012 * math.sin(16 * th) * ss(0.10, 0.30, u)


_rcache = {}
def hang_r(u, th):  # 캡 아래: 위에서부터 윤곽+여유의 누적 최대 → 머리·어깨에 걸쳐 자연스럽게 떨어짐
    key = (round(th, 5),)
    if key not in _rcache:
        rs = []; cur = RCAP * 0.98
        for i in range(0, 70):
            uu = i * 0.008; z = HC.z - uu * 0.99
            cur = max(cur, ext(z, th) + 0.014)
            rs.append(cur)
        _rcache[key] = rs
    rs = _rcache[key]; f = min(len(rs) - 1.001, u / 0.008); i = int(f); t = f - i
    return rs[i] * (1 - t) + rs[i + 1] * t


def point(s, th):
    d = Vector((math.sin(th), -math.cos(th), 0))
    if s <= S_CAP:
        phi = s / RCAP
        p = HC + d * (RCAP * math.sin(phi)) + Vector((0, 0, RCAP * math.cos(phi)))
        rr = math.hypot(p.x, p.y - HC.y); e = ext(p.z, th) + 0.012
        if rr < e and phi > 0.35:
            p = HC + d * e + Vector((0, 0, p.z - HC.z))
        return p
    u = s - S_CAP
    fold = 1 + 0.03 * math.sin(14 * th) * ss(0.08, 0.30, u) + 0.22 * ss(0.10, 0.30, u)   # 어깨 위로 A라인 퍼짐   # 아래로 갈수록 잔주름
    return HC + d * hang_r(u, th) * fold + Vector((0, 0, -u * 0.99))


COLS, DS = 120, 0.009
bm = bmesh.new()
top = bm.verts.new(HC + Vector((0, 0, RCAP)))
rows = int((S_CAP + 0.45) / DS) + 1
grid = []
for c in range(COLS):
    th = 2 * math.pi * c / COLS
    L = S_CAP + u_end(th)
    grid.append([bm.verts.new(point(r * DS, th)) if r * DS <= L + 1e-6 else None for r in range(1, rows + 1)])
for c in range(COLS):
    th_mid = 2 * math.pi * (c + 0.5) / COLS
    a = (th_mid + math.pi) % (2 * math.pi) - math.pi
    for r in range(rows - 1):
        s_mid = (r + 1.5) * DS
        if abs(a) < arch_half(s_mid):
            continue
        v00, v01 = grid[c][r], grid[c][r + 1]
        v10, v11 = grid[(c + 1) % COLS][r], grid[(c + 1) % COLS][r + 1]
        if v00 and v01 and v10 and v11:
            bm.faces.new((v00, v10, v11, v01))
        elif v00 and v10 and v01:
            bm.faces.new((v00, v10, v01))
        elif v00 and v10 and v11:
            bm.faces.new((v00, v10, v11))
    if grid[c][0] and grid[(c + 1) % COLS][0]:
        bm.faces.new((top, grid[c][0], grid[(c + 1) % COLS][0]))
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
me = bpy.data.meshes.new("Hood"); bm.to_mesh(me); bm.free()
hood = bpy.data.objects.new("Hood", me); bpy.context.scene.collection.objects.link(hood)
for pl in me.polygons:
    pl.use_smooth = True
hood.data.materials.append(M_HOOD)
pin = hood.vertex_groups.new(name="Pin")
for v in me.vertices:  # 머리 부분(아치 포함)은 고정, 목 아래로 풀림
    w = ss(HC.z - 0.16, HC.z - 0.05, v.co.z)
    if w > 0:
        pin.add([v.index], w, 'REPLACE')

# ---- 평활(시뮬 없음: 윤곽 기반이라 관통 없음) ----
sc = bpy.context.scene
bpy.context.view_layer.objects.active = hood
sm = hood.modifiers.new("Smooth", 'SMOOTH'); sm.factor = 0.5; sm.iterations = 6
bpy.ops.object.modifier_apply(modifier="Smooth")
sol = hood.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.003; sol.offset = 1.0

# ---- 눈가림 망사 패널: 아치 테두리에 매달려 코 위에서 수평으로 끝남 ----
Z_BOT = HC.z - 0.045
NA, NR = 48, 14
bm = bmesh.new(); pgrid = []
for i in range(NA + 1):
    a = -ARCH_A + 2 * ARCH_A * i / NA
    s_top = S_TIP + ARCH_L * (abs(a) / ARCH_A) ** (1 / 0.62) if abs(a) > 1e-6 else S_TIP
    ptop = point(min(s_top, S_CAP + 0.02), a)
    pbot = HC + Vector((math.sin(a) * 0.128, -math.cos(a) * 0.122, 0)); pbot.z = Z_BOT
    if ptop.z <= Z_BOT + 0.01:
        ptop.z = Z_BOT + 0.01
    col = []
    for j in range(NR + 1):
        t = j / NR
        p = ptop.lerp(pbot, t)
        out = Vector((math.sin(a), -math.cos(a), 0)) * (0.004 * math.sin(a * 22) * t + 0.012 * math.sin(math.pi * t))
        col.append(bm.verts.new(p + out))
    pgrid.append(col)
for i in range(NA):
    for j in range(NR):
        bm.faces.new((pgrid[i][j], pgrid[i + 1][j], pgrid[i + 1][j + 1], pgrid[i][j + 1]))
me = bpy.data.meshes.new("EyeVeil"); bm.to_mesh(me); bm.free()
eyev = bpy.data.objects.new("EyeVeil", me); sc.collection.objects.link(eyev)
for pl in me.polygons:
    pl.use_smooth = True
eyev.data.materials.append(M_SHEER)


# ---- 바인딩 + 금테 ----
def hood_w(p):
    if p.z > HC.z - 0.06:
        return {"J_Bip_C_Head": 1.0}
    if p.z > HC.z - 0.17:
        t = (HC.z - 0.06 - p.z) / 0.11
        return {"J_Bip_C_Head": 1 - t, "J_Bip_C_Neck": t}
    t = min(1.0, (HC.z - 0.17 - p.z) / 0.10)
    return {"J_Bip_C_Neck": 1 - t, "J_Bip_C_UpperChest": t}


def bind(ob, wfn=None, src=None):
    if src is not None:
        sw = src.matrix_world; kd = kdtree.KDTree(len(src.data.vertices))
        for v in src.data.vertices:
            kd.insert(sw @ v.co, v.index)
        kd.balance(); names = {g.index: g.name for g in src.vertex_groups}
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        if src is not None:
            _, idx, _ = kd.find(p)
            ws = {names[g.group]: g.weight for g in src.data.vertices[idx].groups if names[g.group] != "Pin"}
        else:
            ws = wfn(p)
        for b, w in ws.items():
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            g.add([v.index], w, 'REPLACE')
    ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
    m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm


def add_trim(src, name, r, seg=8):
    bm0 = bmesh.new(); bm0.from_mesh(src.data)
    adj = {}
    for e in bm0.edges:
        if e.is_boundary:
            a_, b_ = e.verts
            adj.setdefault(a_.index, []).append(b_.index); adj.setdefault(b_.index, []).append(a_.index)
    co = {v.index: src.matrix_world @ v.co for v in bm0.verts}; bm0.free()
    seen = set(); bm_ = bmesh.new()
    for s0 in adj:
        if s0 in seen:
            continue
        loop = [s0]; seen.add(s0); cur = s0; prev = None
        while True:
            nxt = [x for x in adj[cur] if x != prev and x not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        if len(loop) < 8:
            continue
        pts = [co[i] for i in loop]
        for _ in range(4):
            n_ = len(pts); pts = [(pts[(i - 1) % n_] + pts[i] * 2 + pts[(i + 1) % n_]) / 4 for i in range(n_)]
        n = len(pts); rings = []; prv = None
        for i, p in enumerate(pts):
            t = (pts[(i + 1) % n] - pts[(i - 1) % n]).normalized()
            ref = prv if prv is not None else (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0)))
            nn = (ref - t * ref.dot(t)).normalized(); prv = nn; bb = t.cross(nn)
            rings.append([bm_.verts.new(p + (nn * math.cos(2 * math.pi * k / seg) + bb * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)])
        for i in range(n):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for k in range(seg):
                bm_.faces.new((r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]))
    me_ = bpy.data.meshes.new(name); bm_.to_mesh(me_); bm_.free()
    ob = bpy.data.objects.new(name, me_); sc.collection.objects.link(ob)
    for pl in me_.polygons:
        pl.use_smooth = True
    ob.data.materials.append(M_GOLD)
    bind(ob, src=src)


bind(hood, hood_w)
bind(eyev, lambda p: {"J_Bip_C_Head": 1.0})
add_trim(hood, "Trim_Hood", 0.0035)

bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE'); bpy.ops.pose.select_all(action='SELECT'); bpy.ops.pose.transforms_clear()
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_25_Hood.blend"))

# ---- 렌더(A포즈) ----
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
sun = bpy.data.objects.new("SunV", bpy.data.lights.new("SunV", 'SUN')); sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(-25)); sc.collection.objects.link(sun)
cd = bpy.data.cameras.new("c"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
def shot(n, c, s, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res; cd.ortho_scale = s; r = math.radians(ang)
    pos = Vector((c.x + math.sin(r) * 6, c.y - math.cos(r) * 6, c.z))
    cam.location = pos; cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, n + ".png"); bpy.ops.render.render(write_still=True)
hc = Vector((0, HC.y, HC.z - 0.08))
for n, ang in (("head_front", 0), ("head_q34", 35), ("head_side", 90), ("head_back", 180)):
    shot(n, hc, 0.62, ang, (700, 700))
for n, ang in (("full_front", 0), ("full_side", 90), ("full_back", 180)):
    shot(n, Vector((0, 0, 0.88)), 1.86, ang, (600, 1100))
print("STEP25_DONE")
