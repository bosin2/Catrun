"""MainMenu/Tutorial: replace the sleeping old Demon King with the latest Maou (veil-less sleep variant)
and swap the bed blanket for one draped over the new pose. Maps are backed up in
Saved/MaouBedSwap20261207/backup before running. Original SK_Maou_v3 / SM_Blanket_DemonBed_A are not modified.
Run: UnrealEditor-Cmd Catrun.uproject -run=pythonscript -script=<this>
"""
import json
import os
import unreal as u

SRC = "D:/Catrun/SourceArt/Tutorial/MaouBed20261207/"
DEST = "/Game/Characters/Maou/SleepBed_20261207"
SKEL = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3_Skeleton"
ANIM = "/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/A_Maou_Sleep_Loop"
MATS = "/Game/Characters/Maou/DeskMaterials_20261203/MI_DeskMaou_"
BEDDING_MAT = "/Game/Environment/Shared/Castle/Props/Bedding/DemonBed/Materials/M_BeddingSet"
MAPS = ["/Game/Maps/Tutorial", "/Game/Maps/MainMenu"]
OLD_LABEL = "SK_Tutorial_DemonKing_Sleeping"
NEW_LABEL = "SK_Tutorial_Maou_Sleeping"
BLANKET_LABEL = "SM_Tutorial_Blanket"
# relative to the old Demon King actor (which sits on the mattress at the bed centre):
# head on the pillow, head end lifted 8 degrees
OFFSET = u.Vector(56.0, 0.0, 3.0)
ROLL = 8.0
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
AT = u.AssetToolsHelpers.get_asset_tools()
R = {"maps": {}}


def task(fbx, name, opts):
    t = u.AssetImportTask()
    t.filename = SRC + fbx; t.destination_path = DEST; t.destination_name = name
    t.automated = True; t.replace_existing = True; t.save = False; t.options = opts
    return t


def setp(obj, **kw):
    for k, v in kw.items():
        obj.set_editor_property(k, v)


def import_assets():
    o = u.FbxImportUI()
    setp(o, automated_import_should_detect_type=False, import_as_skeletal=True, import_mesh=True,
         import_animations=False, import_materials=False, import_textures=False, create_physics_asset=False,
         skeleton=u.load_asset(SKEL))
    setp(o.get_editor_property("skeletal_mesh_import_data"), import_uniform_scale=1.0, convert_scene=True,
         convert_scene_unit=True, force_front_x_axis=False, import_meshes_in_bone_hierarchy=True,
         import_morph_targets=False, update_skeleton_reference_pose=False, use_t0_as_ref_pose=False,
         normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS, reorder_material_to_fbx_order=True)
    s = u.FbxImportUI()
    setp(s, automated_import_should_detect_type=False, import_as_skeletal=False, import_mesh=True,
         import_materials=False, import_textures=False, mesh_type_to_import=u.FBXImportType.FBXIT_STATIC_MESH)
    setp(s.get_editor_property("static_mesh_import_data"), convert_scene=True, convert_scene_unit=True,
         combine_meshes=True, normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
         generate_lightmap_u_vs=True, auto_generate_collision=False)
    AT.import_asset_tasks([task("SK_Maou_v3_NoVeil.fbx", "SK_Maou_v3_Sleep_NoVeil", o),
                           task("SM_Blanket_MaouBed.fbx", "SM_Blanket_MaouBed", s)])
    mesh = u.load_asset(DEST + "/SK_Maou_v3_Sleep_NoVeil")
    blanket = u.load_asset(DEST + "/SM_Blanket_MaouBed")
    assert mesh and blanket, (mesh, blanket)
    assert mesh.skeleton.get_path_name().startswith(SKEL), mesh.skeleton.get_path_name()
    # materials baked onto the new assets so the map only references them
    # struct array elements are copies: rebuild the arrays explicitly
    sm = list(mesh.get_editor_property("materials"))
    for i, s_ in enumerate(sm):
        n = str(s_.material_slot_name).replace(" (Instance)", "").replace("__Instance_", "")
        mi = u.load_asset(MATS + n)
        assert mi, n
        s_.set_editor_property("material_interface", mi)
        sm[i] = s_
    mesh.set_editor_property("materials", sm)
    bm = u.load_asset(BEDDING_MAT)
    st = list(blanket.get_editor_property("static_materials"))
    for i, s_ in enumerate(st):
        s_.set_editor_property("material_interface", bm)
        st[i] = s_
    blanket.set_editor_property("static_materials", st)
    for a, prop in ((mesh, "materials"), (blanket, "static_materials")):
        bad = [str(x.material_slot_name) for x in a.get_editor_property(prop)
               if not x.material_interface or "WorldGrid" in x.material_interface.get_path_name()]
        assert not bad, bad
    bb = blanket.get_bounds()
    R["blanket_bounds"] = [str(bb.origin), str(bb.box_extent)]
    R["mesh_slots"] = [str(s_.material_slot_name) for s_ in sm]
    for a in (mesh, blanket):
        assert u.EditorAssetLibrary.save_loaded_asset(a, False)
    return mesh, blanket


