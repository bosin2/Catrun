# Step 30: v3 베이스 — VRoid 몸(Maou_22_Bust_Y3) 위에
#  1) 스킨 텍스처의 브라 자국 제거(깊은 V넥이라 보이면 안 됨)
#  2) VRoid 히메컷 머리를 그대로 살려 발목 길이로 늘이고 큰 웨이브/V자 끝을 줌(PDF 09 + 시트 1)
#  3) 머리에 붙는 작은 숫양 뿔(PDF 02) — 무광, 안쪽으로 말림
# 사용: blender --background --python step30_base.py
import bpy, bmesh, sys, os, math, random
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *
import numpy as np

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_22_Bust_Y3.blend"))
arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]
hair = bpy.data.objects["Hair"]
face = bpy.data.objects["Face"]
silk_images(force=True)
M = get_mats()

# ---------------------------------------------------------------- 0) 좌표계 통일
# VRoid 가져오기 때 아마추어에 0.96배 스케일이 남아 있음 → 전부 적용해 로컬=월드로 만든다(이후 단계는 월드 기준)
print("XFORM before", [(o.name, tuple(round(x, 4) for x in o.matrix_world.to_scale())) for o in (arm, body, hair, face)])
for o in bpy.context.scene.objects:
    o.select_set(False)
kids = [o for o in bpy.context.scene.objects if o.type == 'MESH']
for o in kids:
    mwk = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mwk
for o in [arm] + kids:
    o.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in kids:
    o.parent = arm
    o.matrix_parent_inverse.identity()
bpy.context.view_layer.update()
print("XFORM after", [(o.name, tuple(round(x, 4) for x in o.matrix_world.to_scale()), tuple(round(x, 4) for x in o.matrix_world.translation)) for o in (arm, body, hair, face)])

# ---------------------------------------------------------------- 0.5) 하이힐 발 모양 + 로퍼 제거
# 발목을 24도 내리고 발가락은 수평으로 되돌린 포즈를 레스트 포즈로 굽는다(굽 약 6.5cm).
# 몸 전체를 올리는 대신 바닥 높이를 scene["maou_lift"]만큼 낮춰 두고, 마지막 단계에서 한 번에 올린다.
HEEL_DEG = 24.0
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
toe_z0 = arm.pose.bones["J_Bip_L_ToeBase"].head.z
for S_ in "LR":
    for bn, ang in ((f"J_Bip_{S_}_Foot", HEEL_DEG), (f"J_Bip_{S_}_ToeBase", -HEEL_DEG)):
        pb = arm.pose.bones[bn]
        h = pb.head.copy()
        pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(ang), 4, 'X') @ Matrix.Translation(-h) @ pb.matrix
        bpy.context.view_layer.update()
lift = toe_z0 - arm.pose.bones["J_Bip_L_ToeBase"].head.z
bpy.ops.object.mode_set(mode='OBJECT')
for o in bpy.context.scene.objects:
    o.select_set(False)
body.select_set(True)
bpy.context.view_layer.objects.active = body
bpy.ops.object.modifier_apply(modifier="Armature")
body.select_set(False)
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode='OBJECT')
am = body.modifiers.new("Armature", 'ARMATURE')
am.object = arm
while list(body.modifiers).index(am) > 0:
    body.modifiers.move(list(body.modifiers).index(am), 0)
