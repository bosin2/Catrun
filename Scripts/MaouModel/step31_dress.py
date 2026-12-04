# Step 31: 드레스 — PDF 04(목 장식) · 05(허리/트임 마름모) · 10(몸판·치마)
#  A) 몸판: 몸 메시에서 패턴 영역만 잘라내 띄움(홀터 + 깊은 V넥 + 등 V) → 몸과 같은 가중치
#  B) 스탠드칼라 + 금색 V선 + 작은 마름모
#  C) 치마: 엉덩이 요크에서 이어지는 A라인, 가운데 앞판 + 옆선 뒤로 넘어가는 본판 한 장, 안감은 보조색
#  D) 허리·옆트임 마름모
# 사용: blender --background --python step31_dress.py
import bpy, bmesh, sys, os, math, random
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_30_Base.blend"))
arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]
M = get_mats()
tree_all, _b0 = body_bvh(body, exclude_arms=False)
tree, _b1 = body_bvh(body, exclude_arms=True)
contour = BodyContour(tree)
prof = SkirtProfile(contour)
assert (body.matrix_world.translation.length < 1e-6)

# ================================================================ A) 몸판
# (월드 기준 치수: 허리 가장 가는 곳 1.18, 밑가슴 1.24, 가슴 정점 1.29, 겨드랑이 1.35, 목 밑 1.43)
ZA = 1.200       # V넥 꼭짓점(명치 아래)
ZB_ = 1.295      # 가슴 정점 높이(V가 가장 넓은 곳)
ZN = 1.453       # 칼라와 만나는 높이
Z_ARM = 1.325    # 홀터 바깥선이 좁아지기 시작하는 높이(겨드랑이 앞)


def f_bodice(p):
    s = abs(p.x)
    z = p.z
    # 앞: V넥 안쪽 선
    if z <= ZA:
        s_in = -(ZA - z)
    elif z <= ZB_:
        s_in = 0.036 * ((z - ZA) / (ZB_ - ZA)) ** 0.80
    else:
        s_in = lerp(0.036, 0.013, ss(ZB_, ZN, z))
    # 앞: 홀터 바깥선(겨드랑이 → 목). 가슴 전체를 덮고 위에서만 좁아짐
    if z < Z_ARM:
        s_out = 0.5
    else:
        s_out = lerp(0.126, 0.040, min(1.0, (z - Z_ARM) / (ZN - Z_ARM)) ** 0.80)
    ff = min(s - s_in, s_out - s, ZN - z)
    # 뒤: 가운데가 허리까지 파인 V, 옆은 겨드랑이 아래까지
    zb = 1.215 + (1.318 - 1.215) * min(1.0, s / 0.085) ** 0.95
    fb = zb - z
    if z > Z_ARM:
        f = min(ff, 0.004 - p.y)          # 끈은 어깨 꼭대기를 넘지 않고 앞에서 칼라 밑으로 들어감
    else:
        w = ss(-0.045, 0.020, p.y)
        f = lerp(ff, fb, w)
    return min(f, z - 1.125)

ARM_KEYS = ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")
BUST_C = {s_: Vector((s_ * 0.068, -0.085, 1.300)) for s_ in (1, -1)}


def bodice_field(co, w):
    aw = sum(x for n, x in w.items() if any(k in n for k in ARM_KEYS))
    return min(f_bodice(co), (0.80 - aw) * 0.06)


def bodice_center(co, w):
    bw = sum(x for n, x in w.items() if "Bust" in n)
    return BUST_C[1 if co.x >= 0 else -1] if bw > 0.25 else Vector((0, -0.02, min(co.z, 1.30)))   # 어깨 위쪽 면은 위를 향하므로 기준점을 가슴 속에 둠


bodice = garment_from_body(body, arm, "Dress_Bodice", bodice_field, 0.0035, [M["main"]],
                           keep_face=lambda f: f.material_index == 0 and all(0.9 < v.co.z < 1.6 and abs(v.co.x) < 0.25 for v in f.verts),
                           center_fn=bodice_center)
print("BODICE verts", len(bodice.data.vertices))
# ================================================================ B) 칼라
# 목 단면은 앞뒤로 긴 타원(앞 -0.011, 뒤 +0.065) → 중심을 그 가운데에 둔다
NC_ = Vector((0.0, 0.027, 1.47))
_neck_cache = {}


