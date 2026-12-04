"""Add mid/far background depth to /Game/Maps/Cinematic/Cine_Field (2026-12-02, Claude). ADD-ONLY patch.

Run ONLY by the root executor under Saved/ClaudeParallel/editor.lock, as a NullRHI commandlet with GeometryScripting:
  run.ps1 -Mode cmd -Script author_field_background.py -Label fieldbg01
Env: CINESET_RUN (output dir, set by run.ps1); CINE_BG_DRYRUN=1 -> build + verify, do not save the map
(the new mesh packages in the new run folder are still saved).

Steps
  1. Copies the current Cine_Field.umap to Saved/Backups/FieldBackground20261202_<run id>/ and checks SHA256.
  2. Loads the map, snapshots every existing actor/component with unrounded values (transform; component relative
     location/rotation/scale, visibility, hidden-in-game, mobility; static/skinned mesh + material refs; light
     intensity/colour; fog density; label, folder, tags, actor hidden flag).
  3. Deletes nothing. Writes a NEW unique asset folder Background20261202/Run_<stamp>_<uuid8>/ and tags actors
     CineFieldBG20261202 + CineFieldBG20261202_<run id>. Refuses if the folder or any target asset exists
     (meshlib.save_static_mesh deletes an existing asset, so only fresh paths are passed), and refuses to stack on an
     earlier background run already in the map (remove/restore that by hand first).
  4. Builds 5 merged static meshes from field_background_layout.py, reusing the existing CineField materials (no new
     material) and spawns 5 StaticMeshActors in folder 'Background' with tick, collision, overlap and navigation off;
     each setting is read back and asserted. Each mesh package is saved individually and checked on disk.
  5. Re-snapshots; any difference on a pre-existing entry aborts. Re-checks the map file SHA right before saving
     (refuses if the file changed on disk since the backup). The report is always written; errors re-raise.
It never imports author_field.py (that module runs its main on import and would regenerate the original set).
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
import meshlib as ml                       # noqa: E402  (pure helpers + GeometryScript push; no import side effects)
import field_background_layout as layout  # noqa: E402

RUN = Path(os.environ['CINESET_RUN']); RUN.mkdir(parents=True, exist_ok=True)
DRY = os.environ.get('CINE_BG_DRYRUN') == '1'
PROJECT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Cinematic/Cine_Field'
MAP_FILE = PROJECT / 'Content/Maps/Cinematic/Cine_Field.umap'
RUN_ID = time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8]
ASSET_ROOT = f'/Game/Cinematics/Sets/CineField/Background20261202/Run_{RUN_ID}'
VLIT = '/Game/Cinematics/Sets/CineField/Materials/M_CineField_VertexLit'
GRASS = '/Game/Cinematics/Sets/CineField/Materials/M_CineField_Grass'
TAG = 'CineFieldBG20261202'
RUN_TAG = f'{TAG}_{RUN_ID}'
FOLDER = 'Background'
EAL = u.EditorAssetLibrary
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'dry_run': DRY, 'map': MAP, 'run_id': RUN_ID, 'asset_root': ASSET_ROOT, 'run_tag': RUN_TAG}

# layer -> (asset name, material, cast shadow, actor label)
LAYERS = {
    'woodland':  ('SM_FieldBG_WoodlandEdge', VLIT, True, 'BG_L2_WoodlandEdge'),
    'tufts':     ('SM_FieldBG_MeadowTufts', GRASS, False, 'BG_L1_MeadowTufts'),
    'shrubs':    ('SM_FieldBG_TransitionShrubs', VLIT, True, 'BG_L1_TransitionShrubsRocks'),
    'ridges':    ('SM_FieldBG_Ridges', VLIT, False, 'BG_L3_Ridges'),
    'farforest': ('SM_FieldBG_FarForest', VLIT, False, 'BG_L4_FarForest'),
}


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest().upper()


def own(a):
    return TAG in [str(t) for t in a.tags]


def obj_path(o):
    return o.get_path_name() if o else None


def snapshot():
    snap = {}
    for a in ACT.get_all_level_actors():
        if own(a):
            continue
        snap[a.get_path_name()] = {'label': a.get_actor_label(), 'class': a.get_class().get_name(), 'folder': str(a.get_folder_path()),
                                   'xf': a.get_actor_transform().export_text(), 'hidden_game': bool(a.get_editor_property('hidden')),
                                   'tags': sorted(str(t) for t in a.tags)}
        for c in a.get_components_by_class(u.ActorComponent):
            cr = {'class': c.get_class().get_name()}
            if isinstance(c, u.SceneComponent):
                r = c.get_editor_property('relative_rotation')
                cr.update({'vis': bool(c.is_visible()), 'hig': bool(c.get_editor_property('hidden_in_game')),
                           'loc': repr(c.get_editor_property('relative_location').to_tuple()),
                           'rot': repr((r.roll, r.pitch, r.yaw)),
                           'scale': repr(c.get_editor_property('relative_scale3d').to_tuple()),
                           'mob': str(c.get_editor_property('mobility'))})
            if isinstance(c, u.StaticMeshComponent):
                cr['mesh'] = obj_path(c.get_editor_property('static_mesh'))
                cr['mats'] = [obj_path(m) for m in c.get_materials()]
            if isinstance(c, u.SkinnedMeshComponent):
                try:
                    cr['skmesh'] = obj_path(c.get_editor_property('skinned_asset'))
                except Exception:
                    cr['skmesh'] = obj_path(c.get_editor_property('skeletal_mesh'))
                cr['mats'] = [obj_path(m) for m in c.get_materials()]
            if isinstance(c, u.LightComponentBase):
                cr['intensity'] = repr(c.get_editor_property('intensity'))
                cr['color'] = str(c.get_editor_property('light_color'))
            if isinstance(c, u.ExponentialHeightFogComponent):
                cr['fog'] = repr(c.get_editor_property('fog_density'))
            snap[c.get_path_name()] = cr
    return snap


def main():
    assert MAP_FILE.is_file(), MAP_FILE
    for p in (VLIT, GRASS):
        assert EAL.does_asset_exist(p), p
    # 1. backup (binary map: copy the file, never merge)
    bk = PROJECT / f'Saved/Backups/FieldBackground20261202_{RUN_ID}'
    bk.mkdir(parents=True, exist_ok=False)
    shutil.copy2(MAP_FILE, bk / 'Cine_Field.umap')
    report['backup'] = {'path': str(bk / 'Cine_Field.umap'), 'sha256': sha256(bk / 'Cine_Field.umap'), 'source_sha256': sha256(MAP_FILE)}
    assert report['backup']['sha256'] == report['backup']['source_sha256']

    # 2. load + snapshot
    assert LE.load_level(MAP), MAP
    before = snapshot()
    report['existing_entries'] = len(before)

    # 3. preserve everything: no stacking on an earlier run, no existing target path
    earlier = [a.get_actor_label() for a in ACT.get_all_level_actors() if own(a)]
    assert not earlier, f'earlier background run present (left untouched): {earlier}'
    assert not EAL.does_directory_exist(ASSET_ROOT), ASSET_ROOT
    targets = {k: f'{ASSET_ROOT}/Meshes/{v[0]}' for k, v in LAYERS.items()}
    for t in targets.values():
        assert not EAL.does_asset_exist(t), t

    # 4. build + spawn
    meshes, placed, stats = layout.build_all()
    report['layout_stats'] = stats
    gc = stats['geometry_checks']
    assert gc['inner_samples'] == 120 and gc['inner_all_exact_minus20'], gc     # ridge inner ring pinned to ground - 20 cm
    assert gc['far_trees'] == stats['counts']['far_conifers'] and gc['far_floating'] == 0, gc   # every far trunk seated
    (RUN / 'field_background_placed.json').write_text(json.dumps(placed, indent=0), encoding='utf8')
    mats = {VLIT: u.load_asset(VLIT), GRASS: u.load_asset(GRASS)}
    spawned = []
    for key, (asset, mat, shadow, label) in LAYERS.items():
        assert not EAL.does_asset_exist(targets[key]), targets[key]
        sm = ml.save_static_mesh(meshes[key], targets[key], mats[mat], report)
        a = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(0, 0, 0), u.Rotator(0, 0, 0))
        c = a.static_mesh_component
        c.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
        c.set_static_mesh(sm)
        c.set_collision_profile_name('NoCollision')
        c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
        c.set_editor_property('generate_overlap_events', False)
        c.set_editor_property('cast_shadow', shadow)
        c.set_editor_property('can_ever_affect_navigation', False)
        c.set_editor_property('can_character_step_up_on', u.CanBeCharacterBase.ECB_NO)
        c.set_component_tick_enabled(False)
        a.set_actor_enable_collision(False)
        a.set_actor_tick_enabled(False)
        a.set_actor_label(label); a.set_folder_path(FOLDER)
        a.tags = list(a.tags) + [u.Name(TAG), u.Name(RUN_TAG)]
        checks = {'actor_tick': bool(a.is_actor_tick_enabled()), 'comp_tick': bool(c.is_component_tick_enabled()),
                  'collision': str(c.get_collision_enabled()), 'actor_collision': bool(a.get_actor_enable_collision()),
                  'nav': bool(c.get_editor_property('can_ever_affect_navigation')),
                  'overlap': bool(c.get_editor_property('generate_overlap_events')),
                  'mesh': obj_path(c.get_editor_property('static_mesh')), 'mat0': obj_path(c.get_material(0))}
        assert not (checks['actor_tick'] or checks['comp_tick'] or checks['actor_collision'] or checks['nav'] or checks['overlap']), (label, checks)
        assert 'NO_COLLISION' in checks['collision'].upper(), (label, checks)
        assert checks['mesh'] == sm.get_path_name() and checks['mat0'] == mats[mat].get_path_name(), (label, checks)
        o, e = a.get_actor_bounds(False, False)
        spawned.append({'label': label, 'asset': sm.get_path_name(), 'shadow': shadow, 'tris': stats[key]['tris'], 'checks': checks,
                        'bounds_origin': [round(x) for x in o.to_tuple()], 'bounds_extent': [round(x) for x in e.to_tuple()]})
    report['spawned'] = spawned
    saved = {}
    for t in targets.values():
        ok = EAL.save_asset(t, only_if_is_dirty=False)
        f = PROJECT / ('Content/' + t[len('/Game/'):] + '.uasset')
        saved[t] = {'save_asset': bool(ok), 'file': f.is_file(), 'bytes': f.stat().st_size if f.is_file() else 0}
        assert ok and saved[t]['file'] and saved[t]['bytes'] > 0, (t, saved[t])
    report['asset_saves'] = saved

    # 5. verify pre-existing work untouched, then save
    after = snapshot()
    diff = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report['existing_changed'] = diff[:50]
    assert not diff, f'{len(diff)} pre-existing entries changed'
    if DRY:
        report['saved'] = False
    else:
        now = sha256(MAP_FILE)
        assert now == report['backup']['source_sha256'], f'map file changed on disk since backup: {now}'
        assert LE.save_current_level()
        report['saved'] = True
        report['map_sha256_after'] = sha256(MAP_FILE)
    report['ok'] = True


try:
    main()
    print('CINESET_FIELDBG_OK', 'dry' if DRY else 'saved', RUN_ID)
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_FIELDBG_FAIL', report['error'])
    raise
finally:
    (RUN / 'field_background_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf8')
