"""Fresh, lit actual-map thumbnails, or a guarded texture-only update.

capture: RHI commandlet with -AllowCommandletRendering, not -nullrhi.
import: NullRHI is sufficient. CATRUN_THUMBNAIL_CAPTURE points to capture.json.
No map or widget is saved. Capture-only lights/camera are transient.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import traceback
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
MODE = os.environ.get('CATRUN_THUMBNAIL_MODE', 'capture')
assert MODE in ('capture', 'import')
VIEWS = {
    'Tutorial': ((-235, -190, 184), (177, 5, 106), 83, (1., .9, .8)),
    'Stage1': ((212, 125, 210), (738, 343, 109), 73, (1., .9, .8)),
    'Stage2': ((1696, 3924, 215), (1335, 3482, 111), 82, (.8, .88, 1.)),
    # Current Stage3 converts layout Y to negative world Y. The November
    # thumbnail source predates that move and must not supply today's camera.
    'Stage3': ((-250, -3030, 650), (-250, -4000, 160), 75, (1., .94, .85)),
}
AS = u.EditorAssetLibrary
TARGETS = {stage: '/Game/UI/Continue/Thumbnails/T_Chapter_' + stage for stage in VIEWS}

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def disk(package):
    return ROOT / 'Content' / (package.removeprefix('/Game/') + '.uasset')

BEFORE = {str(p): sha(p) for folder in ('Content', 'Config')
          for p in (ROOT / folder).rglob('*') if p.is_file()}
R = {'ok': False, 'mode': MODE, 'scope': __doc__, 'thumbnails': {}, 'map_saves': 0}
(RUN / 'protected_before.json').write_text(json.dumps(BEFORE, indent=2), encoding='utf8')

def capture():
    assert '-nullrhi' not in u.SystemLibrary.get_command_line().lower()
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    levels = u.get_editor_subsystem(u.LevelEditorSubsystem)
    editor = u.get_editor_subsystem(u.UnrealEditorSubsystem)
    assert not editor.get_game_world()
    assert not u.EditorLoadingAndSavingUtils.get_dirty_map_packages()
    for stage, (location, aim, fov, color) in VIEWS.items():
        (RUN / 'progress.json').write_text(json.dumps({'stage':stage,'phase':'loading','ok':False}),encoding='utf8')
        assert levels.load_level('/Game/Maps/' + stage)
        world = editor.get_editor_world()
        pos = u.Vector(*location)
        rotation = u.MathLibrary.find_look_at_rotation(pos, u.Vector(*aim))
        camera = actors.spawn_actor_from_class(u.SceneCapture2D, pos, rotation, transient=True)
        light = actors.spawn_actor_from_class(u.PointLight, pos + u.Vector(0, 0, 65), u.Rotator(), transient=True)
        try:
            fill = light.get_component_by_class(u.PointLightComponent)
            fill.set_intensity(1800.)
            fill.set_attenuation_radius(1800.)
            fill.set_light_color(u.LinearColor(*color, 1.))
            fill.set_editor_property('cast_shadows', False)
            component = camera.get_component_by_class(u.SceneCaptureComponent2D)
            target = u.RenderingLibrary.create_render_target2d(world, 1280, 720,
                u.TextureRenderTargetFormat.RTF_RGBA8, u.LinearColor(0, 0, 0, 1), False)
            for key, value in dict(texture_target=target, capture_every_frame=False,
                capture_on_movement=False, fov_angle=float(fov),
                capture_source=u.SceneCaptureSource.SCS_FINAL_COLOR_LDR,
                primitive_render_mode=u.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST).items():
                component.set_editor_property(key, value)
            component.clear_show_only_components()
            for actor in u.GameplayStatics.get_all_actors_of_class(world, u.Actor):
                if any(word in actor.get_actor_label().lower() for word in
                    ('roof', 'ceiling', 'occluder', 'collision', 'accessblocker', 'set_descentstair')):
                    continue
                for mesh in actor.get_components_by_class(u.PrimitiveComponent):
                    if isinstance(mesh, (u.StaticMeshComponent, u.SkeletalMeshComponent)) and mesh.is_visible() \
                            and not mesh.get_editor_property('hidden_in_game'):
                        component.show_only_component(mesh)
            pp = component.get_editor_property('post_process_settings')
            for key, value in dict(override_auto_exposure_method=True,
                auto_exposure_method=u.AutoExposureMethod.AEM_MANUAL,
                override_auto_exposure_apply_physical_camera_exposure=True,
                auto_exposure_apply_physical_camera_exposure=False,
                override_auto_exposure_bias=True, auto_exposure_bias=1.4,
                override_vignette_intensity=True, vignette_intensity=.06).items():
                pp.set_editor_property(key, value)
            component.set_editor_property('post_process_settings', pp)
            assert u.CatrunAuthoringLibrary.finish_asset_compilation()
            assert u.CatrunAuthoringLibrary.refresh_sky_lighting(world)
            component.capture_scene()
            image = RUN / ('T_Chapter_' + stage + '.png')
            u.RenderingLibrary.export_render_target(world, target, str(RUN), image.name)
            data = image.read_bytes()
            assert data.startswith(b'\x89PNG\r\n\x1a\n') and struct.unpack('>II', data[16:24]) == (1280, 720)
            R['thumbnails'][stage] = dict(image=str(image), sha256=sha(image),
                map='/Game/Maps/' + stage, map_sha256=sha(ROOT / 'Content/Maps' / (stage + '.umap')),
                location=location, aim=aim, fov=fov, temporary_fill_intensity=1800,
                temporary_fill_radius=1800, exposure_bias=1.4)
            (RUN / 'capture_progress.json').write_text(json.dumps(R,indent=2),encoding='utf8')
        finally:
            actors.destroy_actor(light)
            actors.destroy_actor(camera)

def import_images():
    lock = ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner = lock.read_text()
    def locked():
        assert owner.startswith('cine-sets cmd ' + RUN.name + ' pid=') and lock.read_text() == owner, 'Serial import lease required'
    locked()
    source = Path(os.environ['CATRUN_THUMBNAIL_CAPTURE']).resolve()
    report = json.loads(source.read_text(encoding='utf8'))
    assert report['ok'] and report['mode'] == 'capture' and set(report['thumbnails']) == set(VIEWS)
    assert not u.EditorLoadingAndSavingUtils.get_dirty_map_packages()
    assert not u.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    R['capture_receipt'] = str(source)
    R['capture_receipt_sha256'] = sha(source)
    backup = RUN / 'Backup'
    backup.mkdir()
    for stage, package in TARGETS.items():
        record = report['thumbnails'][stage]
        image = Path(record['image'])
        assert sha(image) == record['sha256']
        assert sha(ROOT / 'Content/Maps' / (stage + '.umap')) == record['map_sha256'], 'Map changed since capture: ' + stage
        assert AS.does_asset_exist(package)
        original = disk(package)
        shutil.copy2(original, backup / original.name)
        assert sha(backup / original.name) == BEFORE[str(original)]
    for stage, package in TARGETS.items():
        record = report['thumbnails'][stage]
        task = u.AssetImportTask()
        for key, value in dict(filename=record['image'], destination_path=package.rsplit('/', 1)[0],
            destination_name=package.rsplit('/', 1)[1], automated=True, replace_existing=True,
            replace_existing_settings=False, save=False).items():
            task.set_editor_property(key, value)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        assert list(task.get_editor_property('imported_object_paths')) == [package + '.' + package.rsplit('/', 1)[1]]
        texture = AS.load_asset(package)
        assert isinstance(texture, u.Texture2D)
        assert (texture.blueprint_get_size_x(), texture.blueprint_get_size_y()) == (1280, 720)
        for key, value in dict(compression_settings=u.TextureCompressionSettings.TC_EDITOR_ICON,
            lod_group=u.TextureGroup.TEXTUREGROUP_UI, mip_gen_settings=u.TextureMipGenSettings.TMGS_NO_MIPMAPS,
            srgb=True).items():
            texture.set_editor_property(key, value)
        AS.set_metadata_tag(texture, 'CatrunCaptureSHA256', record['sha256'])
        locked()
        assert sha(disk(package)) == BEFORE[str(disk(package))], 'Concurrent thumbnail change'
        assert AS.save_loaded_asset(texture, False)
        R['thumbnails'][stage] = dict(record, texture=texture.get_path_name(), asset_sha256=sha(disk(package)))
    assert not u.EditorLoadingAndSavingUtils.get_dirty_map_packages()
    assert not u.EditorLoadingAndSavingUtils.get_dirty_content_packages()

try:
    capture() if MODE == 'capture' else import_images()
    R['ok'] = True
except Exception:
    R['error'] = traceback.format_exc()
finally:
    allowed = {str(disk(x)) for x in TARGETS.values()} if MODE == 'import' else set()
    changed = [p for p, h in BEFORE.items() if not Path(p).is_file() or sha(p) != h]
    R['changed_files'] = changed
    added = [str(p) for folder in ('Content', 'Config') for p in (ROOT / folder).rglob('*')
             if p.is_file() and str(p) not in BEFORE]
    R['new_protected_files'] = added
    R['unexpected_changes'] = [p for p in changed if p not in allowed] + added
    R['protected_unchanged'] = not R['unexpected_changes']
    R['ok'] = R['ok'] and R['protected_unchanged']
    (RUN / (MODE + '.json')).write_text(json.dumps(R, ensure_ascii=False, indent=2), encoding='utf8')
    if not R['ok']:
        raise RuntimeError(R.get('error', 'Protected files changed'))
