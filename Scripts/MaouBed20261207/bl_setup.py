"""Shared setup: Maou Sleep_Loop pose placed in blanket-local space (Blender units), blanket imported."""
import bpy, math, mathutils
WORK = "D:/Catrun/SourceArt/Tutorial/MaouBed20261207/"
SC = "D:/Catrun/Saved/MaouBedSwap20261207/blender_"

def setup():
    arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
    act = bpy.data.actions["A_Maou_Sleep_Loop"]
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    arm.location = (0, 0.70, 0.0375)
    arm.rotation_mode = 'XYZ'
    arm.rotation_euler = (math.radians(8), 0, 0)
    arm.scale = (1.25, 1.25, 1.25)
    bpy.context.scene.frame_set(1)
    bpy.ops.import_scene.fbx(filepath=WORK + "SM_Blanket_DemonBed_A_export.fbx")
    bl = bpy.data.objects["SM_Blanket_DemonBed_A"]
    head = arm.matrix_world @ arm.pose.bones["J_Bip_C_Head"].head
    print("HEAD in blanket space", head, "(expect y~-1.26 z~0.249? sign check)")
    return arm, bl

def render(name, loc, target, lens=35, hide=()):
    sc = bpy.context.scene
    cam = bpy.data.objects.get("QCam")
    if not cam:
        cam = bpy.data.objects.new("QCam", bpy.data.cameras.new("QCam"))
        sc.collection.objects.link(cam)
    cam.location = loc
    d = mathutils.Vector(target) - mathutils.Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    cam.data.clip_start = 0.01
    sc.camera = cam
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.hide_render = o.name in hide
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_shadows = True
    sc.render.resolution_x, sc.render.resolution_y = 960, 600
    sc.render.filepath = SC + "bl_" + name + ".png"
    bpy.ops.render.render(write_still=True)
