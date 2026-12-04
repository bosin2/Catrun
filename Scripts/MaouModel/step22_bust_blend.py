# Step 22: 가슴-흉곽 경계의 '움푹한 고랑'만 채워 자연스럽게 잇기 (볼록한 가슴 형태는 유지)
# 방법: 영역을 크게 평활한 면 S를 만들고, 원본이 S보다 안쪽(고랑)인 곳만 S 쪽으로 → 변위장 평활(찢어짐 방지)
# 사용: blender --background Maou_21_HairBust_Hair.blend --python step22_bust_blend.py -- TAG [strength] [smooth_iter] [passes]
import bpy, bmesh, os, sys, math
from mathutils import Vector

ROOT = r"C:\Users\whghk\Catrun"
a = sys.argv[sys.argv.index("--") + 1:]
TAG = a[0]; STR = float(a[1]) if len(a) > 1 else 1.0
SIT = int(a[2]) if len(a) > 2 else 40; PASSES = int(a[3]) if len(a) > 3 else 2
DSM = int(a[4]) if len(a) > 4 else 12
OUT = os.path.join(ROOT, r"Saved\MaouModel\step22"); os.makedirs(OUT, exist_ok=True)

body = bpy.data.objects["Body"]; arm = bpy.data.objects["Armature"]
mw = body.matrix_world; imw = mw.inverted()
me = body.data
print("custom normals", me.has_custom_normals)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
dl = bm.verts.layers.deform.verify()
isb = bm.verts.layers.int.new("isb")

# ---- 0) 따로 떨어진 가슴 덩어리(2개)를 몸통 구멍 테두리에 용접 ----
from mathutils import kdtree
comp = [-1] * len(bm.verts); cid = 0
for v in bm.verts:
    if comp[v.index] >= 0:
        continue
    st = [v]; comp[v.index] = cid
    while st:
        x = st.pop()
        for e in x.link_edges:
            o = e.other_vert(x)
            if comp[o.index] < 0:
                comp[o.index] = cid; st.append(o)
    cid += 1
from collections import Counter
main = Counter(comp).most_common(1)[0][0]
def inreg(v):
    p = mw @ v.co; return 1.15 < p.z < 1.5 and abs(p.x) < 0.16 and p.y < 0.03
cb = [v for v in bm.verts if v.is_boundary and comp[v.index] == main and inreg(v)]
bb = [v for v in bm.verts if v.is_boundary and comp[v.index] != main and inreg(v)]
kd = kdtree.KDTree(len(cb))
for i, v in enumerate(cb):
    kd.insert(v.co, i)
kd.balance()
for v in bb:  # 가슴 테두리 점 → 가장 가까운 몸통 테두리 점으로
    co, i, d = kd.find(v.co)
    v.co = co.copy()
RIM = [mw @ v.co for v in bb]
for v in bm.verts:
    v[isb] = 0 if comp[v.index] == main else 1
bmesh.ops.remove_doubles(bm, verts=bb + cb, dist=1e-5)
# 남은 작은 틈 메우기
bm.edges.ensure_lookup_table()
gap = [e for e in bm.edges if e.is_boundary and inreg(e.verts[0])]
res = bmesh.ops.holes_fill(bm, edges=gap, sides=12)
bmesh.ops.triangulate(bm, faces=res["faces"])
bm.verts.ensure_lookup_table(); bm.verts.index_update()
print("WELD remaining boundary in region", sum(1 for v in bm.verts if v.is_boundary and inreg(v)))
gi = {g.name: g.index for g in body.vertex_groups}
armg = [i for n, i in gi.items() if any(k in n for k in ("UpperArm", "Shoulder", "LowerArm", "Hand"))]
N = len(bm.verts)
nb = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
AZ = 1.295  # 가슴 최전방 높이(probe 결과)


def ss(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t)


# 마스크: 앞가슴(쇄골 아래~가슴 아래), 팔 제외, 가슴 아래 주름은 가운데 골 부근만
P0 = [mw @ v.co for v in bm.verts]
mask = [0.0] * N
for i, p in enumerate(P0):
    if p.y > 0.03:
        continue
    armw = sum(bm.verts[i][dl].get(k, 0) for k in armg)
    if armw > 0.5:
        continue
    m = ss(1.50, 1.44, p.z) * ss(0.155, 0.125, abs(p.x)) * (1 - armw)
    if p.z < AZ - 0.01:  # 아래쪽: 가운데 골만
        m *= ss(AZ - 0.06, AZ - 0.01, p.z) * 0 + ss(0.05, 0.02, abs(p.x)) * ss(AZ - 0.08, AZ - 0.02, p.z)
    mask[i] = m

P = [p.copy() for p in P0]
for _ in range(PASSES):
    S = [p.copy() for p in P]
    act = [i for i in range(N) if mask[i] > 0 or any(mask[j] > 0 for j in nb[i])]
    for _ in range(SIT):
        S2 = {i: sum((S[j] for j in nb[i]), Vector()) / len(nb[i]) for i in act if nb[i]}
        for i, s in S2.items():
            S[i] = S[i] * 0.4 + s * 0.6
    # 법선(현재 형태)
    for i, v in enumerate(bm.verts):
        v.co = imw @ P[i]
    bm.normal_update()
    D = [Vector()] * N
    for i in act:
        n = (mw.to_3x3() @ bm.verts[i].normal).normalized()
        d = S[i] - P[i]
        s = d.dot(n)
        if s > 0:  # 원본이 평활면보다 안쪽 = 고랑 → 바깥으로 채움
            D[i] = n * s * mask[i] * STR
    for _ in range(DSM):  # 변위장 평활 → 이음새/찢어짐 방지
        D = [(D[i] * 2 + sum((D[j] for j in nb[i]), Vector())) / (2 + len(nb[i])) if mask[i] > 0 else D[i] for i in range(N)]
    P = [P[i] + D[i] * (1 if mask[i] > 0 else 0) for i in range(N)]
    print("pass max disp", max(d.length for d in D))

