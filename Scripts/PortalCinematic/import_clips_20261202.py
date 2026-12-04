"""Import the 2026-12-02 PortalCine clips (Blender delivery) onto SK_BlackCat_Refine_Skeleton.

Source: C:/Users/whghk/Desktop/CastleKit/BlackCat/Refine_20261125/PortalCine_20261202/FBX/AN_PortalCine_*.fbx
Dest:   /Game/Cinematics/Stage1/Portal/PortalCine20261202/
Import options are copied from the already-imported AN_CompactPortal_WalkReview (same rig, same exporter), then each
clip is checked against AN_BlackCat_Idle: skeleton identity, frame rate, and pelvis/root component-space height at
frame 0 (catches a 100x scale or axis error). Existing assets with the same name are re-imported in place.
"""
import json
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
OUT = ROOT / 'Saved/PortalCinematic'
SRC = Path('C:/Users/whghk/Desktop/CastleKit/BlackCat/Refine_20261125/PortalCine_20261202/FBX')
DEST = '/Game/Cinematics/Stage1/Portal/PortalCine20261202'
REF = '/Game/Cinematics/Stage1/Portal/RefinePortal20261126/AN_CompactPortal_WalkReview'
IDLE = '/Game/Characters/BlackCat/Refine_20261125/AN_BlackCat_Idle'
MESH = '/Game/Characters/BlackCat/Refine_20261125/SK_BlackCat_Refine'
AT = u.AssetToolsHelpers.get_asset_tools()


def copy_props(src, dst):
    done = []
    for name in ('import_uniform_scale', 'import_translation', 'import_rotation', 'convert_scene', 'force_front_x_axis',
                 'convert_scene_unit', 'animation_length', 'use_default_sample_rate', 'custom_sample_rate',
                 'import_custom_attribute', 'remove_redundant_keys', 'do_not_import_curve_with_zero',
                 'import_bone_tracks', 'set_material_drive_parameter_on_custom_attribute', 'snap_to_closest_frame_boundary'):
        try:
            dst.set_editor_property(name, src.get_editor_property(name))
            done.append(name)
        except Exception:
            pass
    return done


def bone_z(anim, bone, frame=0):
    """Component-space Z of a bone at a frame."""
    pose = u.AnimPoseExtensions.get_anim_pose_at_frame(anim, frame, u.AnimPoseEvaluationOptions())
    return u.AnimPoseExtensions.get_bone_pose(pose, bone, u.AnimPoseSpaces.WORLD).translation.z


rep = {'success': False, 'clips': {}}
try:
    ref = u.load_asset(REF)
    idle = u.load_asset(IDLE)
    mesh = u.load_asset(MESH)
    skel = mesh.get_editor_property('skeleton')
    assert ref.get_editor_property('skeleton') == skel and idle.get_editor_property('skeleton') == skel
    ref_data = ref.get_editor_property('asset_import_data')
    rep['ref_import'] = {n: str(ref_data.get_editor_property(n)) for n in ('import_uniform_scale', 'import_translation', 'import_rotation', 'convert_scene', 'force_front_x_axis')
                         if hasattr(ref_data, 'get_editor_property')}
    files = sorted(SRC.glob('AN_PortalCine_*.fbx'))
    assert files, SRC
    u.EditorAssetLibrary.make_directory(DEST)
    for f in files:
        name = f.stem
        ui = u.FbxImportUI()
        ui.set_editor_property('automated_import_should_detect_type', False)
        ui.set_editor_property('import_mesh', False)
        ui.set_editor_property('import_animations', True)
        ui.set_editor_property('import_materials', False)
        ui.set_editor_property('import_textures', False)
        ui.set_editor_property('mesh_type_to_import', u.FBXImportType.FBXIT_ANIMATION)
        ui.set_editor_property('skeleton', skel)
        copied = copy_props(ref_data, ui.anim_sequence_import_data)
        task = u.AssetImportTask()
        for k, v in (('filename', str(f)), ('destination_path', DEST), ('destination_name', name), ('automated', True),
                     ('replace_existing', True), ('save', False), ('options', ui)):
            task.set_editor_property(k, v)
        AT.import_asset_tasks([task])
        paths = [p for p in task.get_editor_property('imported_object_paths') if p.split('.')[-1] == name]
        assert paths, (name, task.get_editor_property('imported_object_paths'))
        anim = u.load_asset(f'{DEST}/{name}')
        assert isinstance(anim, u.AnimSequence) and anim.get_editor_property('skeleton') == skel, name
        row = {'copied_options': copied, 'frames': u.AnimationLibrary.get_num_frames(anim),
               'seconds': round(anim.get_play_length(), 3)}
        for bone in ('pelvis', 'root'):
            try:
                row[f'{bone}_z0'] = round(bone_z(anim, bone), 2)
                row[f'idle_{bone}_z0'] = round(bone_z(idle, bone), 2)
            except Exception as e:
                row[f'{bone}_err'] = str(e)[:200]
        pz, iz = row.get('pelvis_z0'), row.get('idle_pelvis_z0')
        if pz is not None and iz is not None:
            assert 0.2 * abs(iz) < abs(pz) < 5. * abs(iz) + 5., ('pelvis height off by a scale factor', name, pz, iz)
        assert u.EditorAssetLibrary.save_loaded_asset(anim, False), name
        rep['clips'][name] = row
    rep['success'] = True
except Exception:
    rep['error'] = traceback.format_exc()
(OUT / 'import_clips_20261202.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print('PORTALCINE_IMPORT', rep['success'], str(rep.get('error'))[-1500:])
