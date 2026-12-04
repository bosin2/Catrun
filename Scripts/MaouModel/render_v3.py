# v3 검수 렌더: A포즈로 전신 4방향 + 클로즈업
# 사용: blender --background <file.blend> --python render_v3.py -- <out_dir> [shots: full,head,torso,leg,sleeve]
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
from maou_lib import pose_apose
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = args[0]
SHOTS = (args[1] if len(args) > 1 else "full,head,torso").split(",")
POSE = (args[2] if len(args) > 2 else "A")
HIDE = tuple(x for x in (args[3] if len(args) > 3 else "").split(",") if x)
PREFIX = args[4] if len(args) > 4 else ""
os.makedirs(OUT, exist_ok=True)
for o in bpy.data.objects:
    if HIDE and o.name.startswith(HIDE):
        o.hide_render = True
sc = bpy.context.scene
arm = bpy.data.objects["Armature"]
if POSE == "A":
    pose_apose(arm, down_deg=73, elbow_deg=11)      # 팔을 자연스럽게 내린 자세(레스트는 T포즈 그대로)
EXTRA = args[5] if len(args) > 5 else ""
if EXTRA:
    exec(compile(open(EXTRA, encoding="utf-8").read(), EXTRA, "exec"))      # 검수용 추가 포즈
try:
    sc.render.engine = 'BLENDER_EEVEE'
except TypeError:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.view_settings.view_transform = 'Standard'
try:
    sc.eevee.taa_render_samples = 128      # 디더 투명(베일) 노이즈 줄이기
except AttributeError:
    pass
sc.render.film_transparent = False
w = bpy.data.worlds.new("W_v3")
sc.world = w
w.use_nodes = True
nt = w.node_tree
bg = next((n for n in nt.nodes if n.type == 'BACKGROUND'), None) or nt.nodes.new("ShaderNodeBackground")
outn = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None) or nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(bg.outputs[0], outn.inputs[0])
bg.inputs[0].default_value = (0.42, 0.40, 0.46, 1)
bg.inputs[1].default_value = 1.0
for o in list(bpy.data.objects):
    if o.type in ('LIGHT', 'CAMERA'):
        bpy.data.objects.remove(o, do_unlink=True)
cd = bpy.data.cameras.new("cam_v3")
cd.type = 'ORTHO'
cam = bpy.data.objects.new("cam_v3", cd)
sc.collection.objects.link(cam)
sc.camera = cam
sun = bpy.data.objects.new("Sun_v3", bpy.data.lights.new("Sun_v3", 'SUN'))
sun.data.energy = 3.2
sc.collection.objects.link(sun)


def shot(name, c, scale, ang, res, elev=0.0):
    sc.render.resolution_x, sc.render.resolution_y = res
    cd.ortho_scale = scale
    r = math.radians(ang)
    e = math.radians(elev)
    pos = Vector((c.x + math.sin(r) * 6 * math.cos(e), c.y - math.cos(r) * 6 * math.cos(e), c.z + 6 * math.sin(e)))
    cam.location = pos
    cam.rotation_euler = (c - pos).to_track_quat('-Z', 'Y').to_euler()
    # 빛은 카메라 왼쪽 위에서
    lr = r - math.radians(35)
    lp = Vector((math.sin(lr), -math.cos(lr), 0.9))
    sun.rotation_euler = (Vector((0, 0, 0)) - lp).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(OUT, PREFIX + name + ".png")
    bpy.ops.render.render(write_still=True)


FULL = (Vector((0, 0.05, 0.89)), 1.95, (620, 1140))
if "full" in SHOTS:
    for n, a in (("front", 0), ("q34", 35), ("side", 90), ("back", 180)):
        shot("full_" + n, FULL[0], FULL[1], a, FULL[2])
if "head" in SHOTS:
    for n, a in (("front", 0), ("side", 90), ("back", 180), ("q34", 35)):
        shot("head_" + n, Vector((0, 0.03, 1.60)), 0.52, a, (640, 640))
if "face" in SHOTS:
    for n, a in (("front", 0), ("q34", 28)):
        shot("face_" + n, Vector((0, 0.0, 1.578)), 0.22, a, (640, 640))
if "torso" in SHOTS:
    for n, a in (("front", 0), ("q34", 35), ("side", 90), ("back", 180)):
        shot("torso_" + n, Vector((0, 0.0, 1.25)), 0.72, a, (640, 720))
if "leg" in SHOTS:
    for n, a in (("front", 0), ("q34", 35), ("side", 90)):
        shot("leg_" + n, Vector((0, 0.0, 0.50)), 1.10, a, (640, 800))
if "sleeve" in SHOTS:
    for n, a in (("front", 0), ("side", 90), ("back", 180)):
        shot("sleeve_" + n, Vector((0.28, 0.0, 1.10)), 0.80, a, (640, 720))
if "foot" in SHOTS:
    for n, a in (("front", 0), ("q34", 40), ("side", 90)):
        shot("foot_" + n, Vector((0, -0.02, 0.10)), 0.42, a, (700, 500), elev=8)
if "neck" in SHOTS:
    for n, a in (("side", 90), ("bq", 145), ("back", 180)):
        shot("neck_" + n, Vector((0, 0.03, 1.48)), 0.26, a, (640, 560))
if "hip" in SHOTS:
    for n, a in (("bq", 145), ("back", 180)):
        shot("hip_" + n, Vector((0, 0.03, 1.15)), 0.60, a, (640, 640))
print("RENDER_DONE")
