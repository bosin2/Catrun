"""Keep floor contact and horns in the B medium shot; preserve all other staging."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap';EXPECTED='1fceded00f911d9e5837ac101802504a9840e5660b2b31688c826c46bf4f674d';R={'ok':False}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    assert sha(MAP)==EXPECTED
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'));assert backup['sha256'].lower()==EXPECTED and sha(Path(backup['backup']))==EXPECTED
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);assert le.load_level('/Game/Maps/Stage3')
    acts=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors();by={a.get_actor_label():a for a in acts}
    specs={'CAM_E3B_01_HugMedium':((-390,-3820,95),(-250,-3540,55),28),'CAM_E3B_02_CheekRubCU':((-345,-3640,105),(-250,-3505,100),45)}
    card=by['CINE_HallLight_20261202_214230_8578587f72bb'];selected=set(specs)|{card.get_actor_label()}
    unchanged={a.get_path_name():a.get_actor_transform().export_text() for a in acts if a.get_actor_label() not in selected}
    assert card.get_actor_scale3d().x==60
    for label,(src,dst,lens) in specs.items():
        a=by[label];assert isinstance(a,u.CineCameraActor)
        a.set_actor_location(u.Vector(*src),False,True);a.set_actor_rotation(u.MathLibrary.find_look_at_rotation(u.Vector(*src),u.Vector(*dst)),True)
        c=a.get_cine_camera_component();c.set_editor_property('current_focal_length',lens);c.set_editor_property('current_aperture',8)
        focus=c.get_editor_property('focus_settings');focus.set_editor_property('manual_focus_distance',(u.Vector(*src)-u.Vector(*dst)).length());c.set_editor_property('focus_settings',focus)
    assert unchanged=={a.get_path_name():a.get_actor_transform().export_text() for a in acts if a.get_actor_label() not in selected}
    assert le.save_current_level();R.update(ok=True,map_before_sha256=EXPECTED,map_after_sha256=sha(MAP),backup=backup,cameras=specs,card_width_cm=6000,packages_saved=1)
except Exception:R['error']=traceback.format_exc()
finally:(RUN/'ending_a_scene.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
if not R['ok']:raise RuntimeError(R['error'])
print('CINESET_ENDING_B_CAMERAS',R['ok'])
