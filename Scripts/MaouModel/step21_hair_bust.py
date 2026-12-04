# Step 21: VRoid 베이스 수정 — 머리카락 길이 연장(메시+헤어 본), 가슴을 부드럽게(스키닝 가중치 기반 처짐)
# 사용: blender.exe --background SourceArt/Maou/Blender/Maou_20_VRoidBase.blend --python step21_hair_bust.py -- [tag] [hair_end] [sag_deg]
import bpy, os, sys, math
from mathutils import Vector, Matrix

ROOT = r"C:\Users\whghk\Catrun"
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TAG = args[0] if args else "A"
HAIR_END = float(args[1]) if len(args) > 1 else 0.92   # 목표 머리끝 높이(m)
SAG = float(args[2]) if len(args) > 2 else 12.0        # 가슴 처짐 각도(도)
OUT = os.path.join(ROOT, r"Saved\MaouModel\step21")
os.makedirs(OUT, exist_ok=True)

arm = bpy.data.objects["Armature"]
hair = bpy.data.objects["Hair"]
body = bpy.data.objects["Body"]
AW = arm.matrix_world

# ---------- 1) 머리카락 ----------
ZT = 1.45  # 이 높이 아래만 늘림(목 아래) — 앞머리/정수리는 그대로
hz = [(hair.matrix_world @ v.co).z for v in hair.data.vertices]
S = (ZT - HAIR_END) / (ZT - min(hz))
def zmap(z):
    return z if z >= ZT else ZT - (ZT - z) * S
mw, imw = hair.matrix_world, hair.matrix_world.inverted()
for v in hair.data.vertices:
    p = mw @ v.co; p.z = zmap(p.z); v.co = imw @ p
hair.data.update()
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
iaw = AW.inverted()
for eb in arm.data.edit_bones:
    if "Hair" in eb.name:
        for a in ("head", "tail"):
            p = AW @ getattr(eb, a); p.z = zmap(p.z); setattr(eb, a, iaw @ p)
bpy.ops.object.mode_set(mode='OBJECT')
print("HAIR stretch", round(S, 3), "end", HAIR_END)

# ---------- 2) 가슴: 뿌리(Bust1 head) 기준 아래로 회전 + 윗면 완만하게 ----------
gi = {g.name: g.index for g in body.vertex_groups}
mw, imw = body.matrix_world, body.matrix_world.inverted()
for side in ("L", "R"):
    piv = AW @ arm.data.bones[f"J_Sec_{side}_Bust1"].head_local
    g1, g2 = gi[f"J_Sec_{side}_Bust1"], gi[f"J_Sec_{side}_Bust2"]
    for v in body.data.vertices:
        w = sum(g.weight for g in v.groups if g.group in (g1, g2))
        if w <= 0.001:
            continue
        w = min(1.0, w)
        p = mw @ v.co; d = p - piv
        # 아래로 처짐(질량이 앞쪽 아래로 흐르는 느낌): 가중치에 비례한 회전
        th = math.radians(SAG) * w ** 0.6
        d = Matrix.Rotation(th, 3, 'X') @ d
        # 윗면은 덜 튀어나오게(위쪽 경사 완만), 아랫면은 살짝 둥글게 아래로
        up = max(0.0, min(1.0, (d.z + 0.01) / 0.06))
        d.y *= 1.0 - 0.07 * w * up
        lo = max(0.0, min(1.0, (-d.z) / 0.06))
        d.z -= 0.006 * w * lo
        d.x *= 1.0 + 0.04 * w   # 약간 옆으로 퍼짐
        v.co = imw @ (piv + d)
body.data.update()

