"""Apply the checked grass layout to Cine_Field through the shared CineSets commandlet runner."""
import copy
import hashlib
import importlib.util
import json
import os
import shutil
import traceback
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
PROJECT = Path(u.Paths.project_dir()).resolve()
MAP = '/Game/Maps/Cinematic/Cine_Field'
MAP_FILE = PROJECT / 'Content/Maps/Cinematic/Cine_Field.umap'
BASE = '/Game/Cinematics/Sets/CineField'
RUN_ID = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8]
ASSETS = f'{BASE}/FieldRefine20261203/Run_{RUN_ID}'
TAG = 'CineFieldRefine20261203'
GRASS = BASE + '/Materials/M_CineField_Grass'
LIT = BASE + '/Materials/M_CineField_VertexLit'
OLD = {k: BASE + '/Meshes/SM_CineField_Grass' + k.title() for k in ('near', 'mid', 'far')}
NAMES = {'near': 'SM_FieldGrass_Near', 'mid': 'SM_FieldGrass_Mid',
         'frame': 'SM_FieldGrass_FrameClump', 'accent': 'SM_FieldEdge_FallenLogAndStones'}
ADD = {'frame': 'Field_FrameClump', 'accent': 'Field_FallenLogAndStones'}
BACKGROUND = ('BG_L2_WoodlandEdge', 'BG_L1_MeadowTufts', 'BG_L1_TransitionShrubsRocks',
              'BG_L3_Ridges', 'BG_L4_FarForest')
CAMERAS = {'CAM_O_C03_CatEyeCU': (156, -52, 26), 'CAM_O_C04_LanternSweep': (90, -60, 20),
           'CAM_EA_FieldDay_CatByRock': (150, -95, 48), 'CAM_O_C05_SideMedium': (-25, -330, 70)}
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
EAL = u.EditorAssetLibrary
report = {'ok': False, 'map_saved': False, 'map': MAP, 'asset_root': ASSETS, 'run_id': RUN_ID,
          'assets_created': {}, 'added_actors': {}}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def package_file(package):
    return (PROJECT / 'Content' / package.removeprefix('/Game/')).with_suffix('.uasset')


def object_path(obj):
    return obj.get_path_name() if obj else None


def object_name(package):
    return package + '.' + package.rsplit('/', 1)[1]


def check_dirty(stage, allowed=()):
    io = u.EditorLoadingAndSavingUtils
    packages = {p.get_path_name() for p in (*io.get_dirty_content_packages(), *io.get_dirty_map_packages())}
    unexpected = packages.difference(allowed)
    report.setdefault('dirty_checks', {})[stage] = sorted(packages)
    if unexpected:
        raise RuntimeError(f'{stage}: unexpected unsaved packages {sorted(unexpected)}')


def rotation(r):
    return (r.roll, r.pitch, r.yaw)


def snapshot(actors):
    rows = {}
    for a in actors:
        key = a.get_path_name()
        rows[key] = dict(label=a.get_actor_label(), kind=a.get_class().get_name(), folder=str(a.get_folder_path()),
                         tags=list(map(str, a.tags)), hidden=bool(a.get_editor_property('hidden')),
                         loc=a.get_actor_location().to_tuple(), rot=rotation(a.get_actor_rotation()),
                         scale=a.get_actor_scale3d().to_tuple(), tick=a.is_actor_tick_enabled(),
                         collision=a.get_actor_enable_collision())
        for c in a.get_components_by_class(u.ActorComponent):
            prop = c.get_editor_property
            row = dict(kind=c.get_class().get_name(), tick=c.is_component_tick_enabled(),
                       tags=list(map(str, prop('component_tags'))))
            if isinstance(c, u.SceneComponent):
                row.update(loc=prop('relative_location').to_tuple(), rot=rotation(prop('relative_rotation')),
                           scale=prop('relative_scale3d').to_tuple(), vis=c.is_visible(), hidden=prop('hidden_in_game'),
                           mobility=str(prop('mobility')), parent=object_path(c.get_attach_parent()))
            if isinstance(c, u.PrimitiveComponent):
                row.update(collision=str(c.get_collision_enabled()), profile=str(c.get_collision_profile_name()),
                           overlap=prop('generate_overlap_events'), shadow=prop('cast_shadow'),
                           nav=prop('can_ever_affect_navigation'))
            if isinstance(c, u.MeshComponent):
                row['materials'] = [object_path(m) for m in c.get_materials()]
                row['overrides'] = [object_path(m) for m in prop('override_materials')]
            if isinstance(c, u.StaticMeshComponent):
                row['mesh'] = object_path(prop('static_mesh'))
            if isinstance(c, u.SkinnedMeshComponent):
                row['skinned_asset'] = object_path(c.get_skinned_asset())
            if isinstance(c, u.SkeletalMeshComponent):
                row.update(animation_mode=str(prop('animation_mode')),
                           animation=prop('animation_data').export_text(), anim_class=object_path(prop('anim_class')))
            if isinstance(c, u.CineCameraComponent):
                row.update(focal=prop('current_focal_length'), aperture=prop('current_aperture'),
                           lens=prop('lens_settings').export_text(), focus=prop('focus_settings').export_text(),
                           filmback=prop('filmback').export_text(), sensor_width=prop('filmback').sensor_width,
                           sensor_height=prop('filmback').sensor_height)
            if isinstance(c, u.LightComponentBase):
                color = prop('light_color')
                row.update(intensity=prop('intensity'), color=(color.r, color.g, color.b, color.a))
            if isinstance(c, u.ExponentialHeightFogComponent):
                row.update(fog={k: prop(k) for k in ('fog_density', 'fog_height_falloff', 'start_distance')})
            assert c.get_path_name() not in rows
            rows[c.get_path_name()] = row
    return rows


