# Step 32c: 흔들림 본(스프링 본) — 치마·베일·늘린 뒷머리에 본 사슬을 넣고 가중치를 다시 묶는다. 형태는 바꾸지 않는다.
#  - 치마 : 뒤·옆 7줄 x 4마디 + 가운데 앞판 1줄 x 4마디   (부모: J_Bip_C_Hips)
#           허벅지 위쪽은 기존 몸 가중치(허벅지를 따라감)를 남기고 아래로 갈수록 사슬로 넘어간다
#  - 베일 : 등 뒤 5줄 x 5마디                              (부모: J_Bip_C_UpperChest)
#  - 뒷머리: 굵은 다발마다 1줄 x 5마디                      (부모: J_Bip_C_Head)
# 본 이름은 VRoid 관례(J_Sec_*)를 따른다. UE에서는 이 사슬에 스프링 물리(AnimDynamics / KawaiiPhysics 등)를 건다.
# 참고한 방식(https://live2d-workflow.pages.dev/): 다발마다 사슬, 뿌리는 고정·끝으로 갈수록 늦게, 긴 머리는 무겁게, 하의는 허벅지를 따라감.
# 사용: blender --background --python step32c_rig.py
import bpy, bmesh, sys, os, math, json
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import *

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32b_Veil.blend"))
arm = bpy.data.objects["Armature"]
body = bpy.data.objects["Body"]
hair = bpy.data.objects["Hair"]
G = ground()
PI2 = 2 * math.pi
YC = 0.020
tree, _b = body_bvh(body, exclude_arms=True)
prof = SkirtProfile(BodyContour(tree))
n_bones0 = len(arm.data.bones)


def hat(s, k, n):
    """세로 방향 가중치: 마디 k(0..n-1)의 중심(k+0.5)에서 1, 이웃 마디 중심에서 0. 양 끝은 끝 마디가 전부 가짐."""
    s = max(0.5, min(n - 0.5, s))
    return max(0.0, 1 - abs(s - (k + 0.5)))


def seg_param(zs, z):
    """관절 높이 목록 zs(내림차순)에서 z의 위치 s = 마디번호 + 마디 안 비율."""
    n = len(zs) - 1
    if z >= zs[0]:
        return 0.0
    for i in range(n):
        if z >= zs[i + 1]:
            return i + (zs[i] - z) / max(1e-6, zs[i] - zs[i + 1])
    return float(n)


# ---------------------------------------------------------------- 사슬 정의(관절 위치 계산)
chains = {}        # 이름 -> dict(pts=[...], parent=..., group=...)

# 치마 본판: 정면 0도 기준 각도(옆 100도 ~ 뒤 180도 ~ 반대 옆 260도)
SK_ANG = [100, 125, 152, 180, 208, 235, 260]
SK_Z = [0.98, 0.74, 0.50, 0.26, G + 0.02]
for i, a in enumerate(SK_ANG):
    th = math.radians(a)
    pts = []
    for z in SK_Z:
        r = prof.base(z, th)
        pts.append(Vector((math.sin(th) * r, -math.cos(th) * r, z)))
    chains[f"J_Sec_Skirt_{chr(65 + i)}"] = dict(pts=pts, parent="J_Bip_C_Hips", group="skirt")
# 치마 가운데 앞판
Z_APEX, Z_TIP = 0.975, G + 0.085
R_APEX = prof.base(Z_APEX, 0.0)
SF_Z = [Z_APEX, 0.74, 0.50, 0.26, Z_TIP]
chains["J_Sec_SkirtFront"] = dict(
    pts=[Vector((0.0, -(R_APEX + 0.022 * (Z_APEX - z) / (Z_APEX - Z_TIP)), z)) for z in SF_Z],
    parent="J_Bip_C_Hips", group="skirt")

# 베일: 긴 자락 메시에서 실제 위치를 읽어 관절을 천 위에 둔다
VL_ANG = [-40, -20, 0, 20, 40]            # 뒤 가운데 기준
VL_Z = [1.42, 1.14, 0.84, 0.54, 0.26, G + 0.02]
vlong = [v.co.copy() for v in bpy.data.objects["Veil_Long"].data.vertices]
for i, a in enumerate(VL_ANG):
    th = math.pi + math.radians(a)
    pts, r_prev = [], 0.16
    for z in VL_Z:
        rs = []
        for p in vlong:
            if abs(p.z - z) < 0.035:
                pth = math.atan2(p.x, -(p.y - YC)) % PI2
                if abs(pth - th) < math.radians(7):
                    rs.append(math.hypot(p.x, p.y - YC))
        r_prev = min(rs) if rs else r_prev          # 겹친 두 장 가운데 안쪽 장 위에
        pts.append(Vector((math.sin(th) * r_prev, YC - math.cos(th) * r_prev, z)))
    chains[f"J_Sec_Veil_{chr(65 + i)}"] = dict(pts=pts, parent="J_Bip_C_UpperChest", group="veil")

