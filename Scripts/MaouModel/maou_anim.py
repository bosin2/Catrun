# 마왕 모션 제작 도구 (Blender 5.2 백그라운드용)
#  - Rig   : 포즈 명세(골반 위치, 발·손 목표 위치, 척추·머리 각도 등) → 본 행렬을 수학으로 직접 풀어 키프레임
#            (depsgraph 갱신 없이 계산하므로 빠르다)
#  - Chains: 치마·베일·뒷머리 흔들림 사슬을 스프링으로 계산해 같이 굽는다(바닥·다리·몸통 충돌 포함)
# 좌표: 앞 = -Y, 왼쪽 = +X, 위 = +Z. 각도는 도(degree).
import bpy, math
from mathutils import Vector, Matrix, Quaternion, Euler

FPS = 30
Y = Vector((0, 1, 0))


def eul(p=0.0, r=0.0, y=0.0):
    """pitch(X: +면 앞으로 숙임) → roll(Y: +면 왼쪽으로 기울임) → yaw(Z: +면 왼쪽으로 돌아봄)."""
    return Euler((math.radians(p), math.radians(r), math.radians(y)), 'XYZ').to_quaternion()


def ss(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    if isinstance(a, Vector):
        return a.lerp(b, t)
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * t for x, y in zip(a, b))
    return a + (b - a) * t


def mix(pa, pb, t):
    """두 포즈 명세를 섞는다."""
    return {k: lerp(pa[k], pb[k], t) for k in pa}


def timeline(keys, t):
    """keys: [(시각, 포즈)] → 시각 t의 포즈(구간마다 부드럽게)."""
    if t <= keys[0][0]:
        return dict(keys[0][1])
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t <= t1:
            return mix(p0, p1, ss((t - t0) / (t1 - t0)))
    return dict(keys[-1][1])


