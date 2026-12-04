# Step 32: 소매(PDF 06) · 가터(PDF 07) · 구두(PDF 08)
#  - 소매: 윗팔 밴드 + 겉 자락(보조색, 뒤가 긴 비대칭) + 안쪽 풍선 소매 + 금줄 커프스
#  - 가터: 허벅지 고리 + 앞쪽 연결끈 + 금색 버클
#  - 구두: 발 메시에서 잘라낸 펌프스 + 굽 + 발목 끈
# 사용: blender --background --python step32_acc.py
import bpy, bmesh, sys, os, math, random
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_31_Dress.blend"))
arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]
M = get_mats()
G = ground()
treeA, bmA = body_bvh(body, exclude_arms=False)
random.seed(21)

# ================================================================ 소매
AX_Y, AX_Z = 0.026, 1.401
X_BAND0, X_BAND1 = 0.158, 0.190
X_CUFF0, X_CUFF1 = 0.470, 0.512
NPH = 44


def arm_r(x, phi):
    d = Vector((0, math.cos(phi), math.sin(phi)))
    r = ray_r(treeA, (x, AX_Y, AX_Z), d, far=0.20)
    return min(0.055, r) if r else 0.03


def arm_r_s(x, phi):
    return max(arm_r(x, phi), (arm_r(x, phi - 0.2) + arm_r(x, phi + 0.2)) / 2)


def r_inner(u):
    """안쪽 소매 반지름(0=밴드 아래, 1=커프스). 팔을 따라 서서히 넓어지다 손목 위에서 부드럽게 모이는 비숍 소매.
    (예전의 공처럼 부푼 풍선 형태는 둔해 보여 줄임)"""
    if u < 0.74:
        return lerp(0.041, 0.060, ss(0.0, 0.74, u) ** 1.5)
    k = (u - 0.74) / 0.26
    return 0.030 + (0.060 - 0.030) * math.sqrt(max(0.0, 1 - k * k))


