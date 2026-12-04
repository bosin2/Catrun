"""Restore C03's original cat framing after correcting the marker from scale1 to2.

The camera and its look-at point move by the same factor about the cat pivot.
Focal length and orientation are preserved, so the cat's projected composition
matches the prior scale1 shot. No mesh, materials, animation or other actors change.
Run under Scripts/CineSets/run.ps1's shared editor lock.
"""
import hashlib
import json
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
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'ok': False, 'map_saved': False}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def close(a, b):
    return (a - b).length() < 0.001


def snapshot(cam):
    result = {}
    for actor in ACT.get_all_level_actors():
        if actor != cam:
            result[actor.get_path_name()] = actor.get_actor_transform().export_text()
    return result


def main():
    source_hash = sha(MAP_FILE)
    assert LE.load_level(MAP)
    actors = ACT.get_all_level_actors()
    cams = [a for a in actors if a.get_actor_label() == 'CAM_O_C03_CatEyeCU']
    cats = [a for a in actors if a.get_actor_label() == 'SCALE_Cat_PlayMesh']
    assert len(cams) == len(cats) == 1
    cam, cat = cams[0], cats[0]
    assert isinstance(cam, u.CineCameraActor)
    assert 'CineField20261202' in [str(t) for t in cam.tags]
    assert close(cat.get_actor_location(), u.Vector(0, 0, 0))
    assert close(cat.get_actor_scale3d(), u.Vector(2, 2, 2)), 'expected corrected play-cat scale'
    cc = cam.get_cine_camera_component()
    assert abs(cc.get_editor_property('current_focal_length') - 50.0) < 0.001
    fs = cc.get_editor_property('focus_settings')
    assert fs.get_editor_property('focus_method') == u.CameraFocusMethod.MANUAL
    before_loc = cam.get_actor_location()
    original = u.Vector(78, -26, 13)
    desired = u.Vector(156, -52, 26)
    desired_focus = (desired - u.Vector(0, 0, 26)).length()
    report.update({'source_sha256': source_hash, 'location_before': list(before_loc.to_tuple()),
                   'location_target': list(desired.to_tuple()), 'focus_target': desired_focus})
    if close(before_loc, desired) and abs(fs.manual_focus_distance - desired_focus) < 0.001:
        report.update({'ok': True, 'changed': False})
        return
    assert close(before_loc, original), 'camera changed since reviewed framing; refusing overwrite'
    assert abs(fs.manual_focus_distance * 2 - desired_focus) < 0.01, 'unexpected original focus'
    rotation = cam.get_actor_rotation().export_text()
    before = snapshot(cam)
    assert sha(MAP_FILE) == source_hash, 'map changed since load'
    backup_dir = ROOT / 'Saved/Backups' / ('CineFieldCamera_' + datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8])
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup = backup_dir / MAP_FILE.name
    shutil.copy2(MAP_FILE, backup)
    assert sha(backup) == source_hash
    report['backup'] = str(backup)
    cam.set_actor_location(desired, False, True)
    fs.set_editor_property('manual_focus_distance', desired_focus)
    cc.set_editor_property('focus_settings', fs)
    assert close(cam.get_actor_location(), desired)
    assert cam.get_actor_rotation().export_text() == rotation
    assert snapshot(cam) == before
    assert sha(MAP_FILE) == source_hash, 'map changed before save'
    assert LE.save_current_level()
    report.update({'ok': True, 'changed': True, 'map_saved': True, 'other_actor_count': len(before),
                   'other_actor_transforms_unchanged': True, 'map_sha256_after': sha(MAP_FILE)})


try:
    main()
    print('CINESET_FIELD_FRAME_OK', report)
except Exception:
    report['error'] = traceback.format_exc()
    raise
finally:
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / 'field_camera_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
