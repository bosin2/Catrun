"""Sleep variant of SK_Maou_v3 without Veil_* meshes. Same export settings as step33 (source blend unchanged)."""
import bpy
OUT = "D:/Catrun/SourceArt/Tutorial/MaouBed20261207/SK_Maou_v3_NoVeil.fbx"
sc = bpy.context.scene
arm = [o for o in sc.objects if o.type == 'ARMATURE'][0]
meshes = [o for o in sc.objects if o.type == 'MESH']
for o in meshes:
    for m in o.modifiers:
        if m.name.startswith("Outline") or m.type == 'NODES':
            m.show_viewport = False; m.show_render = False
# sleeping: bake closed eyes into the face (the sleep clips carry no expression keys)
face = sc.objects["Face"]
SLEEP_KEYS = {"Fcl_EYE_Close": 1.0, "Fcl_EYE_Iris_Hide": 1.0, "Fcl_EYE_Highlight_Hide": 1.0}
kb = face.data.shape_keys.key_blocks
basis = [v.co.copy() for v in kb["Basis"].data]
co = [c.copy() for c in basis]
for name, w in SLEEP_KEYS.items():
    ref = kb[name].relative_key
    for i, d in enumerate(kb[name].data):
        co[i] += (d.co - ref.data[i].co) * w
face.shape_key_clear()
for i, v in enumerate(face.data.vertices):
    v.co = co[i]
face.data.update()
print("FACE_BAKED", face.data.shape_keys is None)
for o in sc.objects:
    o.select_set(o.type == 'ARMATURE' or (o.type == 'MESH' and not o.name.startswith("Veil")))
bpy.context.view_layer.objects.active = arm
print("EXPORT_OBJS", [o.name for o in sc.objects if o.select_get()])
bpy.ops.export_scene.fbx(filepath=OUT, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         use_mesh_modifiers=True, mesh_smooth_type='FACE', add_leaf_bones=False,
                         bake_anim=False, path_mode='COPY', embed_textures=False, use_armature_deform_only=False,
                         axis_forward='-Z', axis_up='Y')
print("NOVEIL_DONE")
