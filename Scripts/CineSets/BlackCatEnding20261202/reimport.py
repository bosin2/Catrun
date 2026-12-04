"""Animation-only FBX reimport check in a fresh empty Blender (2026-12-02, Claude). Root runs it:

  blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python reimport.py -- --out <OUT>

For each exported clip (LookBackGaze 1..91, EarPerkLookBack 1..46, HeldGazeTail 1..46): 78-bone hierarchy == source,
exactly one action, its exact frame range, 30 fps, armature scale 1,
then EVERY frame: joint world positions and skinning matrices (pose @ rest^-1) vs the authored reference written by
qa_export.py. Gates (blackcat_final78_source_brief.md 7.6 / elevator build_delivery thresholds): max joint error
< 0.001 game cm, max rest joint error < 0.001 game cm, skinning component error < 1e-4, no non-finite values. Writes <OUT>/QA/reimport.json; exit 1 on any failure.
"""
import json
import math
import pathlib
import sys

import bpy
from mathutils import Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = pathlib.Path(dict(zip(argv[0::2], argv[1::2]))['--out']).resolve()
GCM = 200.
EXPECTED_LENGTHS = {'AN_BlackCat_Ending_LookBackGaze': 91, 'AN_BlackCat_Ending_EarPerkLookBack': 46,
                    'AN_BlackCat_Ending_HeldGazeTail': 46}


def finite_matrix(matrix, label):
    assert len(matrix) == 4 and all(len(row) == 4 for row in matrix), (label, 'expected 4x4 matrix')
    assert all(isinstance(x, (int, float)) and math.isfinite(x) for row in matrix for x in row), (label, 'non-finite matrix')


def validate_reference(ref, bones):
    """Reject incomplete references before a zero-iteration comparison could be reported as a pass."""
    assert set(ref) == set(EXPECTED_LENGTHS), ('unexpected clips', sorted(ref))
    assert len(bones) == 78, ('expected 78 source bones', len(bones))
    bone_names = set(bones)
    for name, bone in bones.items():
        assert bone['parent'] is None or bone['parent'] in bone_names, (name, 'missing parent')
        finite_matrix(bone['matrix'], ('rest', name))
    for name, count in EXPECTED_LENGTHS.items():
        assert len(ref[name]) == count, (name, 'wrong sample count', len(ref[name]), count)
        for f, frame in enumerate(ref[name], 1):
            assert set(frame) == bone_names, (name, f, 'incomplete bone sample')
            for bone, matrix in frame.items():
                finite_matrix(matrix, (name, f, bone))


def main():
    ref = json.loads((OUT / 'QA/source_animation_matrices.json').read_text())
    bones = json.loads((OUT / 'QA/source_bones.json').read_text())
    validate_reference(ref, bones)
    expected = {n: b['parent'] for n, b in bones.items()}
    rest = {n: Matrix(b['matrix']) for n, b in bones.items()}
    results, failed = [], []
    for name, frames in ref.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps = 30
        path = OUT / 'FBX' / (name + '.fbx')
        bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=0, ignore_leaf_bones=False, automatic_bone_orientation=False)
        arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
        assert len(arms) == 1, [o.name for o in bpy.data.objects]
        arm = arms[0]
        hier = {b.name: b.parent.name if b.parent else None for b in arm.data.bones}
        act = arm.animation_data.action if arm.animation_data else None
        pos = skin = rest_err = 0.; bad = 0
        for f, frame in enumerate(frames, 1):
            bpy.context.scene.frame_set(f)
            for n, m in frame.items():
                im = arm.matrix_world @ arm.pose.bones[n].matrix; sm = Matrix(m)
                imported_rest = arm.matrix_world @ arm.data.bones[n].matrix_local
                finite_matrix(im, (name, f, n, 'imported pose'))
                finite_matrix(imported_rest, (name, n, 'imported rest'))
                pos = max(pos, (im.translation - sm.translation).length)
                idef = im @ imported_rest.inverted(); sdef = sm @ rest[n].inverted()
                finite_matrix(idef, (name, f, n, 'imported skin matrix'))
                finite_matrix(sdef, (name, f, n, 'source skin matrix'))
                skin = max(skin, max(abs(idef[i][j] - sdef[i][j]) for i in range(4) for j in range(4)))
                bad += not all(math.isfinite(x) for r in im for x in r)
        for n in bones:
            rest_err = max(rest_err, ((arm.matrix_world @ arm.data.bones[n].matrix_local).translation - rest[n].translation).length)
        r = {'file': path.name, 'hierarchy_equal': hier == expected, 'bones': len(hier), 'actions': len(bpy.data.actions),
             'frame_range': list(act.frame_range) if act else None, 'expected_range': [1, len(frames)],
              'fps': bpy.context.scene.render.fps, 'fps_base': bpy.context.scene.render.fps_base, 'armature_scale': list(arm.scale),
              'compared_frames': len(frames), 'compared_bone_samples': sum(len(frame) for frame in frames),
             'max_joint_position_error_game_cm': pos * GCM, 'max_rest_joint_error_game_cm': rest_err * GCM,
             'max_skinning_matrix_component_error': skin, 'nonfinite': bad}
        ok = (r['hierarchy_equal'] and r['bones'] == 78 and r['actions'] == 1 and act is not None
              and all(abs(a - b) <= 1e-6 for a, b in zip(r['frame_range'], [1, EXPECTED_LENGTHS[name]]))
              and r['fps'] == 30 and abs(r['fps_base'] - 1.) <= 1e-6
              and all(abs(x - 1) < 1e-6 for x in r['armature_scale']) and r['max_joint_position_error_game_cm'] < .001
              and r['max_rest_joint_error_game_cm'] < .001 and r['max_skinning_matrix_component_error'] < 1e-4 and bad == 0)
        r['pass'] = ok
        if not ok:
            failed.append(path.name)
        results.append(r)
        print('ECAT_REIMPORT', r, flush=True)
    assert len(results) == len(EXPECTED_LENGTHS) == 3
    (OUT / 'QA/reimport.json').write_text(json.dumps({'results': results, 'failed': failed}, indent=1))
    if failed:
        print('ECAT_REIMPORT_FAIL', failed); sys.exit(1)
    print('ECAT_REIMPORT_OK')


try:
    main()
except SystemExit:
    raise
except Exception:
    import traceback
    traceback.print_exc(); print('ECAT_REIMPORT_ERROR'); sys.exit(1)