def build_sleeve(side):
    S = "L" if side > 0 else "R"
    bm = bmesh.new()
    flip = side < 0
    P = lambda x, phi, r: Vector((side * x, AX_Y + math.cos(phi) * r, AX_Z + math.sin(phi) * r))
    phis = [2 * math.pi * k / NPH for k in range(NPH)]
    ph = [random.uniform(0, 2 * math.pi) for _ in range(3)]
    # 1) 밴드
    rows = []
    for x, off in ((X_BAND0, 0.0034), (X_BAND0 + 0.004, 0.0056), (0.174, 0.0062), (X_BAND1 - 0.004, 0.0056), (X_BAND1, 0.0030)):
        rows.append([bm.verts.new(P(x, p, arm_r_s(x, p) + off)) for p in phis])
    grid_faces(bm, rows, closed=True, mat=0, flip=flip)
    # 2) 안쪽 풍선 소매
    NX = 22
    rows = []
    for i in range(NX + 1):
        u = i / NX
        x = lerp(X_BAND1 - 0.003, X_CUFF0 + 0.003, u)
        row = []
        for p in phis:
            pleat = 1 + 0.050 * math.sin(11 * p + ph[0]) * ss(0.30, 0.85, u) * (1 - 0.5 * ss(0.9, 1.0, u))
            r = max(arm_r_s(x, p) + 0.0035, r_inner(u) * pleat)
            row.append(bm.verts.new(P(x, p, r)))
        rows.append(row)
    grid_faces(bm, rows, closed=True, mat=0, flip=flip)
    # 3) 커프스 + 금줄
    rows = []
    for x, off in ((X_CUFF0, 0.003), (X_CUFF0 + 0.004, 0.0062), (0.491, 0.0066), (X_CUFF1 - 0.004, 0.0062), (X_CUFF1, 0.003)):
        rows.append([bm.verts.new(P(x, p, arm_r_s(x, p) + off)) for p in phis])
    grid_faces(bm, rows, closed=True, mat=0, flip=flip)
    with Part(bm):
        tube_along(bm, [P(0.491, p, arm_r_s(0.491, p) + 0.0072) for p in phis], 0.0024, seg=6, mat=2, closed=True,
                   up_hint=Vector((side, 0, 0)), flat=0.55)
    # 3.5) 커프스 두 번째 금줄(가는 것)
    with Part(bm):
        tube_along(bm, [P(X_CUFF0 + 0.008, p, arm_r_s(X_CUFF0 + 0.008, p) + 0.0070) for p in phis], 0.0015, seg=5, mat=2, closed=True,
                   up_hint=Vector((side, 0, 0)), flat=0.6)
    # 4) 겉 자락: 밴드 아래의 짧은 2단 프릴(뒤쪽이 조금 긴 비대칭, 물결 밑단)
    NV = 8
    LEN = X_CUFF0 - X_BAND1
    for tier, (lf, lb, extra) in enumerate(((0.30, 0.48, 0.0), (0.16, 0.27, 0.007))):
        rows = []
        for j in range(NV + 1):
            v = j / NV
            row = []
            for p in phis:
                back = (0.5 + 0.5 * math.cos(p)) ** 1.4
                wave = math.sin(5 * p + ph[1] + tier * 1.7)
                xh = X_BAND1 + LEN * lerp(lf, lb, back) + 0.005 * wave
                x = lerp(X_BAND1 - 0.006, xh, v)
                u = max(0.0, min(1.0, (x - X_BAND1) / LEN))
                ruffle = (0.5 + 0.5 * wave) * 0.011
                r = max(0.047, r_inner(u) * 1.03 + 0.006) + extra + (0.014 + ruffle) * v ** 1.5
                row.append(bm.verts.new(P(x, p, r)))
            rows.append(row)
        grid_faces(bm, rows, closed=True, mat=1, flip=flip)
    ob = new_object(f"Sleeve_{S}", bm, mats=[M["main"], M["second"], M["gold"]])

    ELBOW = 0.309

    def wfn(p):
        x = abs(p.x)
        t = ss(ELBOW - 0.045, ELBOW + 0.045, x)
        w = {f"J_Bip_{S}_UpperArm": 1 - t, f"J_Bip_{S}_LowerArm": t}
        return w
    # 밴드 부근(어깨 쪽)은 피부와 같이 움직이도록 몸 가중치를, 그 아래는 팔 본에 고정
    bind_like_body(ob, body, arm)
    for v in ob.data.vertices:
        if abs(v.co.x) >= 0.205:
            for g in ob.vertex_groups:
                try:
                    g.remove([v.index])
                except RuntimeError:
                    pass
            for b, w in wfn(v.co).items():
                if w > 0:
                    (ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)).add([v.index], w, 'REPLACE')
    so = ob.modifiers.new("Thick", 'SOLIDIFY'); so.thickness = 0.002; so.offset = -1.0
    add_outline(ob, 0.0012)
    return ob


for s_ in (1, -1):
    o = build_sleeve(s_)
print("SLEEVE verts", len(o.data.vertices))

