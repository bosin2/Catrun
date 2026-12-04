"""Add only shot-gated H1 upper-wall tiles to current Stage3, via the shared runner.

No new mesh/material assets, existing actor edits, light edits, or sequence wiring.
All owned actors are saved hidden in game, collisionless and without ticking,
shadows, distance-field/GI contribution, or reflection-capture/ray-tracing presence.
film_cams shows each group only for its matching C06/E1_04 shot. Sequence support
is deliberately pending. A latest-map SHA256 backup is made before any mutation.
"""
import hashlib
import json
import os
import shutil
import sys
import traceback
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hall_fill_layout as layout

RUN = Path(os.environ['CINESET_RUN'])
ROOT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Stage3'
MAP_FILE = ROOT / 'Content/Maps/Stage3.umap'
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'ok': False, 'map_saved': False, 'map': MAP, 'owner_tag': layout.OWNER_TAG,
          'actors': [], 'material_checks': {}, 'sequence_integration': 'pending; film_cams shot gating only'}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def owns(actor):
    return layout.OWNER_TAG in [str(tag) for tag in actor.tags]


def protected_snapshot():
    return {actor.get_path_name(): {
        'transform': actor.get_actor_transform().export_text(),
        'hidden': actor.get_editor_property('hidden'),
        'tags': [str(tag) for tag in actor.tags],
        'components': {component.get_path_name(): {
            prop: component.get_editor_property(prop).export_text()
            for prop in ('relative_location', 'relative_rotation', 'relative_scale3d')}
            for component in actor.get_components_by_class(u.SceneComponent)}}
        for actor in ACT.get_all_level_actors() if not owns(actor)}