# 뒷머리: step30에서 남겨 둔 다발 그룹(MAOU_CL_k)별 중심선
HAIR_Z0 = 1.36
hair_cl = {}
for g in hair.vertex_groups:
    if g.name.startswith("MAOU_CL_"):
        hair_cl[g.index] = int(g.name.split("_")[-1])
cl_verts = {}
for v in hair.data.vertices:
    for ge in v.groups:
        if ge.group in hair_cl:
            cl_verts.setdefault(hair_cl[ge.group], []).append(v.index)
hair_zs = {}
for k, idxs in sorted(cl_verts.items()):
    cos = [hair.data.vertices[i].co for i in idxs]
    zmin = min(p.z for p in cos)
    zs = [lerp(HAIR_Z0, zmin + 0.02, j / 5) for j in range(6)]
    pts, prev = [], None
    for z in zs:
        near = [p for p in cos if abs(p.z - z) < 0.04]
        if near:
            prev = Vector((sum(p.x for p in near) / len(near), sum(p.y for p in near) / len(near), z))
        elif prev is not None:
            prev = Vector((prev.x, prev.y, z))
        else:
            prev = Vector((0.0, 0.16, z))
        pts.append(prev.copy())
    chains[f"J_Sec_HairLong_{k + 1}"] = dict(pts=pts, parent="J_Bip_C_Head", group="hair")
    hair_zs[k] = zs

# ---------------------------------------------------------------- 본 만들기
for o in bpy.context.scene.objects:
    o.select_set(False)
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
for name, ch in chains.items():
    prev = eb[ch["parent"]]
    ch["bones"] = []
    for i in range(len(ch["pts"]) - 1):
        b = eb.new(f"{name}_{i + 1}")
        b.head = ch["pts"][i]
        b.tail = ch["pts"][i + 1]
        b.parent = prev
        b.use_connect = i > 0
        prev = b
        ch["bones"].append(b.name)
bpy.ops.object.mode_set(mode='OBJECT')
print("RIG bones", n_bones0, "->", len(arm.data.bones), "chains", len(chains))


# ---------------------------------------------------------------- 가중치 다시 묶기
def reweight(ob, fn):
    """fn(co, index) -> (사슬 가중치 dict, 사슬 비율 0..1). 기존 가중치와 섞고 영향 본 4개로 제한한다."""
    names = {g.index: g.name for g in ob.vertex_groups}
    changed = 0
    plan = []
    for v in ob.data.vertices:
        cw, wc = fn(v.co, v.index)
        if wc <= 0 or not cw:
            continue
        tot = sum(cw.values()) or 1.0
        new = {}
        for ge in v.groups:
            nm = names.get(ge.group)
            if nm and not nm.startswith("MAOU_CL_"):
                new[nm] = new.get(nm, 0.0) + ge.weight * (1 - wc)
        for nm, w in cw.items():
            new[nm] = new.get(nm, 0.0) + w / tot * wc
        top = sorted(((w, nm) for nm, w in new.items() if w > 1e-4), reverse=True)[:4]
        s = sum(w for w, _ in top) or 1.0
        plan.append((v.index, [ge.group for ge in v.groups], [(nm, w / s) for w, nm in top]))
    for idx, old, new in plan:
        for gi in old:
            if not names[gi].startswith("MAOU_CL_"):
                ob.vertex_groups[gi].remove([idx])
        for nm, w in new:
            (ob.vertex_groups.get(nm) or ob.vertex_groups.new(name=nm)).add([idx], w, 'REPLACE')
        changed += 1
    return changed


def chain_blend(angle_list, key_fmt, a, s, nseg):
    """각도 방향으로 이웃한 두 사슬 + 세로로 이웃한 두 마디에 나눠 준다."""
    a = max(angle_list[0], min(angle_list[-1], a))
    out = {}
    for i in range(len(angle_list) - 1):
        if angle_list[i] <= a <= angle_list[i + 1]:
            f = (a - angle_list[i]) / (angle_list[i + 1] - angle_list[i])
            for ci, wa in ((i, 1 - f), (i + 1, f)):
                if wa <= 0:
                    continue
                for k in range(nseg):
                    w = hat(s, k, nseg) * wa
                    if w > 0:
                        out[f"{key_fmt.format(chr(65 + ci))}_{k + 1}"] = w
            break
    return out


XK, ZK = 0.046, G + 0.24


HIP_Z, KNEE_Z = 0.95, 0.50


