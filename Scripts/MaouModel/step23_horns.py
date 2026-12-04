# Step 23: 확정 몸(Maou_22_Bust_Y3)에 나선 양뿔 추가 — 별도 오브젝트, 머리 뼈(J_Bip_C_Head)에 100% 가중치
# 형태: 둥근 삼각 단면 + 굵기 비례 간격의 가로 마디(홈). 재질: 셀 3단 + 뿌리→끝 그라데이션 + 홈 어둡게 + 광택 줄 + 림라이트
# 사용: blender --background --python step23_horns.py -- [tag] [base_up] [base_side] [R0] [turns] [thick0]
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, BLEND_DIR
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TAG = a[0] if a else "A"
# 뿔 색 프리셋(환경변수 HORN_PAL): grad 3단(뿌리/중간/끝), shade(그늘 2단 배율), hl(광택), rim(림라이트)
PALS = {
    "E": dict(grad=((0.016, 0.010, 0.022), (0.045, 0.030, 0.052), (0.13, 0.10, 0.13)), shade=((0.40, 0.36, 0.46), (0.68, 0.64, 0.72)), hl=(0.10, 0.08, 0.12), rim=(0.12, 0.06, 0.16)),
    # 흑자주: 붉은 기 있는 자두색, 끝은 연자주
    "Plum": dict(grad=((0.018, 0.004, 0.016), (0.075, 0.020, 0.060), (0.26, 0.10, 0.20)), shade=((0.38, 0.22, 0.42), (0.68, 0.52, 0.70)), hl=(0.30, 0.14, 0.26), rim=(0.30, 0.06, 0.24)),
    # 흑요석: 거의 검정 + 차가운 보라 광택
    "Obsidian": dict(grad=((0.006, 0.004, 0.012), (0.018, 0.012, 0.034), (0.06, 0.045, 0.11)), shade=((0.45, 0.40, 0.60), (0.72, 0.68, 0.85)), hl=(0.30, 0.22, 0.55), rim=(0.20, 0.10, 0.45)),
    # 시트 톤: 짙은 보라 + 마디 끝이 따뜻한 모브
    "Sheet": dict(grad=((0.020, 0.010, 0.026), (0.070, 0.040, 0.080), (0.30, 0.20, 0.24)), shade=((0.36, 0.28, 0.44), (0.66, 0.58, 0.72)), hl=(0.22, 0.15, 0.22), rim=(0.18, 0.08, 0.22)),
}
# 각질(케라틴) 무광: 광택 줄 없음, 림 아주 약하게, 끝은 따뜻한 뼈빛 모브
PALS["Keratin"] = dict(grad=((0.020, 0.012, 0.022), (0.058, 0.038, 0.056), (0.22, 0.16, 0.15)), shade=((0.45, 0.40, 0.48), (0.72, 0.68, 0.74)), hl=(0.0, 0.0, 0.0), rim=(0.045, 0.028, 0.055))
# 시트 톤 무광: 끝 밝아짐 없이 균일한 짙은 보라(뿌리 쪽만 아주 약간 더 어둡게)
PALS["SheetMatte"] = dict(grad=((0.030, 0.016, 0.040), (0.042, 0.024, 0.056), (0.046, 0.027, 0.060)), shade=((0.45, 0.38, 0.52), (0.72, 0.66, 0.78)), hl=(0.0, 0.0, 0.0), rim=(0.05, 0.025, 0.07))
# 푸른빛 도는 진한 검정(2026-12-01 사용자 지시)
PALS["BlueBlack"] = dict(grad=((0.010, 0.012, 0.020), (0.015, 0.018, 0.029), (0.017, 0.020, 0.032)), shade=((0.45, 0.47, 0.58), (0.72, 0.74, 0.82)), hl=(0.0, 0.0, 0.0), rim=(0.030, 0.040, 0.075))
PAL = PALS[os.environ.get("HORN_PAL", "E")]
H = dict(base_up=float(a[1]) if len(a) > 1 else 0.15, base_side=float(a[2]) if len(a) > 2 else 1.05,
         R0=float(a[3]) if len(a) > 3 else 0.070, turns=float(a[4]) if len(a) > 4 else 1.35,
         thick0=float(a[5]) if len(a) > 5 else 0.034, R1=0.016, thick1=0.004, base_fwd=-0.10,
         out_drift=float(os.environ.get("HORN_DRIFT", 0.035)), tilt_deg=float(os.environ.get("HORN_TILT", 10)),
         yaw_deg=float(os.environ.get("HORN_YAW", 0)))