# ---- 필렛: 가슴 테두리 바깥(몸통 쪽) 살을 테두리에서 멀어질수록 낮게 들어올려 경사로 잇기 ----
FH = float(a[5]) if len(a) > 5 else 0.0
FR = float(a[6]) if len(a) > 6 else 0.045
if FH > 0:
    isb = bm.verts.layers.int.get("isb")
    for i, v in enumerate(bm.verts):
        v.co = imw @ P[i]
    bm.normal_update()
    rk = kdtree.KDTree(len(RIM))
    for i, r in enumerate(RIM):
        rk.insert(r, i)
    rk.balance()
    D = [Vector()] * N
    for i, v in enumerate(bm.verts):
        if v[isb] or P[i].y > 0.03:
            continue
        r, _, d = rk.find(P[i])
        if d > FR:
            continue
        up = ss(AZ - 0.04, AZ + 0.03, r.z)              # 위/옆쪽 테두리: 완전 / 아래 주름: 없음
        inner = ss(0.06, 0.03, abs(r.x)) * ss(AZ - 0.09, AZ - 0.03, r.z)  # 가운데 골 아래쪽
        h = FH * max(up, inner) * (1 - d / FR) ** 2
        n = (mw.to_3x3() @ v.normal).normalized()
        D[i] = n * h
    act = [i for i in range(N) if D[i].length > 0]
    act = set(act) | {j for i in act for j in nb[i]}
    for _ in range(DSM):
        D = [(D[i] * 2 + sum((D[j] for j in nb[i]), Vector())) / (2 + len(nb[i])) if i in act else D[i] for i in range(N)]
    P = [P[i] + D[i] for i in range(N)]
    print("FILLET max", max(d.length for d in D))
# ---- 스키 슬로프: x 단면마다 가슴 최전방점→쇄골 아래(ZTOP)까지 오목 경사선, 그 뒤에 있는 점만 앞으로 (용접 후라 찢어지지 않음) ----
SLOPE = float(a[7]) if len(a) > 7 else 0.0
if SLOPE > 0:
    ZTOP = 1.47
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
    sm = {}
    for k in bins:
        nb_ = [bins[j] for j in range(k - 2, k + 3) if j in bins]
        sm[k] = tuple(sum(t[i] for t in nb_) / len(nb_) for i in range(3))
    def env(x):
        f = x / 0.01; k0 = math.floor(f); t = f - k0
        if k0 not in sm or k0 + 1 not in sm:
            return None
        return tuple(sm[k0][i] * (1 - t) + sm[k0 + 1][i] * t for i in range(3))
    D = [Vector()] * N
    for i, p in enumerate(P):
        if p.y > 0.03 or abs(p.x) > 0.15:
            continue
        e = env(p.x)
        if e is None:
            continue
        zc, yc, yt = e
        if not (zc < p.z < ZTOP):
            continue
        t = (p.z - zc) / (ZTOP - zc)
        y_env = yc + (yt - yc) * t ** SLOPE
        xf = ss(0.14, 0.11, abs(p.x))
        if p.y > y_env:
            D[i] = Vector((0, (y_env - p.y) * xf, 0))
    act = {i for i in range(N) if D[i].length > 0}
    for _ in range(2):
        act |= {j for i in list(act) for j in nb[i]}
    for _ in range(DSM):
        D = [(D[i] * 2 + sum((D[j] for j in nb[i]), Vector())) / (2 + len(nb[i])) if i in act else D[i] for i in range(N)]
    P = [P[i] + D[i] for i in range(N)]
    print("SLOPE moved", len(act), "max", max(d.length for d in D))
for i, v in enumerate(bm.verts):
    v.co = imw @ P[i]
bm.to_mesh(me); bm.free(); me.update()
if me.has_custom_normals:
    bpy.context.view_layer.objects.active = body
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, rf"SourceArt\Maou\Blender\Maou_22_Bust_{TAG}.blend"))

sc = bpy.context.scene
cd = bpy.data.cameras.new("C3"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("C3", cd); sc.collection.objects.link(cam); sc.camera = cam
def shot(name, center, scale, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.ortho_scale = scale; r = math.radians(ang)
    pos = Vector((center.x + math.sin(r) * 6, center.y - math.cos(r) * 6, center.z))
    cam.location = pos; cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, f"{TAG}_{name}.png"); bpy.ops.render.render(write_still=True)
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.85, 0.78, 0.74)
sh.show_cavity = True; sh.cavity_type = 'WORLD'
sh.background_type = 'VIEWPORT'; sh.background_color = (0.2, 0.2, 0.22)
bpy.data.objects["Hair"].hide_render = True
tc = Vector((0, -0.05, 1.29))
for n, ang in (("front", 0), ("q34", 35), ("side", 90)):
    shot(n, tc, 0.42, ang, (700, 700))
print("STEP22_DONE")
