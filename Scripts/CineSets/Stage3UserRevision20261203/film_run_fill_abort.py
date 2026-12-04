"""Bounded saved-director E1 abort: actual light and input restoration; no package writes."""
import os,json,hashlib,traceback,time
from pathlib import Path
import unreal as u
root=Path(u.Paths.project_dir()).resolve();run=Path(os.environ['CINESET_RUN']);os.environ['CATRUN_USE_PLACED_DIRECTOR']='1';os.environ['CATRUN_REAL_EPILOGUE']='0'
connection=json.loads(Path(os.environ['CATRUN_STAGE3_REVISION_RECEIPT']).read_text(encoding='utf-8-sig'));creative=json.loads(Path(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT']).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert connection['ok'] and sha(root/'Content/Maps/Stage3.umap')==connection['map_sha256_after']
source=root/'Scripts/CineSets/FlowIntegration20261203/film_native_ending_flow.py';ns={'__name__':'__abort_fixture__','__file__':str(source)};exec(compile(source.read_text(encoding='utf-8-sig'),str(source),'exec'),ns)
S,R=ns['S'],ns['R'];u.unregister_slate_post_tick_callback(S['handle']);base_tick=ns['tick'];ns['capture']=lambda *args:None
R['kind']='actual_saved_E1_abort_runfill_restoration';R['production_completion_claim']=False

def end(error=None):
 if S.get('done'):return
 S['done']=True;R['error']=error;R['protected_unchanged']=all(sha(p)==h for p,h in ns['before'].items());R['ok']=not error and R['protected_unchanged'] and bool(R.get('restored'))
 (run/'run_fill_abort.json').write_text(json.dumps(R,indent=2));print('RUN_FILL_ABORT',R['ok'],error);u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
ns['finish']=end

def tick(dt):
 try:
  if S.get('aborted'):
   hidden=[a.get_editor_property('hidden') for a in S['lights']];flow=S['director'].flow
   assert all(hidden) and flow.get_phase()==u.CatrunCinematicPhase.IDLE and not S['director'].sequences.is_armed()
   assert not S['pc'].is_move_input_ignored() and not S['pc'].is_look_input_ignored()
   assert not flow.has_ending_letterbox() and not flow.is_ending_camera_shake_suppressed()
   R['restored']={'lights_hidden':hidden,'phase':str(flow.get_phase()),'bridge_armed':False,'input_restored':True,'bars_and_shake_ownership_released':True}
   end();return
  base_tick(dt)
  if S.get('done') or S.get('phase')!='play':return
  d=S['director'];player=S['players']['e1'];frame=player.get_current_time().time.frame_number.value
  assert S['sequenceactors']['e1'].get_sequence().get_path_name()==creative['sequences']['e1']['sequence']
  if d.flow.get_phase()==u.CatrunCinematicPhase.ARRIVAL and frame>=5:
   actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(S['cat'].get_world(),u.PointLight)};S['lights']=[actors['CINE_Ending_RunFill_'+str(i)] for i in range(3)]
   hidden=[a.get_editor_property('hidden') for a in S['lights']];assert not any(hidden)
   R['before_abort']={'e1_frame':frame,'lights_hidden':hidden,'sequence':creative['sequences']['e1']['sequence']}
   d.flow.abort_ending();S['aborted']=True
 except Exception:end(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