RIDGE_DEPTH = float(os.environ.get("HORN_RD", 0.085)); RIDGE_PERIOD = float(os.environ.get("HORN_RP", 0.42))
OUT = os.path.join(ROOT, r"Saved\MaouModel\step23"); os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_22_Bust_Y3.blend"))
arm = bpy.data.objects["Armature"]; face = bpy.data.objects["Face"]
aw = arm.matrix_world

# 머리 크기: Face 메시(두피 포함) 실제 정점 bbox
P = [face.matrix_world @ v.co for v in face.data.vertices]
mn = Vector((min(p.x for p in P), min(p.y for p in P), min(p.z for p in P)))
mx = Vector((max(p.x for p in P), max(p.y for p in P), max(p.z for p in P)))
HC = (mn + mx) / 2; HR = (mx.z - mn.z) / 2; HW = (mx.x - mn.x) / 2
print("HEAD", HC, "HR", HR, "HW", HW)


def ss(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0))); return t * t * (3 - 2 * t)


def horn_mesh(name, pts, radii, seg=28):
    """정점 속성 horn_t(뿌리0→끝1), horn_groove(홈 깊이)를 기록."""
    n = len(pts)
    L = [0.0]
    for i in range(1, n):
        L.append(L[-1] + (pts[i] - pts[i - 1]).length)
    U = [0.0]  # 마디 위상: 굵을수록 간격 넓게
    for i in range(1, n):
        U.append(U[-1] + (L[i] - L[i - 1]) / (RIDGE_PERIOD * max(radii[i], 0.006)))
    bm = bmesh.new(); prev = None; rings = []; attr = []
    for i, p in enumerate(pts):
        tg = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = prev if prev is not None else Vector((1, 0, 0))
        nn = (ref - tg * ref.dot(tg)).normalized(); prev = nn; bb = tg.cross(nn)
        tt = L[i] / L[-1]
        f = U[i] % 1.0
        jit = 0.8 + 0.4 * math.sin(U[i] * 2.7) * math.sin(U[i] * 0.9)
        g = jit * math.exp(-((f - 0.5) / 0.11) ** 2) * (1 - 0.75 * tt) * ss(0.0, 0.03, tt)
        ring = []
        for k in range(seg):
            an = 2 * math.pi * k / seg
            sec = 1 + 0.10 * math.cos(3 * an) + 0.06 * math.cos(an)   # 둥근 삼각 단면
            rr = radii[i] * sec * (1 - RIDGE_DEPTH * g)
            ring.append(bm.verts.new(p + (nn * math.cos(an) * 0.92 + bb * math.sin(an) * 1.08) * rr))
            attr.append((tt, g))
        rings.append(ring)
    for i in range(n - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    bm.faces.new(list(reversed(rings[0])))
    tip = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * radii[-1] * 1.5)
    attr.append((1.0, 0.0))
    for k in range(seg):
        bm.faces.new((rings[-1][k], rings[-1][(k + 1) % seg], tip))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for nm, idx in (("horn_t", 0), ("horn_groove", 1)):
        at = me.attributes.new(nm, 'FLOAT', 'POINT')
        at.data.foreach_set("value", [x[idx] for x in attr])
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    return ob


