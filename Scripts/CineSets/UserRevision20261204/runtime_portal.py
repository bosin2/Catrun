"""Actual saved Stage1 exit -> Stage2 arrival, with whole-viewport camera samples.

CATRUN_PORTAL_CONNECTION_RECEIPT: connector's portal_sequences_connected.json,
or CATRUN_PORTAL_STAGE1_CONNECTION_RECEIPT plus
CATRUN_PORTAL_STAGE2_CONNECTION_RECEIPT for separately saved subset connections.
The existing portal fixture checkpoint is reused unchanged: one deliberate pawn
placement at the real exit overlap, not a manual level/puzzle playthrough.
Native checkpoint writes are permitted ONLY under this run's isolated User/Saved.
No map, asset, configuration, or user's existing SaveGames may change.
"""
import ast, hashlib, json, os, time, traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
DATA={'maps':{}}; CONNECTIONS={}
for key in ('stage1','stage2'):
 path=os.environ.get('CATRUN_PORTAL_'+key.upper()+'_CONNECTION_RECEIPT') or os.environ.get('CATRUN_PORTAL_CONNECTION_RECEIPT')
 assert path,'Missing connected map receipt: '+key
 receipt=Path(path).resolve(); data=json.loads(receipt.read_text(encoding='utf-8-sig'))
 assert data['ok'] and data['protected_unchanged'] and key in data['maps'],key
 DATA['maps'][key]=data['maps'][key]; CONNECTIONS[key]=str(receipt)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for key,row in DATA['maps'].items():
 assert row['saved'] and sha(ROOT/'Content'/(row['map'][6:]+'.umap'))==row['map_sha256_after']
assert Path(u.Paths.project_saved_dir()).resolve()==(RUN/'User/Saved').resolve(), 'Save path is not isolated'
assert '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
SOURCE=ROOT/'Scripts/PortalCinematic/capture_pie.py'
# Reuse its proven floor-traced exit placement without importing its PIE startup.
node=next(n for n in ast.parse(SOURCE.read_text(encoding='utf-8-sig')).body
          if isinstance(n,ast.FunctionDef) and n.name=='checkpoint')
exec(compile(ast.Module(body=[node],type_ignores=[]),str(SOURCE),'exec'),globals())
BEFORE={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames')
        for p in (ROOT/folder).rglob('*') if p.is_file()}
R={'ok':False,'scope':__doc__,'checks':{},'shots':[],'samples':[],
   'connection_receipts':CONNECTIONS,'checkpoint_source':str(SOURCE),
   'checkpoint_source_sha256':sha(SOURCE),'isolated_save_directory':u.Paths.project_saved_dir()}
S={'start':time.monotonic(),'phase':'boot','targets':{},'seen':set(),'last_sample':{}}
GS=u.GameplayStatics

def xyz(v):return [v.x,v.y,v.z]
def check(name,value):
 R['checks'][name]=bool(value)
 assert value,name
def phase(name):S.update(phase=name,changed=time.monotonic())
def named(world,cls):
 return next((a for a in GS.get_all_actors_of_class(world,u.Actor) if a.get_class().get_name()==cls),None)
def shot(world,pc,name,row):
 path=RUN/(name+'.png')
 u.SystemLibrary.execute_console_command(world,'Shot showui -nosuffix filename="'+path.as_posix()+'"',pc)
 R['shots'].append(dict(row,file=str(path)))
