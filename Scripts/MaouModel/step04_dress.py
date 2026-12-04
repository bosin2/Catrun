# Step 04: 드레스(상의/스커트/소매/금테/초커/보석/가터) — 모든 파츠 별도 오브젝트
# 수위 조절용 앞판 Dress_FrontPanel_Modest 는 별도 오브젝트(기본 숨김)
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector, Matrix, kdtree

OUT = os.path.join(ROOT, r"Saved\MaouModel\step04")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_02_HairHorn.blend"))
arm = bpy.data.objects["Armature"]; aw = arm.matrix_world
body = bpy.data.objects["MaouBody"]; bw = body.matrix_world
def bh(n): return aw @ arm.data.bones[n].head_local
hip_z = bh("J_Bip_C_Hips").z
neck_z = bh("J_Bip_C_Neck").z
arm_z = bh("J_Bip_L_UpperArm").z - 0.06
chest_z = bh("J_Bip_C_UpperChest").z
SX = {S: (1 if bh(f"J_Bip_{S}_UpperArm").x > 0 else -1) for S in "LR"}
print("landmarks hip", hip_z, "neck", neck_z, "armpit", arm_z)

M_DRESS = toon_material("M_Maou_Dress", (0.13, 0.075, 0.17), (0.045, 0.025, 0.065), 0.3)
M_DRESS2 = toon_material("M_Maou_DressInner", (0.22, 0.13, 0.27), (0.09, 0.05, 0.12), 0.3)
M_GOLD = toon_material("M_Maou_Gold", (0.80, 0.62, 0.38), (0.42, 0.30, 0.17), 0.35)
M_GEM = toon_material("M_Maou_Gem", (0.45, 0.18, 0.70), (0.18, 0.06, 0.30), 0.4)

def new_obj(name, bm_):
    me = bpy.data.meshes.new(name); bm_.to_mesh(me); bm_.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    return ob

def bind(ob, wfn=None, src=None):
    """wfn(p)->dict 또는 src 메시의 가장 가까운 정점 가중치 복사"""
    if src is None and wfn is None:
        ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
        m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm
        return ob
    if src is not None:
        sw = src.matrix_world
        kd = kdtree.KDTree(len(src.data.vertices))
        for v in src.data.vertices:
            kd.insert(sw @ v.co, v.index)
        kd.balance()
        names = {g.index: g.name for g in src.vertex_groups}
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        if src is not None:
            _, idx, _ = kd.find(p)
            ws = {names[g.group]: g.weight for g in src.data.vertices[idx].groups if g.group in names and g.weight > 0.01}
        else:
            ws = wfn(p)
        for b, w in ws.items():
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            g.add([v.index], w, 'REPLACE')
    ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
    m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm
    return ob

def tube_bm(bm_, pts, r, closed, seg=8):
    n = len(pts); rings = []; prev = None
    for i, p in enumerate(pts):
        a = pts[(i + 1) % n] if closed else pts[min(i + 1, n - 1)]
        b = pts[(i - 1) % n] if closed else pts[max(i - 1, 0)]
        t = (a - b).normalized()
        ref = prev if prev is not None else (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0)))
        nn = (ref - t * ref.dot(t)).normalized(); prev = nn; bb = t.cross(nn)
        rings.append([bm_.verts.new(p + (nn * math.cos(2 * math.pi * k / seg) + bb * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)])
    for i in range(n if closed else n - 1):
        r0 = rings[i]; r1 = rings[(i + 1) % n]
        for k in range(seg):
            bm_.faces.new((r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]))