def leg_follow(z):
    """허벅지 본을 따라가는 정도의 높이별 보정. 무릎 위는 그대로, 무릎 아래는 줄여서
    '무릎에 걸쳐 아래로 늘어지는' 모양이 되게 한다(안 줄이면 밑단이 다리보다 훨씬 멀리 날아감)."""
    return min(1.0, (HIP_Z - KNEE_Z) / max(1e-3, HIP_Z - z))


def w_skirt(co, idx):
    """2026-12-02: 치마가 엉덩이 사슬만 따라가면 걸을 때 다리가 천을 뚫고 나와 찢어진 것처럼 보인다(사용자 지적).
    → 다리 앞·옆의 천은 그 다리(허벅지 본)를 따라가고, 뒤로 갈수록 덜 따라가게 섞는다. 나머지는 흔들림 사슬."""
    z = co.z
    wc = ss(1.00, 0.84, z)                 # 이 위쪽은 몸에서 옮겨 받은 가중치를 그대로 쓴다
    if wc <= 0:
        return None, 0.0
    k = leg_follow(z)
    out = {}
    # 가운데 앞판(트임 아래에서 따로 늘어지는 좁은 판): 두 다리 사이에서 좌우 반씩 살짝 따라감
    xc = lerp(0.060, XK, min(1.0, (Z_APEX - z) / (Z_APEX - ZK))) + 0.003
    if z < Z_APEX + 0.005 and abs(co.x) <= xc and co.y < -0.05:
        f = 0.35 * k
        s_l = ss(-0.03, 0.03, co.x)
        out["J_Bip_L_UpperLeg"] = f * s_l
        out["J_Bip_R_UpperLeg"] = f * (1 - s_l)
        s = seg_param(SF_Z, z)
        for j in range(4):
            if hat(s, j, 4) > 0:
                out[f"J_Sec_SkirtFront_{j + 1}"] = (1 - f) * hat(s, j, 4)
        return out, wc
    a = math.degrees(math.atan2(co.x, -co.y)) % 360
    d = a if a <= 180 else 360 - a                         # 정면에서의 각도 0..180
    f = (0.75 if d <= 100 else lerp(0.75, 0.30, (d - 100) / 80)) * k
    s_l = ss(205, 155, a)                                   # +X 쪽이 왼다리
    out["J_Bip_L_UpperLeg"] = f * s_l
    out["J_Bip_R_UpperLeg"] = f * (1 - s_l)
    for nm, w in chain_blend(SK_ANG, "J_Sec_Skirt_{}", a, seg_param(SK_Z, z), 4).items():
        out[nm] = (1 - f) * w
    return {n_: w_ for n_, w_ in out.items() if w_ > 1e-4}, wc


def w_veil(co, idx):
    wc = ss(1.46, 1.34, co.z)
    if wc <= 0:
        return None, 0.0
    a = math.degrees(math.atan2(co.x, -(co.y - YC))) % 360 - 180
    return chain_blend(VL_ANG, "J_Sec_Veil_{}", a, seg_param(VL_Z, co.z), 5), wc


vert_cl = {}
for k, idxs in cl_verts.items():
    for i in idxs:
        vert_cl[i] = k


def w_hair(co, idx):
    k = vert_cl.get(idx)
    if k is None:
        return None, 0.0
    wc = ss(1.42, 1.30, co.z)
    if wc <= 0:
        return None, 0.0
    s = seg_param(hair_zs[k], co.z)
    return {f"J_Sec_HairLong_{k + 1}_{j + 1}": hat(s, j, 5) for j in range(5) if hat(s, j, 5) > 0}, wc


def smooth_weights(ob, zmax, iters=14):
    """몸에서 옮겨 받은 가중치는 가장 가까운 면 기준이라 얼룩덜룩하다(걸을 때 찢어져 보임) → 이웃끼리 평균해 고르게."""
    me = ob.data
    nb = [[] for _ in me.vertices]
    for e_ in me.edges:
        a_, b_ = e_.vertices
        nb[a_].append(b_)
        nb[b_].append(a_)
    W = [{ge.group: ge.weight for ge in v.groups} for v in me.vertices]
    sel = [v.index for v in me.vertices if v.co.z < zmax]
    for _ in range(iters):
        new = {}
        for i in sel:
            acc = dict(W[i])
            n = 1
            for j in nb[i]:
                for g_, w_ in W[j].items():
                    acc[g_] = acc.get(g_, 0.0) + w_
                n += 1
            new[i] = {g_: w_ / n for g_, w_ in acc.items()}
        for i, d_ in new.items():
            W[i] = d_
    for i in sel:
        for gi in [ge.group for ge in me.vertices[i].groups]:
            ob.vertex_groups[gi].remove([i])
        top = sorted(((w_, g_) for g_, w_ in W[i].items() if w_ > 1e-4), reverse=True)[:4]
        tot = sum(w_ for w_, _ in top) or 1.0
        for w_, g_ in top:
            ob.vertex_groups[g_].add([i], w_ / tot, 'REPLACE')
    return len(sel)


