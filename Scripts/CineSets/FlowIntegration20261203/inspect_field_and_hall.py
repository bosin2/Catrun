"""Read-only saved camera/ground inputs for two authorized bounded refinements."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
LE=u.get_editor_subsystem(u.LevelEditorSubsystem);ACT=u.get_editor_subsystem(u.EditorActorSubsystem)
paths=list((ROOT/'Content/Maps').rglob('*.umap'))+list((ROOT/'Content/Cinematics/Sets/CineField').rglob('*.uasset'))
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
r={'ok':False}
try:
 assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets cmd '+RUN.name+' pid=')
 assert LE.load_level('/Game/Maps/Stage3')
 cam,=[a for a in ACT.get_all_level_actors() if a.get_actor_label()=='CAM_E1_04_HallWide']
 c=cam.get_cine_camera_component();f=c.get_editor_property('filmback')
 r['hall_camera']={'focal_mm':c.current_focal_length,'sensor_width_mm':f.sensor_width,'sensor_height_mm':f.sensor_height,
  'horizontal_fov_deg':c.field_of_view,'aspect_ratio':c.aspect_ratio,'constrain_aspect_ratio':c.constrain_aspect_ratio,
  'location':list(cam.get_actor_location().to_tuple()),'rotation':list(cam.get_actor_rotation().to_tuple())}
 assert LE.load_level('/Game/Maps/Cinematic/Cine_Field')
 a,=[a for a in ACT.get_all_level_actors() if a.get_actor_label()=='Field_Ground']
 c=a.static_mesh_component;m=c.get_material(0);ML=u.MaterialEditingLibrary
 r['ground']={'actor':a.get_path_name(),'mesh':c.static_mesh.get_path_name(),'material':m.get_path_name(),
  'class':m.get_class().get_name(),'scalar_parameters':list(map(str,ML.get_scalar_parameter_names(m))),
  'vector_parameters':list(map(str,ML.get_vector_parameter_names(m)))}
 if isinstance(m,u.Material):
  r['ground']['scalar_defaults']={n:ML.get_material_default_scalar_parameter_value(m,n) for n in r['ground']['scalar_parameters']}
  r['ground']['vector_defaults']={n:list(ML.get_material_default_vector_parameter_value(m,n).to_tuple()) for n in r['ground']['vector_parameters']}
 r['dirty_maps']=[x.get_path_name() for x in u.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
 r['dirty_content']=[x.get_path_name() for x in u.EditorLoadingAndSavingUtils.get_dirty_content_packages()]
 assert not r['dirty_maps'] and not r['dirty_content']
 r['ok']=True
except Exception:r['error']=traceback.format_exc()
finally:
 r['protected_unchanged']=all(Path(p).is_file() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items())
 r['ok']=r['ok'] and r['protected_unchanged']
 (RUN/'inputs.json').write_text(json.dumps(r,indent=2),encoding='utf8')
 print('CINESET_INPUTS',r['ok'])
if not r['ok']:raise RuntimeError(r)
