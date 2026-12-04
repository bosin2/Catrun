# CC0 애니 베이스(skin) → 173cm + 체형 후보(가슴·골반·엉덩이·허리). 원본 토폴로지/형태를 유지하는 부드러운 변형만 사용.
# 사용: blender --background --disable-autoexec --python base10_variants.py
import bpy, bmesh, math, os, sys
from mathutils import Vector

SRC = r"C:\Users\whghk\Catrun\SourceArt\Maou\CC0_StylizedFemale\character_modular_mesh_ftype.blend"
BLEND_DIR = r"C:\Users\whghk\Catrun\SourceArt\Maou\Blender"
OUT = r"C:\Users\whghk\Catrun\Saved\MaouModel\base10"
os.makedirs(OUT, exist_ok=True)
TARGET_H = 1.73

# 값 단위: m (원본 156cm 스케일 기준 변위)
VARIANTS = {
    "V1": dict(breast=0.035, lift=0.014, hip=0.028, thigh=0.014, butt=0.028, waist=-0.010),
    "V2": dict(breast=0.050, lift=0.020, hip=0.038, thigh=0.019, butt=0.038, waist=-0.012),
    "V3": dict(breast=0.065, lift=0.026, hip=0.048, thigh=0.024, butt=0.048, waist=-0.014),
}
KEEP = ["skin", "eyeballs", "eyebrow", "eyelash", "teethlower", "teethupper", "toungue"]


def smooth(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def gauss(x, c, s):
    return math.exp(-((x - c) / s) ** 2)


def landmarks(P):
    H = max(p.z for p in P)
    crotch = min(p.z for p in P if abs(p.x) < 0.006 and 0.3 * H < p.z < 0.7 * H)
    # 가슴 꼭지점(좌우): 가슴 높이대에서 가장 앞(-Y)
    apex = {}
    for s in (1, -1):
        cand = [p for p in P if 0.62 * H < p.z < 0.80 * H and 0.02 < p.x * s < 0.14]
        apex[s] = min(cand, key=lambda p: p.y)
    # 허리: 사타구니~가슴 사이 가장 좁은 높이
    best = None
    for i in range(40):
        z = crotch + (apex[1].z - crotch) * (0.25 + 0.6 * i / 39)
        w = max((abs(p.x) for p in P if abs(p.z - z) < 0.006 and abs(p.y) < 0.2 and abs(p.x) < 0.25), default=1)
        if best is None or w < best[1]:
            best = (z, w)
    waist = best[0]
    # 골반 최대폭 높이
    best = None
    for i in range(30):
        z = crotch + (waist - crotch) * i / 29
        w = max((abs(p.x) for p in P if abs(p.z - z) < 0.006 and abs(p.x) < 0.3), default=0)
        if best is None or w > best[1]:
            best = (z, w)
    hipz = best[0]
    knee = crotch * 0.52
    return dict(H=H, crotch=crotch, apex=apex, waist=waist, hipz=hipz, knee=knee)


def deform(P, L, v, N, nbrs):
    """법선 방향 부드러운 변위(스컬프트 Inflate 방식) + 변위장 라플라시안 평활."""
    cr = L["crotch"]; hipz = L["hipz"]; wz = L["waist"]
    R = 0.075
    D = []
    for p, n in zip(P, N):
        d = Vector()
        # 가슴
        for s_ in (1, -1):
            A = L["apex"][s_]
            m = 1.0 - smooth(0.0, R, (p - A).length * 0.85 + abs(p.z - A.z) * 0.15)
            if m > 0:
                front = smooth(-0.1, 0.6, -n.y)
                d += n * (v["breast"] * m * front) + Vector((0, -0.3 * v["breast"] * m * front, v["lift"] * m * m))
        # 골반/허벅지 옆
        side = abs(n.x) ** 1.2
        d += n * (v["hip"] * gauss(p.z, hipz - 0.02, 0.075) * side)
        # 허벅지 전체 볼륨(사타구니 아래 ~ 무릎 위)
        d += n * (v["thigh"] * gauss(p.z, cr - 0.10, 0.11) * smooth(cr + 0.06, cr - 0.02, p.z) ** 0.0 * (1.0 if p.z < cr + 0.04 else 0.0))
        # 엉덩이
        back = smooth(0.0, 0.7, n.y)
        cheek = max(gauss(p.x, 0.065, 0.06), gauss(p.x, -0.065, 0.06))
        d += n * (v["butt"] * back * cheek * gauss(p.z, cr + 0.04, 0.065))
        # 허리
        d += n * (v["waist"] * gauss(p.z, wz, 0.045) * (0.4 + 0.6 * abs(n.x)))
        D.append(d)
    for _ in range(14):  # 변위장 평활 → 혹/이음새 제거
        D = [(D[i] * 2 + sum((D[j] for j in nbrs[i]), Vector())) / (2 + len(nbrs[i])) if nbrs[i] else D[i] for i in range(len(D))]
    return [p + d for p, d in zip(P, D)]


def setup_scene():
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.98, 0.80, 0.74)
    sh.show_cavity = True; sh.cavity_type = 'WORLD'
    sh.background_type = 'VIEWPORT'; sh.background_color = (0.20, 0.20, 0.22)
    sc.view_settings.view_transform = 'Standard'
    cd = bpy.data.cameras.new("C"); cd.type = 'ORTHO'
    cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
    return sc, cam