# ---------- 2b) 밥그릇 경계 메우기: 쇄골→가슴꼭대기 경사(스키 슬로프)와 가운데 골을 '앞으로만' 채움 ----------
FILL = len(args) > 4 and args[4] == "fill"
moved = set()
if FILL:
    # 세로 단면(x 칸)마다: 가장 앞 점(zc,yc)에서 쇄골 아래(ZTOP)까지 살짝 오목한 경사선 → 그보다 뒤에 있는 점만 앞으로
    P = [mw @ v.co for v in body.data.vertices]
    ZTOP = 1.46
    front = [p for p in P if p.y < 0.06 and abs(p.x) < 0.16]
    bins = {}
    for k in range(-15, 16):
        x0 = k * 0.01
        col = [p for p in front if abs(p.x - x0) < 0.014]
        mid = [p for p in col if 1.22 < p.z < 1.40]
        top = [p for p in col if abs(p.z - ZTOP) < 0.025]
        if mid and top:
            m = min(mid, key=lambda p: p.y)
            bins[k] = (m.z, m.y, min(q.y for q in top))
    # x 방향 평활(칸끼리 이음새 방지)
    ks = sorted(bins)
    sm = {}
    for k in ks:
        nb_ = [bins[j] for j in (k - 1, k, k + 1) if j in bins]
        sm[k] = tuple(sum(t[i] for t in nb_) / len(nb_) for i in range(3))
    def env(x):
        f = x / 0.01; k0 = math.floor(f); t = f - k0
        if k0 not in sm or k0 + 1 not in sm:
            return None
        a_, b_ = sm[k0], sm[k0 + 1]
        return tuple(a_[i] * (1 - t) + b_[i] * t for i in range(3))
    for i, p in enumerate(P):
        if p.y > 0.02 or abs(p.x) > 0.145:
            continue
        e = env(p.x)
        if e is None:
            continue
        zc, yc, yt = e
        if not (zc < p.z < ZTOP):
            continue
        t = (p.z - zc) / (ZTOP - zc)
        y_env = yc + (yt - yc) * t ** 1.35
        xf = 1.0 - max(0.0, min(1.0, (abs(p.x) - 0.115) / 0.03))   # 겨드랑이 쪽은 서서히 원래대로
        if p.y > y_env and xf > 0:
            P[i] = Vector((p.x, p.y + (y_env - p.y) * xf, p.z)); moved.add(i)
    for i in moved:
        body.data.vertices[i].co = imw @ P[i]
    body.data.update()
    print("FILL moved", len(moved), "bins", len(bins))

# 가슴 테두리(가슴↔흉곽 경계 능선, 아래 주름)를 부드럽게: 가중치 경계 띠만 라플라시안 평활
SMOOTH = int(args[3]) if len(args) > 3 else 0
if SMOOTH:
    import bmesh
    bm = bmesh.new(); bm.from_mesh(body.data)
    dl = bm.verts.layers.deform.verify()
    bg = [gi[n] for n in ("J_Sec_L_Bust1", "J_Sec_L_Bust2", "J_Sec_R_Bust1", "J_Sec_R_Bust2")]
    # 가장자리 띠만, 부피를 유지하는 Taubin 평활(λ/μ 교대) — 일반 평활은 가슴이 쪼그라듦
    bm.verts.ensure_lookup_table()
    if moved:  # 채운 영역 + 2링
        ring = set(moved)
        for _ in range(1):
            ring |= {e.other_vert(bm.verts[i]).index for i in list(ring) for e in bm.verts[i].link_edges}
        band = [bm.verts[i] for i in ring if not bm.verts[i].is_boundary and abs((mw @ bm.verts[i].co).x) < 0.13]
    else:
        band = [v for v in bm.verts if not v.is_boundary and 0.01 < sum(v[dl].get(k, 0) for k in bg) < 0.6]
    print("SMOOTH band", len(band))
    nb = {v: [e.other_vert(v) for e in v.link_edges] for v in band}
    for _ in range(SMOOTH):
        for f in (0.5, -0.53):
            new = {v: v.co + (sum((u.co for u in nb[v]), Vector()) / len(nb[v]) - v.co) * f for v in band}
            for v, c in new.items():
                v.co = c
    bm.to_mesh(body.data); bm.free(); body.data.update()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, rf"SourceArt\Maou\Blender\Maou_21_HairBust_{TAG}.blend"))

# ---------- 렌더 ----------
sc = bpy.context.scene
wd = bpy.data.worlds.new("W2"); sc.world = wd; wd.use_nodes = True
bgn = wd.node_tree.nodes.get("Background") or wd.node_tree.nodes.new("ShaderNodeBackground")
bgn.inputs[0].default_value = (0.5, 0.5, 0.52, 1)
cd =bpy.data.cameras.new("C2"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("C2", cd); sc.collection.objects.link(cam); sc.camera = cam
H = 1.73; c = Vector((0, 0, H / 2))
def shot(name, center, scale, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.ortho_scale = scale
    a = math.radians(ang)
    pos = Vector((center.x + math.sin(a) * 6, center.y - math.cos(a) * 6, center.z))
    cam.location = pos; cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, f"{TAG}_{name}.png"); bpy.ops.render.render(write_still=True)
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
for n, a in (("front", 0), ("side", 90), ("back", 180)):
    shot(f"tex_{n}", c, H * 1.06, a, (640, 1100))
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.85, 0.78, 0.74)
sh.show_cavity = True; sh.cavity_type = 'WORLD'
sh.background_type = 'VIEWPORT'; sh.background_color = (0.2, 0.2, 0.22)
hair.hide_render = True
tc = Vector((0, -0.05, 1.27))
for n, a in (("front", 0), ("q34", 35), ("side", 90)):
    shot(f"bust_{n}", tc, 0.42, a, (700, 700))
print("STEP21_DONE")
