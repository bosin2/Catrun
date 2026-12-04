# Step 05: 베일 2겹 (천 시뮬레이션으로 드레이프 → 적용) + 금테
# 1층: 정수리 → 앞은 코 위(눈가림), 옆·뒤는 팔꿈치 근처.  2층: 정수리 → 바닥, 앞은 열림.
import bpy, bmesh, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector, Matrix

OUT = os.path.join(ROOT, r"Saved\MaouModel\step05")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_03_Dress.blend"))
sys.argv = [a for a in sys.argv]  # noqa
import importlib.util
spec = importlib.util.spec_from_file_location("d4", os.path.join(os.path.dirname(__file__), "step04_dress.py"))
arm = bpy.data.objects["Armature"]; aw = arm.matrix_world
face = bpy.data.objects["Face"]; hair = bpy.data.objects["Hair001"]
pose_apose(arm)
bpy.context.view_layer.update()

fmn, fmx = mesh_bbox([face, hair])
HC = Vector(((fmn.x + fmx.x) / 2, (fmn.y + fmx.y) / 2 + 0.01, (fmn.z + fmx.z) / 2))
crown = fmx.z
RCAP = crown - HC.z + 0.014
print("HC", HC, "RCAP", RCAP)

M_VEIL1 = toon_material("M_Maou_Veil1", (0.16, 0.09, 0.20), (0.07, 0.04, 0.10), 0.3, alpha=0.94)
M_VEIL2 = toon_material("M_Maou_Veil2", (0.20, 0.12, 0.26), (0.09, 0.05, 0.13), 0.3, alpha=0.45)
M_GOLD = bpy.data.materials["M_Maou_Gold"]

PIN_FADE = 0.22
def veil_mesh(name, cols, ds, length_fn, radius_fn, open_front=0.0):
    """정수리 중심 극좌표 격자. length_fn(theta)->호 길이, radius_fn(u, theta)->캡 아래 반지름"""
    bm_ = bmesh.new()
    s_cap = RCAP * math.pi / 2
    top = bm_.verts.new(HC + Vector((0, 0, RCAP)))
    max_rows = int(max(length_fn(2 * math.pi * c / cols) for c in range(cols)) / ds) + 1
    grid = []
    pin = set([top.index])
    for c in range(cols):
        th = 2 * math.pi * c / cols     # 0 = 정면(-Y)
        d = Vector((math.sin(th), -math.cos(th), 0))
        L = length_fn(th)
        col = []
        for r in range(1, max_rows + 1):
            s = r * ds
            if s > L + 1e-6:
                col.append(None); continue
            if s <= s_cap:
                phi = s / RCAP
                p = HC + d * (RCAP * math.sin(phi)) + Vector((0, 0, RCAP * math.cos(phi)))
            else:
                u = s - s_cap
                p = HC + d * radius_fn(u, th) + Vector((0, 0, -u * 0.985))
            col.append(bm_.verts.new(p))
        grid.append(col)
    for c in range(cols):
        th_mid = 2 * math.pi * (c + 0.5) / cols
        a = (th_mid + math.pi) % (2 * math.pi) - math.pi
        for r in range(max_rows - 1):
            v00 = grid[c][r]; v01 = grid[c][r + 1]; v10 = grid[(c + 1) % cols][r]; v11 = grid[(c + 1) % cols][r + 1]
            s_mid = (r + 1.5) * ds
            if open_front and abs(a) < open_front and s_mid > s_cap + 0.10:
                continue
            if v00 and v01 and v10 and v11:
                bm_.faces.new((v00, v10, v11, v01))
            elif v00 and v10 and v01:
                bm_.faces.new((v00, v10, v01))
        if grid[c][0] and grid[(c + 1) % cols][0]:
            bm_.faces.new((top, grid[c][0], grid[(c + 1) % cols][0]))
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if not v.link_faces], context='VERTS')
    bm_.normal_update()
    me = bpy.data.meshes.new(name); bm_.to_mesh(me); bm_.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    pg = ob.vertex_groups.new(name="Pin")
    for v in me.vertices:
        dz = v.co.z - HC.z
        if dz > RCAP * 0.30:
            w = 1.0
        else:  # 캡 아래로 내려가며 부드럽게 풀림(얼굴 앞 형태 유지)
            w = max(0.0, 1.0 - (RCAP * 0.30 - dz) / PIN_FADE)
        if w > 0:
            pg.add([v.index], w, 'REPLACE')
    return ob

