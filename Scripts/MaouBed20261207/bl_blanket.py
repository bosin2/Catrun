"""Heightfield drape: new blanket fitted over Maou's Sleep_Loop pose (blanket-local space)."""
import sys, math, bpy, bmesh, mathutils
import numpy as np
from mathutils.bvhtree import BVHTree
sys.path.insert(0, "D:/Catrun/Scripts/MaouBed20261207")
import bl_setup as S
P = dict(top=1.03, foot=-1.80, half=1.03, cell=0.02, clear=0.025, slope=0.6, base=0.012,
         cuff=0.13, thick=0.02, blur=5)
arm, old = S.setup()
dg = bpy.context.evaluated_depsgraph_get()
KEEP = ("Body", "Dress_", "Sleeve_", "Shoe", "Garter")
verts, polys = [], []
for o in bpy.data.objects:
    if o.type != 'MESH' or o.parent != arm or not o.name.startswith(KEEP):
        continue
    me = o.evaluated_get(dg).to_mesh()
    off = len(verts)
    verts += [o.matrix_world @ v.co for v in me.vertices]
    polys += [[off + i for i in p.vertices] for p in me.polygons]
    o.evaluated_get(dg).to_mesh_clear()
bvh = BVHTree.FromPolygons(verts, polys)
xs = np.arange(-P["half"], P["half"] + 1e-6, P["cell"])
ys = np.arange(P["foot"], P["top"] + 1e-6, P["cell"])
H = np.zeros((len(ys), len(xs)))
down = mathutils.Vector((0, 0, -1))
for j, y in enumerate(ys):
    for i, x in enumerate(xs):
        hit = bvh.ray_cast(mathutils.Vector((x, y, 2.0)), down)
        if hit[0] is not None and hit[0].z > 0.02:
            H[j, i] = hit[0].z + P["clear"]
# splat every body vertex too: thin vertical pieces (skirt flaps) slip between rays
for v in verts:
    i = int(round((v.x + P["half"]) / P["cell"])); j = int(round((v.y - P["foot"]) / P["cell"]))
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            if 0 <= j + dj < len(ys) and 0 <= i + di < len(xs) and v.z > 0.0:
                H[j + dj, i + di] = max(H[j + dj, i + di], v.z + P["clear"] + 0.01)
Hb = H.copy()
# soft max-blur so thin features (hands, toes) read as a bump, not a spike
def blur(A, n):
    for _ in range(n):
        B = A.copy()
        B[1:-1, 1:-1] = (A[1:-1, 1:-1] * 4 + A[:-2, 1:-1] + A[2:, 1:-1] + A[1:-1, :-2] + A[1:-1, 2:]) / 8
        A = B
    return A
H = np.maximum(H, blur(H, 2))
# chamfer dilation: cloth falls from the body to the mattress with a limited slope
d1, d2 = P["slope"] * P["cell"], P["slope"] * P["cell"] * 1.4142
for _ in range(40):
    G = H.copy()
    G[1:, :] = np.maximum(G[1:, :], H[:-1, :] - d1); G[:-1, :] = np.maximum(G[:-1, :], H[1:, :] - d1)
    G[:, 1:] = np.maximum(G[:, 1:], H[:, :-1] - d1); G[:, :-1] = np.maximum(G[:, :-1], H[:, 1:] - d1)
    G[1:, 1:] = np.maximum(G[1:, 1:], H[:-1, :-1] - d2); G[:-1, :-1] = np.maximum(G[:-1, :-1], H[1:, 1:] - d2)
    G[1:, :-1] = np.maximum(G[1:, :-1], H[:-1, 1:] - d2); G[:-1, 1:] = np.maximum(G[:-1, 1:], H[1:, :-1] - d2)
    H = G
# bunched blanket where the player cat lies (BP_Cat_Player at world (170,-215), capsule bottom z102)
CAT = (0.4375, -0.375); PILE_TOP = 0.37; PILE_R = 0.30
X0, Y0 = np.meshgrid(xs, ys)
dd = np.hypot((X0 - CAT[0]) / 1.0, (Y0 - CAT[1]) / 1.25) / PILE_R
pile = PILE_TOP * np.where(dd < 1, 0.5 + 0.5 * np.cos(np.pi * np.clip(dd, 0, 1) ** 1.6), 0)
pile *= 1 + 0.06 * np.sin(np.arctan2(Y0 - CAT[1], X0 - CAT[0]) * 5)
H = np.maximum(H, pile)
H = blur(H, P["blur"] * 3)
# gentle cloth folds on the flat part, fading where it lies over the body
X, Y = np.meshgrid(xs, ys)
fold = 0.012 * np.sin(X * 9.0 + np.sin(Y * 2.3) * 1.5) * np.clip(1 - H / 0.12, 0, 1) * np.clip((np.abs(X) - 0.25) / 0.3, 0, 1)
fold += 0.006 * np.sin(Y * 7.0 + X * 2.0)
H = np.maximum(H + fold, 0) + P["base"]
# edges settle onto the mattress
edge = np.clip((P["half"] - np.abs(X)) / 0.10, 0, 1)
H = P["base"] + (H - P["base"]) * (0.35 + 0.65 * edge)
def blur2(A, n):
    for _ in range(n):
        B = A.copy()
        B[1:-1, 1:-1] = (A[1:-1, 1:-1] * 4 + A[:-2, 1:-1] + A[2:, 1:-1] + A[1:-1, :-2] + A[1:-1, 2:]) / 8
        A = B
    return A