class Rig:
    SPINE = (("J_Bip_C_Spine", 0.30), ("J_Bip_C_Chest", 0.30), ("J_Bip_C_UpperChest", 0.40))
    NECK = (("J_Bip_C_Neck", 0.35), ("J_Bip_C_Head", 0.65))
    FINGERS = ("Index", "Middle", "Ring", "Little")

    def __init__(self, arm):
        self.arm = arm
        B = arm.data.bones
        self.order = []

        def walk(b):
            self.order.append(b.name)
            for c in b.children:
                walk(c)
        for b in B:
            if b.parent is None:
                walk(b)
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in B}
        self.rest = {b.name: b.matrix_local.copy() for b in B}
        self.rrot = {n: m.to_3x3() for n, m in self.rest.items()}
        self.rrot_inv = {n: m.inverted() for n, m in self.rrot.items()}
        self.rel = {n: (self.rest[p].inverted() @ self.rest[n]) if p else self.rest[n].copy() for n, p in self.parent.items()}
        self.blen = {b.name: (b.tail_local - b.head_local).length for b in B}
        self.head0 = {b.name: b.head_local.copy() for b in B}
        h = self.head0
        self.L1 = (h["J_Bip_L_LowerLeg"] - h["J_Bip_L_UpperLeg"]).length
        self.L2 = (h["J_Bip_L_Foot"] - h["J_Bip_L_LowerLeg"]).length
        self.A1 = (h["J_Bip_L_LowerArm"] - h["J_Bip_L_UpperArm"]).length
        self.A2 = (h["J_Bip_L_Hand"] - h["J_Bip_L_LowerArm"]).length
        self.prevq = {}
        self.keyed = [n for n in self.order if n.startswith("J_Bip_") or n.startswith("J_Sec_Skirt") or n.startswith("J_Sec_Veil")
                      or n.startswith("J_Sec_HairLong")]

    # ---------------------------------------------------------------- 기본 포즈(서 있기)
    def base(self):
        h = self.head0
        p = dict(hips=Vector((0, 0, -0.012)), hips_r=(0.0, 0.0, 0.0), spine_r=(0.0, 0.0, 0.0), head_r=(0.0, 0.0, 0.0))
        for S, sx in (("L", 1), ("R", -1)):
            sh = h[f"J_Bip_{S}_UpperArm"]
            a = math.radians(77)
            p[f"foot{S}"] = h[f"J_Bip_{S}_Foot"].copy()
            p[f"foot{S}_r"] = (0.0, 0.0)
            p[f"knee{S}"] = Vector((sx * 0.05, -1, 0))
            p[f"hand{S}"] = sh + Vector((sx * math.cos(a) * 0.435, -0.025, -math.sin(a) * 0.435))
            p[f"hand{S}_w"] = 0.0
            p[f"elbow{S}"] = Vector((sx * 0.25, 0.9, 0.1))
            p[f"hdir{S}"] = Vector((sx * 0.10, -0.15, -1.0))
            p[f"hpalm{S}"] = Vector((-sx, 0.0, 0.0))
            p[f"sho{S}"] = (0.0, 0.0)
            p[f"curl{S}"] = 0.28
        return p

    # ---------------------------------------------------------------- 풀이
    @staticmethod
    def _two_bone(A, T, l1, l2, pole):
        v = T - A
        d = max(1e-4, min(v.length, l1 + l2 - 1e-4))
        n = v.normalized()
        ca = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
        a = math.acos(ca)
        p = pole - n * pole.dot(n)
        if p.length < 1e-6:
            p = Vector((0, 0, 1)) - n * n.z
        p.normalize()
        E = A + n * (l1 * math.cos(a)) + p * (l1 * math.sin(a))
        return E, A + n * d

    def ops_from_pose(self, P):
        ops = {}
        h0 = self.head0["J_Bip_C_Hips"]
        ops["J_Bip_C_Hips"] = [('pos', h0 + P["hips"]), ('world', eul(*P["hips_r"]))]
        for n, f in self.SPINE:
            ops[n] = [('rest', eul(*[a * f for a in P["spine_r"]]))]
        for n, f in self.NECK:
            ops[n] = [('rest', eul(*[a * f for a in P["head_r"]]))]
        for S, sx in (("L", 1), ("R", -1)):
            raise_, fwd = P[f"sho{S}"]
            ops[f"J_Bip_{S}_Shoulder"] = [('rest', eul(0, -sx * raise_, -sx * fwd))]
            hand = P[f"hand{S}"] + P["hips"] * (1 - P[f"hand{S}_w"])
            palm = P[f"hpalm{S}"].normalized()
            ops[f"J_Bip_{S}_UpperArm"] = [('ik', hand, P[f"elbow{S}"], f"J_Bip_{S}_LowerArm", self.A1, self.A2, palm)]
            ops[f"J_Bip_{S}_Hand"] = [('frame', P[f"hdir{S}"].normalized(), palm, sx)]
            ops[f"J_Bip_{S}_UpperLeg"] = [('ik', P[f"foot{S}"], P[f"knee{S}"], f"J_Bip_{S}_LowerLeg", self.L1, self.L2, None)]
            fp, fy = P[f"foot{S}_r"]
            ops[f"J_Bip_{S}_Foot"] = [('world', eul(fp, 0, fy))]
            c = P[f"curl{S}"]
            for fn in self.FINGERS:
                for j, deg in ((1, 55), (2, 70), (3, 45)):
                    ops[f"J_Bip_{S}_{fn}{j}"] = [('rest', eul(0, sx * deg * c, 0))]
            for j, deg in ((1, 18), (2, 25), (3, 20)):
                ops[f"J_Bip_{S}_Thumb{j}"] = [('rest', eul(0, 0, -sx * deg * c))]
        return ops

    def solve(self, P):
        ops = self.ops_from_pose(P)
        M, dyn = {}, {}
        for n in self.order:
            p = self.parent[n]
            Minh = (M[p] @ self.rel[n]) if p else self.rest[n].copy()
            R = Minh.to_3x3()
            pos = Minh.translation.copy()
            for op in ops.get(n, []) + dyn.pop(n, []):
                k = op[0]
                if k == 'pos':
                    pos = op[1].copy()
                elif k == 'rest':
                    R = (R @ self.rrot_inv[n]) @ op[1].to_matrix() @ self.rrot[n]
                elif k == 'world':
                    R = op[1].to_matrix() @ self.rrot[n]
                elif k == 'aim':
                    q = (R @ Y).rotation_difference(op[1].normalized())
                    R = q.to_matrix() @ R
                    palm = op[2]
                    if palm is not None:            # 손바닥 방향에 맞춰 아래팔을 미리 비틀어 손목이 꼬이지 않게
                        ax = (R @ Y).normalized()
                        cur = (R @ self.rrot_inv[n]) @ Vector((0, 0, -1))
                        a = cur - ax * cur.dot(ax)
                        b = palm - ax * palm.dot(ax)
                        if a.length > 1e-4 and b.length > 1e-4:
                            ang = a.angle(b)
                            if a.cross(b).dot(ax) < 0:
                                ang = -ang
                            R = Matrix.Rotation(ang * 0.7, 3, ax) @ R
                elif k == 'ik':
                    _k, target, pole, lower, l1, l2, palm = op
                    E, T2 = self._two_bone(pos, target, l1, l2, pole)
                    q = (R @ Y).rotation_difference((E - pos).normalized())
                    R = q.to_matrix() @ R
                    dyn[lower] = [('aim', T2 - E, palm)]
                elif k == 'frame':
                    _k, f, nrm, sx = op
                    nrm = nrm - f * nrm.dot(f)
                    if nrm.length < 1e-5:
                        nrm = Vector((0, 0, -1)) - f * (-f.z)
                    nrm.normalize()
                    f0 = Vector((sx, 0, 0))
                    n0 = Vector((0, 0, -1))
                    A0 = Matrix((f0, n0, f0.cross(n0))).transposed()
                    A1 = Matrix((f, nrm, f.cross(nrm))).transposed()
                    R = (A1 @ A0.transposed()) @ self.rrot[n]
            M[n] = Matrix.Translation(pos) @ R.to_4x4()
        return M

    # ---------------------------------------------------------------- 키프레임
    def new_action(self, name):
        ad = self.arm.animation_data or self.arm.animation_data_create()
        old = bpy.data.actions.get(name)
        if old:
            bpy.data.actions.remove(old)
        ad.action = None
        self.prevq = {}
        self._pending = name
        for pb in self.arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)

    def key(self, M, frame):
        pbs = self.arm.pose.bones
        for n in self.keyed:
            p = self.parent[n]
            base = (M[p] @ self.rel[n]) if p else self.rest[n]
            B = base.inverted() @ M[n]
            q = B.to_quaternion()
            pq = self.prevq.get(n)
            if pq is not None and pq.dot(q) < 0:
                q.negate()
            self.prevq[n] = q.copy()
            pb = pbs[n]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            if n == "J_Bip_C_Hips":
                pb.location = B.translation
                pb.keyframe_insert("location", frame=frame)
        if getattr(self, "_pending", None):
            act = self.arm.animation_data.action
            act.name = self._pending
            act.use_fake_user = True
            self._pending = None

    def use_action(self, act):
        ad = self.arm.animation_data or self.arm.animation_data_create()
        ad.action = act
        slots = getattr(act, "slots", None)
        if slots and hasattr(ad, "action_slot"):
            try:
                ad.action_slot = slots[0]
            except Exception:
                pass