def main():
    assert MAP_FILE.is_file(), f'missing Stage3: {MAP_FILE}'
    source_hash = digest(MAP_FILE)
    assert LE.load_level(MAP), 'cannot load Stage3'
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == MAP + '.Stage3', world.get_path_name()
    actors = list(ACT.get_all_level_actors())
    plan = list(layout.tiles())
    expected_labels = {item['label'] for item in plan}
    assert len(expected_labels) == len(plan) == 40
    owned = {}
    for actor in actors:
        name = actor.get_actor_label()
        if owns(actor):
            assert name in expected_labels, f'unexpected owned actor: {name}'
            assert name not in owned, f'duplicate owned label: {name}'
            assert isinstance(actor, u.StaticMeshActor), f'wrong owned actor class: {name}'
            owned[name] = actor
        else:
            assert name not in expected_labels, f'label belongs to someone else: {name}'
    materials = {}
    for label in {item['material_source'] for item in plan}:
        sources = [actor for actor in actors if actor.get_actor_label() == label]
        assert len(sources) == 1, f'expected one existing wall source: {label}'
        component = sources[0].get_component_by_class(u.StaticMeshComponent)
        assert component and component.static_mesh, f'wall mesh missing: {label}'
        assert component.static_mesh.get_path_name().split('.')[0] == layout.WALL_200, label
        origin, extent = sources[0].get_actor_bounds(False, False)
        assert abs(origin.z - 150.) < .1 and abs(extent.z - 150.) < .1, f'wall height changed: {label}'
        materials[label] = [component.get_material(i) for i in range(component.get_num_materials())]
        assert len(materials[label]) == 3 and all(materials[label]), f'wall materials changed: {label}'
        for material in materials[label]:
            path = material.get_path_name()
            if path in report['material_checks']:
                continue
            base = material.get_base_material()
            mask = u.MaterialEditingLibrary.get_material_property_input_node(base, u.MaterialProperty.MP_OPACITY_MASK)
            report['material_checks'][path] = {
                'base': base.get_path_name(),
                'readability_source': u.EditorAssetLibrary.get_metadata_tag(material, 'Stage3ReadabilitySource'),
                'camera_clear_radius': u.MaterialEditingLibrary.get_material_instance_scalar_parameter_value(material, 'CameraClearRadius'),
                'opacity_node_class': mask.get_class().get_name() if mask else None,
                'opacity_custom_code': mask.get_editor_property('code') if isinstance(mask, u.MaterialExpressionCustom) else None,
                'custom_primitive_data': 'not copied from the source component; new components use their own upper-wall bounds'}
    meshes = {path: u.load_asset(path) for path in {item['mesh'] for item in plan}}
    assert all(meshes.values()), 'existing wall/closure mesh missing'
    protected = protected_snapshot()

    backup_dir = ROOT / 'Saved/Backups' / ('CineHallFill_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8])
    backup_dir.mkdir(parents=True, exist_ok=False)
    assert digest(MAP_FILE) == source_hash, 'Stage3 changed since load; refusing stale save'
    backup = backup_dir / 'Stage3.umap'
    shutil.copy2(MAP_FILE, backup)
    assert digest(backup) == source_hash, 'backup SHA256 mismatch'
    report.update({'backup': str(backup), 'backup_sha256': source_hash,
                   'map_sha256_before': source_hash, 'protected_actor_count': len(protected)})

    for item in plan:
        actor = owned.get(item['label'])
        action = 'updated' if actor else 'created'
        if actor is None:
            actor = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(*item['location']), u.Rotator())
            assert actor, f'cannot create {item["label"]}'
        component = actor.static_mesh_component
        component.set_editor_property('can_ever_affect_navigation', False)
        component.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
        component.set_static_mesh(meshes[item['mesh']])
        for index, material in enumerate(materials[item['material_source']]):
            component.set_material(index, material)
        actor.set_actor_location(u.Vector(*item['location']), False, True)
        actor.set_actor_rotation(u.Rotator(), True)
        actor.set_actor_scale3d(u.Vector(*item['scale']))
        actor.set_actor_label(item['label'])
        actor.set_folder_path(layout.FOLDER)
        actor.tags = [u.Name(layout.OWNER_TAG), u.Name(item['shot_tag'])]
        actor.set_actor_enable_collision(False)
        actor.set_actor_tick_enabled(False)
        actor.set_actor_hidden_in_game(True)
        component.set_collision_profile_name('NoCollision')
        component.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
        component.set_editor_property('generate_overlap_events', False)
        component.set_editor_property('can_character_step_up_on', u.CanBeCharacterBase.ECB_NO)
        component.set_component_tick_enabled(False)
        component.set_hidden_in_game(True, True)
        component.set_visibility(True, True)
        for prop in ('cast_shadow', 'cast_hidden_shadow', 'affect_dynamic_indirect_lighting',
                     'affect_indirect_lighting_while_hidden', 'affect_distance_field_lighting',
                     'visible_in_ray_tracing', 'visible_in_reflection_captures',
                     'visible_in_real_time_sky_captures'):
            component.set_editor_property(prop, False)
        origin, extent = actor.get_actor_bounds(False, False)
        assert origin.z - extent.z >= 299.9, f'fill intrudes below existing wall top: {item["label"]}'
        assert abs(extent.x * 2 - item['width']) < .1, f'unexpected wall width: {item["label"]}'
        assert actor.get_editor_property('hidden') and component.get_editor_property('hidden_in_game')
        assert not actor.is_actor_tick_enabled() and not component.is_component_tick_enabled()
        assert not component.get_editor_property('can_ever_affect_navigation')
        assert component.get_collision_enabled() == u.CollisionEnabled.NO_COLLISION
        report['actors'].append({'label': item['label'], 'action': action, 'shot': item['shot'],
                                 'mesh': item['mesh'], 'material_source': item['material_source'],
                                 'materials': [material.get_path_name() for material in materials[item['material_source']]],
                                 'transform': actor.get_actor_transform().export_text(),
                                 'bounds_origin': list(origin.to_tuple()), 'bounds_extent': list(extent.to_tuple()),
                                 'hidden_in_game': True, 'collision': 'NoCollision', 'tick': False,
                                 'can_affect_navigation': False})
    assert protected_snapshot() == protected, 'pre-existing actor/component state changed'
    assert len([actor for actor in ACT.get_all_level_actors() if owns(actor)]) == len(plan)
    assert digest(MAP_FILE) == source_hash, 'Stage3 changed before save; refusing stale save'
    assert LE.save_current_level(), 'Stage3 save failed'
    report.update({'ok': True, 'map_saved': True, 'map_sha256_after': digest(MAP_FILE),
                   'protected_snapshot_unchanged': True})


try:
    main()
    print('CINESET_HALL_FILL_OK', len(report['actors']))
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_HALL_FILL_FAIL', report['error'])
    raise
finally:
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / 'hall_fill_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