def make_asset(geometry, path, material, ml):
    # Always use the create-only API; meshlib's save helper can delete an existing package.
    assert not EAL.does_asset_exist(path) and not package_file(path).exists(), path
    dm = ml.to_dynamic(geometry)
    assert dm.get_triangle_count() == len(geometry.t), path
    options = u.GeometryScriptCreateNewStaticMeshAssetOptions()
    for prop, value in {'enable_recompute_normals': False, 'enable_recompute_tangents': True,
                        'enable_nanite': False, 'enable_collision': False}.items():
        options.set_editor_property(prop, value)
        assert options.get_editor_property(prop) == value
    result = u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dm, path, options)
    candidates = result if isinstance(result, tuple) else (result,)
    mesh, = [obj for obj in candidates if isinstance(obj, u.StaticMesh)]
    assert object_path(mesh) == object_name(path)
    mesh.set_material(0, material)
    assert mesh.get_material(0) == material
    return mesh


def add_actor(key, mesh):
    a = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(0, 0, 0), u.Rotator(0, 0, 0))
    c = a.static_mesh_component
    c.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    c.set_static_mesh(mesh)
    c.set_collision_profile_name('NoCollision')
    c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    c.set_editor_property('generate_overlap_events', False)
    c.set_editor_property('can_ever_affect_navigation', False)
    c.set_editor_property('cast_shadow', key == 'accent')
    c.set_component_tick_enabled(False)
    a.set_actor_enable_collision(False)
    a.set_actor_tick_enabled(False)
    a.set_actor_label(ADD[key])
    a.set_folder_path('FieldRefinement')
    a.tags = [*a.tags, u.Name(TAG), u.Name(TAG + '_' + RUN_ID)]
    assert c.static_mesh == mesh and c.get_material(0) == mesh.get_material(0)
    assert c.get_collision_enabled() == u.CollisionEnabled.NO_COLLISION and not a.get_actor_enable_collision()
    assert not c.get_editor_property('generate_overlap_events') and not c.get_editor_property('can_ever_affect_navigation')
    assert not a.is_actor_tick_enabled() and not c.is_component_tick_enabled()
    assert c.get_editor_property('cast_shadow') == (key == 'accent')
    report['added_actors'][ADD[key]] = object_path(a)
    return a


