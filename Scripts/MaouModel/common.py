# 공용 렌더/유틸 (Blender 5.2)
import bpy, os, math
from mathutils import Vector

ROOT = r"C:\Users\whghk\Catrun"
BLEND_DIR = os.path.join(ROOT, r"SourceArt\Maou\Blender")


def enable_vrm():
    import addon_utils
    addon_utils.enable("bl_ext.blender_org.vrm", default_set=True, persistent=True)


def mesh_bbox(objs):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for ob in objs:
        if ob.type != 'MESH' or ob.hide_render:
            continue
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    return mn, mx


def setup_render(res=(768, 1280)):
    sc = bpy.context.scene
    try:
        sc.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new("RenderWorld"); sc.world = w
    w.use_nodes = True
    bg = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if bg is None:
        nt = w.node_tree
        bg = nt.nodes.new("ShaderNodeBackground")
        outn = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None) or nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs[0], outn.inputs[0])
    bg.inputs[0].default_value = (0.09, 0.07, 0.11, 1)
    if "Sun" not in bpy.data.objects:
        sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
        sc.collection.objects.link(sun)
    if "Cam" not in bpy.data.objects:
        cd = bpy.data.cameras.new("Cam"); cd.type = 'ORTHO'
        cam = bpy.data.objects.new("Cam", cd); sc.collection.objects.link(cam)
    sc.camera = bpy.data.objects["Cam"]
    return sc


def render_views(out_dir, views=None, center=None, height=None, prefix=""):
    os.makedirs(out_dir, exist_ok=True)
    sc = bpy.context.scene; cam = sc.camera
    if center is None:
        mn, mx = mesh_bbox(bpy.data.objects)
        center = (mn + mx) / 2; height = mx.z - mn.z
    views = views or {"front": 0, "threequarter": 35, "side": 90, "back": 180}
    cam.data.ortho_scale = height * 1.12
    for name, ang in views.items():
        a = math.radians(ang)
        pos = Vector((center.x + math.sin(a) * 6, center.y - math.cos(a) * 6, center.z))
        cam.location = pos
        cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(out_dir, f"{prefix}{name}.png")
        bpy.ops.render.render(write_still=True)


def render_closeup(path, center, scale, ang=0, res=(768, 768)):
    sc = bpy.context.scene; cam = sc.camera
    old = (sc.render.resolution_x, sc.render.resolution_y)
    sc.render.resolution_x, sc.render.resolution_y = res
    cam.data.ortho_scale = scale
    a = math.radians(ang)
    pos = Vector((center.x + math.sin(a) * 6, center.y - math.cos(a) * 6, center.z))
    cam.location = pos
    cam.rotation_euler = (center - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    sc.render.resolution_x, sc.render.resolution_y = old


def toon_material(name, base, shade, shade_pos=0.25, alpha=1.0, emission_strength=1.0):
    """간단한 셀 셰이딩(2톤) 재질."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = mat.node_tree; nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.inputs[0].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].color = (*shade, 1)
    ramp.color_ramp.elements[1].position = shade_pos; ramp.color_ramp.elements[1].color = (*base, 1)
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[1].default_value = emission_strength
    nt.links.new(d.outputs[0], s2r.inputs[0]); nt.links.new(s2r.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], em.inputs[0])
    if alpha < 1.0:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader"); mix.inputs[0].default_value = alpha
        nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], o.inputs[0])
        try:
            mat.surface_render_method = 'BLENDED'
        except Exception:
            pass
        mat.use_backface_culling = False
    else:
        nt.links.new(em.outputs[0], o.inputs[0])
    return mat


def pose_apose(arm, down_deg=62, elbow_deg=8):
    """렌더용 A포즈(레스트는 T포즈 유지)."""
    from mathutils import Matrix
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    rw = arm.matrix_world
    def align(name, d):
        pb = arm.pose.bones[name]
        bpy.context.view_layer.update()
        cur = rw @ pb.matrix
        y = (cur.to_3x3() @ Vector((0, 1, 0))).normalized()
        q = y.rotation_difference(d.normalized())
        pb.matrix = rw.inverted() @ (Matrix.Translation(cur.translation) @ (q.to_matrix() @ cur.to_3x3()).to_4x4())
        bpy.context.view_layer.update()
    for S in "LR":
        sx = 1 if (rw @ arm.data.bones[f"J_Bip_{S}_UpperArm"].head_local).x > 0 else -1
        a = math.radians(down_deg); b = math.radians(down_deg + elbow_deg)
        align(f"J_Bip_{S}_UpperArm", Vector((sx * math.cos(a), 0, -math.sin(a))))
        align(f"J_Bip_{S}_LowerArm", Vector((sx * math.cos(b), -0.08, -math.sin(b))))
        align(f"J_Bip_{S}_Hand", Vector((sx * math.cos(b), -0.08, -math.sin(b))))
    bpy.ops.object.mode_set(mode='OBJECT')
