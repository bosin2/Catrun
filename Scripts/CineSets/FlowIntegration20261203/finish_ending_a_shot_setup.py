"""Measured film06 correction: retain the readable OTS and reduce clipped fill."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap';EXPECTED='9eb3234761c1874a6fd155dc8b2685cfdb051fc5fa5b19b5436645dcf3170ec8'
R={'ok':False,'packages_saved':0}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    assert sha(MAP)==EXPECTED
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'))
    assert backup['sha256'].lower()==EXPECTED and sha(Path(backup['backup']))==EXPECTED
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);assert le.load_level('/Game/Maps/Stage3')
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors();by={a.get_actor_label():a for a in actors}
    specs={'CAM_E3A_01_PawThreshold':((-130,-4400,5),(-250,-4525,8),40),
           'CAM_E3A_02_MaouFaceCU':((-315,-3650,83),(-250,-3505,98),45),
           'CAM_E3A_03_OverMaouToLight':((-160,-3240,140),(-250,-4300,50),35)}
    untouched={a.get_path_name():a.get_actor_transform().export_text() for a in actors if a.get_actor_label() not in specs}
    for label,(src,dst,lens) in specs.items():
        a=by[label];assert isinstance(a,u.CineCameraActor)
        a.set_actor_location(u.Vector(*src),False,True)
        a.set_actor_rotation(u.MathLibrary.find_look_at_rotation(u.Vector(*src),u.Vector(*dst)),True)
        c=a.get_cine_camera_component();c.set_editor_property('current_focal_length',lens)
        focus=c.get_editor_property('focus_settings');focus.set_editor_property('manual_focus_distance',(u.Vector(*src)-u.Vector(*dst)).length());c.set_editor_property('focus_settings',focus)
    light=by['CINE_Ending_GateFill_20261203'];lc=light.get_component_by_class(u.RectLightComponent)
    assert light.get_editor_property('hidden') and lc.get_editor_property('intensity')==1500.
    lc.set_intensity(120.)
    lc.set_light_color(u.LinearColor(1.,.85,.65,1.))
    # One bounded cinematic-only floor and backlight. Normal gameplay keeps
    # them hidden; the floor has no collision or navigation contribution.
    ac=u.get_editor_subsystem(u.EditorActorSubsystem)
    floor_label='CINE_Ending_ExitFloor_20261203';back_label='CINE_Ending_ExitBacklight_20261203'
    assert floor_label not in by and back_label not in by
    floor=ac.spawn_actor_from_class(u.StaticMeshActor,u.Vector(-250,-4950,-5))
    floor.set_actor_label(floor_label);floor.tags=['CatrunEndingCinematicOnly']
    floor.static_mesh_component.set_static_mesh(u.load_asset('/Engine/BasicShapes/Cube'))
    floor.set_actor_scale3d(u.Vector(12,8,.1))
    floor.static_mesh_component.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    floor.static_mesh_component.set_editor_property('can_ever_affect_navigation',False)
    floor.static_mesh_component.set_cast_shadow(False)
    floor.set_actor_hidden_in_game(True);floor.static_mesh_component.set_hidden_in_game(False,False)
    back=ac.spawn_actor_from_class(u.RectLight,u.Vector(-250,-4880,100))
    back.set_actor_label(back_label);back.tags=['CatrunEndingCinematicOnly']
    back.set_actor_rotation(u.MathLibrary.find_look_at_rotation(back.get_actor_location(),u.Vector(-250,-4500,5)),True)
    bc=back.get_component_by_class(u.RectLightComponent);bc.set_mobility(u.ComponentMobility.MOVABLE)
    bc.set_editor_property('intensity_units',u.LightUnits.LUMENS);bc.set_intensity(400.)
    bc.set_editor_property('attenuation_radius',900.);bc.set_editor_property('source_width',300.);bc.set_editor_property('source_height',150.)
    bc.set_cast_shadows(True);bc.set_light_color(u.LinearColor(1.,.9,.78,1.))
    back.set_actor_hidden_in_game(True);bc.set_hidden_in_game(False,False)
    assert untouched=={a.get_path_name():a.get_actor_transform().export_text() for a in actors if a.get_actor_label() not in specs}
    assert le.save_current_level()
    R.update(ok=True,packages_saved=1,map_before_sha256=EXPECTED,map_after_sha256=sha(MAP),backup=backup,fill_lumens=120,cameras=specs,visible_actors=[floor_label,back_label])
except Exception:R['error']=traceback.format_exc()
finally:(RUN/'ending_a_scene.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
if not R['ok']:raise RuntimeError(R['error'])
print('CINESET_ENDING_A_SCENE',R['ok'])