front_factor = lambda th: 0.5 * (1 + math.cos(th))  # 1=정면, 0=뒤
s_cap = RCAP * math.pi / 2
# 1층: 앞(눈가림) 짧게, 옆·뒤 길게
v1 = veil_mesh("Veil_1", 72, 0.012,
               lambda th: s_cap + 0.07 + 0.48 * (1 - front_factor(th)) ** 0.7,
               lambda u, th: RCAP + 0.10 * min(1, u / 0.25) ** 0.8 + 0.06 * max(0, u - 0.25))
# 2층: 바닥까지, 앞 열림
v2 = veil_mesh("Veil_2", 96, 0.016,
               lambda th: s_cap + (HC.z - 0.02) - 0.02 + 0.10 * (1 - front_factor(th)),
               lambda u, th: RCAP + 0.035 + 0.24 * min(1, u / 0.30) ** 0.8 + 0.30 * max(0, u - 0.30) / 1.3,
               open_front=math.radians(48))
v1.data.materials.append(M_VEIL1); v2.data.materials.append(M_VEIL2)

# ---- 충돌체 ----
col_names = ["MaouBody", "Face", "Hair001", "HairBackCap", "Hair_Long", "Dress_Bodice", "Dress_Skirt",
             "Dress_Sleeve_L", "Dress_Sleeve_R", "Choker"]
saved_sub = {}
for n in col_names:
    ob = bpy.data.objects.get(n)
    if not ob:
        continue
    for m in ob.modifiers:
        if m.type == 'SUBSURF':
            saved_sub[(n, m.name)] = m.levels; m.levels = 0
    cm = ob.modifiers.new("Collision", 'COLLISION')
    ob.collision.thickness_outer = 0.006
    ob.collision.cloth_friction = 8
# 베일1은 베일2 위에 오므로 베일2를 먼저 시뮬 → 베일1은 베일2도 충돌체로
sc = bpy.context.scene
sc.frame_start = 1; sc.frame_end = 50

def run_cloth(ob, frames=50, mass=0.15):
    cl = ob.modifiers.new("Cloth", 'CLOTH')
    st = cl.settings
    st.quality = 6; st.mass = mass
    st.tension_stiffness = 12; st.compression_stiffness = 12; st.shear_stiffness = 6
    st.bending_stiffness = 0.8; st.air_damping = 3.0; st.pin_stiffness = 1.0
    st.vertex_group_mass = "Pin"
    cl.collision_settings.use_collision = True
    cl.collision_settings.distance_min = 0.004
    cl.collision_settings.collision_quality = 3
    cl.point_cache.frame_start = 1; cl.point_cache.frame_end = frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="Cloth")
    sm = ob.modifiers.new("Smooth", 'SMOOTH'); sm.factor = 0.6; sm.iterations = 4
    bpy.ops.object.modifier_apply(modifier="Smooth")
    sc.frame_set(1)

run_cloth(v2, 55)
v2.modifiers.new("Collision", 'COLLISION'); v2.collision.thickness_outer = 0.004
run_cloth(v1, 45, mass=0.12)
# 충돌체 정리
for ob in bpy.data.objects:
    for m in list(ob.modifiers):
        if m.type == 'COLLISION':
            ob.modifiers.remove(m)
for (n, mn), lv in saved_sub.items():
    bpy.data.objects[n].modifiers[mn].levels = lv

