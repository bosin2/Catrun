# 몸 검사용 클레이 렌더 (Workbench, 회색, 스튜디오 조명) + 와이어 오버레이 버전
# 사용: blender --background --python clay_render.py -- <blend파일명> <출력폴더> [wire]
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, args[0]))
OUT = args[1]; os.makedirs(OUT, exist_ok=True)
WIRE = len(args) > 2 and args[2] == "wire"
keep = {"MaouBody", "Face", "Hair001", "HairBackCap"}
for o in bpy.data.objects:
    if o.type == 'MESH' and o.name not in keep:
        o.hide_render = True
arm = bpy.data.objects["Armature"]
pose_apose(arm, down_deg=60)
sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.62, 0.62, 0.64)
sh.show_cavity = True; sh.cavity_type = 'BOTH'
sh.show_specular_highlight = False
sh.background_type = 'VIEWPORT'; sh.background_color = (0.16, 0.16, 0.17)
sc.view_settings.view_transform = 'Standard'
sc.render.resolution_x, sc.render.resolution_y = 720, 1280
if WIRE:
    b = bpy.data.objects["MaouBody"]
    w = b.copy(); w.data = b.data; sc.collection.objects.link(w)
    for m in list(w.modifiers):
        if m.type == 'SUBSURF':
            w.modifiers.remove(m)
    wm = w.modifiers.new("Wire", 'WIREFRAME'); wm.thickness = 0.0012; wm.use_replace = True
    mat = bpy.data.materials.new("wire"); mat.diffuse_color = (0.15, 0.15, 0.17, 1)
    w.data = b.data.copy(); w.data.materials.clear(); w.data.materials.append(mat)
    sh.color_type = 'MATERIAL'
    for o in (b, bpy.data.objects["Face"]):
        if not o.data.materials:
            continue
    bm_ = bpy.data.materials.new("clay"); bm_.diffuse_color = (0.62, 0.62, 0.64, 1)
    b.data.materials.clear(); b.data.materials.append(bm_)
cd = bpy.data.cameras.new("C"); cd.type = 'ORTHO'
cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
bpy.context.view_layer.update()
mn, mx = mesh_bbox([bpy.data.objects["MaouBody"], bpy.data.objects["Face"]])
c = (mn + mx) / 2; H = mx.z - mn.z
def shot(name, center, scale, ang, res=(720, 1280)):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.ortho_scale = scale
    a = math.radians(ang)
    pos = Vector((center.x + math.sin(a) * 6, center.y - math.cos(a) * 6, center.z))
    cam.location = pos; cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, name + ".png"); bpy.ops.render.render(write_still=True)
for n, a in (("front", 0), ("q34", 35), ("side", 90), ("back", 180)):
    shot(n, c, H * 1.08, a)
shot("torso", Vector((0, 0, mn.z + H * 0.68)), 0.62, 20, (900, 900))
shot("hips", Vector((0, 0, mn.z + H * 0.50)), 0.62, 140, (900, 900))
print("CLAY_DONE")