def neck_r(z, th):
    """목 중심축에서 피부까지 거리. 몸 메시의 이음매 틈으로 광선이 빠지는 경우가 있어 주변 표본의 중앙값을 쓴다."""
    key = (round(z, 4), round(th, 4))
    if key in _neck_cache:
        return _neck_cache[key]
    vals = []
    for dz in (0.0, 0.0015, -0.0015):
        for da in (0.0, 0.035, -0.035):
            d = Vector((math.sin(th + da), -math.cos(th + da), 0))
            h = tree.ray_cast(Vector((NC_.x, NC_.y, z + dz)) + d * 0.6, -d, 0.6)
            if h[0] is not None:
                vals.append(0.6 - h[3])
    vals.sort()
    r = vals[len(vals) // 2] if vals else 0.04
    _neck_cache[key] = r
    return r

COL_TOP, COL_BOT = 1.490, 1.457    # 이 몸은 목이 짧고 아래가 원뿔형 → 목 밑동 위에만 얹고 피부 경사를 따라감
TIP_Z = 1.392                     # 앞 가운데 아래 끝(가슴뼈 위)
NOTCH_Z = 1.412                   # 앞 위쪽 V 노치의 바닥
OFF_C = 0.0042


def collar_zt(th, dth):
    return COL_TOP - 0.013 * (0.5 + 0.5 * math.cos(th)) - (COL_TOP - NOTCH_Z) * max(0.0, 1 - dth / 0.30)


def collar_r(z, th):
    r_ref = neck_r(1.476, th) + OFF_C
    return min(neck_r(z, th) + OFF_C, r_ref + 0.014) if z > 1.424 else neck_r(z, th) + OFF_C


bm = bmesh.new()
NA, NR = 72, 6
rows = []
for j in range(NR + 1):
    v = j / NR
    row = []
    for i in range(NA):
        th = 2 * math.pi * i / NA
        dth = min(th, 2 * math.pi - th)                  # 정면에서의 각도
        k = max(0.0, 1 - dth / 0.80) ** 1.7
        zt = collar_zt(th, dth)
        zb = COL_BOT - (COL_BOT - TIP_Z) * k
        z = lerp(zb, zt, v)
        r = collar_r(z, th) + 0.0015 * math.sin(math.pi * v)
        row.append(bm.verts.new(Vector((NC_.x + math.sin(th) * r, NC_.y - math.cos(th) * r, z))))
    rows.append(row)
with Part(bm, center=lambda p: Vector((NC_.x, NC_.y, p.z))):
    grid_faces(bm, rows, closed=True, mat=0)
# 금색 V선(노치 가장자리) + 끝의 작은 마름모
for sgn in (1, -1):
    pts = []
    for q in range(13):
        dth = 0.30 * (1 - q / 12)
        th = (sgn * dth) % (2 * math.pi)
        zt = collar_zt(th, dth)
        r = collar_r(zt, th) + 0.0026
        pts.append(Vector((NC_.x + math.sin(th) * r, NC_.y - math.cos(th) * r, zt)))
    with Part(bm):
        tube_along(bm, pts, 0.0021, seg=6, mat=1, flat=0.6, up_hint=Vector((0, -1, 0)))
r_tip = neck_r(1.398, 0.0) + OFF_C + 0.001
with Part(bm):
    diamond(bm, (NC_.x, NC_.y - r_tip, 1.3985), (1, 0, 0), (0, 0.18, 1), (0, -1, 0.18), 0.017, 0.031,
            thick=0.0028, rim=0.20, mat_gold=1, mat_in=2)
collar = new_object("Dress_Collar", bm, mats=[M["main"], M["gold"], M["inset"]])
bind_like_body(collar, body, arm)
so = collar.modifiers.new("Thick", 'SOLIDIFY'); so.thickness = 0.0026; so.offset = 1.0
add_outline(collar, 0.0010)
# ================================================================ C) 치마 — 시트 1번 구조: 가운데 앞판 + 뒤로 넘어가는 한 장
# 2026-12-02: 조각을 여러 장으로 쪼갠 안은 사용자가 거부("옷이 이상해졌다"). 시트 그림대로
#  - 가운데 앞판(뾰족한 한 장)
#  - 본판 한 장: 앞 가장자리가 허벅지에서 빠르게 옆선 뒤로 넘어가 앞·옆 어디서 봐도 다리가 드러남
#  금선은 본판 앞 가장자리 두 줄뿐. 주름은 크고 부드럽게.
random.seed(5)
Z_APEX = 0.975                               # 트임이 시작하는 높이
XC = 0.060                                   # 가운데 앞판 반폭(요크 구간)
OPEN_H = 0.30                                # 이 높이 구간 안에서 가장자리가 옆선까지 넘어감
NRW = 46
ZS = [lerp(prof.Z_TOP, prof.Z_HEM, (j / NRW) ** 0.95) for j in range(NRW + 1)]
PH = [random.uniform(0, 2 * math.pi) for _ in range(12)]
PI2 = 2 * math.pi


def th_for_x(z, x):
    lo, hi = 0.0, math.pi / 2
    for _ in range(40):
        mid = (lo + hi) / 2
        if prof.base(z, mid) * math.sin(mid) < x:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def th_edge(z):
    """본판 앞 가장자리의 각도(정면 0). 요크에서는 앞판 옆에 붙어 있다가 허벅지에서 옆선 뒤(약 95도)로 넘어간다."""
    thc = th_for_x(max(z, Z_APEX), XC)
    if z >= Z_APEX:
        return thc
    t_all = (Z_APEX - z) / (Z_APEX - prof.Z_HEM)
    e = 1 - (1 - min(1.0, (Z_APEX - z) / OPEN_H)) ** 2.2
    end = math.radians(86 + 10 * t_all + 5.0 * math.sin(PI2 * 1.25 * t_all + PH[6]) * t_all)   # 크게 한두 번 휘는 S자
    return lerp(thc, end, e)


def fold(u):
    return (0.55 * math.sin(PI2 * 6 * u + PH[0]) + 0.30 * math.sin(PI2 * 10 * u + PH[1])
            + 0.15 * math.sin(PI2 * 15 * u + PH[2]))


def skirt_point(z, th, u=None):
    r = prof.base(z, th)
    if u is not None:
        edge = ss(0.0, 0.05, u) * ss(0.0, 0.05, 1 - u)            # 가장자리는 주름 없이 깔끔하게
        r *= 1 + prof.fold_amp(z) * fold(u) * (0.30 + 0.70 * edge)
        # 앞 가장자리는 아래로 갈수록 살짝 바깥으로 들려 가볍게 흩날림
        t_all = max(0.0, (Z_APEX - z) / (Z_APEX - prof.Z_HEM))
        r += 0.030 * t_all ** 1.5 * ((1 - ss(0.0, 0.16, u)) + (1 - ss(0.0, 0.16, 1 - u)))
    return Vector((math.sin(th) * r, -math.cos(th) * r, z))


def hem_dz(th, s):
    # 밑단: 뒤는 바닥에 살짝 끌리고 앞쪽 가장자리는 조금 들림
    return (0.030 * (0.5 + 0.5 * math.cos(th)) - 0.004) * ss(0.6, 1.0, s)


bm = bmesh.new()
NCOL = 132
rows = []
for j, z in enumerate(ZS):
    the = th_edge(z)
    row = []
    for i in range(NCOL + 1):
        u = i / NCOL
        th = lerp(the, PI2 - the, u)
        p = skirt_point(z, th, u)
        p.z += hem_dz(th, j / NRW)
        row.append(bm.verts.new(p))
    rows.append(row)
grid_faces(bm, rows, mat=0)
slit_edges = [[row[idx].co.copy() for row, z in zip(rows, ZS) if z <= Z_APEX + 0.004] for idx in (0, -1)]
hem_line = [v.co.copy() for v in rows[-2]]
# 가운데 앞판: 요크에서는 본판과 붙고, 아래로는 좁아지다 뾰족하게 끝남
NCC = 10
G = ground()
ZK = G + 0.24
Z_TIP = G + 0.085
XK = 0.046
R_APEX = prof.base(Z_APEX, 0.0)          # 트임 시작 높이에서의 앞면 위치 — 앞판은 여기서 거의 수직으로 떨어진다
crows = []
zc_list = [z for z in ZS if z > ZK] + [lerp(ZK, Z_TIP, k / 6) for k in range(1, 7)]
for z in zc_list:
    if z >= Z_APEX:
        xc = XC
    elif z > ZK:
        xc = lerp(XC, XK, (Z_APEX - z) / (Z_APEX - ZK))
    else:
        xc = XK * ((z - Z_TIP) / (ZK - Z_TIP)) ** 0.9
    row = []
    for i in range(NCC + 1):
        v = i / NCC * 2 - 1
        x = v * xc
        if z >= Z_APEX:
            th = math.copysign(th_for_x(z, abs(x)), x) if abs(x) > 1e-6 else 0.0
            p = skirt_point(z, th % PI2)
        else:
            # 요크 아래로는 본판 앞면보다 살짝 안쪽에서 수직에 가깝게 떨어짐(가운데가 살짝 볼록한 한 장)
            tc = (Z_APEX - z) / (Z_APEX - Z_TIP)
            y = -(R_APEX + 0.022 * tc) - 0.010 * math.cos(v * math.pi / 2) * ss(Z_APEX, 0.7, z)
            p = Vector((x, y, z if z > ZK else z + 0.02 * abs(v) * (ZK - z) / (ZK - Z_TIP)))
        row.append(bm.verts.new(p))
    crows.append(row)
grid_faces(bm, crows, mat=0)
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0006)
print('SKIRT orient', orient_outward(bm))
skirt = new_object("Dress_Skirt", bm, mats=[M["main"], M["second"]])
bind_like_body(skirt, body, arm)
so = skirt.modifiers.new("Thick", 'SOLIDIFY'); so.thickness = 0.0030; so.offset = -1.0
so.material_offset = 1; so.material_offset_rim = 0
add_outline(skirt, 0.0012)
print("SKIRT verts", len(skirt.data.vertices))

