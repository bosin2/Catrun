# 거유 조형: 구(약간 타원) 볼륨을 가슴판에 smooth-union으로 합침.
#  - 위쪽(쇄골 쪽)은 넓은 블렌드 → 완만한 경사, 아래쪽은 좁은 블렌드 → 밑가슴 접힘
#  - 기준: 디자인 시트 비율 가이드(가슴 지름 ≈ 0.10H, 돌출 ≈ 0.07H)
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(__file__))
import importlib.util
spec = importlib.util.spec_from_file_location("b10", os.path.join(os.path.dirname(__file__), "base10_variants.py"))

SRC = r"C:\Users\whghk\Catrun\SourceArt\Maou\CC0_StylizedFemale\character_modular_mesh_ftype.blend"
BLEND_DIR = r"C:\Users\whghk\Catrun\SourceArt\Maou\Blender"
OUT = r"C:\Users\whghk\Catrun\Saved\MaouModel\base11"
os.makedirs(OUT, exist_ok=True)
TARGET_H = 1.73
KEEP = ["skin", "eyeballs", "eyebrow", "eyelash", "teethlower", "teethupper", "toungue"]
BODY = dict(breast=0.0, lift=0.0, hip=0.0, thigh=0.0, butt=0.018, waist=-0.008)   # 골반은 아래 hips_widen 으로
HIP_WIDEN = 0.085   # 허리 아래~허벅지 중간을 한 덩어리로 좌우 확장(힙딥 방지)   # 골반/엉덩이/허리(V2~V3 사이)
# 원본(156cm) 스케일 기준. R=가슴 반지름, fwd=현재 꼭지점보다 앞으로 나오는 양, out=바깥으로 벌림, up=높이 보정
# 물방울(티어드롭) 형태: 위 작은 구(r1, C_up) ↔ 아래 큰 구(r2, C_low)를 잇는 round cone.
# sag=원래 꼭지점보다 아래로 처지는 양, fwd=앞으로 나오는 양, up_len=위 구까지 높이, k_top/k_bot=몸과 합치는 블렌드 폭
BUSTS = {
    "T1": dict(r2=0.062, r1=0.029, fwd=0.032, sag=0.020, out=0.008, up_len=0.074, up_back=0.030, k_top=0.045, k_bot=0.024),
    "T2": dict(r2=0.066, r1=0.030, fwd=0.035, sag=0.024, out=0.009, up_len=0.076, up_back=0.031, k_top=0.047, k_bot=0.024),
    "T3": dict(r2=0.070, r1=0.031, fwd=0.038, sag=0.028, out=0.010, up_len=0.078, up_back=0.032, k_top=0.049, k_bot=0.024),
}

# base10 의 landmarks/deform 재사용 (파일 끝 실행부 없이 함수만 로드)
src = open(os.path.join(os.path.dirname(__file__), "base10_variants.py"), encoding="utf-8").read()
src = src[:src.index("for name, v in")]
g = {}
exec(compile(src, "base10_variants", "exec"), g)
landmarks, deform, smooth = g["landmarks"], g["deform"], g["smooth"]


