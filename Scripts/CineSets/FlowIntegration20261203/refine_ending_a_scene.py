"""Correct the three owned E3-A camera prototypes and card component visibility.
Keeps normal-game actor visibility, geometry, gameplay settings and sources intact.
"""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap'
EXPECTED='f87aea4aa908fa502a13c95ed4843685f02ebe9a2496ad81df4ac1924fa1bd98'
R={'ok':False,'packages_saved':0}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    assert sha(MAP)==EXPECTED
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'))
    assert backup['sha256'].lower()==EXPECTED and sha(Path(backup['backup']))==EXPECTED
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);assert le.load_level('/Game/Maps/Stage3')
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    by={a.get_actor_label():a for a in actors}
    specs={
      'CAM_E3A_01_PawThreshold':((-130,-4510,5),(-250,-4525,8),40,8),
      'CAM_E3A_02_MaouFaceCU':((-315,-3650,88),(-250,-3505,107),60,8),
      'CAM_E3A_03_OverMaouToLight':((-145,-3280,140),(-250,-4300,95),40,8)}
    card=by['CINE_HallLight_20261202_214230_8578587f72bb']
    selected=set(specs)|{card.get_actor_label(),'CINE_Ending_GateFill_20261203'}
    untouched={a.get_path_name():a.get_actor_transform().export_text() for a in actors if a.get_actor_label() not in selected}
    rows=[]
    for label,(src,dst,lens,aperture) in specs.items():
        a=by[label];assert isinstance(a,u.CineCameraActor)
        before=a.get_actor_transform().export_text()
        a.set_actor_location(u.Vector(*src),False,True)
        a.set_actor_rotation(u.MathLibrary.find_look_at_rotation(u.Vector(*src),u.Vector(*dst)),True)
        c=a.get_cine_camera_component();c.set_editor_property('current_focal_length',lens)
        c.set_editor_property('current_aperture',aperture)
        focus=c.get_editor_property('focus_settings')
        focus.set_editor_property('focus_method',u.CameraFocusMethod.MANUAL)
        focus.set_editor_property('manual_focus_distance',(u.Vector(*src)-u.Vector(*dst)).length())
        c.set_editor_property('focus_settings',focus)
        rows.append({'label':label,'before':before,'after':a.get_actor_transform().export_text(),'lens':lens,'aperture':aperture})
    assert card.get_editor_property('hidden')
    card.static_mesh_component.set_hidden_in_game(False,False)
    assert card.get_editor_property('hidden'), 'Normal gameplay card stays hidden'
    label='CINE_Ending_GateFill_20261203'
    assert label not in by, 'Do not replace an existing light'
    light=u.get_editor_subsystem(u.EditorActorSubsystem).spawn_actor_from_class(u.RectLight,u.Vector(-250,-3900,180))
    light.set_actor_label(label)
    light.tags=['CatrunEndingCinematicOnly']
    light.set_actor_rotation(u.MathLibrary.find_look_at_rotation(light.get_actor_location(),u.Vector(-250,-3505,95)),True)
    light.set_actor_hidden_in_game(True)
    lc=light.get_component_by_class(u.RectLightComponent)
    lc.set_mobility(u.ComponentMobility.MOVABLE)
    lc.set_editor_property('intensity_units',u.LightUnits.LUMENS)
    lc.set_intensity(1500)
    lc.set_editor_property('attenuation_radius',1200.)
    lc.set_editor_property('source_width',250.)
    lc.set_editor_property('source_height',250.)
    lc.set_cast_shadows(False)
    lc.set_hidden_in_game(False,False)
    assert untouched=={a.get_path_name():a.get_actor_transform().export_text() for a in actors if a.get_actor_label() not in selected}
    assert le.save_current_level()
    R.update(ok=True,packages_saved=1,cameras=rows,card=card.get_actor_label(),cinematic_fill=label,map_before_sha256=EXPECTED,map_after_sha256=sha(MAP),backup=backup,unrelated_actor_transforms_unchanged=len(untouched))
except Exception:R['error']=traceback.format_exc()
finally:
    (RUN/'ending_a_scene.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_ENDING_A_SCENE',R['ok'])
if not R['ok']:raise RuntimeError(R['error'])
