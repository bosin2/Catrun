# Step 32b: 베일 — 캐릭터 시트 1번("베일 1층: 눈가림·짧음 / 베일 2층: 어깨~바닥")
# 2026-12-02 두 번째 판: 뻣뻣한 두건 + 굵은 금테는 사용자가 "촌스럽다"고 거부.
#  → 머리 꼭대기에서 등 뒤로 넓게 흘러내리는 얇고 비치는 천(만틸라) 세 겹 + 가는 금선.
#  - Veil_Top  : 머리를 덮고 어깨 뒤~팔꿈치 높이까지 넓게 퍼지는 1층. 앞은 뾰족 아치로 열림
#  - Veil_Front: 아치 안을 채워 눈을 가리는 가림막(별도 오브젝트 — 끄고 켤 수 있음)
#  - Veil_Long : 1층 밑에서 시작하는 2층(무릎 길이 + 바닥 길이), 부드러운 물결 밑단
#  - Veil_Trim : 가는 금선
# 팔(T포즈 레스트/A포즈)과 겹치지 않게 어깨 아래 구간은 항상 팔·소매 뒤(y >= 0.128)에 둔다.
# 사용: blender --background --python step32b_veil.py
import bpy, bmesh, sys, os, math, random
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32_Full.blend"))
arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]
M = get_mats()
G = ground()
random.seed(33)
PI2 = 2 * math.pi


def combo_tree(names, drop_arms=True):
    bm = bmesh.new()
    for n in names:
        o = bpy.data.objects[n]
        if n == "Body" and drop_arms:
            _t, b = body_bvh(o, exclude_arms=True)
            me = bpy.data.meshes.new("_tmp")
            b.to_mesh(me)
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
        else:
            bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    return BVHTree.FromBMesh(bm), bm


def face_out(bm, faces, yc):
    """열린 천 면들을 몸 축에서 바깥을 보게."""
    bm.normal_update()
    acc = 0.0
    for f in faces:
        c = f.calc_center_median()
        rad = Vector((c.x, c.y - yc, 0))
        if rad.length > 1e-6:
            acc += f.normal.dot(rad.normalized()) * f.calc_area()
    if acc < 0:
        bmesh.ops.reverse_faces(bm, faces=faces)


def knots(K, z):
    """(z, 값) 표를 z 내림차순으로 선형 보간."""
    if z >= K[0][0]:
        return K[0][1]
    for (z0, v0), (z1, v1) in zip(K, K[1:]):
        if z >= z1:
            return lerp(v0, v1, (z0 - z) / (z0 - z1))
    return K[-1][1]


# ---------------------------------------------------------------- 기준 치수(레스트, 굽 올리기 전 좌표)
HC = Vector((0.0, 0.020, 1.615))      # 머리 중심
YC = HC.y
t_head, _k1 = combo_tree(["Hair", "Face", "Body"])
t_cape, _k2 = combo_tree(["Hair", "Body", "Dress_Skirt", "Dress_Bodice"])
Chead = BodyContour(t_head, yc=YC, zb=0.01, ab=5.0, zmin=1.16, zmax=1.70)
CC = BodyContour(t_cape, yc=YC, zb=0.02, ab=4.0, zmin=G, zmax=1.50)
PHC = [random.uniform(0, PI2) for _ in range(24)]


def dvec(phi, th):
    return Vector((math.sin(phi) * math.sin(th), -math.sin(phi) * math.cos(th), math.cos(phi)))


# 머리(머리카락 포함) 돔 반지름 표: 정수리(phi=0)에서 phi=78도까지
PH_STEP, NPHI, NTHG = 6.0, 14, 72
DG = []
for i in range(NPHI):
    row = []
    for k in range(NTHG):
        d = dvec(math.radians(i * PH_STEP), PI2 * k / NTHG)
        h = t_head.ray_cast(HC + d * 0.5, -d, 0.5)
        row.append(0.5 - h[3] if h[0] is not None else 0.0)
    DG.append(row)
for _ in range(3):      # 가닥 사이 골을 메우고 매끈하게(봉우리는 유지)
    new = [r[:] for r in DG]
    for i in range(NPHI):
        for k in range(NTHG):
            nb = [DG[max(0, i - 1)][k], DG[min(NPHI - 1, i + 1)][k], DG[i][(k - 1) % NTHG], DG[i][(k + 1) % NTHG]]
            new[i][k] = max(DG[i][k], sum(nb) / 4)
    DG = new


def dome_R(phi_deg, th):
    fi = max(0.0, min(NPHI - 1.001, phi_deg / PH_STEP))
    i = int(fi)
    ui = fi - i
    fk = (th % PI2) / PI2 * NTHG
    k = int(fk) % NTHG
    uk = fk - int(fk)
    k2 = (k + 1) % NTHG
    return lerp(lerp(DG[i][k], DG[i][k2], uk), lerp(DG[i + 1][k], DG[i + 1][k2], uk), ui)


