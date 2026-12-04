# Step 20: 사용자가 VRoid로 만든 아바타(VRM) 임포트 → 173cm 스케일 → 확인 렌더(원본 재질 + 클레이)
# 사용: blender.exe --background --python step20_vroid_import.py
import bpy, os, math, json
from mathutils import Vector

ROOT = r"C:\Users\whghk\Catrun"
VRM = os.path.join(ROOT, r"SourceArt\Maou\VRoid_User\Maou_VRoid_v1.vrm")
BLEND_DIR = os.path.join(ROOT, r"SourceArt\Maou\Blender")
OUT = os.path.join(ROOT, r"Saved\MaouModel\step20")
os.makedirs(OUT, exist_ok=True)
TARGET_H = 1.73

bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
addon_utils.enable("bl_ext.blender_org.vrm", default_set=True, persistent=True)
bpy.ops.import_scene.vrm(filepath=VRM)


def bbox(objs):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in objs:
        dg = bpy.context.evaluated_depsgraph_get()
        me = o.evaluated_get(dg).to_mesh()
        for v in me.vertices:
            w = o.matrix_world @ v.co
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
        o.evaluated_get(dg).to_mesh_clear()
    return mn, mx


meshes = [o for o in bpy.data.objects if o.type == 'MESH']
mn, mx = bbox(meshes)
H0 = mx.z - mn.z
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
k = TARGET_H / H0
arm.scale = (arm.scale[0] * k,) * 3
bpy.context.view_layer.update()
mn, mx = bbox(meshes)

info = {"orig_height": H0, "scale": k, "new_height": mx.z - mn.z, "objects": []}
for o in bpy.data.objects:
    e = {"name": o.name, "type": o.type}
    if o.type == 'MESH':
        e["verts"] = len(o.data.vertices)
        e["shape_keys"] = len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0
        e["materials"] = [m.name for m in o.data.materials if m]
    info["objects"].append(e)
with open(os.path.join(OUT, "import_info.json"), "w", encoding="utf-8") as f:
    json.dump(info, f, ensure_ascii=False, indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_20_VRoidBase.blend"))

sc = bpy.context.scene
c = (mn + mx) / 2; H = mx.z - mn.z
cd = bpy.data.cameras.new("C"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN')); sun.data.energy = 2.5
sun.rotation_euler = (math.radians(50), 0, math.radians(-25)); sc.collection.objects.link(sun)
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes.get("Background") or w.node_tree.nodes.new("ShaderNodeBackground")
bg.inputs[0].default_value = (0.5, 0.5, 0.52, 1); bg.inputs[1].default_value = 1.0
sc.view_settings.view_transform = 'Standard'


def shot(name, center, scale, ang, res):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.ortho_scale = scale
    a = math.radians(ang)
    pos = Vector((center.x + math.sin(a) * 6, center.y - math.cos(a) * 6, center.z))
    cam.location = pos; cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, name + ".png"); bpy.ops.render.render(write_still=True)


def views(prefix):
    for n, a in (("front", 0), ("q34", 35), ("side", 90), ("back", 180)):
        shot(f"{prefix}_{n}", c, H * 1.06, a, (640, 1100))
    shot(f"{prefix}_torso", Vector((0, c.y, mn.z + H * 0.66)), 0.6, 25, (900, 900))
    shot(f"{prefix}_face", Vector((0, c.y, mn.z + H * 0.90)), 0.36, 0, (800, 800))


# 1) 원본(MToon) 재질
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
views("tex")
# 2) 체형 확인용 클레이
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.85, 0.78, 0.74)
sh.show_cavity = True; sh.cavity_type = 'WORLD'
sh.background_type = 'VIEWPORT'; sh.background_color = (0.2, 0.2, 0.22)
for n, a in (("front", 0), ("q34", 35), ("side", 90)):
    shot(f"clay_{n}", c, H * 1.06, a, (640, 1100))
print("STEP20_DONE", H0, "->", mx.z - mn.z)