def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def sd_round_cone(p, a, b, r1, r2):
    ba = b - a; l2 = ba.dot(ba); rr = r1 - r2; a2 = l2 - rr * rr; il2 = 1.0 / l2
    pa = p - a; y = pa.dot(ba); z = y - l2
    v = pa * l2 - ba * y; x2 = v.dot(v)
    y2 = y * y * l2; z2 = z * z * l2
    k = math.copysign(1, rr) * rr * rr * x2
    if math.copysign(1, z) * a2 * z2 > k:
        return math.sqrt(x2 + z2) * il2 - r2
    if math.copysign(1, y) * a2 * y2 < k:
        return math.sqrt(x2 + y2) * il2 - r1
    return (math.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1


def bust(P, N, L, b):
    return _bust(P, N, L, b)


def _bust(P, N, L, b):
    out = list(P)
    e = 0.0015
    for s in (1, -1):
        A = L["apex"][s]
        r2 = b["r2"]
        cx = max(abs(A.x) + b["out"], r2 * 0.95)
        Cl = Vector((s * cx, A.y - b["fwd"] + r2, A.z - b["sag"]))
        Cu = Vector((s * (cx - 0.012), Cl.y + b["up_back"], Cl.z + b["up_len"]))
        f = lambda q: sd_round_cone(q, Cu, Cl, b["r1"], r2)
        for i, p in enumerate(P):
            if p.x * s < -0.004 or p.y > Cl.y + r2:     # 반대편/등쪽 제외
                continue
            sd = f(p)
            # 아래(밑가슴)는 좁은 블렌드 → 접힘, 위는 넓게
            t = smooth(Cl.z - r2 * 0.3, Cl.z + r2 * 0.6, p.z)
            k = b["k_bot"] + (b["k_top"] - b["k_bot"]) * t
            if sd > k:
                continue
            ab = Cl - Cu
            tt = max(0.0, min(1.0, (p - Cu).dot(ab) / ab.dot(ab)))
            n = (p - (Cu + ab * tt))
            if n.length < 1e-6:
                n = N[i]
            n = (N[i] + Vector((0, -0.7, 0))).normalized()   # 법선 + 앞쪽 편향(아래를 보는 밑면도 앞으로 나오게)
            fil = -smin(0.0, sd, k)
            hit = 0.0
            if sd < 0:   # 법선 방향으로 표면 밖까지 이동(이분 탐색)
                lo, hi = 0.0, 0.0
                step = 0.01
                while f(p + n * hi) < 0 and hi < 0.4:
                    lo = hi; hi += step
                for _ in range(20):
                    mid = (lo + hi) / 2
                    if f(p + n * mid) < 0: lo = mid
                    else: hi = mid
                hit = hi
            if sd < 0:
                disp, g = max(hit, fil), n
            else:
                gx = f(p + Vector((e, 0, 0))) - f(p - Vector((e, 0, 0)))
                gy = f(p + Vector((0, e, 0))) - f(p - Vector((0, e, 0)))
                gz = f(p + Vector((0, 0, e))) - f(p - Vector((0, 0, e)))
                g = -Vector((gx, gy, gz))       # 표면 쪽(안쪽)으로? → 아니라 바깥으로 밀어야 하므로 아래에서 부호 처리
                g = -g if g.length > 0 else n
                disp = fil
            # 가슴골: 중앙선 가까이는 덜 밀어서 골(오목)이 생기게
            disp *= 0.25 + 0.75 * smooth(0.0, cx * 0.95, abs(p.x))
            if disp <= 0 or g.length < 1e-9:
                continue
            nq = out[i] + g.normalized() * disp
            if nq.x * s < 0.003:
                nq.x = s * 0.003
            out[i] = nq
    return out


def hips_widen(Q, L, a):
    cr, wz, knee = L["crotch"], L["waist"], L["knee"]
    lo = knee + (cr - knee) * 0.35      # 허벅지 중간 아래에서 0
    out = []
    for q in Q:
        up = smooth(wz, L["hipz"], q.z) if q.z > L["hipz"] else 1.0   # 허리 0 → 골반 1
        dn = smooth(lo, cr - 0.05, q.z)                               # 허벅지 중간 0 → 사타구니 1
        body_w = 1.0 - smooth(0.17, 0.21, abs(q.x))     # 팔/손(바깥쪽)은 제외
        f = 1 + a * min(up, dn) * body_w
        out.append(Vector((q.x * f, q.y, q.z)))
    return out


def scene_render(objs, prefix):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.98, 0.80, 0.74)
    sh.show_cavity = True; sh.cavity_type = 'WORLD'
    sh.background_type = 'VIEWPORT'; sh.background_color = (0.20, 0.20, 0.22)
    sc.view_settings.view_transform = 'Standard'
    cd = bpy.data.cameras.new("C"); cd.type = 'ORTHO'
    cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    mn = Vector(map(min, *pts)); mx = Vector(map(max, *pts)); c = (mn + mx) / 2
    def shot(name, cc, scale, ang, res):
        sc.render.resolution_x, sc.render.resolution_y = res
        cd.ortho_scale = scale
        r = math.radians(ang); pos = Vector((cc.x + math.sin(r) * 6, cc.y - math.cos(r) * 6, cc.z))
        cam.location = pos; cam.rotation_euler = (cc - pos).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(OUT, f"{prefix}_{name}.png"); bpy.ops.render.render(write_still=True)
    H = mx.z - mn.z
    shot("front", c, H * 1.08, 0, (860, 1100))
    shot("q34", c, H * 1.08, 35, (860, 1100))
    shot("side", c, H * 1.08, 90, (560, 1100))
    cc = Vector((0, c.y, mn.z + H * 0.70))
    shot("bust_front", cc, 0.62, 0, (700, 700))
    shot("bust_34", cc, 0.62, 35, (700, 700))
    shot("bust_side", cc, 0.62, 90, (700, 700))