def boundary_loops(ob):
    bm_ = bmesh.new(); bm_.from_mesh(ob.data)
    edges = [e for e in bm_.edges if e.is_boundary]
    adj = {}
    for e in edges:
        a, b = e.verts
        adj.setdefault(a.index, []).append(b.index); adj.setdefault(b.index, []).append(a.index)
    co = {v.index: ob.matrix_world @ v.co for v in bm_.verts}
    seen = set(); loops = []
    for s in adj:
        if s in seen:
            continue
        loop = [s]; seen.add(s); cur = s; prev = None
        while True:
            nxt = [x for x in adj[cur] if x != prev and x not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        closed = s in adj[cur]
        if len(loop) > 3:
            loops.append(([co[i].copy() for i in loop], closed))
    bm_.free()
    return loops

def add_trim(src, name, r=0.0035, min_len=0.05):
    bm_ = bmesh.new()
    for pts, closed in boundary_loops(src):
        L = sum((pts[i + 1] - pts[i]).length for i in range(len(pts) - 1))
        if L < min_len:
            continue
        for _ in range(4):  # 계단 완화
            n_ = len(pts)
            pts = [pts[i] if (not closed and i in (0, n_ - 1)) else (pts[(i - 1) % n_] + pts[i] * 2 + pts[(i + 1) % n_]) / 4 for i in range(n_)]
        tube_bm(bm_, pts, r, closed)
    ob = new_obj(name, bm_); ob.data.materials.append(M_GOLD)
    return bind(ob, src=src)

# ================= 1. 상의(바디 복제 → 영역 남기기 → 법선 방향 오프셋) =================
z_top = neck_z + 0.01; z_vbot = hip_z + 0.07
def v_half(z):  # V 트임 반폭
    if z > z_top or z < z_vbot:
        return 0.0
    t = (z_top - z) / (z_top - z_vbot)
    return 0.004 + 0.085 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.8 * (1 - 0.15 * t)
def halter_half(z):  # 겨드랑이 위 홀터 끈 반폭(바깥 한계)
    t = max(0.0, min(1.0, (z - arm_z) / (z_top - arm_z)))
    return 0.15 * (1 - t) + 0.045 * t

def bodice_keep(p, n, ws):
    armw = sum(w for b, w in ws.items() if ("UpperArm" in b or "LowerArm" in b or "Hand" in b))
    legw = sum(w for b, w in ws.items() if "Leg" in b or "Foot" in b)
    if armw > 0.35 or legw > 0.9:
        return False
    if p.z < hip_z - 0.07 or p.z > z_top + 0.01:
        return False
    front = n.y < 0.15
    if not front and p.z > hip_z + 0.16:        # 등 트임
        return False
    if p.z > arm_z and not (front and abs(p.x) < halter_half(p.z)):
        return False
    if front and abs(p.x) < v_half(p.z):          # 앞 V 트임
        return False
    return True

_SUBD = None
def subdivided_body():
    global _SUBD
    if _SUBD is None:
        tmp = bpy.data.objects.new("_tmp_sub", body.data.copy()); bpy.context.scene.collection.objects.link(tmp)
        tmp.matrix_world = bw.copy()
        for g in body.vertex_groups:
            tmp.vertex_groups.new(name=g.name)
        m = tmp.modifiers.new("S", 'SUBSURF'); m.levels = 2
        dg = bpy.context.evaluated_depsgraph_get()
        _SUBD = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        bpy.data.objects.remove(tmp, do_unlink=True)
    return _SUBD

def body_subset(name, keep_fn, offset, invert=False):
    bm_ = bmesh.new(); bm_.from_mesh(subdivided_body())
    bm_.normal_update()
    dl = bm_.verts.layers.deform.verify()
    names = {g.index: g.name for g in body.vertex_groups}
    kill = []
    for v in bm_.verts:
        ws = {names[k]: w for k, w in v[dl].items() if k in names}
        keep = keep_fn(bw @ v.co, (bw.to_3x3() @ v.normal).normalized(), ws)
        if keep == invert:
            kill.append(v)
    bmesh.ops.delete(bm_, geom=kill, context='VERTS')
    for v in bm_.verts:
        v.co += v.normal * offset
    ob = new_obj(name, bm_)
    ob.matrix_world = bw.copy()
    for g in body.vertex_groups:      # 세분화 메시의 가중치 인덱스와 같은 순서로 그룹 생성
        ob.vertex_groups.new(name=g.name)
    return ob

bod = body_subset("Dress_Bodice", bodice_keep, 0.006)
bod.data.materials.append(M_DRESS)
bind(bod)
sol = bod.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.003

# 수위 조절 앞판: V 트임 영역만
def panel_keep(p, n, ws):
    return n.y < 0.15 and abs(p.x) < v_half(p.z) + 0.01 and hip_z + 0.02 < p.z < z_top
pan = body_subset("Dress_FrontPanel_Modest", panel_keep, 0.005)
pan.data.materials.append(M_DRESS2)
bind(pan)
pan.hide_render = True; pan.hide_viewport = True

# ================= 2. 스커트 (앞판 + 양 트임 + 뒤 긴 자락) =================
skirt_top = hip_z - 0.04
band = [(bw @ v.co) for v in body.data.vertices if abs((bw @ v.co).z - skirt_top) < 0.02]
COLS = 120; ROWS = 70
def body_r(theta):
    d = Vector((math.sin(theta), -math.cos(theta), 0))
    best = 0.12
    for p in band:
        q = Vector((p.x, p.y, 0))
        if q.length < 1e-4:
            continue
        if q.normalized().dot(d) > 0.985:
            best = max(best, q.length)
    return best
rtop = [body_r(2 * math.pi * c / COLS) + 0.014 for c in range(COLS)]
rtop = [(rtop[c - 1] + rtop[c] + rtop[(c + 1) % COLS]) / 3 for c in range(COLS)]
slit_top = hip_z - 0.13
FRONT_PANEL = math.radians(21); SLIT_W = math.radians(32)
bm_ = bmesh.new(); grid = []
for r_ in range(ROWS):
    t = r_ / (ROWS - 1)
    z = skirt_top + (0.012 - skirt_top) * t
    row = []
    for c in range(COLS):
        th = 2 * math.pi * c / COLS
        back = max(0.0, -math.cos(th))
        flare = 0.30 * t ** 1.4 + 0.10 * back * t ** 1.6
        fold = math.sin(th * 11 + 0.5) * 0.022 * t ** 1.1
        R = rtop[c] + flare + fold
        trail = 0.18 * back ** 2 * t ** 2.5
        row.append(bm_.verts.new(Vector((math.sin(th) * R, -math.cos(th) * R + trail * 0.0, z))))
        if back > 0 and t > 0.8:
            row[-1].co.y += trail
    grid.append(row)
def in_slit(th, z):
    a = (th + math.pi) % (2 * math.pi) - math.pi
    return z < slit_top and FRONT_PANEL < abs(a) < FRONT_PANEL + SLIT_W
for r_ in range(ROWS - 1):
    for c in range(COLS):
        th = 2 * math.pi * (c + 0.5) / COLS
        zc = (grid[r_][c].co.z + grid[r_ + 1][c].co.z) / 2
        if in_slit(th, zc):
            continue
        bm_.faces.new((grid[r_][c], grid[r_][(c + 1) % COLS], grid[r_ + 1][(c + 1) % COLS], grid[r_ + 1][c]))
bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context='VERTS')
sk = new_obj("Dress_Skirt", bm_)
sk.data.materials.append(M_DRESS)
def skirt_w(p):
    return {"J_Bip_C_Hips": 1.0}