def main():
    if not __debug__:
        raise RuntimeError('Python assertions must be enabled for preservation checks')
    layout_path = Path(__file__).with_name('layout.py')
    spec = importlib.util.spec_from_file_location('cine_field_refine_layout', layout_path)
    layout = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(layout)
    lock = PROJECT / 'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner = lock.read_text(encoding='utf-8-sig')
    assert owner.startswith('cine-sets cmd ' + RUN.name + ' pid='), 'commandlet runner lock owner mismatch'
    check_dirty('before_backup_and_load')
    assert MAP_FILE.is_file()
    # The binary backup is sufficient only for an internally packaged map.
    for directory in ('__ExternalActors__', '__ExternalObjects__'):
        directory = PROJECT / 'Content' / directory / 'Maps/Cinematic/Cine_Field'
        assert not (directory.exists() and any(p.is_file() for p in directory.rglob('*'))), directory
    assert all(f.suffix == '.umap' for f in MAP_FILE.parent.glob('Cine_Field.*')), 'unexpected map sidecars'
    source_hash = digest(MAP_FILE)
    backup = PROJECT / 'Saved/Backups' / ('FieldRefine20261203_' + RUN_ID) / MAP_FILE.name
    backup.parent.mkdir(parents=True, exist_ok=False)
    shutil.copy2(MAP_FILE, backup)
    report['backup'] = {'path': str(backup), 'sha256': digest(backup), 'source_sha256': source_hash}
    assert report['backup']['sha256'] == source_hash == digest(MAP_FILE)
    assert LE.load_level(MAP)
    check_dirty('after_load')
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert object_path(world) == object_name(MAP)
    actors = list(ACT.get_all_level_actors())
    labels = {}
    for a in actors:
        name = a.get_actor_label()
        labels.setdefault(name, []).append(a)
        assert TAG not in map(str, a.tags) and name not in ADD.values(), 'refinement already present or label occupied'
    assert not EAL.does_directory_exist(ASSETS) and not package_file(ASSETS).with_suffix('').exists()
    protected = [*OLD.values(), GRASS, LIT]
    for label in BACKGROUND:
        actor, = labels[label]
        assert 'CineFieldBG20261202' in map(str, actor.tags)
        protected.append(actor.static_mesh_component.static_mesh.get_path_name().split('.')[0])
    for label, location in CAMERAS.items():
        actor, = labels[label]
        assert isinstance(actor, u.CineCameraActor) and tuple(actor.get_actor_location().to_tuple()) == location, label
    grass_components = {}
    for key, original in OLD.items():
        actor, = labels['Field_Grass_' + key.title()]
        assert isinstance(actor, u.StaticMeshActor) and 'CineField20261202' in map(str, actor.tags)
        assert tuple(actor.get_actor_location().to_tuple()) == (0., 0., 0.)
        assert tuple(actor.get_actor_scale3d().to_tuple()) == (1., 1., 1.)
        assert rotation(actor.get_actor_rotation()) == (0., 0., 0.)
        c = actor.static_mesh_component
        assert object_path(c.static_mesh) == object_name(original) and object_path(c.get_material(0)) == object_name(GRASS)
        grass_components[key] = c
    source_assets = {p: digest(package_file(p)) for p in protected}
    report['source_asset_sha256'] = source_assets
    before = snapshot(actors)
    report['existing_entries'] = len(before)
    (RUN / 'field_refine_before.json').write_text(json.dumps(before, ensure_ascii=False, indent=1), encoding='utf-8')
    grass_material, lit_material = u.load_asset(GRASS), u.load_asset(LIT)
    assert grass_material and lit_material
    geometry, report['geometry'] = layout.build_all()
    check_dirty('before_new_packages')
    paths = {k: ASSETS + '/' + name for k, name in NAMES.items()}
    new_mesh = {k: make_asset(g, paths[k], lit_material if k == 'accent' else grass_material, layout.ml)
                for k, g in geometry.items()}
    expected = copy.deepcopy(before)
    for key in ('near', 'mid'):
        c = grass_components[key]
        c.set_static_mesh(new_mesh[key])
        expected[c.get_path_name()]['mesh'] = object_path(new_mesh[key])
    added = {object_path(add_actor(k, new_mesh[k])) for k in ADD}
    all_actors = list(ACT.get_all_level_actors())
    assert {object_path(a) for a in all_actors} == {object_path(a) for a in actors} | added
    for name in ADD.values():
        a, = [a for a in all_actors if a.get_actor_label() == name]
        assert object_path(a) == report['added_actors'][name]
    after = snapshot([a for a in all_actors if object_path(a) not in added])
    diff = {k: {'before': before.get(k), 'after': after.get(k)} for k in before.keys() | after.keys()
            if before.get(k) != after.get(k)}
    report['existing_deltas'] = diff
    assert after == expected and len(diff) == 2, 'unexpected existing actor/component change'
    assert source_assets == {p: digest(package_file(p)) for p in protected}, 'source asset changed'
    remaining = {MAP, *paths.values()}
    for key, mesh in new_mesh.items():
        path = paths[key]
        check_dirty('before_save_' + key, remaining)
        assert lock.read_text(encoding='utf-8-sig') == owner and digest(MAP_FILE) == source_hash
        assert EAL.save_loaded_asset(mesh, only_if_is_dirty=False)
        file = package_file(path)
        assert file.is_file() and file.stat().st_size > 0
        report['assets_created'][path] = dict(sha256=digest(file), bytes=file.stat().st_size,
                                              material=object_path(mesh.get_material(0)), triangles=len(geometry[key].t))
        remaining.remove(path)
    check_dirty('before_map_save', {MAP})
    assert source_assets == {p: digest(package_file(p)) for p in protected}, 'source changed before map save'
    assert lock.read_text(encoding='utf-8-sig') == owner and object_path(world) == object_name(MAP)
    assert digest(MAP_FILE) == source_hash, 'map changed since backup; refusing save'
    assert LE.save_current_level(), 'map save failed'
    report['map_saved'] = True
    report['map_sha256_after'] = digest(MAP_FILE)
    assert report['map_sha256_after'] != source_hash
    assert source_assets == {p: digest(package_file(p)) for p in protected}, 'source asset changed during save'
    report['ok'] = True


if __name__ == '__main__':
    try:
        main()
        print('CINESET_FIELD_REFINE_OK', RUN_ID)
    except Exception:
        report['error'] = traceback.format_exc()
        print('CINESET_FIELD_REFINE_FAIL', report['error'])
        raise
    finally:
        (RUN / 'field_refine_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