def hull(z, th):
    """머리카락·치마·몸을 감싸는 볼록한 바깥 반지름(가닥 사이로 파고들지 않게)."""
    best = 0.0
    for dz in (-0.03, 0.0, 0.03):
        zz = min(1.49, max(G + 0.001, z + dz))
        for d in (-0.6, -0.4, -0.2, 0.0, 0.2, 0.4, 0.6):
            best = max(best, CC.r(zz, th + d) * math.cos(d))
    return best


def behind_arms(p):
    """팔·소매가 지나가는 높이에서는 팔 뒤쪽 면(y >= 0.128)으로 밀어 둔다."""
    k = ss(0.15, 0.19, abs(p.x)) * ss(0.70, 0.80, p.z) * ss(1.50, 1.46, p.z)
    if k > 0 and p.y < 0.128:
        p.y = lerp(p.y, 0.128, k)
    return p


def flute(u, o=0, n=(6, 10, 15)):
    """크고 부드러운 세로 주름."""
    return (0.55 * math.sin(PI2 * n[0] * u + PHC[o]) + 0.30 * math.sin(PI2 * n[1] * u + PHC[o + 1])
            + 0.15 * math.sin(PI2 * n[2] * u + PHC[o + 2]))


# ---------------------------------------------------------------- 2층(긴 자락) 형태
ZT = 1.50                              # 2층이 시작하는 높이(목덜미, 머리카락 뒤에 숨음)
EDGE2 = math.radians(50)               # 뒤 가운데에서 가장자리까지의 각도(등 뒤에만)
# 1층과 같은 기울기로 넓어지다가 바닥까지 이어진다(위쪽 끝이 가로 단차로 비쳐 보이지 않게)
A2 = [(1.50, 0.110), (1.44, 0.135), (1.30, 0.175), (1.00, 0.235), (0.60, 0.33), (0.25, 0.42), (G, 0.50)]   # 옆 반폭(등 너비에서 천천히 넓어짐)
B2 = [(1.50, 0.130), (1.30, 0.19), (1.00, 0.25), (0.60, 0.38), (0.25, 0.54), (G, 0.66)]   # 뒤 깊이(끌리는 자락)


def cape_base(z, th):
    t = max(0.0, min(1.0, (ZT - z) / (ZT - G)))
    a, b = knots(A2, z), knots(B2, z)
    return hull(z, th) + lerp(0.010, 0.022, ss(1.50, 1.30, z)), ellipse_r(th, a, b, b), t


def cape_pt(z, u, layer):
    e2 = EDGE2 * (0.22 + 0.78 * ss(1.50, 1.36, z))      # 맨 위는 목덜미 한 점에서 시작해 머리카락 뒤에 숨는다
    th = math.pi - e2 + 2 * e2 * u
    hb, f, t = cape_base(z, th)
    amp = 0.16 * ss(0.04, 0.75, t)
    r = max(hb, f * (1 + amp * flute(u, layer * 3))) + 0.014 * layer
    return behind_arms(Vector((math.sin(th) * r, YC - math.cos(th) * r, z)))


# ---------------------------------------------------------------- 1층 형태
OFF_H = 0.010


def off_h(phi_deg, th):
    """머리에서 띄우는 거리. 정수리와 앞 아치 위는 살짝 솟게 해서 수영모처럼 달라붙지 않게."""
    return OFF_H + 0.008 * math.exp(-((phi_deg - 42.0) / 16.0) ** 2) * max(0.0, math.cos(th)) ** 8

ND0, NDR = 13, 18                      # 돔 줄 수(phi 6~78도) / 늘어지는 줄 수
PHI1 = math.radians(ND0 * PH_STEP)
Z_APEX, XO = 1.700, 0.080              # 앞 아치 꼭짓점 높이 / 얼굴 옆 반폭
E1 = math.radians(50)                  # 턱선 아래에서 1층이 남는 범위(뒤 가운데 ±50도 — 어깨에 닿지 않음)
A1 = [(1.56, 0.115), (1.50, 0.125), (1.44, 0.150), (1.30, 0.195), (1.00, 0.255)]   # 옆 반폭
B1 = [(1.56, 0.140), (1.44, 0.168), (1.30, 0.195), (1.00, 0.24)]     # 뒤 깊이


def u_back(th):
    return max(0.0, min(1.0, ((th % PI2) - (math.pi - E1)) / (2 * E1)))


def hem1(th):
    u = u_back(th)
    return 1.25 - 0.27 * math.sin(math.pi * u) ** 1.3 + 0.030 * math.sin(PI2 * 4.5 * u + PHC[12])   # 옆은 높고 뒤 가운데로 깊게 내려가는 V자 밑단


