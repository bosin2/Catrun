# MPFB 실사 몸 → 애니 체형 변형 (T포즈, 리그와 메시에 동일 적용)
# 레퍼런스: 7~7.5등신, 사타구니 ≈ 0.52H, 짧은 상체·긴 다리, 가는 팔다리, 잘록한 허리, 둥근 가슴.
import bpy, bmesh, math
from mathutils import Vector

P = dict(
    crotch=0.50, nipple=0.725, shoulder=0.80,        # 키 대비 목표 높이(맨발)
    # 해부 구조를 망가뜨리지 않도록 약하게: (뼈 시작, 뼈 끝) 반지름 배율. 손/손가락은 건드리지 않음
    limb={"upperarm": (0.96, 0.92), "lowerarm": (0.92, 0.88), "thigh": (1.08, 0.98), "calf": (0.98, 0.88)},
    torso=[(0.44, 1.04, 1.02), (0.50, 1.06, 1.03), (0.55, 1.02, 1.0), (0.61, 0.91, 0.94),
           (0.65, 0.92, 0.95), (0.71, 0.97, 1.0), (0.77, 0.97, 0.98), (0.84, 0.96, 0.96)],
    breast_r=0.085, breast_inflate=0.16, breast_lift=0.010, butt=1.08, smooth_iter=2,
)


def _interp(table, h):
    if h <= table[0][0]:
        return table[0][1:]
    for (h0, *a), (h1, *b) in zip(table, table[1:]):
        if h <= h1:
            t = (h - h0) / (h1 - h0)
            return tuple(x + (y - x) * t for x, y in zip(a, b))
    return table[-1][1:]