def apply_map(path, mesh, blanket):
    assert u.EditorLoadingAndSavingUtils.load_map(path)
    acts = ACT.get_all_level_actors()
    old = [a for a in acts if a.get_actor_label() == OLD_LABEL]
    bl = [a for a in acts if a.get_actor_label() == BLANKET_LABEL]
    assert len(old) == 1 and len(bl) == 1, (path, len(old), len(bl))
    old = old[0]
    base = old.get_actor_location()
    rot = old.get_actor_rotation()
    folder = old.get_folder_path()
    for a in acts:
        if a.get_actor_label() == NEW_LABEL:
            ACT.destroy_actor(a)
    loc = base + OFFSET
    a = ACT.spawn_actor_from_class(u.SkeletalMeshActor, loc, u.Rotator(ROLL, rot.pitch, rot.yaw))
    a.set_actor_label(NEW_LABEL)
    a.set_folder_path(folder)
    c = a.skeletal_mesh_component
    c.set_skeletal_mesh_asset(mesh)
    c.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE)
    d = c.get_editor_property("animation_data")
    d.set_editor_property("anim_to_play", u.load_asset(ANIM))
    d.set_editor_property("saved_looping", True)
    d.set_editor_property("saved_playing", True)
    c.set_editor_property("animation_data", d)
    c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    a.set_actor_enable_collision(False)
    # keep old collision behaviour of the bed area (old king had none either?) - record it
    R["maps"][path] = {"old_collision": old.get_actor_enable_collision(), "new_loc": str(loc),
                       "old_blanket_mesh": bl[0].static_mesh_component.static_mesh.get_path_name()}
    ACT.destroy_actor(old)
    bl[0].static_mesh_component.set_static_mesh(blanket)
    # anything resting on/around the bed, for review
    R["maps"][path]["near_bed"] = [(x.get_actor_label(), x.get_class().get_name(), str(x.get_actor_location()))
                                   for x in ACT.get_all_level_actors()
                                   if abs(x.get_actor_location().x - 200) < 200 and abs(x.get_actor_location().y + 250) < 130
                                   and x.get_actor_location().z > 40]
    import time
    for attempt in range(60):  # another editor may briefly hold the .umap (MainMenu is the startup map)
        if u.EditorLoadingAndSavingUtils.save_map(u.EditorLevelLibrary.get_editor_world(), path):
            R["maps"][path]["save_attempts"] = attempt + 1
            break
        time.sleep(10)
    else:
        raise RuntimeError("save failed: " + path)


import sys
mesh, blanket = import_assets()
if "--assets-only" not in sys.argv and os.environ.get("MAOUBED_ASSETS_ONLY") != "1":
    for p in MAPS:
        apply_map(p, mesh, blanket)
print("MAOUBED_REPORT " + json.dumps(R, ensure_ascii=False))
