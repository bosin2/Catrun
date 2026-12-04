# 모션 검수 시트: 동작마다 몇 프레임을 뽑아 한 줄로 렌더한다.
# 사용: blender --background Maou_40_Anim.blend --python anim_sheet.py -- <out_dir> [angle=35] [frames_per_action=6] [action 이름들...]
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from maou_anim import Rig
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = args[0]
ANG = float(args[1]) if len(args) > 1 else 35.0
NF = int(args[2]) if len(args) > 2 else 6
ONLY = args[3:]
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]
rig = Rig(arm)
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
try:
    sc.eevee.taa_render_samples = 24
except AttributeError:
    pass
sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new("W_anim")
sc.world = w
w.use_nodes = True
bg = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None)
bg.inputs[0].default_value = (0.42, 0.40, 0.46, 1)
for o in list(bpy.data.objects):
    if o.type in ('LIGHT', 'CAMERA'):
        bpy.data.objects.remove(o, do_unlink=True)
cd = bpy.data.cameras.new("cam_a")
cd.type = 'ORTHO'
_cam = [float(x) for x in os.environ.get('MAOU_CAM', '0.92,0.6,2.25').split(',')]      # 조준 높이, 카메라 올림, 화면 폭
cd.ortho_scale = _cam[2]
cam = bpy.data.objects.new("cam_a", cd)
sc.collection.objects.link(cam)
sc.camera = cam
sun = bpy.data.objects.new("Sun_a", bpy.data.lights.new("Sun_a", 'SUN'))
sun.data.energy = 3.2
sc.collection.objects.link(sun)
c = Vector((0, 0.0, _cam[0]))
r = math.radians(ANG)
pos = Vector((c.x + math.sin(r) * 6, c.y - math.cos(r) * 6, c.z + _cam[1]))
cam.location = pos
cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
lr = r - math.radians(35)
lp = Vector((math.sin(lr), -math.cos(lr), 0.9))
sun.rotation_euler = (Vector((0, 0, 0)) - lp).to_track_quat('-Z', 'Y').to_euler()
_k = float(os.environ.get('MAOU_RES', '1'))
sc.render.resolution_x, sc.render.resolution_y = int(380 * _k), int(420 * _k)
acts = sorted((a for a in bpy.data.actions if a.name.startswith("A_Maou_")), key=lambda a: a.name)
for act in acts:
    short = act.name.replace("A_Maou_", "")
    if ONLY and short not in ONLY:
        continue
    rig.use_action(act)
    n = int(act.get("maou_frames", 60))
    last = n - 1 if act.get("maou_loop") else n
    for k in range(NF):
        f = round(last * k / (NF - 1))
        sc.frame_set(f)
        sc.render.filepath = os.path.join(OUT, f"{short}_{k}.png")
        bpy.ops.render.render(write_still=True)
    print("SHEET_ROW", short, n)
print("ANIM_SHEET_DONE")
