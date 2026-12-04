"""Saved Stage3 transforms and eyeline geometry. Read-only, no candidate adoption."""
import hashlib
import json
import os
from pathlib import Path
import traceback
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
REPORT = {'kind': 'saved_staging_axes_not_animated_eyeline_approval', 'ok': False, 'actors': []}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def vec(v):
    return list(v.to_tuple())


def transform(t):
    return {'translation': vec(t.translation), 'rotation_quaternion': vec(t.rotation),
            'scale': vec(t.scale3d), 'basis': {
                label: vec(u.MathLibrary.transform_direction(t, u.Vector(*xyz)))
                for label, xyz in [('x', (1,0,0)), ('y', (0,1,0)), ('z', (0,0,1))]}}


paths = list((ROOT/'Content').rglob('*.umap')) + list((ROOT/'Config').glob('*.ini'))
paths += list((ROOT/'Content/Characters/BlackCat/Final').rglob('*.uasset'))
before = {str(p): sha(p) for p in paths}
try:
    assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets cmd '+RUN.name+' pid=')
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
    actors = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    for a in actors:
        label = a.get_actor_label()
        if not any(k in (label+a.get_class().get_name()).lower() for k in ('cine_', 'cam_e', 'cam_o', 'cat', 'final', 'outsideground', 'hallfill')):
            continue
        row = {'label': label, 'class': a.get_class().get_path_name(),
               'transform': transform(a.get_actor_transform()), 'hidden': a.get_editor_property('hidden'), 'components': []}
        for c in a.get_components_by_class(u.SceneComponent):
            cr = {'name': c.get_name(), 'class': c.get_class().get_name(), 'world': transform(c.get_world_transform()),
                  'relative_location': vec(c.get_editor_property('relative_location')),
                  'relative_rotation': vec(c.get_editor_property('relative_rotation'))}
            if isinstance(c, u.SkeletalMeshComponent):
                cr['mesh'] = str(c.get_skinned_asset())
                cr['head_socket_world'] = transform(c.get_socket_transform('head', u.RelativeTransformSpace.RTS_WORLD))
            row['components'].append(cr)
        REPORT['actors'].append(row)
    cat = next((r for r in REPORT['actors'] if r['label'] == 'CINE_MQ_Cat_Spot'), None)
    REPORT['cat_marker_exact_name_found'] = cat is not None
    REPORT['limits'] = ['Saved marker transforms only; no new animation played.',
                        'Actor X and mesh basis are reported separately. Head socket orientation is not automatically an optical gaze axis.',
                        'Natural78 adoption still requires actual animated world gaze, approach side and camera continuity.']
    REPORT['ok'] = True
except Exception:
    REPORT['error'] = traceback.format_exc()
finally:
    REPORT['protected_before'] = before
    REPORT['protected_unchanged'] = all(Path(p).is_file() and sha(Path(p))==h for p,h in before.items())
    REPORT['ok'] = REPORT['ok'] and REPORT['protected_unchanged']
    (RUN/'stage3_axes.json').write_text(json.dumps(REPORT,indent=2),encoding='utf8')
    print('CINESET_STAGE3_AXES', REPORT['ok'])
if not REPORT['ok']:
    raise RuntimeError(REPORT.get('error','Protected bytes changed'))