# 허리밴드 + 트임 금테
bm = bmesh.new()
wb = []
for z, off in ((prof.Z_TOP + 0.011, 0.0015), (prof.Z_TOP + 0.005, 0.0030), (prof.Z_TOP - 0.008, 0.0030), (prof.Z_TOP - 0.014, 0.0012)):
    row = []
    for i in range(96):
        th = 2 * math.pi * i / 96
        r = max(prof.base(z, th), contour.r(z, th) + 0.0075) + off
        row.append(bm.verts.new(Vector((math.sin(th) * r, -math.cos(th) * r, z))))
    wb.append(row)
grid_faces(bm, wb, closed=True, mat=0, flip=True)
for edge in slit_edges:
    pts = []
    for p in edge:
        rad = Vector((p.x, p.y, 0)).normalized()
        pts.append(p + rad * 0.0012)
    tube_along(bm, pts, 0.0026, seg=6, mat=1, flat=0.55, up_hint=Vector((0, -1, 0)))
# 밑단 바로 위를 한 바퀴 도는 가는 금선(큰 면에 디테일 한 줄)
tube_along(bm, [p + Vector((p.x, p.y, 0)).normalized() * 0.0016 for p in hem_line], 0.0015, seg=4, mat=1, flat=0.7,
           up_hint=Vector((0, 0, 1)))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