class Chains:
    """흔들림 사슬 스프링. 천은 '세상 기준으로 원래 늘어진 모양'으로 돌아가려 하고(up 비율), 바닥·다리·몸통을 뚫지 않는다."""
    FLOOR = 0.018

    def __init__(self, rig):
        self.rig = rig
        self.groups = []
        names = set(rig.order)
        defs = (("J_Sec_Skirt", "J_Bip_C_Hips", dict(stiff=0.16, drag=0.30, up=0.70, legs=True)),
                ("J_Sec_Veil", "J_Bip_C_UpperChest", dict(stiff=0.07, drag=0.20, up=0.85, legs=True)),
                ("J_Sec_HairLong", "J_Bip_C_Head", dict(stiff=0.09, drag=0.22, up=0.85, legs=True)))
        for prefix, root, prm in defs:
            firsts = sorted(n for n in names if n.startswith(prefix) and n.endswith("_1"))
            for f in firsts:
                stem = f[:-2]
                bones, i = [], 1
                while f"{stem}_{i}" in names:
                    bones.append(f"{stem}_{i}")
                    i += 1
                self.groups.append(dict(bones=bones, root=root, **prm))
        self.state = {}

    def reset(self):
        self.state = {}

    @staticmethod
    def _yaw_only(R, rrot_inv):
        C = R @ rrot_inv
        f = C @ Vector((0, -1, 0))
        if abs(f.z) > 0.7:
            # 누운 자세: 앞 방향이 수직이라 방위각을 못 구한다 → 머리 쪽 방향으로 대신 구한다
            u = C @ Vector((0, 0, 1))
            yaw = math.atan2(-u.x, u.y) if f.z > 0 else math.atan2(u.x, -u.y)
            return Matrix.Rotation(yaw, 3, 'Z')
        return Matrix.Rotation(math.atan2(f.x, -f.y), 3, 'Z')

    @staticmethod
    def _capsule(p, a, b, r):
        ab = b - a
        t = max(0.0, min(1.0, (p - a).dot(ab) / max(1e-9, ab.length_squared)))
        c = a + ab * t
        v = p - c
        d = v.length
        if d < r:
            return c + (v / d if d > 1e-6 else Vector((0, -1, 0))) * r
        return p

    def step(self, M):
        rig = self.rig
        t = lambda n: M[n].translation
        caps_leg = []
        for S in "LR":
            caps_leg.append((t(f"J_Bip_{S}_UpperLeg"), t(f"J_Bip_{S}_LowerLeg"), 0.090))
            caps_leg.append((t(f"J_Bip_{S}_LowerLeg"), t(f"J_Bip_{S}_Foot"), 0.065))
        caps_body = [(t("J_Bip_C_Hips"), t("J_Bip_C_UpperChest"), 0.135), (t("J_Bip_C_Hips"), t("J_Bip_C_Hips") + Vector((0, 0, -0.06)), 0.16)]
        for g in self.groups:
            yawM = self._yaw_only(M[g["root"]].to_3x3(), rig.rrot_inv[g["root"]])
            for n in g["bones"]:
                p = rig.parent[n]
                Minh = M[p] @ rig.rel[n]
                head = Minh.translation.copy()
                R = Minh.to_3x3()
                ln = rig.blen[n]
                d_inh = (R @ Y).normalized()
                d_up = (yawM @ (rig.rrot[n] @ Y)).normalized()
                d_rest = d_inh.lerp(d_up, g["up"]).normalized()
                rest_tail = head + d_rest * ln
                st = self.state.get(n)
                if st is None:
                    nxt = rest_tail
                    cur = rest_tail
                else:
                    prev, cur = st
                    nxt = cur + (cur - prev) * (1 - g["drag"]) + (rest_tail - cur) * g["stiff"]
                for _ in range(2):
                    d = nxt - head
                    nxt = head + (d.normalized() if d.length > 1e-6 else d_rest) * ln
                    for a, b, r in (caps_leg + caps_body if g["legs"] else caps_body):
                        nxt = self._capsule(nxt, a, b, r + 0.03)
                    if nxt.z < self.FLOOR:
                        dz = self.FLOOR - head.z
                        hv = Vector((nxt.x - head.x, nxt.y - head.y, 0))
                        if abs(dz) < ln:
                            hl = math.sqrt(ln * ln - dz * dz)
                            if hv.length < 1e-5:
                                hv = Vector((d_up.x, d_up.y, 0)) if Vector((d_up.x, d_up.y, 0)).length > 1e-4 else Vector((0, 1, 0))
                            hv = hv.normalized() * hl
                            nxt = Vector((head.x + hv.x, head.y + hv.y, self.FLOOR))
                        else:
                            nxt.z = self.FLOOR
                d = nxt - head
                nxt = head + (d.normalized() if d.length > 1e-6 else d_rest) * ln
                q = (R @ Y).rotation_difference((nxt - head).normalized())
                M[n] = Matrix.Translation(head) @ (q.to_matrix() @ R).to_4x4()
                self.state[n] = (cur.copy(), nxt.copy())
        return M


def bake(rig, chains, name, nframes, pose_fn, loop=False, preroll=24):
    """pose_fn(t초) → 포즈 명세. loop=True면 한 바퀴를 먼저 돌려 흔들림을 이어 붙인다."""
    rig.new_action(name)
    chains.reset()
    dur = nframes / FPS
    warm = nframes if loop else preroll
    for i in range(warm):
        tt = (i / FPS) if loop else 0.0
        chains.step(rig.solve(pose_fn(tt)))
    last = nframes if not loop else nframes          # 루프는 0..N(마지막 = 첫 프레임과 같은 포즈)
    for f in range(0, last + 1):
        tt = f / FPS
        if loop and f == nframes:
            tt = 0.0
        M = chains.step(rig.solve(pose_fn(tt)))
        rig.key(M, f)
    act = rig.arm.animation_data.action
    act["maou_loop"] = bool(loop)
    act["maou_frames"] = nframes
    return act
