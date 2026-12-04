"""Save ONE day + ONE night atmosphere preset into Cine_Field (2026-12-02, Claude). Narrow, verified patch.
Root only, under the editor lock, after choosing presets from film_atmo_variants.py:
  $env:CINE_ATMO_DAY='D1'; $env:CINE_ATMO_NIGHT='N1'
  run.ps1 -Mode cmd -Script tune_field_atmosphere.py -Label atmo_tune01
(either env may be omitted to leave that rig alone; CINE_ATMO_DRYRUN=1 verifies without saving)

Allowed writes: Day_WhiteHeightFog / Night_BlackHeightFog fog density, height falloff, start distance, inscattering
(+ directional inscattering at night), and Night_BackRim intensity. Everything else — background run actors, set,
characters, cameras, lantern, other lights, post-process — must compare identical (unrounded) before saving.
New backup + SHA; map SHA re-checked right before save; report always written; errors re-raise.
"""
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
import uuid
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import atmo_presets as ap  # noqa: E402

RUN = Path(os.environ['CINESET_RUN']); RUN.mkdir(parents=True, exist_ok=True)
DAY = os.environ.get('CINE_ATMO_DAY') or None
NIGHT = os.environ.get('CINE_ATMO_NIGHT') or None
DRY = os.environ.get('CINE_ATMO_DRYRUN') == '1'
PROJECT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Cinematic/Cine_Field'
MAP_FILE = PROJECT / 'Content/Maps/Cinematic/Cine_Field.umap'
RUN_ID = time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8]
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'run_id': RUN_ID, 'day': DAY, 'night': NIGHT, 'dry_run': DRY}


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest().upper()


def obj_path(o):
    return o.get_path_name() if o else None


def snapshot():
    snap = {}
    for a in ACT.get_all_level_actors():
        snap[a.get_path_name()] = {'label': a.get_actor_label(), 'class': a.get_class().get_name(), 'folder': str(a.get_folder_path()),
                                   'xf': a.get_actor_transform().export_text(), 'hidden_game': bool(a.get_editor_property('hidden')),
                                   'tags': sorted(str(t) for t in a.tags)}
        for c in a.get_components_by_class(u.ActorComponent):
            cr = {'class': c.get_class().get_name()}
            if isinstance(c, u.SceneComponent):
                r = c.get_editor_property('relative_rotation')
                cr.update({'vis': bool(c.is_visible()), 'hig': bool(c.get_editor_property('hidden_in_game')),
                           'loc': repr(c.get_editor_property('relative_location').to_tuple()), 'rot': repr((r.roll, r.pitch, r.yaw)),
                           'scale': repr(c.get_editor_property('relative_scale3d').to_tuple()), 'mob': str(c.get_editor_property('mobility'))})
            if isinstance(c, u.StaticMeshComponent):
                cr['mesh'] = obj_path(c.get_editor_property('static_mesh')); cr['mats'] = [obj_path(m) for m in c.get_materials()]
            if isinstance(c, u.SkinnedMeshComponent):
                try:
                    cr['skmesh'] = obj_path(c.get_editor_property('skinned_asset'))
                except Exception:
                    cr['skmesh'] = obj_path(c.get_editor_property('skeletal_mesh'))
                cr['mats'] = [obj_path(m) for m in c.get_materials()]
            if isinstance(c, u.LightComponentBase):
                cr['intensity'] = repr(c.get_editor_property('intensity')); cr['color'] = str(c.get_editor_property('light_color'))
            if isinstance(c, u.ExponentialHeightFogComponent):
                cr['density'] = repr(c.get_editor_property('fog_density')); cr['falloff'] = repr(c.get_editor_property('fog_height_falloff'))
                cr['start'] = repr(c.get_editor_property('start_distance'))
                cr['inscat'] = str(c.get_editor_property('fog_inscattering_luminance'))
                cr['dirinscat'] = str(c.get_editor_property('directional_inscattering_luminance'))
            snap[c.get_path_name()] = cr
    return snap


def editor_apply(actors, key):
    p = ap.PRESETS[key]; done = []
    if 'fog' in p:
        lab, f = p['fog']; c = actors[lab].component
        c.set_editor_property('fog_density', f['density']); c.set_editor_property('fog_height_falloff', f['falloff'])
        c.set_editor_property('start_distance', f['start'])
        c.set_editor_property('fog_inscattering_luminance', u.LinearColor(*f['inscat'], 1.))
        done += [(c.get_path_name(), k) for k in ('density', 'falloff', 'start', 'inscat')]
        if 'dirinscat' in f:
            c.set_editor_property('directional_inscattering_luminance', u.LinearColor(*f['dirinscat'], 1.)); done.append((c.get_path_name(), 'dirinscat'))
    if 'rim' in p:
        lab, inten = p['rim']; lc = actors[lab].light_component
        lc.set_editor_property('intensity', inten); done.append((lc.get_path_name(), 'intensity'))
    return done


def main():
    assert DAY or NIGHT, 'set CINE_ATMO_DAY and/or CINE_ATMO_NIGHT'
    assert DAY in (None,) + ap.DAY_KEYS and NIGHT in (None,) + ap.NIGHT_KEYS, (DAY, NIGHT)
    bk = PROJECT / f'Saved/Backups/FieldAtmosphere20261202_{RUN_ID}'
    bk.mkdir(parents=True, exist_ok=False)
    shutil.copy2(MAP_FILE, bk / 'Cine_Field.umap')
    report['backup'] = {'path': str(bk / 'Cine_Field.umap'), 'sha256': sha256(bk / 'Cine_Field.umap'), 'source_sha256': sha256(MAP_FILE)}
    assert report['backup']['sha256'] == report['backup']['source_sha256']
    assert LE.load_level(MAP), MAP
    actors = {a.get_actor_label(): a for a in ACT.get_all_level_actors()}
    report['background_run_actors'] = sorted(l for l, a in actors.items() if 'CineFieldBG20261202' in [str(t) for t in a.tags])
    before = snapshot()
    allowed = set()
    for key in (DAY, NIGHT):
        if key:
            allowed |= set(editor_apply(actors, key))
    after = snapshot()
    changed = {}
    for k in set(before) | set(after):
        b, a_ = before.get(k), after.get(k)
        if b == a_:
            continue
        fields = sorted(f for f in set(b or {}) | set(a_ or {}) if (b or {}).get(f) != (a_ or {}).get(f))
        changed[k] = {f: [(b or {}).get(f), (a_ or {}).get(f)] for f in fields}
    report['changed'] = changed
    illegal = [(k, f) for k, d in changed.items() for f in d if (k, f) not in allowed]
    assert not illegal, f'unexpected changes: {illegal[:20]}'
    if DRY:
        report['saved'] = False
    else:
        now = sha256(MAP_FILE)
        assert now == report['backup']['source_sha256'], f'map file changed on disk since backup: {now}'
        assert LE.save_current_level()
        report['saved'] = True; report['map_sha256_after'] = sha256(MAP_FILE)
    report['ok'] = True


try:
    main()
    print('CINESET_ATMO_TUNE_OK', DAY, NIGHT, 'dry' if DRY else 'saved', RUN_ID)
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_ATMO_TUNE_FAIL', report['error'])
    raise
finally:
    (RUN / 'atmo_tune_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf8')