def copy_weights_from(dst, src, zmax):
    """dst의 z < zmax 정점에 src에서 가장 가까운 정점의 가중치를 그대로 복사(금선·장식이 치마와 따로 놀지 않게)."""
    from mathutils import kdtree
    kd = kdtree.KDTree(len(src.data.vertices))
    for v in src.data.vertices:
        kd.insert(v.co, v.index)
    kd.balance()
    sn = {g.index: g.name for g in src.vertex_groups}
    n = 0
    for v in dst.data.vertices:
        if v.co.z >= zmax:
            continue
        _co, si, _d = kd.find(v.co)
        for gi in [ge.group for ge in v.groups]:
            dst.vertex_groups[gi].remove([v.index])
        for ge in src.data.vertices[si].groups:
            nm = sn[ge.group]
            (dst.vertex_groups.get(nm) or dst.vertex_groups.new(name=nm)).add([v.index], ge.weight, 'REPLACE')
        n += 1
    return n


report = {}
skirt_ob = bpy.data.objects["Dress_Skirt"]
print("RIG smooth skirt weights", smooth_weights(skirt_ob, 1.10))
for name, fn in (("Dress_Skirt", w_skirt), ("Veil_Top", w_veil), ("Veil_Long", w_veil), ("Veil_Trim", w_veil), ("Hair", w_hair)):
    ob = bpy.data.objects[name]
    report[name] = reweight(ob, fn)
    print("RIG reweight", name, report[name], "/", len(ob.data.vertices))
for name in ("Dress_Trim", "Dress_Ornaments"):
    print("RIG copy from skirt", name, copy_weights_from(bpy.data.objects[name], skirt_ob, 1.03))
for g in [g for g in hair.vertex_groups if g.name.startswith("MAOU_CL_")]:
    hair.vertex_groups.remove(g)

# 새로 만든 메시 전체: 영향 본 4개 이하(UE 기본 한도)로 제한
n_lim = 0
for ob in bpy.context.scene.objects:
    if ob.type != 'MESH':
        continue
    names = {g.index: g.name for g in ob.vertex_groups}
    for v in ob.data.vertices:
        if len(v.groups) > 4:
            ws = sorted(((ge.weight, ge.group) for ge in v.groups), reverse=True)
            keep = ws[:4]
            s = sum(w for w, _ in keep) or 1.0
            for w, gi in ws[4:]:
                ob.vertex_groups[gi].remove([v.index])
            for w, gi in keep:
                ob.vertex_groups[gi].add([v.index], w / s, 'REPLACE')
            n_lim += 1
print("RIG limited to 4 influences:", n_lim, "verts")

# ---------------------------------------------------------------- UE용 사슬 목록 + 물리 권장값
exp_dir = os.path.join(ROOT, r"SourceArt\Maou\Export")
os.makedirs(exp_dir, exist_ok=True)
hint = {
    "note": "흔들림 본 사슬. UE에서 AnimDynamics/KawaiiPhysics/RigidBody 등 스프링 물리를 사슬 단위로 건다. 값은 출발점.",
    "groups": {
        "skirt": {"parent": "J_Bip_C_Hips", "stiffness": "중간(뿌리 0.5 → 끝 0.2)", "damping": 0.35,
                  "collide": "양쪽 허벅지·종아리 캡슐(J_Bip_L/R_UpperLeg, LowerLeg) — 다리가 치마를 밀어내게",
                  "limit": "뿌리 마디 앞뒤 ±35도"},
        "veil": {"parent": "J_Bip_C_UpperChest", "stiffness": "낮음(0.25 → 0.08)", "damping": 0.45,
                 "collide": "등·엉덩이 캡슐", "limit": "앞으로(몸 쪽으로) 넘어오지 않게 0도, 뒤로 60도"},
        "hair": {"parent": "J_Bip_C_Head", "stiffness": "낮음(0.3 → 0.1), 길고 무거운 머리이므로 중력 크게", "damping": 0.5,
                 "collide": "등·엉덩이 캡슐", "limit": "뒤로 50도, 옆으로 30도"},
    },
    "chains": {n: {"group": c["group"], "bones": c["bones"]} for n, c in chains.items()},
}
with open(os.path.join(exp_dir, "SK_Maou_v3_rig.json"), "w", encoding="utf-8") as f:
    json.dump(hint, f, ensure_ascii=False, indent=1)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_32c_Rig.blend"))
print("STEP32C_DONE")
