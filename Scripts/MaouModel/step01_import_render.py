# Step 01: VRM 베이스 임포트 + 정면/측면/3/4 확인 렌더 (Blender 5.2 --background)
# 사용: blender.exe --background --python step01_import_render.py
import bpy, os, math, json, sys
from mathutils import Vector

ROOT = r"C:\Users\whghk\Catrun"
VRM = os.path.join(ROOT, r"SourceArt\Maou\CC0_VRoid\AvatarSample_D_Darkness.vrm")
BLEND_DIR = os.path.join(ROOT, r"SourceArt\Maou\Blender")
OUT = os.path.join(ROOT, r"Saved\MaouModel\step01")
os.makedirs(BLEND_DIR, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
for mod in ("bl_ext.blender_org.vrm",):
    addon_utils.enable(mod, default_set=True, persistent=True)

bpy.ops.import_scene.vrm(filepath=VRM)

info = {"objects": []}
mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
for ob in bpy.data.objects:
    e = {"name": ob.name, "type": ob.type}
    if ob.type == 'MESH':
        e["verts"] = len(ob.data.vertices)
        e["shape_keys"] = [k.name for k in ob.data.shape_keys.key_blocks] if ob.data.shape_keys else []
        e["materials"] = [m.name for m in ob.data.materials if m]
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    if ob.type == 'ARMATURE':
        e["bones"] = len(ob.data.bones)
        e["bone_names"] = [b.name for b in ob.data.bones][:80]
    info["objects"].append(e)
info["bbox_min"] = list(mn); info["bbox_max"] = list(mx)
with open(os.path.join(OUT, "import_info.json"), "w", encoding="utf-8") as f:
    json.dump(info, f, ensure_ascii=False, indent=1)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_00_BaseImport.blend"))

# ---- 렌더 세팅 ----
sc = bpy.context.scene
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x = 768
sc.render.resolution_y = 1280
sc.render.film_transparent = False
sc.view_settings.view_transform = 'Standard'
world = bpy.data.worlds.new("W"); sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.09, 0.07, 0.11, 1); bg.inputs[1].default_value = 1.0

center = (mn + mx) / 2
h = mx.z - mn.z
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
sc.collection.objects.link(sun)

cam_data = bpy.data.cameras.new("Cam"); cam_data.type = 'ORTHO'
cam_data.ortho_scale = h * 1.12
cam = bpy.data.objects.new("Cam", cam_data); sc.collection.objects.link(cam)
sc.camera = cam

views = {"front": 0, "side": 90, "threequarter": 35, "back": 180}
dist = 6.0
for name, ang in views.items():
    a = math.radians(ang)
    # 모델 정면 = -Y 가정
    pos = Vector((math.sin(a) * dist, -math.cos(a) * dist, center.z))
    cam.location = pos
    d = Vector((center.x, center.y, center.z)) - pos
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, f"{name}.png")
    bpy.ops.render.render(write_still=True)

# 얼굴 클로즈업
cam_data.ortho_scale = 0.45
cam.location = Vector((center.x, -dist, mx.z - 0.15))
cam.rotation_euler = (math.radians(90), 0, 0)
sc.render.resolution_x = 768; sc.render.resolution_y = 768
sc.render.filepath = os.path.join(OUT, "face.png")
bpy.ops.render.render(write_still=True)
print("STEP01_DONE", h)
