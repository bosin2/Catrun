"""Codex-run UE helpers. Importing this module performs no asset operations."""
from pathlib import Path
import os
import re
import unreal as u
from contract import ROOT, CLIPS, MESH, SKELETON, IDLE, asset_file, require, sha
from pose_checks import audit_clip, evaluated, reference, seam_audit, SCALE_ABS


def set_properties(obj, items):
    for key, value in items.items():
        obj.set_editor_property(key, value)


def context():
    require(Path(u.Paths.project_dir()).resolve() == ROOT.resolve(), 'Wrong UE project')
    owner = ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt'
    require(owner.is_file(), 'Shared runner lock required')
    output = Path(os.environ['CINESET_RUN']).resolve(strict=True)
    output.relative_to((ROOT / 'Saved/CineSets20261202').resolve())
    require(re.fullmatch(r'cine-sets cmd ' + re.escape(output.name) + r' pid=\d+ id=[0-9a-fA-F-]{36}', owner.read_text()),
            'Lock token is not the shared commandlet runner for this exact output')
    return output


def registry(folder):
    items = u.AssetRegistryHelpers.get_asset_registry().get_assets_by_path(u.Name(folder), recursive=True)
    return sorted(str(row.package_name) for row in items)


def folder_files(destination):
    folder = asset_file(destination).with_suffix('')
    return {str(p): sha(p) for p in sorted(folder.rglob('*')) if p.is_file()} if folder.exists() else {}


def load_reference(docs):
    mesh, skeleton, idle = [u.load_asset(path) for path in (MESH, SKELETON, IDLE)]
    require(isinstance(mesh, u.SkeletalMesh) and isinstance(skeleton, u.Skeleton) and isinstance(idle, u.AnimSequence), 'Missing native Final78 witnesses')
    require(mesh.get_editor_property('skeleton') == skeleton and idle.get_editor_property('skeleton') == skeleton, 'Final witness skeleton mismatch')
    return mesh, skeleton, idle, reference(u, mesh, skeleton, idle, docs['source_bones'])


def unchanged_reference(mesh, skeleton, idle, docs, baseline):
    current = reference(u, mesh, skeleton, idle, docs['source_bones'])
    require(current == baseline, 'Existing skeleton/reference/Idle changed in memory')


def import_one(source_folder, destination, name, skeleton):
    require(name in CLIPS, 'Master/source-only clip must not be imported')
    path = destination + '/' + name
    require(not u.EditorAssetLibrary.does_asset_exist(path) and not asset_file(path).exists(), 'Refusing replacement: ' + path)
    ui = u.FbxImportUI()
    set_properties(ui, {'automated_import_should_detect_type': False,
        'mesh_type_to_import': u.FBXImportType.FBXIT_ANIMATION,
        'import_as_skeletal': True, 'import_mesh': False, 'import_animations': True,
        'import_materials': False, 'import_textures': False, 'create_physics_asset': False,
        'physics_asset': None, 'skeleton': skeleton, 'override_full_name': True})
    set_properties(ui.get_editor_property('skeletal_mesh_import_data'),
                   {'update_skeleton_reference_pose': False, 'use_t0_as_ref_pose': False})
    set_properties(ui.get_editor_property('texture_import_data'),
                   {'material_search_location': u.MaterialSearchLocation.DO_NOT_SEARCH})
    set_properties(ui.get_editor_property('anim_sequence_import_data'), {
        'import_translation': u.Vector(0, 0, 0), 'import_rotation': u.Rotator(0, 0, 0),
        'import_uniform_scale': 100., 'convert_scene': True, 'convert_scene_unit': True,
        'force_front_x_axis': False, 'import_meshes_in_bone_hierarchy': True,
        'animation_length': u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,
        'use_default_sample_rate': False, 'custom_sample_rate': 30,
        'snap_to_closest_frame_boundary': False, 'import_bone_tracks': True,
        'import_custom_attribute': False, 'remove_redundant_keys': False,
        'preserve_local_transform': False})
    task = u.AssetImportTask()
    set_properties(task, {'filename': str(source_folder / 'FBX' / (name + '.fbx')),
        'destination_path': destination, 'destination_name': name, 'automated': True,
        'replace_existing': False, 'replace_existing_settings': False, 'save': False,
        'async_': False, 'options': ui, 'factory': u.FbxFactory()})
    u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    results = list(task.get_editor_property('imported_object_paths'))
    require(results == [path + '.' + name], 'Unexpected import results (no save): ' + repr(results))
    clip = u.load_asset(path)
    require(isinstance(clip, u.AnimSequence) and clip.get_path_name() == results[0], 'Unexpected imported asset class/path')
    set_properties(clip, {'enable_root_motion': False, 'force_root_lock': False})
    return clip


