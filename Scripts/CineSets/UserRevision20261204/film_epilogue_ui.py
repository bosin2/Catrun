"""Current saved revision native gate through real epilogue/menu, whole UI capture.
No content writes; staged prerequisites remain explicit in reused gate fixture.
Requires run_parallel -EnableAudio for real media clock; no audio waveform claim.
"""
import os,json,hashlib,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
connection_path=Path(os.environ['CATRUN_STAGE3_REVISION_RECEIPT']);connection=json.loads(connection_path.read_text(encoding='utf-8-sig'))
creative_path=Path(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT']);creative=json.loads(creative_path.read_text(encoding='utf-8-sig'))
assert connection['ok'] and connection['map_saved'] and creative['ok']
assert sha(ROOT/'Content/Maps/Stage3.umap')==connection['map_sha256_after']
owner=json.loads((RUN/'owner.json').read_text(encoding='utf-8-sig'));assert owner['audio_enabled'] and owner['clock_mode']=='realtime_maxfps30'
source=ROOT/'Scripts/CineSets/FlowIntegration20261203/film_native_gate_ending_flow.py'
assert sha(source)=='75951f8f7b447296e418a02487d6f3d8909832976adbc780b09db1ecb664ab92'
ns={'__name__':'__current_ending_ui__','__file__':str(source)};exec(compile(source.read_text(encoding='utf-8-sig'),str(source),'exec'),ns)
S,R=ns['S'],ns['R'];u.unregister_slate_post_tick_callback(S['handle']);base_tick=ns['tick'];base_finish=ns['finish']
R.update(connection_receipt=str(connection_path),creative_receipt=str(creative_path),clock='realtime_maxfps30',capture_scope='Actual whole viewport Slate only; no diagnostic DrawWidget, recorded audio or full manual puzzle claim',presentation=[],whole_ui=[])
for k,row in creative['sequences'].items():
 assert connection['sequences'][k]['new']==row['sequence']
 p=ROOT/'Content'/(row['sequence'].split('.')[0][6:]+'.uasset');ns['before'][str(p)]=sha(p)
 ns['receipts'][k]['asset']=row['sequence'].split('.')[0]

def shot(w,pc,label):
 p=RUN/(label+'.png');u.SystemLibrary.execute_console_command(w,'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',pc);R['shots'].append(str(p))
ns['capture']=shot

def epilogue_capture(w,pc,label):
 widgets=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunEpilogueWidget,False) if x.is_in_viewport()]
 assert len(widgets)==1
 widget=widgets[0];row={'label':label,'path':str(RUN/(label+'.png')),'phase':widget.get_presentation_phase(),'picture':widget.get_picture_index(),'elapsed':widget.get_presentation_elapsed(),'movie_seconds':widget.get_media_seconds(),'visible':widget.is_visible(),'visibility':str(widget.get_visibility()),'opacity':widget.get_render_opacity()}
 try:
  row['cached_size']=list(u.SlateLibrary.get_local_size(widget.get_cached_geometry()).to_tuple())
 except Exception as ex:row['geometry_diagnostic_error']=str(ex)
 for key,name in (('front','CurrentPicture'),('back','PreviousPicture')):
  try:
   child=next(x for x in u.ObjectIterator(u.Image) if x.get_name()==name and x.get_path_name().startswith(widget.get_path_name()))
   resource=child.get_editor_property('brush').get_editor_property('resource_object')
   row[key]={'visibility':str(child.get_visibility()),'opacity':child.get_render_opacity(),'cached_size':list(u.SlateLibrary.get_local_size(child.get_cached_geometry()).to_tuple()),'brush_resource':resource.get_path_name() if resource else None}
  except Exception as ex:row[key]={'diagnostic_error':str(ex)}
 R['whole_ui'].append(row)
 R.setdefault('epilogue_states',[]).append(row.copy())
 shot(w,pc,label)
ns['capture_epilogue']=epilogue_capture

def finish(error=None):
 try:
  if ns['ENDING']=='a' and R.get('menu_return'):
   assert S.get('movie_later_samples',set())=={1.2,4.,7.4},'Eight-second day movie was not observed through 7.4 seconds'
  for path in R['shots']:
   p=Path(path);assert p.is_file(),'Missing whole-UI capture '+path
  R['screenshot_hashes']={p:sha(p) for p in R['shots']}
  R['whole_ui_pixel_status']='Pending offline pixel inspection; native flow pass alone does not prove visible media'
 except Exception:error=(error or '')+'\n'+traceback.format_exc()
 base_finish(error)
ns['finish']=finish

def tick(dt):
 try:
  world=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
  if world and world.get_name()!='Stage3':
   base_tick(dt);return
  d=S.get('director')
  if d and u.SystemLibrary.is_valid(d):
   if not S.get('identity_checked'):
    for k,a in S['sequenceactors'].items():assert a.get_sequence().get_path_name()==creative['sequences'][k]['sequence']
    S['identity_checked']=True
   phase=d.flow.get_phase()
   if phase in (u.CatrunCinematicPhase.ARRIVAL,u.CatrunCinematicPhase.CHOICE,u.CatrunCinematicPhase.OUTCOME,u.CatrunCinematicPhase.EPILOGUE):
    assert d.flow.has_ending_letterbox() and d.flow.is_ending_camera_shake_suppressed()
    if not R['presentation'] or R['presentation'][-1]['phase']!=str(phase):R['presentation'].append({'phase':str(phase),'mask':True,'shake_suppressed':True})
  base_tick(dt)
  if not S.get('done') and S.get('phase')=='play':
   d=S['director'];phase=d.flow.get_phase()
   if phase==u.CatrunCinematicPhase.EPILOGUE:
    widgets=[x for x in u.WidgetLibrary.get_all_widgets_of_class(S['cat'].get_world(),u.CatrunEpilogueWidget,False) if x.is_in_viewport()]
    if widgets and widgets[0].get_presentation_phase()=='Movie':
     widget=widgets[0]
     wipes=[x for x in u.ObjectIterator(u.CatrunWatercolorTransitionWidget) if x.get_parent() and x.get_parent().get_path_name().startswith(widget.get_path_name())]
     assert len(wipes)==1 and wipes[0].get_visibility()==u.SlateVisibility.COLLAPSED,'Idle watercolor overlay must stay collapsed during movie'
     R.setdefault('movie_overlay_observation',{'collapsed_checks':0,'runtime_mutations':0})['collapsed_checks']+=1
     t=widget.get_media_seconds()
     for target in (1.2,4.,7.4):
      if t>=target and target not in S.setdefault('movie_later_samples',set()):
       label='epilogue_movie_'+str(target).replace('.','_')
       epilogue_capture(S['cat'].get_world(),S['pc'],label);S['movie_later_samples'].add(target);break
   key='e1' if phase==u.CatrunCinematicPhase.ARRIVAL else (ns['ENDING'] if phase==u.CatrunCinematicPhase.OUTCOME else None)
   if key:
    frame=S['players'][key].get_current_time().time.frame_number.value
    thresholds=(20,60,180,392,465) if key=='e1' else ((70,100,118,190) if key=='a' else (45,130,190,240))
    for target in thresholds:
     label='scene_'+key+'_'+str(target)
     if frame>=target and label not in S.setdefault('scene_samples',set()):
      shot(S['cat'].get_world(),S['pc'],label);S['scene_samples'].add(label)
      R.setdefault('scene_samples',[]).append({'label':label,'target_frame':target,'observed_frame':frame,'view':S['pc'].get_view_target().get_actor_label()})
      break
 except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)