bpy.context.scene["maou_lift"] = lift
print("HEEL lift", round(lift, 4))
# 로퍼(재질 슬롯 2) 면 제거 — 구두는 step32에서 새로 만든다
bm = bmesh.new()
bm.from_mesh(body.data)
shoe = [f for f in bm.faces if f.material_index == 2]
bmesh.ops.delete(bm, geom=shoe, context='FACES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bm.to_mesh(body.data)
bm.free()
body.data.update()
print("SHOES removed faces", len(shoe))
# ---------------------------------------------------------------- 1) 스킨 텍스처
img = bpy.data.images["_10"]
W, H = img.size
px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)
r0, r1 = H - 640, H - 410          # 브라 영역(위에서 410~640행)
band = px[r0:r1, 430:1500, :]
luma = band[..., :3].mean(axis=2)
skin = np.median(band[luma > 0.97][:, :3], axis=0)
mask = luma < 0.97
band[mask, 0:3] = skin
px[r0:r1, 430:1500, :] = band
lum_all = px[..., :3].mean(axis=2)
dark = lum_all < 0.6
dark[H - 1250:H - 890, 430:1500] = False          # 팬티는 유지
n_extra = int(dark.sum())
px[dark, 0:3] = skin
print("SKIN_FIX pixels", int(mask.sum()), "extra dark", n_extra, "skin", skin)
# 피부 톤: VRoid 원본은 순백(1.0, 0.996, 0.996)이라 조명 아래에서 유령처럼 하얗게 뜬다 → 시트 팔레트의 옅은 살구빛으로
SKIN_TINT = np.array([1.0, 0.915, 0.885], dtype=np.float32)
px[..., :3] *= SKIN_TINT
img.pixels[:] = px.ravel().tolist()
img.update()
img.pack()

# 얼굴 피부 텍스처도 같은 톤 + 볼 홍조, 피부 그림자색은 검정이 아니라 분홍빛으로
SHADE_SKIN = srgb("#E9B9B9")
face_img = None
for mm in bpy.data.materials:
    if "SKIN" not in mm.name or not mm.use_nodes:
        continue
    out_ = mm.node_tree.nodes.get("Mtoon1Material.Mtoon1Output")
    if out_ and "Shade Color" in out_.inputs:
        out_.inputs["Shade Color"].default_value = (*SHADE_SKIN, 1.0)
    if "Face" in mm.name:
        nn = mm.node_tree.nodes.get("Mtoon1BaseColorTexture.Image")
        if nn and nn.image:
            face_img = nn.image
            face_skin_mat = mm