def normalize_if_proven(clip, mesh, skeleton, docs, ref, report):
    direct = audit_clip(u, clip, mesh, skeleton, docs, ref, u.AnimDataEvalType.SOURCE)
    report['as_imported'] = direct
    if direct['passed']:
        report['action'] = 'none; source contract already matches'
        return
    # Unit root on all46 frames is necessary but not sufficient. All78 component
    # positions, rotations, scales, paws and source skin matrices must pass the
    # exact100 hypothesis before touching the new root keys.
    unit = all(max(abs(v - 1) for v in row['bones']['root']['local']['s']) <= 1e-5 for row in direct['frames'])
    require(unit, 'Source mismatch is not the known unit-root vs Final100 condition')
    require(max(abs(v - 100) for v in ref['idle_root']['s']) <= SCALE_ABS, 'Reference root is not100')
    hypothesis = audit_clip(u, clip, mesh, skeleton, docs, ref, u.AnimDataEvalType.SOURCE, hypothetical_factor=100)
    report['exact100_hypothesis'] = hypothesis
    require(hypothesis['passed'], 'Root100 hypothesis failed full78/all46 source equivalence; refusing guessed normalization')
    root = [u.AnimationLibrary.extract_root_track_transform(clip, frame / 30) for frame in range(46)]
    for frame, transform in zip(direct['frames'], root):
        from pose_checks import record
        require(record(transform) == frame['bones']['root']['local'], 'Root extraction differs from evaluated SOURCE local pose')
    before_nonroot = [{n: row for n, row in frame['bones'].items() if n != 'root'} for frame in direct['frames']]
    controller = clip.get_editor_property('controller')
    controller.open_bracket('New Ending clip only: measured Final78 root unit conversion')
    try:
        ok = controller.set_bone_track_keys('root', [r.translation * 100 for r in root],
             [r.rotation for r in root], [u.Vector(*ref['idle_root']['s']) for _ in root])
        require(ok, 'Root track controller rejected normalization')
    finally:
        controller.close_bracket()
    after = audit_clip(u, clip, mesh, skeleton, docs, ref, u.AnimDataEvalType.SOURCE)
    # Controller is only allowed to edit root. Component transforms intentionally
    # change; nonroot LOCAL data must remain exactly identical after evaluation.
    for original, frame in zip(before_nonroot, after['frames']):
        require(all(original[n]['local'] == frame['bones'][n]['local'] for n in original), 'Root edit altered nonroot local tracks')
    report['after_root_only_normalization'] = after
    report['action'] = 'root translations x100; root scales copied from verified Idle100; original root rotations retained'
    require(after['passed'], 'Post-normalization all-frame equivalence failed')


def all_poses(clips, mesh, skeleton, docs, ref):
    result = {'modes': {}, 'strict_platform_codec_path_proven': False,
        'compression_scope': 'COMPRESSED requested in editor API. Engine may fall back to raw; this is not cooked runtime codec proof.',
        'not_verified': ['rendered deformation/appearance', 'vertex-level UE mesh equivalence', 'runtime cooked codec', 'map binding']}
    for mode, enum in [('source', u.AnimDataEvalType.SOURCE), ('requested_compressed', u.AnimDataEvalType.COMPRESSED)]:
        rows = {name: audit_clip(u, clips[name], mesh, skeleton, docs, ref, enum) for name in CLIPS}
        seams = seam_audit(rows[CLIPS[0]], rows[CLIPS[1]], docs['manifest'].get('contract'))
        result['modes'][mode] = {'clips': rows, 'seams': seams,
                                 'passed': all(r['passed'] for r in rows.values()) and seams['passed']}
    result['passed'] = all(r['passed'] for r in result['modes'].values())
    return result