def horn_material():
    m = bpy.data.materials.new("M_Maou_Horn"); nt = m.node_tree; nt.nodes.clear(); N_ = nt.nodes; Ln = nt.links.new
    out = N_.new("ShaderNodeOutputMaterial")
    at_t = N_.new("ShaderNodeAttribute"); at_t.attribute_name = "horn_t"
    at_g = N_.new("ShaderNodeAttribute"); at_g.attribute_name = "horn_groove"

    def ramp(fac_socket, stops, constant=False):
        r = N_.new("ShaderNodeValToRGB"); cr = r.color_ramp
        if constant:
            cr.interpolation = 'CONSTANT'
        cr.elements[0].position, cr.elements[0].color = stops[0]
        cr.elements[1].position, cr.elements[1].color = stops[-1]
        for pos, col in stops[1:-1]:
            e = cr.elements.new(pos); e.color = col
        Ln(fac_socket, r.inputs["Fac"]); return r.outputs["Color"]

    def vmath(op, x, y=None, scale=None):
        v = N_.new("ShaderNodeVectorMath"); v.operation = op
        Ln(x, v.inputs[0])
        if y is not None:
            Ln(y, v.inputs[1])
        if scale is not None:
            Ln(scale, v.inputs["Scale"])
        return v.outputs[0]

    def to_bw(shader_out):
        s2 = N_.new("ShaderNodeShaderToRGB"); Ln(shader_out, s2.inputs[0])
        bw = N_.new("ShaderNodeRGBToBW"); Ln(s2.outputs[0], bw.inputs[0]); return bw.outputs[0]

    # 뿌리(검보라) → 중간 → 끝(바랜 회보라)
    grad = ramp(at_t.outputs["Fac"], [(0.0, (*PAL["grad"][0], 1)), (0.6, (*PAL["grad"][1], 1)), (1.0, (*PAL["grad"][2], 1))])
    gm = N_.new("ShaderNodeMapRange"); gm.inputs["To Min"].default_value = 1.0; gm.inputs["To Max"].default_value = 0.35
    Ln(at_g.outputs["Fac"], gm.inputs["Value"])
    base = vmath('SCALE', grad, scale=gm.outputs["Result"])
    # 각질 얼룩: 잔 노이즈로 색을 살짝 흔들어 플라스틱/금속 느낌 제거
    tc = N_.new("ShaderNodeTexCoord")
    nz = N_.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 55.0; nz.inputs["Detail"].default_value = 8.0
    Ln(tc.outputs["Object"], nz.inputs["Vector"])
    nm = N_.new("ShaderNodeMapRange"); nm.inputs["From Min"].default_value = 0.3; nm.inputs["From Max"].default_value = 0.7
    nm.inputs["To Min"].default_value = 0.78; nm.inputs["To Max"].default_value = 1.18
    Ln(nz.outputs["Fac"], nm.inputs["Value"])
    base = vmath('SCALE', base, scale=nm.outputs["Result"])
    # 셀 3단 음영
    dif = N_.new("ShaderNodeBsdfDiffuse")
    cel = ramp(to_bw(dif.outputs[0]), [(0.0, (*PAL["shade"][0], 1)), (0.22, (*PAL["shade"][1], 1)), (0.62, (1, 1, 1, 1))], constant=True)
    lit = vmath('MULTIPLY', base, cel)
    # 광택 줄 — 홈에서는 끔
    gl = N_.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.28
    hl = ramp(to_bw(gl.outputs[0]), [(0.0, (0, 0, 0, 1)), (0.55, (*PAL["hl"], 1))], constant=True)
    nog = N_.new("ShaderNodeMath"); nog.operation = 'SUBTRACT'; nog.inputs[0].default_value = 1.0
    Ln(at_g.outputs["Fac"], nog.inputs[1])
    lit = vmath('ADD', lit, vmath('SCALE', hl, scale=nog.outputs[0]))
    # 림라이트
    lw = N_.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    rim = ramp(lw.outputs["Facing"], [(0.0, (0, 0, 0, 1)), (0.74, (*PAL["rim"], 1))], constant=True)
    lit = vmath('ADD', lit, rim)
    em = N_.new("ShaderNodeEmission"); Ln(lit, em.inputs["Color"]); Ln(em.outputs[0], out.inputs["Surface"])
    return m