if face_img is not None and face_img.name != img.name:
    fw, fh = face_img.size
    fa = np.array(face_img.pixels[:], dtype=np.float32).reshape(fh, fw, 4)
    fa[..., :3] *= SKIN_TINT
    # 볼 위치의 UV를 얼굴 메시에서 찾아 부드러운 홍조를 칠한다
    fme = face.data
    uvd = fme.uv_layers[0].data
    midx = [i for i, m_ in enumerate(fme.materials) if m_ and m_.name == face_skin_mat.name]
    loops_of = {}
    for pl in fme.polygons:
        if pl.material_index in midx:
            for li in pl.loop_indices:
                loops_of.setdefault(fme.loops[li].vertex_index, li)
    n_blush = 0
    for sx in (1, -1):
        tgt = Vector((sx * 0.044, -0.066, 1.540))
        cand = sorted(loops_of, key=lambda vi: (fme.vertices[vi].co - tgt).length)
        v0 = cand[0]
        far = next((vi for vi in cand if 0.012 < (fme.vertices[vi].co - fme.vertices[v0].co).length < 0.03), None)
        if far is None or (fme.vertices[v0].co - tgt).length > 0.02:
            continue
        uv0 = Vector(uvd[loops_of[v0]].uv)
        uv_per_m = (Vector(uvd[loops_of[far]].uv) - uv0).length / (fme.vertices[far].co - fme.vertices[v0].co).length
        sig = 0.015 * uv_per_m
        yy, xx = np.mgrid[0:fh, 0:fw]
        du = (xx / fw - uv0.x) / (sig * 1.35)
        dv = (yy / fh - uv0.y) / sig
        al = 0.26 * np.exp(-0.5 * (du * du + dv * dv))[..., None]
        fa[..., :3] = fa[..., :3] * (1 - al) + np.array([1.0, 0.66, 0.66], dtype=np.float32) * al
        n_blush += 1
    # 입가의 점(2026-12-02 사용자 지시 "입가에 점 하나"): 왼쪽 입꼬리 아래 바깥. 정면에서 광선을 쏴 그 자리의 UV를 구한다.
    fbm = bmesh.new()
    fbm.from_mesh(fme)
    fbm.faces.ensure_lookup_table()
    f_tree = BVHTree.FromBMesh(fbm)
    n_mole = 0
    MOLE_R = 0.0008                    # 반지름 0.8mm(2026-12-02 사용자 지시: 더 작게, 더 검게)
    for mx_, mz_ in ((0.0235, 1.5165),):
        hit = f_tree.ray_cast(Vector((mx_, -0.5, mz_)), Vector((0, 1, 0)), 1.0)
        if hit[0] is None or fme.polygons[hit[2]].material_index not in midx:
            print("MOLE miss", mx_, mz_, None if hit[0] is None else fme.materials[fme.polygons[hit[2]].material_index].name)
            continue
        pl = fme.polygons[hit[2]]
        from mathutils.interpolate import poly_3d_calc
        ws_ = poly_3d_calc([fme.vertices[vi].co for vi in pl.vertices], hit[0])
        uvm = Vector((0.0, 0.0))
        for w_, li in zip(ws_, pl.loop_indices):
            uvm += Vector(uvd[li].uv) * w_
        # 이 삼각형에서 1m가 UV로 얼마인지
        c0 = fme.vertices[pl.vertices[0]].co
        c1 = fme.vertices[pl.vertices[1]].co
        upm = (Vector(uvd[pl.loop_indices[1]].uv) - Vector(uvd[pl.loop_indices[0]].uv)).length / max(1e-6, (c1 - c0).length)
        rr = MOLE_R * upm
        yy, xx = np.mgrid[0:fh, 0:fw]
        dd = np.sqrt(((xx + 0.5) / fw - uvm.x) ** 2 + ((yy + 0.5) / fh - uvm.y) ** 2) / rr
        al = np.clip(1.6 - dd * 1.6 + 0.6, 0.0, 1.0)[..., None] * (dd < 1.4)[..., None] * 0.98
        fa[..., :3] = fa[..., :3] * (1 - al) + np.array([0.035, 0.03, 0.035], dtype=np.float32) * al
        n_mole += 1
        print("MOLE uv", round(uvm.x, 4), round(uvm.y, 4), "radius px", round(rr * fw, 2))
    fbm.free()
    face_img.pixels[:] = fa.ravel().tolist()
    face_img.update()
    face_img.pack()
    print("FACE skin image", face_img.name, "blush spots", n_blush)

# ---------------------------------------------------------------- 1.5) 머리카락: 반사광 줄이고 더 검게
# VRoid 머리의 번쩍이는 띠는 발광 텍스처(_15)다. 완전히 없애지 않고 HAIR_SHINE 배로 낮춘다.
# 바탕색(_14 머리, _12 두피)은 보랏빛을 덜고 조금 더 어둡게.
HAIR_SHINE = 0.28
done = set()
for mm in bpy.data.materials:
    if "HAIR" not in mm.name or not mm.use_nodes:
        continue
    for nn in mm.node_tree.nodes:
        if nn.type != 'TEX_IMAGE' or nn.image is None or nn.image.name in done or nn.image.size[0] <= 8:
            continue
        kind = nn.name.split(".")[0]
        if kind not in ("Mtoon1BaseColorTexture", "Mtoon1EmissiveTexture"):
            continue
        im = nn.image
        done.add(im.name)
        w_, h_ = im.size
        a = np.array(im.pixels[:], dtype=np.float32).reshape(h_, w_, 4)
        if kind == "Mtoon1EmissiveTexture":
            a[..., :3] *= HAIR_SHINE
        else:
            lum = a[..., :3].mean(axis=2, keepdims=True)
            tgt = lum * np.array([0.93, 0.95, 1.12], dtype=np.float32)
            a[..., :3] = (a[..., :3] * 0.35 + tgt * 0.65) * 0.80
        im.pixels[:] = a.ravel().tolist()
        im.update()
        im.pack()
        print("HAIR_TEX", mm.name, kind, im.name, "mean", [round(float(x), 4) for x in a[..., :3].reshape(-1, 3).mean(axis=0)])