def mant1(z, th):
    r = ellipse_r(th, knots(A1, z), knots(B1, z), knots(B1, z))
    if z < 1.49:
        r = max(r, hull(z, th) + 0.034)
    if z < ZT:
        hb, f, _t = cape_base(z, th)
        r = max(r, max(hb, f) + 0.030)        # 2층을 덮도록
    return r


def veil1_pt(row, th, straight=0.0):
    """row 1..ND0: 머리를 덮는 돔, 그 아래 NDR줄: 어깨 뒤로 퍼지며 늘어지는 자락.
    straight=1 이면 벌어지지 않고 곧게 떨어짐(앞 가림막 가운데)."""
    if row <= ND0:
        return HC + dvec(math.radians(row * PH_STEP), th) * (dome_R(row * PH_STEP, th) + off_h(row * PH_STEP, th))
    s = ((row - ND0) / NDR) ** 1.25
    p1 = HC + dvec(PHI1, th) * (dome_R(ND0 * PH_STEP, th) + OFF_H)
    r1 = math.hypot(p1.x, p1.y - YC)
    z = lerp(p1.z, hem1(th), s)
    w = ss(1.60, 1.38, z) * (1 - straight)
    r = lerp(r1, mant1(z, th), w)
    r *= 1 + 0.10 * ss(1.44, 1.12, z) * flute(u_back(th), 6)
    if z > 1.17:
        r = max(r, Chead.r(z, th) + OFF_H)
    return behind_arms(Vector((math.sin(th) * r, YC - math.cos(th) * r, z)))


def x_open(z):
    if z >= Z_APEX:
        return 0.0
    return XO * math.sin(math.pi / 2 * min(1.0, (Z_APEX - z) / 0.085))     # 뾰족 아치


NROW = ND0 + NDR
TO = {}
th56 = None
for row in range(1, NROW + 1):
    zf = veil1_pt(row, 0.0).z
    if x_open(zf) <= 1e-6:
        TO[row] = 0.0
    elif zf >= 1.56 or th56 is None:
        lo, hi = 0.0, 1.45
        for _ in range(32):
            mid = (lo + hi) / 2
            p = veil1_pt(row, mid)
            if p.x - x_open(p.z) < 0:
                lo = mid
            else:
                hi = mid
        TO[row] = th56 = (lo + hi) / 2
    else:
        # 볼 옆 → 목 옆 → 어깨 뒤로 넘어가 팔 뒤에서 내려감
        s_ = (row - ND0) / NDR
        # 볼 옆에서는 턱선까지 내려오고, 턱선(어깨보다 4cm 이상 위)에서 목 뒤로 돌아 들어간 뒤 등으로만 내려간다
        K = [(1.56, th56), (1.525, math.radians(46)), (1.51, math.radians(62)), (1.495, math.radians(104)),
             (1.48, math.radians(126)), (1.46, math.radians(130))]
        TO[row] = knots(K, zf) + (math.radians(2.5) * math.sin(PI2 * 1.5 * s_ + PHC[13]) * ss(1.38, 1.30, zf))
ROW_OPEN = min(r for r in TO if TO[r] > 0)
print("VEIL open from row", ROW_OPEN, "th_open deg", [round(math.degrees(TO[r]), 1) for r in range(ROW_OPEN, NROW + 1)])

# ---------------------------------------------------------------- Veil_Top
bm = bmesh.new()
NU = 80
rows = []
for row in range(1, NROW + 1):
    tho = TO[row]
    line = []
    for i in range(NU + 1):
        if i == NU and tho <= 1e-6:
            line.append(line[0])
            continue
        line.append(bm.verts.new(veil1_pt(row, lerp(tho, PI2 - tho, i / NU))))
    rows.append(line)
pole = bm.verts.new(HC + Vector((0, 0, dome_R(0, 0) + off_h(0, 0))))
grid_faces(bm, rows, mat=0)
for i in range(NU):
    a, b = rows[0][i], rows[0][i + 1]
    if a is not b:
        bm.faces.new((pole, a, b))
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0004)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
face_out(bm, bm.faces[:], YC)
top = new_object("Veil_Top", bm, mats=[M["veil"]])

# ---------------------------------------------------------------- Veil_Front (눈 가림막)
PANEL_LAST = ND0 + 6                   # 코끝 아래(약 z 1.54)까지
bm = bmesh.new()
NVP = 14
prow = []
R0 = ROW_OPEN - 1


def panel_pt(rr, v):
    lo = int(math.floor(rr))
    hi = min(NROW, lo + 1)
    fr = rr - lo
    a = veil1_pt(lo, (v * TO[lo]) % PI2, straight=1 - abs(v) ** 3)
    if fr < 1e-6:
        return a
    return a.lerp(veil1_pt(hi, (v * TO[hi]) % PI2, straight=1 - abs(v) ** 3), fr)