M_HORN = horn_material()
for side in (1, -1):
    # 뿌리: 관자놀이 위쪽 — 시트처럼 뒤로 넘어갔다가 아래·앞으로 말림
    B = HC + Vector((side * HW * H["base_side"], HR * H["base_fwd"], HR * H["base_up"]))
    N = 420
    phi0 = math.radians(-20); phi1 = phi0 + 2 * math.pi * H["turns"]
    def local(phi, r):
        return Vector((0, -math.cos(phi) * r, math.sin(phi) * r))
    C = B - local(phi0, H["R0"])
    tilt = Matrix.Rotation(math.radians(H["yaw_deg"]) * -side, 3, 'Z') @ Matrix.Rotation(math.radians(H["tilt_deg"]) * side, 3, 'Y')
    pts, radii = [], []
    for i in range(N):
        t = i / (N - 1)
        phi = phi0 + (phi1 - phi0) * t
        r = H["R0"] + (H["R1"] - H["R0"]) * t ** 0.9
        pts.append(C + tilt @ local(phi, r) + Vector((side * H["out_drift"] * t ** 1.3, 0, 0)))
        radii.append(H["thick0"] * (1 - t) ** 0.85 + H["thick1"])
    # 뿌리 줄기: 코일 시작점에서 머리 안쪽으로 이어 박음 → 베일(후드)을 뚫고 나온 모양
    STEM = float(os.environ.get("HORN_STEM", 0.0))
    if STEM > 0:
        tgt = HC + Vector((side * HW * 0.55, 0.0, HR * 0.45))
        dirn = (tgt - pts[0]).normalized(); k = max(2, int(STEM / 0.004))
        stem = [pts[0] + dirn * STEM * (1 - j / k) for j in range(k)]
        pts = stem + pts; radii = [H["thick0"] + H["thick1"]] * k + radii
    ob = horn_mesh("Horn_" + ("L" if side > 0 else "R"), pts, radii)
    ob.data.materials.append(M_HORN)
    g = ob.vertex_groups.new(name="J_Bip_C_Head"); g.add(list(range(len(ob.data.vertices))), 1.0, 'REPLACE')
    ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
    md = ob.modifiers.new("Armature", 'ARMATURE'); md.object = arm
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, f"Maou_23_Horns_{TAG}.blend"))

# ---- 렌더 ----
sc = bpy.context.scene
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
nt = w.node_tree
bg = next((n for n in nt.nodes if n.type == 'BACKGROUND'), None) or nt.nodes.new("ShaderNodeBackground")
outn = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None) or nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(bg.outputs[0], outn.inputs[0]); bg.inputs[0].default_value = (0.5, 0.5, 0.52, 1)
sun = bpy.data.objects.new("SunH", bpy.data.lights.new("SunH", 'SUN')); sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(-25)); sc.collection.objects.link(sun)
cd = bpy.data.cameras.new("c"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
def shot(n, c, s, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res; cd.ortho_scale = s; r = math.radians(ang)
    pos = Vector((c.x + math.sin(r) * 6, c.y - math.cos(r) * 6, c.z))
    cam.location = pos; cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, f"{TAG}_{n}.png"); bpy.ops.render.render(write_still=True)
hc = Vector((0, HC.y, HC.z + 0.02))
for n, ang in (("head_front", 0), ("head_q34", 40), ("head_side", 90), ("head_back", 180)):
    shot(n, hc, 0.48, ang, (600, 600))
shot("horn_close", HC + Vector((0.11, 0, 0.03)), 0.22, 70, (800, 800))
for n, ang in (("full_front", 0), ("full_q34", 35)):
    shot(n, Vector((0, 0, 0.88)), 1.86, ang, (600, 1100))
print("STEP23_DONE")