# ---------------------------------------------------------------- 1.6) 눈동자: 탁한 검정
# 2026-12-02 사용자 지시("눈동자 좀 더 탁한 검정으로"). 홍채 텍스처의 색을 빼고 어둡고 대비 낮게 눌러 준다.
# 눈 반짝임(하이라이트)은 절반으로 줄여 생기 없는 느낌을 맞춘다.
IRIS_GAIN, IRIS_LIFT, EYE_HL = 0.26, 0.022, 0.5
done = set()
for mm in bpy.data.materials:
    if not mm.use_nodes or not ("EyeIris" in mm.name or "EyeHighlight" in mm.name):
        continue
    for nn in mm.node_tree.nodes:
        if nn.type != 'TEX_IMAGE' or nn.image is None or nn.image.name in done or nn.image.size[0] <= 8:
            continue
        if nn.name.split(".")[0] not in ("Mtoon1BaseColorTexture", "Mtoon1ShadeMultiplyTexture", "Mtoon1EmissiveTexture"):
            continue
        im = nn.image
        done.add(im.name)
        w_, h_ = im.size
        a = np.array(im.pixels[:], dtype=np.float32).reshape(h_, w_, 4)
        if "EyeIris" in mm.name:
            lum = a[..., :3].mean(axis=2, keepdims=True)
            a[..., :3] = (lum * IRIS_GAIN + IRIS_LIFT) * np.array([0.98, 0.98, 1.03], dtype=np.float32)
        else:
            a[..., 3] *= EYE_HL
        im.pixels[:] = a.ravel().tolist()
        im.update()
        im.pack()
        print("EYE_TEX", mm.name, nn.name.split(".")[0], im.name, "mean", [round(float(x), 4) for x in a.reshape(-1, 4).mean(axis=0)])

# ---------------------------------------------------------------- 2) 머리 늘이기
tree, _bm_body = body_bvh(body, exclude_arms=True)
contour = BodyContour(tree)
prof = SkirtProfile(contour)

random.seed(11)
mw = hair.matrix_world.copy()
mwi = mw.inverted()
bm = bmesh.new()
bm.from_mesh(hair.data)
bm.verts.ensure_lookup_table()
seen = set()
islands = []
for v in bm.verts:
    if v.index in seen:
        continue
    st = [v]
    seen.add(v.index)
    comp = []
    while st:
        a = st.pop()
        comp.append(a)
        for e in a.link_edges:
            b = e.other_vert(a)
            if b.index not in seen:
                seen.add(b.index)
                st.append(b)
    islands.append(comp)

