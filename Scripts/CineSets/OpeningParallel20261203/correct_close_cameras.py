"""One complete-candidate camera correction; duplicate sequence only, no map or grass edits."""
import hashlib,json,math,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
SRC=ROOT/'Saved/CineSets20261202/opening_parallel02/opening_parallel.json'
R=json.loads(SRC.read_text());assert R['ok'];R.update(ok=False,source_receipt=str(SRC))
DEST='/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_'+RUN.name
MAP=ROOT/'Content/Maps/Cinematic/Cine_Field.umap'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
before=sha(MAP)
try:
 assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Cinematic/Cine_Field')
 seq=u.EditorAssetLibrary.duplicate_asset(R['sequence'],DEST+'/LS_Opening_Field');assert seq
 actors={a.get_actor_label():a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
 corrections={'CAM_O_C03_CatEyeCU':((-70,-130,80),(0,0,22),50,11), 'CAM_O_C04_LanternSweep':((-95,-155,100),(-10,0,30),35,11)}
 R['camera_corrections']={}
 for name,(pos,target,lens,aperture) in corrections.items():
  b=next(b for b in seq.get_bindings() if str(b.get_display_name())==name)
  assert not any(isinstance(t,u.MovieScene3DTransformTrack) for t in b.get_tracks())
  tr=b.add_track(u.MovieScene3DTransformTrack);sec=tr.add_section();sec.set_range(0,450)
  rot=u.MathLibrary.find_look_at_rotation(u.Vector(*pos),u.Vector(*target));values=[*pos,rot.roll,rot.pitch,rot.yaw,1,1,1]
  for ch,v in zip(sec.get_all_channels(),values):ch.set_default(v)
  child=seq.add_possessable(actors[name].get_cine_camera_component());child.set_parent(b)
  focus=math.dist(pos,target)
  for prop,value in [('CurrentFocalLength',lens),('CurrentAperture',aperture),('FocusSettings.ManualFocusDistance',focus)]:
   tr=child.add_track(u.MovieSceneFloatTrack);tr.set_property_name_and_path(prop.split('.')[-1],prop)
   sec=tr.add_section();sec.set_range(0,450);sec.get_channels_by_type(u.MovieSceneScriptingFloatChannel)[0].set_default(value)
  R['camera_corrections'][name]={'position':pos,'aim':target,'lens_mm':lens,'aperture':aperture,'focus_cm':focus}
 # Before OP04a's bell gift, the rescued cat has no collar/bell accessories.
 cat=actors['SCALE_Cat_PlayMesh'];comp=cat.skeletal_mesh_component
 names=[str(n) for n in comp.get_material_slot_names()]
 targets=[i for i,n in enumerate(names) if n in ('Collar_Red','Bell_Gold','Bell_Clapper')]
 assert len(targets)==3, names
 mat=u.AssetToolsHelpers.get_asset_tools().create_asset('M_Opening_PreBellHidden',DEST,u.Material,u.MaterialFactoryNew())
 mat.set_editor_property('blend_mode',u.BlendMode.BLEND_MASKED)
 mat.set_editor_property('used_with_skeletal_mesh',True)
 zero=u.MaterialEditingLibrary.create_material_expression(mat,u.MaterialExpressionConstant,-200,0)
 zero.set_editor_property('r',0.)
 u.MaterialEditingLibrary.connect_material_property(zero,'',u.MaterialProperty.MP_OPACITY_MASK)
 assert not u.MaterialEditingLibrary.recompile_material(mat)
 cb=seq.add_possessable(comp)
 for i in targets:
  tr=cb.add_track(u.MovieScenePrimitiveMaterialTrack)
  info=u.ComponentMaterialInfo();info.set_editor_property('material_slot_index',i);info.set_editor_property('material_slot_name',names[i]);info.set_editor_property('material_type',u.ComponentMaterialType.INDEXED_MATERIAL)
  tr.set_material_info(info);sec=tr.add_section();sec.set_range(0,450)
  sec.get_all_channels()[0].add_key(u.FrameNumber(0),mat)
 R['pre_bell_hidden_slots']=[names[i] for i in targets]
 assert u.EditorAssetLibrary.save_loaded_asset(mat,False)
 assert u.EditorAssetLibrary.save_loaded_asset(seq,False)
 R.update(ok=True,dest=DEST,sequence=seq.get_path_name(),map_unchanged=sha(MAP)==before)
 R['saved']={str(ROOT/'Content'/(DEST[6:]+'/LS_Opening_Field.uasset')):sha(ROOT/'Content'/(DEST[6:]+'/LS_Opening_Field.uasset'))}
except Exception:R['error']=traceback.format_exc()
R['map_unchanged']=sha(MAP)==before;R['ok']=R['ok'] and R['map_unchanged']
(RUN/'opening_parallel.json').write_text(json.dumps(R,indent=2));print('CINESET_OPENING_CAMERA',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','map changed'))