# ---- 금테 + 바인딩 ----
sh_z = (aw @ arm.data.bones["J_Bip_C_UpperChest"].head_local).z
def veil_w(p):
    if p.z > HC.z - RCAP * 0.6:
        return {"J_Bip_C_Head": 1.0}
    if p.z > HC.z - RCAP * 1.6:
        t = (HC.z - RCAP * 0.6 - p.z) / RCAP
        return {"J_Bip_C_Head": 1 - t, "J_Bip_C_Neck": t}
    return {"J_Bip_C_UpperChest": 1.0}
spec.loader  # noqa
# step04 의 bind/add_trim 을 재사용하기 위해 간단히 재구현
from mathutils import kdtree
def bind(ob, wfn=None, src=None):
    if src is not None:
        sw = src.matrix_world; kd = kdtree.KDTree(len(src.data.vertices))
        for v in src.data.vertices:
            kd.insert(sw @ v.co, v.index)
        kd.balance(); names = {g.index: g.name for g in src.vertex_groups}
    for v in ob.data.vertices:
        p = ob.matrix_world @ v.co
        if src is not None:
            _, idx, _ = kd.find(p)
            ws = {names[g.group]: g.weight for g in src.data.vertices[idx].groups if names[g.group] != "Pin"}
        else:
            ws = wfn(p)
        for b, w in ws.items():
            g = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
            g.add([v.index], w, 'REPLACE')
    ob.parent = arm; ob.matrix_parent_inverse = aw.inverted()
    m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm
def tube_bm(bm_, pts, r, closed, seg=6):
    n = len(pts); rings = []; prev = None
    for i, p in enumerate(pts):
        a = pts[(i + 1) % n] if closed else pts[min(i + 1, n - 1)]
        b = pts[(i - 1) % n] if closed else pts[max(i - 1, 0)]
        t = (a - b).normalized()
        ref = prev if prev is not None else (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0)))
        nn = (ref - t * ref.dot(t)).normalized(); prev = nn; bb = t.cross(nn)
        rings.append([bm_.verts.new(p + (nn * math.cos(2 * math.pi * k / seg) + bb * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)])
    for i in range(n if closed else n - 1):
        r0 = rings[i]; r1 = rings[(i + 1) % n]
        for k in range(seg):
            bm_.faces.new((r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]))
def add_trim(src, name, r):
    bm0 = bmesh.new(); bm0.from_mesh(src.data)
    adj = {}
    for e in bm0.edges:
        if e.is_boundary:
            a, b = e.verts
            adj.setdefault(a.index, []).append(b.index); adj.setdefault(b.index, []).append(a.index)
    co = {v.index: src.matrix_world @ v.co for v in bm0.verts}; bm0.free()
    seen = set(); bm_ = bmesh.new()
    for s in adj:
        if s in seen:
            continue
        loop = [s]; seen.add(s); cur = s; prev = None
        while True:
            nxt = [x for x in adj[cur] if x != prev and x not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        if len(loop) > 6:
            pts = [co[i] for i in loop]
            for _ in range(5):
                n_ = len(pts)
                pts = [(pts[(i - 1) % n_] + pts[i] * 2 + pts[(i + 1) % n_]) / 4 for i in range(n_)]
            tube_bm(bm_, pts, r, s in adj[cur])
    me = bpy.data.meshes.new(name); bm_.to_mesh(me); bm_.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(M_GOLD)
    bind(ob, src=src)

for v in (v1, v2):
    bind(v, veil_w)
add_trim(v1, "Trim_Veil_1", 0.003)
add_trim(v2, "Trim_Veil_2", 0.0035)

# 포즈를 레스트로 되돌려 저장(베일 형태는 A포즈 드레이프 상태로 고정됨)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE'); bpy.ops.pose.select_all(action='SELECT'); bpy.ops.pose.transforms_clear()
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_04_Veil.blend"))
pose_apose(arm)
setup_render()
render_views(OUT)
render_closeup(os.path.join(OUT, "face.png"), HC + Vector((0, 0, -0.03)), 0.5, ang=0)
render_closeup(os.path.join(OUT, "face34.png"), HC + Vector((0, 0, -0.03)), 0.5, ang=35)
print("STEP05_DONE")