def render(sc, cam, objs, prefix):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    mn = Vector(map(min, *pts)); mx = Vector(map(max, *pts)); c = (mn + mx) / 2
    sc.render.resolution_x, sc.render.resolution_y = 560, 1100
    cam.data.ortho_scale = (mx.z - mn.z) * 1.08
    for n, a in (("front", 0), ("q34", 35), ("side", 90), ("back", 180)):
        r = math.radians(a); pos = Vector((c.x + math.sin(r) * 6, c.y - math.cos(r) * 6, c.z))
        cam.location = pos; cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(OUT, f"{prefix}_{n}.png"); bpy.ops.render.render(write_still=True)
    # 상체 근접
    sc.render.resolution_x, sc.render.resolution_y = 800, 800
    cam.data.ortho_scale = 0.75
    for n, a in (("torso34", 30),):
        cc = Vector((0, c.y, mn.z + (mx.z - mn.z) * 0.62))
        r = math.radians(a); pos = Vector((math.sin(r) * 6, cc.y - math.cos(r) * 6, cc.z))
        cam.location = pos; cam.rotation_euler = (cc - pos).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(OUT, f"{prefix}_{n}.png"); bpy.ops.render.render(write_still=True)


for name, v in [("V0", None)] + list(VARIANTS.items()):
    bpy.ops.wm.open_mainfile(filepath=SRC, load_ui=False)
    for o in list(bpy.data.objects):
        if o.name not in KEEP:
            bpy.data.objects.remove(o, do_unlink=True)
    objs = [bpy.data.objects[n] for n in KEEP if n in bpy.data.objects]
    k = TARGET_H / max((o.matrix_world @ Vector(c)).z for o in objs for c in o.bound_box)
    skin = bpy.data.objects["skin"]
    if v is not None:
        P = [skin.matrix_world @ vv.co for vv in skin.data.vertices]
        bm_ = bmesh.new(); bm_.from_mesh(skin.data); bm_.normal_update(); bm_.verts.ensure_lookup_table()
        N = [(skin.matrix_world.to_3x3() @ vv.normal).normalized() for vv in bm_.verts]
        nbrs = [[e.other_vert(vv).index for e in vv.link_edges] for vv in bm_.verts]
        bm_.free()
        L = landmarks(P)
        if name == "V1":
            print("LANDMARKS", {kk: (round(vv, 3) if isinstance(vv, float) else None) for kk, vv in L.items()})
        Q = deform(P, L, v, N, nbrs)
        inv = skin.matrix_world.inverted()
        for vv, q in zip(skin.data.vertices, Q):
            vv.co = inv @ q
        skin.data.update()
    for o in objs:
        o.data.transform(__import__("mathutils").Matrix.Scale(k, 4))
        o.data.update()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, f"Maou_10_Base_{name}.blend"))
    sc, cam = setup_scene()
    render(sc, cam, objs, name)
print("BASE10_DONE")