# whatever of the body reaches the edge stays covered (tent over it), then soften once more
Hc = np.maximum(Hb, blur2(Hb, 2)) + 0.008
H = np.maximum(H, Hc)
H = np.maximum(blur2(H, 3), Hc)
viol = []
for v in verts:
    i = int(round((v.x + P["half"]) / P["cell"])); j = int(round((v.y - P["foot"]) / P["cell"]))
    if 0 <= j < len(ys) and 0 <= i < len(xs):
        if v.z > H[j, i] - 0.004 and v.y < P["top"] - 0.02:
            viol.append((round(v.x, 3), round(v.y, 3), round(v.z, 3), round(H[j, i], 3)))
    elif v.z > 0.0 and v.y < P["top"]:
        viol.append(("OUT", round(v.x, 3), round(v.y, 3), round(v.z, 3)))
print("VIOL", len(viol), viol[:12])
print("H max", H.max(), "body cells", int((H > 0.1).sum()))
# build mesh: main sheet + turned-down cuff band folded back over the top edge
bm = bm_ = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
nx, ny = len(xs), len(ys)
grid = [[bm.verts.new((xs[i], ys[j], H[j, i])) for i in range(nx)] for j in range(ny)]
# bedding atlas (T_BeddingSet_*): squares that lie fully inside the old blanket's islands
def UV(x, y):  # main sheet -> slot 0 top-surface island
    return (0.330 + (x + 1.0) / 2.0 * 0.105, 0.072 + (y + 1.85) / 2.95 * 0.105)
def UV1(x, t):  # cuff band -> slot 1 island
    return (0.012 + (x + 1.0) / 2.0 * 0.036, 0.457 + min(max(t, 0.0), 1.0) * 0.036)
def quad(a, b, c, d, mat, uvs):
    f = bm.faces.new((a, b, c, d)); f.material_index = mat
    for l, uv in zip(f.loops, uvs): l[uvl].uv = uv
    return f
for j in range(ny - 1):
    for i in range(nx - 1):
        quad(grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i], 0,
             [UV(xs[i], ys[j]), UV(xs[i + 1], ys[j]), UV(xs[i + 1], ys[j + 1]), UV(xs[i], ys[j + 1])])
# cuff: round-over at the top edge then a band lying back on the sheet
nc = int(P["cuff"] / P["cell"])
rows = [grid[ny - 1]]
r = 0.018
for k, ang in enumerate((60, 120, 180)):
    a = math.radians(ang)
    rows.append([bm.verts.new((xs[i], ys[-1] + r * math.sin(a), H[-1, i] + r * (1 - math.cos(a)))) for i in range(nx)])
for k in range(1, nc + 1):
    jj = ny - 1 - k
    rows.append([bm.verts.new((xs[i], ys[jj], H[jj, i] + 2 * r - 0.004 * k / nc)) for i in range(nx)])
for k in range(len(rows) - 1):
    for i in range(nx - 1):
        quad(rows[k + 1][i], rows[k + 1][i + 1], rows[k][i + 1], rows[k][i], 1,
             [UV1(xs[i], k / len(rows)), UV1(xs[i + 1], k / len(rows)), UV1(xs[i + 1], (k + 1) / len(rows)), UV1(xs[i], (k + 1) / len(rows))])
me = bpy.data.meshes.new("SM_Blanket_MaouBed"); bm.to_mesh(me); bm.free()
cl = bpy.data.objects.new("SM_Blanket_MaouBed", me); bpy.context.scene.collection.objects.link(cl)
for m in old.data.materials:
    me.materials.append(m)
so = cl.modifiers.new("solid", 'SOLIDIFY'); so.thickness = P["thick"]; so.offset = -1.0; so.use_even_offset = True
so.material_offset_rim = 1
bpy.context.view_layer.objects.active = cl
bpy.ops.object.modifier_apply(modifier="solid")
for p in cl.data.polygons: p.use_smooth = True
print("BLANKET_NEW verts", len(cl.data.vertices), "faces", len(cl.data.polygons), "z", min(v.co.z for v in cl.data.vertices), max(v.co.z for v in cl.data.vertices))
HIDE = ("SM_Blanket_DemonBed_A", "Veil")
def R(n, *a, **k):
    for o in bpy.data.objects:
        if o.type == 'MESH': o.hide_render = any(h in o.name for h in HIDE)
    S.render(n, *a, **k)
orig = S.render
def render2(name, loc, target, lens=35, hide=()):
    sc = bpy.context.scene
    cam = bpy.data.objects.get("QCam") or bpy.data.objects.new("QCam", bpy.data.cameras.new("QCam"))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    cam.location = loc; d = mathutils.Vector(target) - mathutils.Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = lens; sc.camera = cam
    for o in bpy.data.objects:
        if o.type == 'MESH': o.hide_render = any(h in o.name for h in HIDE)
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'; sc.display.shading.show_shadows = True
    sc.render.resolution_x, sc.render.resolution_y = 960, 600
    sc.render.filepath = S.SC + "bl_" + name + ".png"; bpy.ops.render.render(write_still=True)
render2("new_side", (3.2, -0.2, 1.0), (0, -0.2, 0.2))
render2("new_foot", (0.9, -3.4, 1.6), (0, 0.2, 0.25))
render2("new_head", (1.4, 2.2, 1.2), (0, 0.6, 0.15))
render2("new_cat", (1.9, -1.6, 1.0), (0.3, -0.3, 0.2))
render2("new_top", (0, -0.4, 4.5), (0, -0.39, 0))
bpy.ops.wm.save_as_mainfile(filepath=S.WORK + "MaouBed_Blanket_20261207.blend")
bpy.ops.object.select_all(action='DESELECT'); cl.select_set(True); bpy.context.view_layer.objects.active = cl
bpy.ops.export_scene.fbx(filepath=S.WORK + "SM_Blanket_MaouBed.fbx", use_selection=True, object_types={'MESH'},
                         mesh_smooth_type='FACE', add_leaf_bones=False, bake_anim=False)
print("EXPORTED")
