"""Patch the existing Cine_Field cat scale only; run via run.ps1 under the editor lock.

Reads the current BP_Cat mesh scale and validates mesh identity. Backs up the
latest map before saving. Does not author assets, change cameras, or select final
staging. Camera framing must be reviewed after rendering the corrected scale.
"""
import hashlib
import json
import math
import os
import shutil
import traceback
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
ROOT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Cinematic/Cine_Field'
MAP_FILE = ROOT / 'Content/Maps/Cinematic/Cine_Field.umap'
TAG = 'CineField20261202'
CAT_LABEL = 'SCALE_Cat_PlayMesh'
PLAY_CAT = '/Game/Characters/BlackCat/Blueprints/BP_Cat.BP_Cat_C'
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'map': MAP, 'map_saved': False, 'camera_adjustments': [], 'ok': False}


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def bounds(component):
    origin, extent, radius = u.SystemLibrary.get_component_bounds(component)
    return {'origin': list(origin.to_tuple()), 'extent': list(extent.to_tuple()), 'radius': radius}


def protected_snapshot(cat, mesh):
    """The SkeletalMeshActor mesh is its root: its actor scale changes with it."""
    result = {}
    for actor in ACT.get_all_level_actors():
        item = {'class': actor.get_class().get_path_name(), 'label': actor.get_actor_label(),
                'location': actor.get_actor_location().export_text(),
                'rotation': actor.get_actor_rotation().export_text(),
                'hidden': actor.get_editor_property('hidden'),
                'tags': [str(tag) for tag in actor.tags], 'components': {}}
        if actor != cat:
            item['scale'] = actor.get_actor_scale3d().export_text()
        for component in actor.get_components_by_class(u.SceneComponent):
            state = {prop: component.get_editor_property(prop).export_text()
                     for prop in ('relative_location', 'relative_rotation')}
            if component != mesh:
                state['relative_scale3d'] = component.get_editor_property('relative_scale3d').export_text()
            item['components'][component.get_path_name()] = state
        result[actor.get_path_name()] = item
    return result


def main():
    assert MAP_FILE.is_file(), f'map file missing: {MAP_FILE}'
    source_hash = sha256(MAP_FILE)
    report['map_sha256_before'] = source_hash
    assert LE.load_level(MAP), f'cannot load {MAP}'
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == MAP + '.Cine_Field', world.get_path_name()
    cats = [actor for actor in ACT.get_all_level_actors() if actor.get_actor_label() == CAT_LABEL]
    assert len(cats) == 1, f'expected exactly one {CAT_LABEL}, found {len(cats)}'
    cat = cats[0]
    assert isinstance(cat, u.SkeletalMeshActor), cat.get_class().get_path_name()
    assert TAG in [str(tag) for tag in cat.tags], 'cat does not belong to the cinematic field set'
    mesh = cat.get_component_by_class(u.SkeletalMeshComponent)
    assert mesh, 'field cat skeletal component missing'
    play_class = u.load_class(None, PLAY_CAT)
    assert play_class, 'play-cat class missing'
    play_mesh = u.get_default_object(play_class).get_editor_property('mesh')
    mesh_asset = mesh.get_editor_property('skeletal_mesh_asset')
    play_asset = play_mesh.get_editor_property('skeletal_mesh_asset')
    assert mesh_asset and play_asset, 'cat skeletal asset missing'
    assert mesh_asset.get_path_name() == play_asset.get_path_name(), 'field/play mesh identity differs; do not replace it'
    desired = list(play_mesh.get_editor_property('relative_scale3d').to_tuple())
    assert len(desired) == 3 and all(math.isfinite(value) and value > 0 for value in desired), desired
    previous = list(mesh.get_editor_property('relative_scale3d').to_tuple())
    before = protected_snapshot(cat, mesh)
    report.update({'actor': CAT_LABEL, 'mesh_asset': mesh_asset.get_path_name(),
                   'scale_source': play_class.get_path_name(), 'scale_before': previous,
                   'scale_target': desired, 'bounds_before': bounds(mesh),
                   'protected_actor_count': len(before)})
    if previous == desired:
        report.update({'changed': False, 'scale_after': previous, 'ok': True})
        return

    backup_dir = ROOT / 'Saved/Backups' / ('CineFieldCatScale_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8])
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup = backup_dir / MAP_FILE.name
    assert sha256(MAP_FILE) == source_hash, 'map changed since load; refusing stale save'
    shutil.copy2(MAP_FILE, backup)
    backup_hash = sha256(backup)
    assert backup_hash == source_hash, 'backup hash does not match loaded map'
    report.update({'backup': str(backup), 'backup_sha256': backup_hash})

    # This is the sole world mutation. Cameras, animation, mesh and materials stay intact.
    mesh.set_editor_property('relative_scale3d', u.Vector(*desired))
    actual = list(mesh.get_editor_property('relative_scale3d').to_tuple())
    assert actual == desired, f'scale readback differs: {actual}'
    assert protected_snapshot(cat, mesh) == before, 'an actor/component changed outside the cat scale'
    assert mesh.get_editor_property('skeletal_mesh_asset').get_path_name() == report['mesh_asset'], 'cat mesh identity changed'
    assert sha256(MAP_FILE) == source_hash, 'map changed before save; refusing stale save'
    assert LE.save_current_level(), 'map save failed'
    report.update({'changed': True, 'map_saved': True, 'scale_after': actual,
                   'bounds_after_in_memory': bounds(mesh), 'protected_snapshot_unchanged': True,
                   'map_sha256_after': sha256(MAP_FILE), 'ok': True})


try:
    main()
    print('CINESET_FIELD_CAT_SCALE_OK', report.get('scale_after'), 'saved', report['map_saved'])
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_FIELD_CAT_SCALE_FAIL', report['error'])
    raise
finally:
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / 'field_cat_scale_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