bind(sk, skirt_w)
sol = sk.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.004
sk.modifiers.new("Subsurf", 'SUBSURF').levels = 1

# ================= 3. 종 모양 소매 (분리형) =================
for S in "LR":
    ua, la, ha = bh(f"J_Bip_{S}_UpperArm"), bh(f"J_Bip_{S}_LowerArm"), bh(f"J_Bip_{S}_Hand")
    axis = (ha - ua).normalized()
    s0 = 0.35 * (la - ua).length; s1 = (ha - ua).length + 0.10
    elbow_s = (la - ua).length; wrist_s = (ha - ua).length
    armv = [(bw @ v.co) for v in body.data.vertices]
    up = Vector((0, 0, 1)); side = axis.cross(up).normalized(); up2 = side.cross(axis).normalized()
    def arm_r(s):
        c = ua + axis * min(s, wrist_s)
        best = 0.03
        for p in armv:
            d = p - c
            if abs(d.dot(axis)) < 0.012:
                rr = (d - axis * d.dot(axis)).length
                if rr < 0.08:
                    best = max(best, rr)
        return best
    ROWS_S, COLS_S = 46, 40
    bm_ = bmesh.new(); grid = []
    r_cache = {}
    for r_ in range(ROWS_S):
        f = r_ / (ROWS_S - 1)
        s = s0 + (s1 - s0) * f
        key = round(min(s, wrist_s), 2)
        if key not in r_cache:
            r_cache[key] = arm_r(key)
        base = r_cache[key] + 0.014
        flare = 0.17 * f ** 2.0
        tier = 0.02 * (math.sin(f * math.pi * 3) ** 2) * f
        c = ua + axis * s - up2 * (0.55 * flare)   # 아래로 처짐
        row = []
        for k in range(COLS_S):
            a = 2 * math.pi * k / COLS_S
            R = base + flare + tier + math.sin(a * 9) * 0.012 * f
            row.append(bm_.verts.new(c + (side * math.cos(a) + up2 * math.sin(a)) * R))
        grid.append(row)
    for r_ in range(ROWS_S - 1):
        for k in range(COLS_S):
            bm_.faces.new((grid[r_][k], grid[r_][(k + 1) % COLS_S], grid[r_ + 1][(k + 1) % COLS_S], grid[r_ + 1][k]))
    sl = new_obj(f"Dress_Sleeve_{S}", bm_)
    sl.data.materials.append(M_DRESS)
    def sleeve_w(p, ua=ua, axis=axis, elbow_s=elbow_s, wrist_s=wrist_s, S=S):
        s = (p - ua).dot(axis)
        if s < elbow_s - 0.04:
            return {f"J_Bip_{S}_UpperArm": 1.0}
        if s < elbow_s + 0.04:
            t = (s - elbow_s + 0.04) / 0.08
            return {f"J_Bip_{S}_UpperArm": 1 - t, f"J_Bip_{S}_LowerArm": t}
        if s < wrist_s:
            return {f"J_Bip_{S}_LowerArm": 1.0}
        return {f"J_Bip_{S}_LowerArm": 0.6, f"J_Bip_{S}_Hand": 0.4}
    bind(sl, sleeve_w)
    sol = sl.modifiers.new("Solidify", 'SOLIDIFY'); sol.thickness = 0.003
    sl.modifiers.new("Subsurf", 'SUBSURF').levels = 1
    add_trim(sl, f"Trim_Sleeve_{S}", r=0.004)