def _smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def reshape(hm, rig, H):
    rw = rig.matrix_world
    mw = hm.matrix_world; imw = mw.inverted()
    def bh(n): return rw @ rig.data.bones[n].head_local
    def bt(n): return rw @ rig.data.bones[n].tail_local
    names = {g.index: g.name for g in hm.vertex_groups}
    me = hm.data
    pos = [mw @ v.co for v in me.vertices]
    wts = [{names[g.group]: g.weight for g in v.groups if g.group in names} for v in me.vertices]

    # ---- 현재 랜드마크 ----
    crotch = min(p.z for p in pos if abs(p.x) < 0.012 and 0.5 < p.z < 1.1)
    nip = [p for p, w in zip(pos, wts) if w.get("nippleTip", 0) > 0.5] or [p for p, w in zip(pos, wts) if w.get("nipple", 0) > 0.5]
    nip_z = sum(p.z for p in nip) / len(nip)
    sh_z = bh("upperarm_l").z
    head_z = bh("head").z
    anchors = [(0.0, 0.0), (crotch, P["crotch"] * H), (nip_z, P["nipple"] * H), (sh_z, P["shoulder"] * H), (head_z, head_z), (10.0, 10.0 + 0)]
    def zmap(z):
        for (a0, b0), (a1, b1) in zip(anchors, anchors[1:]):
            if z <= a1:
                return b0 + (z - a0) * (b1 - b0) / (a1 - a0)
        return z
    d_sh = zmap(sh_z) - sh_z
    print("RESHAPE crotch", crotch, "->", zmap(crotch), "nip", nip_z, "->", zmap(nip_z), "sh", sh_z, "->", zmap(sh_z))

    # ---- 1) 세로 재배치 (팔은 어깨 이동량만큼 평행이동) ----
    def armw(w):
        return min(1.0, sum(v for k, v in w.items() if k.startswith(("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))))
    for i, p in enumerate(pos):
        a = armw(wts[i])
        z1 = zmap(p.z); z2 = p.z + d_sh
        pos[i] = Vector((p.x, p.y, z1 * (1 - a) + z2 * a))
    # 리그 본
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    irw = rw.inverted()
    for eb in rig.data.edit_bones:
        isarm = eb.name.startswith(("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky"))
        for attr in ("head", "tail"):
            w = rw @ getattr(eb, attr)
            w.z = w.z + d_sh if isarm else zmap(w.z)
            setattr(eb, attr, irw @ w)
    bpy.ops.object.mode_set(mode='OBJECT')
    def bh(n): return rw @ rig.data.bones[n].head_local  # noqa: F811
    def bt(n): return rw @ rig.data.bones[n].tail_local  # noqa: F811

    # ---- 2) 팔다리 굵기 (뼈 축 기준 반지름 축소) ----
    segs = {}
    for b in rig.data.bones:
        key = b.name.rsplit("_", 1)[0]
        if key in P["limb"]:
            segs[b.name] = (bh(b.name), bt(b.name), P["limb"][key])
    def axis_pt(a, b, p):
        ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        return a + ab * t, t
    # 몸통 중심선(높이별 y 중심)
    spine = [bh(n) for n in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01")]
    def yc(z):
        for a, b in zip(spine, spine[1:]):
            if z <= b.z:
                t = max(0.0, min(1.0, (z - a.z) / max(1e-4, b.z - a.z)))
                return a.y + (b.y - a.y) * t
        return spine[-1].y
    for i, p in enumerate(pos):
        w = wts[i]
        acc = Vector(); tw = 0.0
        for bn, ww in w.items():
            if bn in segs and ww > 0:
                a, b, (f0, f1) = segs[bn]
                c, tt = axis_pt(a, b, p)
                f = f0 + (f1 - f0) * tt
                acc += (c + (p - c) * f) * ww; tw += ww
        # 몸통 가중치 부분
        torso_w = max(0.0, 1.0 - tw)
        h = p.z / H
        sx, sy = _interp(P["torso"], h)
        cy = yc(p.z)
        if p.y > cy:   # 엉덩이 뒤로
            sy *= 1.0 + (P["butt"] - 1.0) * math.exp(-((h - 0.505) / 0.04) ** 2)
        tp = Vector((p.x * sx, cy + (p.y - cy) * sy, p.z))
        pos[i] = acc + tp * torso_w if tw > 0 else tp
    # 다리 사이 간격 유지: 다리 축 자체는 그대로(뼈 이동 없음)

    # ---- 3) 가슴: 주변과 이어지게 부드럽게 부풀리고 올림 ----
    for sgn in (1, -1):
        side = [pos[i] for i, w in enumerate(wts) if w.get("nippleTip", 0) > 0.5 and pos[i].x * sgn > 0] or                [pos[i] for i, w in enumerate(wts) if w.get("nipple", 0) > 0.5 and pos[i].x * sgn > 0]
        tip = sum(side, Vector()) / len(side)
        R = P["breast_r"]
        C = tip + Vector((0, R * 0.9, 0))
        for i, p in enumerate(pos):
            d = p - C
            if d.y > 0 or p.x * sgn < 0.0:
                continue
            m = 1.0 - _smoothstep(R * 0.5, R * 1.5, d.length)
            if m <= 0:
                continue
            pos[i] = C + d * (1.0 + P["breast_inflate"] * m) + Vector((0, 0, P["breast_lift"] * m))

    for v, p in zip(me.vertices, pos):
        v.co = imw @ p
    me.update()

    # ---- 4) 매끈하게(해부학 디테일 제거) — 손/발 제외 ----
    bm = bmesh.new(); bm.from_mesh(me)
    dl = bm.verts.layers.deform.verify()
    skip = {g.index for g in hm.vertex_groups if g.name.startswith(("hand", "thumb", "index", "middle", "ring", "pinky", "foot", "ball"))}
    sel = [v for v in bm.verts if not v.is_boundary and sum(v[dl].get(k, 0) for k in skip) < 0.3]
    for _ in range(P["smooth_iter"]):
        bmesh.ops.smooth_vert(bm, verts=sel, factor=0.35, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # 유두 등 실사 디테일 제거(애니 체형은 매끈한 가슴)
    nk = {g.index for g in hm.vertex_groups if g.name in ("nipple", "nippleTip")}
    nsel = [v for v in bm.verts if sum(v[dl].get(k, 0) for k in nk) > 0.02]
    ring = set(nsel)
    for v in nsel:
        for e in v.link_edges:
            ring.add(e.other_vert(v))
    for _ in range(P.get("nipple_smooth", 12)):
        bmesh.ops.smooth_vert(bm, verts=list(ring), factor=0.6, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(me); bm.free(); me.update()
