"""Prepare one isolated H4 emissive-card candidate in the latest Stage3.

Root runs this only after review, through the shared CineSets runner. It never
opens the gameplay gate, changes lights/postprocess, updates prior candidates,
or edits an existing asset. Every run requires a fresh report label and creates
one new material in a UUID folder plus one hidden, inert StaticMeshActor.
The map is backed up and every previously loaded actor/component is protected.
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
import hall_light_layout as layout

RUN = Path(os.environ['CINESET_RUN'])
REPORT = RUN / 'hall_light_report.json'
if REPORT.exists():
    raise RuntimeError('hall_light_report.json already exists; use a fresh -Label, never overwrite a candidate run')
ROOT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Stage3'
MAP_FILE = ROOT / 'Content/Maps/Stage3.umap'
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
EA = u.EditorAssetLibrary
ML = u.MaterialEditingLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
RUN_ID = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:12]
RUN_TAG = 'CineHallLightRun_' + RUN_ID
ASSET_DIR = layout.ASSET_ROOT + '/Candidate_' + RUN_ID
report = {'ok': False, 'map_saved': False, 'run_id': RUN_ID, 'run_tag': RUN_TAG,
          'owner_tag': layout.OWNER_TAG, 'asset_directory': ASSET_DIR, 'new_assets': [], 'asset_attempts': [],
          'map': MAP, 'preview_shots': list(layout.PREVIEW_SHOTS),
          'status': 'candidate only; film/sequence visibility and gate opening are not wired'}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def snapshot(actors):
    """Include prior candidates, gate, chain presenter, OutsideGround and lights."""
    result = {}
    for actor in actors:
        state = {'transform': actor.get_actor_transform().export_text(),
                 'hidden': actor.get_editor_property('hidden'),
                 'tags': [str(tag) for tag in actor.tags], 'components': {}}
        for component in actor.get_components_by_class(u.SceneComponent):
            item = {prop: component.get_editor_property(prop).export_text()
                    for prop in ('relative_location', 'relative_rotation', 'relative_scale3d')}
            item['visible'] = component.is_visible()
            item['hidden_in_game'] = component.get_editor_property('hidden_in_game')
            if isinstance(component, u.MeshComponent):
                item['materials'] = [component.get_material(i).get_path_name() if component.get_material(i) else None
                                     for i in range(component.get_num_materials())]
            if isinstance(component, u.StaticMeshComponent):
                item['mesh'] = component.static_mesh.get_path_name() if component.static_mesh else None
            if isinstance(component, u.LightComponentBase):
                item['intensity'] = component.get_editor_property('intensity')
                item['color'] = component.get_editor_property('light_color').export_text()
            state['components'][component.get_path_name()] = item
        result[actor.get_path_name()] = state
    return result


def unique_actor(actors, label):
    found = [actor for actor in actors if actor.get_actor_label() == label]
    assert len(found) == 1, f'expected one actor: {label}; found {len(found)}'
    return found[0]


def check_layout(actors):
    gate_bounds = []
    for label in layout.GATE_LABELS:
        actor = unique_actor(actors, label)
        origin, extent = actor.get_actor_bounds(False, False)
        assert abs(origin.x - layout.GATE_XY[0]) < 1. and abs(origin.y - layout.GATE_XY[1]) < 1., f'gate moved: {label}'
        gate_bounds.append({'label': label, 'origin': list(origin.to_tuple()), 'extent': list(extent.to_tuple())})
        assert layout.CARD_CENTER[1] < origin.y - extent.y - 100., 'card must stay outside the gate structure'
    presenter = unique_actor(actors, layout.PRESENTER_LABEL)
    grounds = [component for component in presenter.get_components_by_class(u.StaticMeshComponent)
               if component.get_name() == layout.OUTSIDE_COMPONENT]
    assert len(grounds) == 1, 'cannot identify the existing OutsideGround; probe before authoring'
    origin, extent, _ = u.SystemLibrary.get_component_bounds(grounds[0])
    assert layout.CARD_CENTER[2] - layout.CARD_HEIGHT / 2 > origin.z + extent.z + 5., 'card intersects OutsideGround height'
    report['source_geometry'] = {'gate_frames': gate_bounds, 'outside_ground': {
        'component': grounds[0].get_path_name(), 'world_transform': grounds[0].get_world_transform().export_text(),
        'bounds_origin': list(origin.to_tuple()), 'bounds_extent': list(extent.to_tuple())}}


def create_material():
    assert not EA.does_directory_exist(ASSET_DIR), f'candidate directory exists: {ASSET_DIR}'
    path = ASSET_DIR + '/M_HallLight_Card'
    assert not EA.does_asset_exist(path), f'refusing existing asset: {path}'
    attempt = {'path': path, 'created': False, 'saved': False}
    report['asset_attempts'].append(attempt)
    material = AT.create_asset('M_HallLight_Card', ASSET_DIR, u.Material, u.MaterialFactoryNew())
    assert material, 'could not create isolated candidate material'
    attempt['created'] = True
    report['new_assets'].append(material.get_path_name())
    material.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    material.set_editor_property('blend_mode', u.BlendMode.BLEND_OPAQUE)
    material.set_editor_property('two_sided', True)
    color = ML.create_material_expression(material, u.MaterialExpressionVectorParameter, -500, -100)
    color.set_editor_property('parameter_name', 'CardColor')
    color.set_editor_property('default_value', u.LinearColor(*layout.COLOR, 1.))
    strength = ML.create_material_expression(material, u.MaterialExpressionScalarParameter, -500, 100)
    strength.set_editor_property('parameter_name', 'EmissiveMultiplier')
    strength.set_editor_property('default_value', layout.EMISSIVE_MULTIPLIER)
    multiply = ML.create_material_expression(material, u.MaterialExpressionMultiply, -200, 0)
    assert ML.connect_material_expressions(color, '', multiply, 'A')
    assert ML.connect_material_expressions(strength, '', multiply, 'B')
    assert ML.connect_material_property(multiply, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
    EA.set_metadata_tag(material, 'CineHallLightOwner', layout.OWNER_TAG)
    EA.set_metadata_tag(material, 'CineHallLightRun', RUN_TAG)
    EA.set_metadata_tag(material, 'CineHallLightStatus', 'Candidate pending D3D12 review')
    ML.recompile_material(material)
    assert EA.save_loaded_asset(material, False), 'candidate material save failed'
    attempt['saved'] = True
    return material


def main():
    assert MAP_FILE.is_file(), 'Stage3 map missing'
    source_hash = digest(MAP_FILE)
    assert LE.load_level(MAP), 'cannot load current Stage3'
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == MAP + '.Stage3', world.get_path_name()
    previous_actors = list(ACT.get_all_level_actors())
    protected = snapshot(previous_actors)
    check_layout(previous_actors)
    plane = u.load_asset(layout.PLANE_MESH)
    assert plane, 'Engine plane missing'
    backup_dir = ROOT / 'Saved/Backups' / ('CineHallLight_' + RUN_ID)
    backup_dir.mkdir(parents=True, exist_ok=False)
    assert digest(MAP_FILE) == source_hash, 'map changed since load; refusing stale save'
    backup = backup_dir / 'Stage3.umap'
    shutil.copy2(MAP_FILE, backup)
    assert digest(backup) == source_hash, 'latest-map backup SHA256 mismatch'
    report.update({'backup': str(backup), 'backup_sha256': source_hash,
                   'map_sha256_before': source_hash, 'protected_actor_count': len(previous_actors)})
    material = create_material()

    actor = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(*layout.CARD_CENTER),
                                       u.Rotator(roll=layout.CARD_ROLL, pitch=0., yaw=0.))
    assert actor, 'card actor creation failed'
    actor.set_actor_label('CINE_HallLight_' + RUN_ID)
    actor.set_folder_path(layout.FOLDER + '/' + RUN_ID)
    actor.tags = [u.Name(layout.OWNER_TAG), u.Name(RUN_TAG)]
    component = actor.static_mesh_component
    component.set_editor_property('can_ever_affect_navigation', False)
    component.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    component.set_static_mesh(plane)
    component.set_material(0, material)
    actor.set_actor_scale3d(u.Vector(layout.CARD_WIDTH / 100., layout.CARD_HEIGHT / 100., 1.))
    actor.set_actor_hidden_in_game(True)
    actor.set_actor_enable_collision(False)
    actor.set_actor_tick_enabled(False)
    component.set_hidden_in_game(True, True)
    component.set_visibility(True, True)
    component.set_collision_profile_name('NoCollision')
    component.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    component.set_component_tick_enabled(False)
    component.set_editor_property('generate_overlap_events', False)
    component.set_editor_property('can_character_step_up_on', u.CanBeCharacterBase.ECB_NO)
    disabled = ('cast_shadow', 'cast_hidden_shadow', 'affect_dynamic_indirect_lighting',
                'affect_indirect_lighting_while_hidden', 'affect_distance_field_lighting',
                'visible_in_ray_tracing', 'visible_in_reflection_captures', 'visible_in_real_time_sky_captures')
    for prop in disabled:
        component.set_editor_property(prop, False)
    origin, extent = actor.get_actor_bounds(False, False)
    assert (origin - u.Vector(*layout.CARD_CENTER)).length() < .1, 'plane pivot differs from candidate centre'
    assert abs(extent.x * 2 - layout.CARD_WIDTH) < .1 and abs(extent.z * 2 - layout.CARD_HEIGHT) < .1 and extent.y < 1., 'plane orientation/size differs from plan'
    normal = actor.get_actor_up_vector()
    assert abs(normal.y) > .999 and abs(normal.z) < .001, 'plane normal is not aligned to the gate axis'
    assert material.get_editor_property('two_sided'), 'both sides must render regardless of plane winding'
    assert all(not component.get_editor_property(prop) for prop in disabled)
    assert actor.get_editor_property('hidden') and component.get_editor_property('hidden_in_game')
    assert not actor.is_actor_tick_enabled() and not component.is_component_tick_enabled()
    assert not component.get_editor_property('can_ever_affect_navigation')
    assert component.get_collision_enabled() == u.CollisionEnabled.NO_COLLISION
    current_actors = list(ACT.get_all_level_actors())
    assert {item.get_path_name() for item in current_actors} == set(protected) | {actor.get_path_name()}, 'unexpected actor set change'
    assert snapshot(previous_actors) == protected, 'pre-existing actor/component/material/light state changed'
    assert digest(MAP_FILE) == source_hash, 'map changed before save; refusing stale save'
    report['card'] = {'label': actor.get_actor_label(), 'actor_path': actor.get_path_name(),
                      'transform': actor.get_actor_transform().export_text(), 'mesh': plane.get_path_name(),
                      'material': material.get_path_name(), 'bounds_origin': list(origin.to_tuple()),
                      'bounds_extent': list(extent.to_tuple()), 'color': list(layout.COLOR),
                      'emissive_multiplier': layout.EMISSIVE_MULTIPLIER, 'hidden_in_game': True,
                      'plane_world_normal': list(normal.to_tuple()), 'material_two_sided': True,
                      'collision': 'NoCollision', 'tick': False, 'can_affect_navigation': False,
                      'disabled_render_properties': {prop: component.get_editor_property(prop) for prop in disabled}}
    assert LE.save_current_level(), 'Stage3 save failed'
    report.update({'map_saved': True, 'map_sha256_after': digest(MAP_FILE),
                   'protected_snapshot_unchanged': True, 'ok': True})


try:
    main()
    print('CINESET_HALL_LIGHT_OK', RUN_TAG)
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_HALL_LIGHT_FAIL', report['error'])
    raise
finally:
    RUN.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