# ================= 4. 금테 =================
add_trim(bod, "Trim_Bodice", r=0.0035, min_len=0.08)
add_trim(sk, "Trim_Skirt", r=0.004, min_len=0.1)

# ================= 5. 초커 + 보석 =================
def ring_at(center, axis, ref_pts, pad, tube, name, mat, bone_w, seg=48):
    axis = axis.normalized()
    u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < 0.9 else Vector((1, 0, 0))).normalized(); w_ = axis.cross(u)
    pts = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        d = u * math.cos(a) + w_ * math.sin(a)
        best = 0.02
        for p in ref_pts:
            q = p - center
            if abs(q.dot(axis)) < 0.012:
                qq = q - axis * q.dot(axis)
                if qq.length > 1e-4 and qq.normalized().dot(d) > 0.97:
                    best = max(best, qq.length)
        pts.append(center + d * (best + pad))
    bm_ = bmesh.new(); tube_bm(bm_, pts, tube, True, seg=8)
    ob = new_obj(name, bm_); ob.data.materials.append(mat)
    return bind(ob, lambda p: bone_w)

allb = [(bw @ v.co) for v in body.data.vertices]
nk = bh("J_Bip_C_Neck"); hd = bh("J_Bip_C_Head")
ck_c = nk + (hd - nk) * 0.35
ring_at(ck_c, hd - nk, allb, 0.006, 0.010, "Choker", M_DRESS, {"J_Bip_C_Neck": 1.0})
ring_at(ck_c + (hd - nk).normalized() * 0.012, hd - nk, allb, 0.012, 0.0025, "Trim_Choker_Top", M_GOLD, {"J_Bip_C_Neck": 1.0})
ring_at(ck_c - (hd - nk).normalized() * 0.012, hd - nk, allb, 0.012, 0.0025, "Trim_Choker_Bot", M_GOLD, {"J_Bip_C_Neck": 1.0})