NPR = PANEL_LAST - R0
for j in range(NPR + 1):
    line = []
    for i in range(NVP + 1):
        v = i / NVP * 2 - 1
        kcol = 1 - 0.20 * abs(v) ** 2.5          # 옆으로 갈수록 조금 짧아져 밑단이 둥글게 올라감(눈 높이는 끝까지 덮음)
        line.append(bm.verts.new(panel_pt(R0 + j * kcol, v)))
    prow.append(line)
panel_hem = [v.co.copy() for v in prow[-1]]
grid_faces(bm, prow, mat=0)
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0004)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
face_out(bm, bm.faces[:], YC)
with Part(bm):
    tube_along(bm, panel_hem, 0.0013, seg=4, mat=1, flat=0.7, up_hint=Vector((0, 0, 1)))
front = new_object("Veil_Front", bm, mats=[M["front"], M["gold"]])

# ---------------------------------------------------------------- Veil_Long (2층: 무릎 길이 + 바닥 길이) + 금선 경로
bm = bmesh.new()
NCC = 96
trim_paths = []


def build_layer(layer, nr, zhem):
    rws = []
    for j in range(nr + 1):
        s = (j / nr) ** 0.95
        line = []
        for i in range(NCC + 1):
            u = i / NCC
            line.append(bm.verts.new(cape_pt(lerp(ZT, zhem(u), s), u, layer)))
        rws.append(line)
    fs = grid_faces(bm, rws, mat=0)
    face_out(bm, fs, YC)
    # 금선: 왼쪽 가장자리(1층 밑단 아래부터) → 밑단 → 오른쪽 가장자리
    left = [l[0].co.copy() for l in rws if l[0].co.z < 1.22]
    right = [l[-1].co.copy() for l in rws if l[-1].co.z < 1.22]
    trim_paths.append(left + [v.co.copy() for v in rws[-1][1:-1]] + right[::-1])


build_layer(0, 38, lambda u: G + 0.006 + 0.008 * (0.5 + 0.5 * math.sin(PI2 * 4 * u + PHC[14])))
build_layer(1, 24, lambda u: lerp(0.98, 0.48, math.sin(math.pi * u) ** 1.3) + 0.035 * math.sin(PI2 * 4.5 * u + PHC[15]))
long_ = new_object("Veil_Long", bm, mats=[M["sheer"]])

# ---------------------------------------------------------------- Veil_Trim (가는 금선)
TR = 0.0017
bm = bmesh.new()
for pts in trim_paths:
    tube_along(bm, pts, TR, seg=4, mat=0, flat=0.7, up_hint=Vector((0, 1, 0)))
# 1층: 앞 아치(오른쪽 밑단 끝 → 꼭짓점 → 왼쪽 밑단 끝) + 밑단
loop = [veil1_pt(r, TO[r]) for r in range(NROW, ROW_OPEN - 1, -1)]
loop.append(veil1_pt(ROW_OPEN - 1, 0.0))
loop += [veil1_pt(r, PI2 - TO[r]) for r in range(ROW_OPEN, NROW + 1)]
tho = TO[NROW]
loop += [veil1_pt(NROW, lerp(tho, PI2 - tho, i / NU)) for i in range(NU - 1, 0, -1)]
tube_along(bm, loop, TR, seg=4, mat=0, closed=True, flat=0.7, up_hint=Vector((0, 1, 0)))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
trim = new_object("Veil_Trim", bm, mats=[M["gold"]])


# ---------------------------------------------------------------- 가중치
def w_head(p):
    k = ss(1.44, 1.53, p.z)
    return {"J_Bip_C_Head": k, "J_Bip_C_UpperChest": 1 - k}


def w_cape(p):
    a = ss(1.18, 1.34, p.z)
    b = ss(0.98, 1.12, p.z) * (1 - a)
    return {"J_Bip_C_UpperChest": a, "J_Bip_C_Spine": b, "J_Bip_C_Hips": max(0.0, 1 - a - b)}


def w_top(p):
    # 1층은 머리에서 시작해 어깨 아래로는 몸통을 따라감
    return w_head(p) if p.z >= 1.44 else w_cape(p)


for bn in ("J_Bip_C_Head", "J_Bip_C_UpperChest", "J_Bip_C_Spine", "J_Bip_C_Hips"):
    assert bn in arm.data.bones, bn
for ob, fn in ((top, w_top), (front, w_head), (long_, w_cape), (trim, w_top)):
    set_weights(ob, fn)
    attach(ob, arm)

for ob in (top, front, long_, trim):
    print("VEIL", ob.name, "verts", len(ob.data.vertices), "tris", sum(len(p.vertices) - 2 for p in ob.data.polygons))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32b_Veil.blend"))
print("STEP32B_DONE")
