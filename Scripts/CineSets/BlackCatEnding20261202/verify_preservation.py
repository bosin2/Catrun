"""Original-data preservation after save/reload (2026-12-02, Claude). Root runs it in a fresh Blender:

  blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python verify_preservation.py -- --out <OUT>

Opens the untouched source blend and the saved work blend in turn and compares ecat_common.signature(): geometry,
topology, face material/smooth, UV, all mesh attributes, weights, groups, shape keys (explicitly 'absent' in the
source), modifiers with all settings, constraints, materials with node settings + node links + image bytes, rest 78
bones, object transforms/parents, every key and handle of the exact 11 original actions. Also: source SHA256 == expected,
UE mesh/skeleton .uasset hashes unchanged, 78 bones / 7,485 vertices / 14,910 triangles / 7 material slots in both, the
source holds exactly the 11 originals and the work blend exactly those 11 + the 3 new actions.
Writes <OUT>/QA/preservation_reload.json; exit 1 on mismatch.
"""
import json
import pathlib
import sys

import bpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ecat_common as C  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = pathlib.Path(dict(zip(argv[0::2], argv[1::2]))['--out']).resolve()


def snapshot(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    arm, mesh = C.objects()
    mesh.data.calc_loop_triangles()
    sig, detail = C.signature(detail=True)
    return {'file': str(path), 'signature': sig, 'shape_keys': detail['shape_keys'], 'modifiers': detail['modifiers'],
            'materials_with_links': [(m['name'], len(m['links']), [n['image'] for n in m['nodes'] if n['image']]) for m in detail['materials'] if m],
            'vertices': len(mesh.data.vertices), 'triangles': len(mesh.data.loop_triangles),
            'material_slots': len(mesh.data.materials), 'bones': len(arm.data.bones),
            'actions': sorted(a.name for a in bpy.data.actions)}


def main():
    sha_before = C.sha(C.SOURCE)
    ue_before = C.ue_hashes()
    src = snapshot(C.SOURCE)
    src_exact_actions = C.original_action_set_exact()
    work = snapshot(OUT / 'SK_BlackCat_EndingE1.blend')
    sha_after = C.sha(C.SOURCE)
    ue_after = C.ue_hashes()
    new = sorted(n for n in work['actions'] if n.startswith(C.NEW_PREFIX))
    checks = {
        'source_sha_expected': sha_before == C.SOURCE_SHA256 and sha_after == C.SOURCE_SHA256,
        'original_data_equal': src['signature'] == work['signature'],
        'counts': all(x['bones'] == 78 and x['vertices'] == 7485 and x['triangles'] == 14910 and x['material_slots'] == 7 for x in (src, work)),
        'source_has_exactly_the_11': src_exact_actions,
        'work_actions': sorted(set(work['actions']) - set(new)) == sorted(C.ORIGINAL_ACTIONS)
                        and new == sorted([C.NEW_PREFIX + 'LookBackGaze', C.NEW_PREFIX + 'EarPerkLookBack', C.NEW_PREFIX + 'HeldGazeTail']),
        'ue_files_unchanged': ue_before == ue_after == {k: v[1] for k, v in C.UE_FILES.items()},
    }
    out = {'checks': checks, 'source': src, 'work': work, 'source_sha256': sha_after, 'ue_hashes': ue_after,
           'work_blend_sha256': C.sha(OUT / 'SK_BlackCat_EndingE1.blend')}
    (OUT / 'QA/preservation_reload.json').write_text(json.dumps(out, indent=1))
    print('ECAT_PRESERVATION', checks)
    if not all(checks.values()):
        sys.exit(1)
    print('ECAT_PRESERVATION_OK')


try:
    main()
except SystemExit:
    raise
except Exception:
    import traceback
    traceback.print_exc(); print('ECAT_PRESERVATION_ERROR'); sys.exit(1)