Z0 = 1.40            # 이 높이 아래부터 늘림(어깨)
NW = 2.0             # 늘린 구간의 웨이브 수
# 2026-12-02 사용자 지시("머리카락 좀 굵어도 됨, 애니메틱하게"): 가는 가닥을 굵은 다발 NCL개로 묶는다.
# 같은 다발의 가닥은 아래로 갈수록 다발 중심으로 모이고, 물결·길이도 다발 단위로 같이 움직인다.
NCL = 9
CL = [dict(ph=random.uniform(0, 0.6), amp=random.uniform(0.9, 1.3), dz=random.uniform(-0.03, 0.05)) for _ in range(NCL)]
n_long = 0
cl_idx = {}
for isl in islands:
    W_ = {v: mw @ v.co for v in isl}
    zmin = min(p.z for p in W_.values())
    if zmin > 1.06:
        continue                      # 앞머리/옆머리(가슴 길이)는 그대로
    n_long += 1
    low = [p for p in W_.values() if p.z < zmin + 0.06]
    cx = sum(p.x for p in low) / len(low)
    cy = sum(p.y for p in low) / len(low)
    th_i = math.atan2(cx, -cy)                    # 가닥의 방향(정면 0)
    dth_i = th_i - math.pi if th_i > 0 else th_i + math.pi
    ci = max(0, min(NCL - 1, int(round((dth_i / (math.pi / 2) * 0.5 + 0.5) * (NCL - 1)))))
    dth_c = ((ci / (NCL - 1)) * 2 - 1) * (math.pi / 2) * 0.92      # 다발 중심 각도(정후면 기준)
    back = min(1.0, abs(dth_c) / (math.pi / 2))                     # 0=정후면, 1=옆
    # 뒤 가운데가 가장 길고 옆으로 갈수록 짧은 V자
    zend = ground() + 0.10 + 0.50 * back ** 1.35 + CL[ci]["dz"] + random.uniform(-0.012, 0.012)
    K = (Z0 - zend) / (Z0 - zmin)
    ph = 2.4 * abs(dth_c) + CL[ci]["ph"] + random.uniform(-0.15, 0.15)   # 이웃 다발과 이어지는 물결
    amp = CL[ci]["amp"]
    sgn = 1
    cl_idx.setdefault(ci, []).extend(v.index for v in isl)
    newp = {}
    for v, p in W_.items():
        if p.z >= Z0:
            newp[v] = (p.copy(), 0.0)
            continue
        d = Z0 - p.z
        t = d / (Z0 - zmin)
        z = Z0 - d * K
        th = math.atan2(p.x, -p.y)
        r = math.hypot(p.x, p.y)
        dth = th - math.pi if th > 0 else th + math.pi     # 정후면 기준 각도(-pi/2..pi/2)
        # 다발 중심으로 모음 → 등에서 살짝 퍼졌다가 끝에서 가운데로 + 옆 다발은 팔에 안 걸리게 뒤쪽으로
        dth = dth_c + (dth - dth_c) * (1 - 0.58 * ss(0.25, 1.0, t) ** 1.1)
        dth *= (1 + 0.40 * math.sin(math.pi * min(1.0, t * 1.1))) * (1 - 0.30 * ss(0.45, 1.0, t)) * (1 - 0.18 * ss(0.0, 0.5, t) * back)
        wav = ss(0.04, 0.35, t) * amp
        wave1 = math.sin(2 * math.pi * NW * t + ph)
        wave2 = math.sin(2 * math.pi * NW * t + ph + 1.4)
        layer = max(0.0, r - 0.10) * 0.45
        vol = 0.045 * math.sin(math.pi * min(1.0, t * 1.05)) ** 0.8
        th2 = math.pi + dth
        r_env = prof.envelope(z, th2) + 0.012 + layer if z < 1.30 else 0.0
        r2 = max(r + vol, r_env) + 0.022 * wav * wave2
        th2 += (0.052 * wav * wave1 * sgn) / max(0.08, r2)
        newp[v] = (Vector((math.sin(th2) * r2, -math.cos(th2) * r2, z)), t)
    # 끝을 뾰족하게: 높이 구간별 중심으로 모음
    NB = 40
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(NB + 1)]
    for v, (p, t) in newp.items():
        b = int(t * NB)
        acc[b][0] += p.x; acc[b][1] += p.y; acc[b][2] += p.z; acc[b][3] += 1
    cen = [Vector((a[0] / a[3], a[1] / a[3], a[2] / a[3])) if a[3] else None for a in acc]
    for v, (p, t) in newp.items():
        if t > 0.05:
            c = cen[int(t * NB)]
            if c is not None:
                # 내려갈수록 가닥을 조금 넓혀 다발 속 빈틈을 메우고, 끝 20%에서만 뾰족하게 모음
                k = (1 + 0.6 * ss(0.05, 0.50, t)) * (1 - 0.92 * ss(0.80, 1.0, t) ** 1.2)
                p = Vector((c.x + (p.x - c.x) * k, c.y + (p.y - c.y) * k, p.z))
        v.co = mwi @ p