def gem(name, pos, h, w, bone_w, facing=Vector((0, -1, 0))):
    bm_ = bmesh.new()
    top = bm_.verts.new(pos + Vector((0, 0, h))); bot = bm_.verts.new(pos - Vector((0, 0, h * 1.3)))
    ring = [bm_.verts.new(pos + Vector((math.cos(a) * w, math.sin(a) * w * 0.45, 0))) for a in [i * math.pi / 2 for i in range(4)]]
    for i in range(4):
        bm_.faces.new((top, ring[i], ring[(i + 1) % 4])); bm_.faces.new((bot, ring[(i + 1) % 4], ring[i]))
    ob = new_obj(name, bm_); ob.data.materials.append(M_GEM)
    for p in ob.data.polygons:
        p.use_smooth = False
    # 금 테두리
    bm2 = bmesh.new()
    pts = [pos + Vector((0, -0.004, h * 1.15)), pos + Vector((w * 1.15, -0.004, 0)),
           pos + Vector((0, -0.004, -h * 1.45)), pos + Vector((-w * 1.15, -0.004, 0))]
    dense = []
    for i in range(4):
        for k in range(6):
            dense.append(pts[i].lerp(pts[(i + 1) % 4], k / 6))
    tube_bm(bm2, dense, 0.0025, True, seg=6)
    fr = new_obj(name + "_Frame", bm2); fr.data.materials.append(M_GOLD)
    bind(ob, lambda p: bone_w); bind(fr, lambda p: bone_w)

front_y = lambda z: min((p.y for p in allb if abs(p.z - z) < 0.01 and abs(p.x) < 0.03), default=-0.1)
gem("Gem_Neck", Vector((0, front_y(ck_c.z) - 0.018, ck_c.z - 0.028)), 0.018, 0.012, {"J_Bip_C_Neck": 1.0})
gem("Gem_Waist", Vector((0, front_y(z_vbot) - 0.012, z_vbot - 0.005)), 0.026, 0.016, {"J_Bip_C_Spine": 1.0})

# ================= 6. 가터(캐릭터 오른쪽 허벅지) + 발목 끈 =================
for S, z_rel, name in (("R", 0.62, "Garter_R"),):
    ul, ll = bh(f"J_Bip_{S}_UpperLeg"), bh(f"J_Bip_{S}_LowerLeg")
    c = ul + (ll - ul) * (1 - z_rel)
    ring_at(c, ul - ll, allb, 0.004, 0.009, name, M_DRESS, {f"J_Bip_{S}_UpperLeg": 1.0})
    ring_at(c + (ul - ll).normalized() * 0.011, ul - ll, allb, 0.010, 0.0022, name + "_Trim", M_GOLD, {f"J_Bip_{S}_UpperLeg": 1.0})
for S in "LR":
    lo, ft = bh(f"J_Bip_{S}_LowerLeg"), bh(f"J_Bip_{S}_Foot")
    c = ft + (lo - ft) * 0.10
    ring_at(c, lo - ft, allb, 0.003, 0.005, f"AnkleStrap_{S}", M_DRESS, {f"J_Bip_{S}_LowerLeg": 1.0})

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_03_Dress.blend"))
pose_apose(arm)
setup_render()
render_views(OUT)
render_closeup(os.path.join(OUT, "torso_front.png"), Vector((0, 0, chest_z)), 0.7, ang=0)
render_closeup(os.path.join(OUT, "torso_34.png"), Vector((0, 0, chest_z)), 0.7, ang=40)
print("STEP04_DONE")