for name, b in BUSTS.items():
    bpy.ops.wm.open_mainfile(filepath=SRC, load_ui=False)
    for o in list(bpy.data.objects):
        if o.name not in KEEP:
            bpy.data.objects.remove(o, do_unlink=True)
    objs = [bpy.data.objects[n] for n in KEEP if n in bpy.data.objects]
    k = TARGET_H / max((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    skin = bpy.data.objects["skin"]
    # 해상도 확보(Catmull-Clark 1단계 적용) — 큰 가슴에서 각지는 것 방지
    bpy.context.view_layer.objects.active = skin; skin.select_set(True)
    sm = skin.modifiers.new("Sub", 'SUBSURF'); sm.levels = 1
    bpy.ops.object.modifier_apply(modifier=sm.name)
    P0 = [skin.matrix_world @ vv.co for vv in skin.data.vertices]
    L = landmarks(P0)
    # 원본 작은 가슴과 밑 접힘을 먼저 평평한 흉벽으로 정리
    bm_ = bmesh.new(); bm_.from_mesh(skin.data); bm_.verts.ensure_lookup_table()
    mwi = skin.matrix_world.inverted()
    sel = [vv for vv in bm_.verts if min((skin.matrix_world @ vv.co - L["apex"][sg]).length for sg in (1, -1)) < 0.085 and not vv.is_boundary]
    for _ in range(40):
        bmesh.ops.smooth_vert(bm_, verts=sel, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm_.to_mesh(skin.data); bm_.free(); skin.data.update()
    P = [skin.matrix_world @ vv.co for vv in skin.data.vertices]
    bm_ = bmesh.new(); bm_.from_mesh(skin.data); bm_.normal_update(); bm_.verts.ensure_lookup_table()
    N = [(skin.matrix_world.to_3x3() @ vv.normal).normalized() for vv in bm_.verts]
    nbrs = [[e.other_vert(vv).index for e in vv.link_edges] for vv in bm_.verts]
    bm_.free()
    Q = bust(P, N, L, b)
    D = [q - p for p, q in zip(P, Q)]
    for _ in range(8):
        D = [((D[i] * 2 + sum((D[j] for j in nbrs[i]), Vector())) / (2 + len(nbrs[i]))) if D[i].length > 1e-6 or any(D[j].length > 1e-6 for j in nbrs[i]) else D[i] for i in range(len(D))]
    Q = [p + d for p, d in zip(P, D)]
    # 가슴골 중앙 띠 다듬기(가는 능선/줄 제거)
    zA = L["apex"][1].z
    strip = [i for i, q in enumerate(Q) if abs(q.x) < 0.022 and zA - 0.10 < q.z < zA + 0.07 and q.y < L["apex"][1].y + 0.08]
    for _ in range(10):
        Qn = list(Q)
        for i in strip:
            nb = nbrs[i]
            Qn[i] = (Q[i] + sum((Q[j] for j in nb), Vector())) / (1 + len(nb))
        Q = Qn
    Q = deform(Q, L, BODY, N, nbrs)
    Q = hips_widen(Q, L, HIP_WIDEN)
    inv = skin.matrix_world.inverted()
    for vv, q in zip(skin.data.vertices, Q):
        vv.co = inv @ q
    skin.data.update()
    for o in objs:
        o.data.transform(Matrix.Scale(k, 4)); o.data.update()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, f"Maou_11_Bust_{name}.blend"))
    scene_render(objs, name)
print("BASE11_DONE")