def finish(error=None):
 if S.get('done'):return
 S['done']=True
 unchanged=all(Path(p).is_file() and sha(p)==h for p,h in BEFORE.items())
 R.update(error=error,protected_unchanged=unchanged,wall_seconds=time.monotonic()-S['start'],
          isolated_saves=[str(p) for p in (RUN/'User/Saved/SaveGames').rglob('*') if p.is_file()])
 R['ok']=not error and unchanged and bool(R['checks']) and all(R['checks'].values())
 (RUN/'runtime_portal.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
 print('CATRUN_PORTAL_RUNTIME',R['ok'],error)
 u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()

def identify(world,key):
 cls='BP_Stage1PortalExit_C' if key=='stage1' else 'BP_Stage2PortalArrival_C'
 director=named(world,cls);assert director,cls
 actor=director.get_editor_property('CinematicActor');assert actor
 seq=actor.get_sequence();expected=DATA['maps'][key]['new']
 check(key+' saved actor sequence matches connected candidate',seq.get_path_name()==expected)
 if key not in S['targets']:
  cuts=[section for track in seq.find_tracks_by_type(u.MovieSceneCameraCutTrack) for section in track.get_sections()]
  targets=[]
  for index,cut in enumerate(cuts):
   start,end=cut.get_start_frame(),cut.get_end_frame()
   inset=min(9,max(1,(end-start)//4))
   targets += [(start+inset,'cut_%02d_start'%index),(end-inset-1,'cut_%02d_end'%index)]
  assert targets,'No camera cuts'
  S['targets'][key]=sorted(targets)
  R.setdefault('sequences',{})[key]={'path':expected,'start':seq.get_playback_start(),
    'end':seq.get_playback_end(),'camera_capture_targets':targets,'actor':actor.get_path_name()}
 return director,actor.get_editor_property('sequence_player')

def sample(world,pc,cat,key,player):
 if not player:return
 current=player.get_current_time().time
 frame=current.frame_number.value+current.sub_frame
 # Natural playback only; no Seek/SetPlaybackPosition or direct Play calls.
 if not player.is_playing():return
 cam=player.get_active_camera_component();mgr=GS.get_player_camera_manager(world,0)
 row={'stage':key,'frame':frame,'world_seconds':GS.get_time_seconds(world),
      'camera':cam.get_path_name() if cam else None,'view':pc.get_view_target().get_name(),
      'eye':xyz(mgr.get_camera_location()),'fov':mgr.get_fov_angle(),
      'pawn':xyz(cat.get_actor_location()),'input_ignored':pc.is_move_input_ignored(),
      'hud_hidden':u.CatrunLevelFlowLibrary.should_hide_gameplay_hud(world)}
 if cam:
  row.update(projection=str(cam.projection_mode),ortho_width=cam.ortho_width,
             eye_to_pawn_cm=(mgr.get_camera_location()-cat.get_actor_location()).length())
 if frame-S['last_sample'].get(key,-100)>=6:
  R['samples'].append(row);S['last_sample'][key]=frame
 for target,label in S['targets'][key]:
  tag=key+'_'+label
  if tag not in S['seen'] and target<=frame<target+3:
   shot(world,pc,tag,row);S['seen'].add(tag);break

def tick(dt):
 try:
  assert time.monotonic()-S['start']<300,'Portal runtime timeout: '+S['phase']
  world=next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
              if not g.get_name().startswith('Default__') and g.get_world()),None)
  if not world:return
  pc,cat=GS.get_player_controller(world,0),GS.get_player_pawn(world,0)
  if not pc or not cat:return
  stage=world.get_name();g=GS.get_time_seconds(world)
  if S['phase']=='boot':
   assert stage=='Stage1','Launch from saved Stage1'
   if g<5 or pc.is_move_input_ignored():return
   move=cat.get_component_by_class(u.CharacterMovementComponent)
   if move.movement_mode!=u.MovementMode.MOVE_WALKING:return
   identify(world,'stage1');checkpoint(world,cat)
   R['checkpoint_pawn']=xyz(cat.get_actor_location());phase('departure');return
  if stage=='Stage1':
   d,p=identify(world,'stage1');sample(world,pc,cat,'stage1',p)
   assert time.monotonic()-S['changed']<120,'Stage1 exit failed to travel'
   return
  check('Native travel reached Stage2',stage=='Stage2')
  d,p=identify(world,'stage2');sample(world,pc,cat,'stage2',p)
  if S['phase']=='departure':phase('arrival')
  if S['phase']=='arrival':
   if not d.get_editor_property('Finished'):return
   if pc.is_move_input_ignored() or pc.is_look_input_ignored():return
   check('Arrival actually started',d.get_editor_property('Started'))
   check('Arrival completed naturally',d.get_editor_property('Finished'))
   check('Gameplay HUD eligibility restored',not u.CatrunLevelFlowLibrary.should_hide_gameplay_hud(world))
   check('Puzzle suspension restored',not u.CatrunPuzzleSuspension.is_suspended(world))
   S['restored_at']=g;phase('restored');return
  if S['phase']=='restored':
   if g-S['restored_at']<.5:return
   shot(world,pc,'stage2_gameplay_restored',{'stage':'stage2','world_seconds':g})
   S['move_start']=xyz(cat.get_actor_location());S['shot_at']=g;phase('capture_wait');return
  if S['phase']=='capture_wait':
   if g-S['shot_at']<.3:return
   phase('move');return
  if S['phase']=='move':
   cat.add_movement_input(u.Vector(0,-1,0),1.,False)
   if cat.get_actor_location().y>S['move_start'][1]-3:
    assert time.monotonic()-S['changed']<8,'Restored pawn did not accept movement';return
   check('Actual gameplay movement restored',True)
   for key in ('stage1','stage2'):
    check(key+' natural playback camera samples present',sum(x['stage']==key for x in R['samples'])>=2)
    check(key+' start/end viewport images requested',sum(x.get('stage')==key for x in R['shots'])>=2)
   check('All requested whole viewport images exist',all(Path(x['file']).is_file() for x in R['shots']))
   R['move_end']=xyz(cat.get_actor_location());finish()
 except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