trim = new_object("Dress_Trim", bm, mats=[M["main"], M["gold"]])
bind_like_body(trim, body, arm)
add_outline(trim, 0.0008)

# ================================================================ D) 마름모 장식
bm = bmesh.new()
# 허리(V넥 꼭짓점 아래)
zc = 1.166
h = tree.ray_cast(Vector((0, -1, zc)), Vector((0, 1, 0)), 2.0)
h2 = tree.ray_cast(Vector((0, -1, zc + 0.03)), Vector((0, 1, 0)), 2.0)
up = (h2[0] - h[0]).normalized()
nrm = Vector((0, -1, 0)); nrm = (nrm - up * nrm.dot(up)).normalized()
diamond(bm, h[0] + nrm * 0.0150, (1, 0, 0), up, nrm, 0.040, 0.078, thick=0.0042, rim=0.19, mat_gold=0, mat_in=1)
# 좌우 트임 시작점
for sgn in (1, -1):
    z = Z_APEX + 0.006
    th = (sgn * th_for_x(z, XC)) % PI2
    p = skirt_point(z, th)
    p2 = skirt_point(z + 0.03, th)
    up = (p2 - p).normalized()
    rad = Vector((math.sin(th), -math.cos(th), 0)); rad = (rad - up * rad.dot(up)).normalized()
    diamond(bm, p + rad * 0.004, up.cross(rad), up, rad, 0.027, 0.052, thick=0.0036, rim=0.20, mat_gold=0, mat_in=1)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
orn = new_object("Dress_Ornaments", bm, mats=[M["gold"], M["inset"]], smooth=False)
bind_like_body(orn, body, arm)
add_outline(orn, 0.0008)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_31_Dress.blend"))
print("STEP31_DONE")