print("HAIR long islands", n_long, "/", len(islands), "clumps", NCL)

# 앞머리는 VRoid 원본 그대로 둔다.
# (2026-12-02: 가닥을 가늘게 깎은 안, 굵은 덩어리로 새로 만든 안 모두 사용자가 거부 → "앞머리 그냥 원래대로 돌려라")
bm.normal_update()
bm.to_mesh(hair.data)
bm.free()
hair.data.update()
# 다발 소속 기록(step32c에서 흔들림 본을 넣을 때 쓰고 지운다)
for ci_, idxs_ in sorted(cl_idx.items()):
    hair.vertex_groups.new(name=f"MAOU_CL_{ci_}").add(idxs_, 1.0, 'REPLACE')
print("HAIR clump groups", {k: len(v) for k, v in sorted(cl_idx.items())})

# ---------------------------------------------------------------- 3) 뿔
def build_horn(side):
    C = Vector((0.106, 0.040, 1.640))
    R0, TURNS, A0 = 0.052, 1.80, math.radians(150)
    N, SEG = 150, 22
    tilt = math.radians(-8)
    yaw = math.radians(32)
    pts = []
    for i in range(N + 1):
        u = i / N
        turns = TURNS * u
        a = A0 - 2 * math.pi * turns
        r = R0 * math.exp(-0.82 * turns)
        lat = -0.050 * (1 - ss(0.0, 0.16, u)) + 0.014 * turns ** 1.25
        x, y, z = lat, r * math.cos(a), r * math.sin(a)
        x, z = x * math.cos(tilt) + z * math.sin(tilt), -x * math.sin(tilt) + z * math.cos(tilt)
        x, y = x * math.cos(yaw) + y * math.sin(yaw), -x * math.sin(yaw) + y * math.cos(yaw)
        pts.append(C + Vector((x, y, z)))
    bm = bmesh.new()
    rows = []
    prev_n = None
    for i, p in enumerate(pts):
        u = i / N
        a = pts[max(0, i - 1)]
        b = pts[min(N, i + 1)]
        tan = (b - a).normalized()
        if prev_n is None:
            nrm = (p - C)
            nrm = (nrm - tan * nrm.dot(tan)).normalized()
        else:
            nrm = (prev_n - tan * prev_n.dot(tan)).normalized()
        prev_n = nrm
        bi = tan.cross(nrm)
        rt = 0.0022 + (0.0285 - 0.0022) * (1 - u) ** 0.9
        ridge = 1 + 0.028 * (1 - u) ** 0.6 * (0.5 - 0.5 * math.cos(2 * math.pi * u * 17)) ** 1.5
        row = []
        for k in range(SEG):
            an = 2 * math.pi * k / SEG
            # 바깥(nrm 방향)으로 살짝 각진 물방울 단면
            keel = 1 + 0.10 * max(0.0, math.cos(an)) ** 3
            row.append(bm.verts.new(p + nrm * (math.cos(an) * rt * ridge * keel) + bi * (math.sin(an) * rt * ridge * 0.88)))
        rows.append(row)
    grid_faces(bm, rows, closed=True)
    tip = bm.verts.new(pts[-1] + (pts[-1] - pts[-2]).normalized() * 0.003)
    for k in range(SEG):
        bm.faces.new((rows[-1][k], rows[-1][(k + 1) % SEG], tip))
    bm.faces.new(list(reversed(rows[0])))
    if side < 0:
        for v in bm.verts:
            v.co.x = -v.co.x
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    ob = new_object("Horn_L" if side > 0 else "Horn_R", bm, mats=[M["horn"]])
    g = ob.vertex_groups.new(name="J_Bip_C_Head")
    g.add([v.index for v in ob.data.vertices], 1.0, 'REPLACE')
    attach(ob, arm)
    add_outline(ob, 0.0012)
    return ob


build_horn(1)
build_horn(-1)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_30_Base.blend"))
print("STEP30_DONE")