# ================================================================ 가터
def leg_tree(side):
    bm = bmesh.new()
    bm.from_mesh(body.data)
    kill = [f for f in bm.faces if any(v.co.x * side < 0.001 or v.co.z > 1.06 for v in f.verts)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.faces.ensure_lookup_table()
    return BVHTree.FromBMesh(bm), bm


def build_garter(side):
    S = "L" if side > 0 else "R"
    lt, _keep = leg_tree(side)
    up = arm.data.bones[f"J_Bip_{S}_UpperLeg"].head_local
    lo = arm.data.bones[f"J_Bip_{S}_LowerLeg"].head_local

    def cen(z):
        t = (up.z - z) / (up.z - lo.z)
        c = up.lerp(lo, max(0.0, t))
        # 표면 중점으로 보정
        xs = [ray_r(lt, (c.x, c.y, z), d, 0.12) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
        if all(xs):
            return Vector((c.x + (xs[0] - xs[1]) / 2, c.y + (xs[2] - xs[3]) / 2, z))
        return Vector((c.x, c.y, z))

    def lr(z, th, c=None):
        c = c or cen(z)
        d = Vector((math.sin(th), -math.cos(th), 0))
        r = ray_r(lt, c, d, 0.14)
        return c, d, (r if r else 0.06)

    bm = bmesh.new()
    Z0 = 0.800
    NA = 48
    # 허벅지 고리
    rows = []
    for dz, off in ((-0.014, 0.0012), (-0.010, 0.0034), (0.0, 0.0038), (0.010, 0.0034), (0.014, 0.0012)):
        z = Z0 + dz
        c = cen(z)
        row = []
        for i in range(NA):
            th = 2 * math.pi * i / NA
            _, d, r = lr(z, th, c)
            row.append(bm.verts.new(c + d * (r + off)))
        rows.append(row)
    with Part(bm, center=lambda p: cen(p.z)):
        grid_faces(bm, rows, closed=True, mat=0)
    # 버클(앞-바깥쪽 — 앞 트임 사이로 보이는 위치)
    thb = side * math.radians(20)
    c, d, r = lr(Z0, thb)
    tang = Vector((math.cos(thb), math.sin(thb), 0))
    with Part(bm):
        rect_loop(bm, c + d * (r + 0.0052), tang, (0, 0, 1), 0.020, 0.034, bar=0.0021, mat=1)
    with Part(bm):
        tube_along(bm, [c + d * (r + 0.0052) + Vector((0, 0, k)) for k in (-0.014, 0.0, 0.014)], 0.0014, seg=4, mat=1)
    # 연결끈: 고리에서 엉덩이까지(치마 속으로 들어감)
    pts = []
    z = Z0 + 0.012
    while z < 1.035:
        c, d, r = lr(z, thb)
        pts.append(c + d * (r + 0.0028))
        z += 0.012
    with Part(bm):
        tube_along(bm, pts, 0.0068, seg=8, mat=0, up_hint=d, flat=0.24)
    c, d, r = lr(0.905, thb)
    with Part(bm):
        rect_loop(bm, c + d * (r + 0.0050), tang, (0, 0, 1), 0.019, 0.011, bar=0.0018, mat=1)
    ob = new_object(f"Garter_{S}", bm, mats=[M["leather"], M["gold"]])
    bind_like_body(ob, body, arm)
    add_outline(ob, 0.0009)
    return ob


for s_ in (1, -1):
    build_garter(s_)

# ================================================================ 구두
def build_shoe(side):
    S = "L" if side > 0 else "R"
    foot = [v.co.copy() for v in body.data.vertices if v.co.x * side > 0 and v.co.z < 0.125]
    xc = sum(p.x for p in foot) / len(foot)
    low = [p for p in foot if p.z < G + 0.10]
    toe_y = min(p.y for p in low)
    heel_y = max(p.y for p in foot if p.z < 0.09)
    L = heel_y - toe_y
    fore = [p for p in foot if p.y < toe_y + 0.4 * L]
    hw = (max(p.x for p in fore) - min(p.x for p in fore)) / 2
    xc_f = (max(p.x for p in fore) + min(p.x for p in fore)) / 2
    NB = 14
    zmin = [min([p.z for p in foot if abs((p.y - toe_y) / L - (k + 0.5) / NB) < 0.8 / NB] or [G]) for k in range(NB)]

    def z_sole(y):
        f = max(0.0, min(NB - 1.001, (y - toe_y) / L * NB - 0.5))
        i = int(f)
        return lerp(zmin[i], zmin[i + 1], f - i)
    print(f"SHOE {S} xc {xc:.3f} toe_y {toe_y:.3f} heel_y {heel_y:.3f} L {L:.3f} hw {hw:.3f} heel_sole {z_sole(heel_y - 0.02):.3f} G {G:.3f}")

    def field(co, w):
        u = (co.y - toe_y) / L
        dx = abs(co.x - xc_f) / hw
        f_vamp = (0.29 + 0.22 * dx * dx) - u
        h = lerp(0.022, 0.050, ss(0.50, 0.97, u))
        f_side = (z_sole(co.y) + h - co.z) / L
        return max(f_vamp, f_side) * L

    def center(co, w):
        return Vector((xc, co.y, z_sole(co.y) + 0.022))

    def post(bm):
        # 앞코를 뾰족하게: 발끝 쪽을 앞으로 늘이고 폭을 줄임
        u0 = 0.30
        for v in bm.verts:
            u = (v.co.y - toe_y) / L
            if u < u0:
                k = (u0 - u) / u0
                v.co.y -= L * 0.13 * k ** 1.25
                v.co.x = xc_f + (v.co.x - xc_f) * (1 - 0.66 * k ** 1.5)
                v.co.z = lerp(v.co.z, min(v.co.z, G + 0.030 + 0.010 * (1 - k)), 0.6 * k)

    shoe = garment_from_body(body, arm, f"Shoe_{S}", field, 0.0030, [M["leather"]],
                             keep_face=lambda f: f.material_index == 0 and all(v.co.x * side > 0 and v.co.z < 0.125 for v in f.verts),
                             center_fn=center, sub=1, solid=0.0016, outline=0.0010, post=post)
    # 구두 속에 완전히 들어간 발 면은 지움(뾰족한 앞코 밖으로 발가락이 비치지 않게)
    bmf = bmesh.new()
    bmf.from_mesh(body.data)
    hidden = [f for f in bmf.faces if f.material_index == 0 and
              all(v.co.x * side > 0 and v.co.z < 0.125 and field(v.co, None) > 0.004 for v in f.verts)]
    bmesh.ops.delete(bmf, geom=hidden, context='FACES')
    bmesh.ops.delete(bmf, geom=[v for v in bmf.verts if not v.link_faces], context='VERTS')
    bmf.to_mesh(body.data)
    bmf.free()
    body.data.update()
    print(f"SHOE {S} hidden foot faces removed", len(hidden))
    # 굽 + 발목 끈
    bm = bmesh.new()
    yh = heel_y - 0.026
    top = Vector((xc, yh, z_sole(yh) + 0.012))
    bot = Vector((xc, heel_y - 0.020, G))
    rows = []
    NH, NC = 9, 16
    for j in range(NH + 1):
        v = j / NH
        c = top.lerp(bot, v)
        c.y -= 0.007 * math.sin(math.pi * v)              # 살짝 안으로 휜 굽
        rx = lerp(0.0215, 0.0098, v ** 0.55)
        ry = lerp(0.0250, 0.0105, v ** 0.55)
        rows.append([bm.verts.new(c + Vector((math.cos(a) * rx, math.sin(a) * ry * (1.0 if math.sin(a) > 0 else 0.8), 0)))
                     for a in (2 * math.pi * k / NC for k in range(NC))])
    with Part(bm):
        grid_faces(bm, rows, closed=True, mat=0)
        bm.faces.new(rows[-1])
        bm.faces.new(rows[0])
    # 발목 끈
    lt, _keep = leg_tree(side)
    ZS_ = 0.128
    c0 = Vector((side * 0.075, 0.036, ZS_))
    xs = [ray_r(lt, c0, d, 0.09) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
    if all(xs):
        c0 = Vector((c0.x + (xs[0] - xs[1]) / 2, c0.y + (xs[2] - xs[3]) / 2, ZS_))
    NA = 36
    rows = []
    for dz, off in ((-0.0075, 0.0010), (-0.0050, 0.0030), (0.0, 0.0034), (0.0050, 0.0030), (0.0075, 0.0010)):
        row = []
        for i in range(NA):
            th = 2 * math.pi * i / NA
            d = Vector((math.sin(th), -math.cos(th), 0))
            cz = Vector((c0.x, c0.y, ZS_ + dz))
            r = ray_r(lt, cz, d, 0.09) or 0.03
            row.append(bm.verts.new(cz + d * (r + off)))
        rows.append(row)
    with Part(bm, center=c0):
        grid_faces(bm, rows, closed=True, mat=0)
    # 버클(바깥쪽)
    thb = side * math.radians(75)
    d = Vector((math.sin(thb), -math.cos(thb), 0))
    r = ray_r(lt, c0, d, 0.09) or 0.03
    with Part(bm):
        rect_loop(bm, c0 + d * (r + 0.0046), Vector((math.cos(thb), math.sin(thb), 0)), (0, 0, 1), 0.014, 0.019, bar=0.0016, mat=1)
    # 뒤꿈치 탭(구두 뒤축 → 발목 끈)
    pts = []
    z = z_sole(heel_y - 0.01) + 0.040
    while z < ZS_ + 0.004:
        h = lt.ray_cast(Vector((c0.x, 0.5, z)), Vector((0, -1, 0)), 1.0)
        if h[0] is not None:
            pts.append(h[0] + Vector((0, 0.0032, 0)))
        z += 0.008
    if len(pts) >= 2:
        with Part(bm):
            tube_along(bm, pts, 0.0075, seg=8, mat=0, up_hint=Vector((0, 1, 0)), flat=0.24)
    ob = new_object(f"ShoeParts_{S}", bm, mats=[M["leather"], M["gold"]])
    bind_like_body(ob, body, arm)
    add_outline(ob, 0.0009)
    return shoe


for s_ in (1, -1):
    build_shoe(s_)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32_Full.blend"))
print("STEP32_DONE")
