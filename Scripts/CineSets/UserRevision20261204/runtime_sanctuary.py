"""Saved Stage3 sanctuary fixture. Isolated process, no asset/map/profile writes.
One player/armor staging and explicit hearing stimulus; subsequent room crossing
uses actual CharacterMovement. Bounded native ending controller lifetime only,
not a manual puzzle playthrough or full cinematic completion.
"""
import hashlib,json,os,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
receipt=Path(os.environ['CATRUN_SANCTUARY_CONNECTION_RECEIPT'])
connected=json.loads(receipt.read_text(encoding='utf-8-sig'))
assert connected['ok'] and connected['map_saved']
assert sha(ROOT/'Content/Maps/Stage3.umap')==connected['map_sha256_after']
before={str(p):sha(p) for folder,pattern in [('Content','*.umap'),('Config','*.ini'),('Saved/SaveGames','*')]
        for p in (ROOT/folder).rglob(pattern) if p.is_file()}
S={'phase':'boot','start':time.monotonic()}
R={'ok':False,'scope':__doc__,'connection_receipt':str(receipt),'checks':[],'shots':[],'hud':[],'packages_saved':0}
def xyz(v):return [v.x,v.y,v.z]
def check(name,value,detail=None):
 R['checks'].append({'name':name,'ok':bool(value),'detail':detail});assert value,(name,detail)
def key(down):
 u.SystemLibrary.execute_console_command(S['w'],'Catrun.Basket.TestKey Tab '+('down' if down else 'up'),S['pc'])
def shot(name):
 p=RUN/(name+'.png');u.SystemLibrary.execute_console_command(S['w'],'Shot showui -nosuffix filename="'+p.as_posix()+'"',S['pc']);R['shots'].append(str(p))
def hud(label,hidden):
 rows=[]
 for cls in (u.CatrunMinimapWidget,u.CatrunPlayerStatusWidget):
  widgets=[x for x in u.WidgetLibrary.get_all_widgets_of_class(S['w'],cls,False) if x.is_in_viewport()]
  check(label+' owns '+cls.__name__,len(widgets)==1)
  opacity=widgets[0].get_render_opacity();rows.append({'class':cls.__name__,'opacity':opacity})
  check(label+' '+cls.__name__+' hidden' if hidden else label+' '+cls.__name__+' restored',opacity<.01 if hidden else opacity>.99)
 R['hud'].append({'label':label,'widgets':rows,'gameplay_hidden':u.CatrunLevelFlowLibrary.should_hide_gameplay_hud(S['w'])})
def hear(target):
 event=u.CatrunSoundEvent();event.source=u.CatrunSoundSource.DEVICE;event.kind=u.CatrunSoundKind.DEVICE
 event.size=u.CatrunSoundSize.LARGE;event.location=target
 S['armor'].on_sound_heard(event,10000.)
def stage_player(y):
 S['move'].stop_movement_immediately();S['cat'].set_actor_location(u.Vector(-250,y,26.2),False,True)
 S['move'].set_movement_mode(u.MovementMode.MOVE_WALKING)
def phase(name,g):S.update(phase=name,at=g)
def finish(error=None):
 if S.get('done'):return
 S['done']=True
 try:
  if S.get('w'):key(False)
  if S.get('director') and S['director'].flow.get_phase()!=u.CatrunCinematicPhase.IDLE:S['director'].flow.abort_ending()
 except Exception:error=(error or '')+'\nCleanup:'+traceback.format_exc()
 R.update(error=error,protected_unchanged=all(Path(p).is_file() and sha(p)==h for p,h in before.items()),wall_seconds=time.monotonic()-S['start'])
 R['ok']=not error and R['protected_unchanged'] and bool(R['checks']) and all(x['ok'] for x in R['checks'])
 (RUN/'runtime_sanctuary.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
 print('CATRUN_SANCTUARY',R['ok'],error);u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
 try:
  assert time.monotonic()-S['start']<150,'Sanctuary fixture timeout'
  if S['phase']=='boot':
   w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
   if not w:return
   cat=u.GameplayStatics.get_player_character(w,0);pc=u.GameplayStatics.get_player_controller(w,0);g=u.GameplayStatics.get_time_seconds(w)
   if not cat or not pc or g<5 or pc.is_move_input_ignored():return
   assert w.get_name()=='Stage3' and '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
   directors=list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunEndingDirector));assert len(directors)==1
   d=directors[0];check('Saved director sanctuary enabled',d.get_editor_property('bEnableSanctuary'))
   volume=d.sanctuary_volume;R['volume']={'center':xyz(volume.get_world_location()),'extent':xyz(volume.get_unscaled_box_extent())}
   armors=list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunArmor));assert armors
   armor=min(armors,key=lambda a:abs(a.get_actor_location().y+2500))
   S.update(w=w,cat=cat,pc=pc,director=d,armor=armor,armors=armors,move=cat.get_component_by_class(u.CharacterMovementComponent))
   armor.get_component_by_class(u.CharacterMovementComponent).stop_movement_immediately();armor.set_actor_location(u.Vector(-250,-2500,100),False,True)
   armor.set_editor_property('PatrolPoints',[]);armor.set_editor_property('bReturnToPost',False)
   R['fixture_staging']={'player':[-250,-2820,26.2],'armor':armor.get_actor_label(),'armor_location':[-250,-2500,100],'selected_armor_patrol_disabled_in_disposable_world':True,'hearing':'injected actual native OnSoundHeard device stimulus, not player bell'}
   stage_player(-2820);u.SystemLibrary.execute_console_command(w,'r.SetRes 1280x720w',pc);key(True);phase('outside',g);return
  g=u.GameplayStatics.get_time_seconds(S['w']);cat=S['cat'];d=S['director'];elapsed=g-S['at']
  if S['phase']=='outside':
   if elapsed<.5:return
   check('Outside room is ordinary gameplay',not u.CatrunEndingDirector.is_player_in_sanctuary(S['w']))
   hud('outside_tab',False);shot('outside_tab');hear(cat.get_actor_location())
   check('Native armor accepted outside pursuit',S['armor'].has_destination());phase('enter',g);return
  if S['phase']=='enter':
   if cat.get_actor_location().y>-3020:
    assert elapsed<8,'Actual movement failed to cross room entry';cat.add_movement_input(u.Vector(0,-1,0),1.);return
   S['move'].stop_movement_immediately();phase('inside',g);return
  if S['phase']=='inside':
   if elapsed<.5:return
   check('Room active before ending starts',u.CatrunEndingDirector.is_player_in_sanctuary(S['w']) and d.flow.get_phase()==u.CatrunCinematicPhase.IDLE)
   check('Player move/look input remains free',not S['pc'].is_move_input_ignored() and not S['pc'].is_look_input_ignored())
   hud('inside_tab',True);shot('inside_tab')
   check('Every actual armor sanctuary suppressed',all(a.is_sanctuary_suppressed() for a in S['armors']))
   check('Old pursuit discarded',not S['armor'].has_destination())
   S['frozen']={a.get_actor_label():xyz(a.get_actor_location()) for a in S['armors']};hear(cat.get_actor_location());phase('hold',g);return
  if S['phase']=='hold':
   if elapsed<1:return
   drift=max((a.get_actor_location()-u.Vector(*S['frozen'][a.get_actor_label()])).length() for a in S['armors'])
   check('Armors cannot coast or pursue into the room',drift<.1,{'max_drift_cm':drift})
   check('Hearing in sanctuary cannot rearm pursuit',not S['armor'].has_destination());phase('exit',g);return
  if S['phase']=='exit':
   if cat.get_actor_location().y<-2800:
    assert elapsed<8,'Actual movement failed to leave room';cat.add_movement_input(u.Vector(0,1,0),1.);return
   S['move'].stop_movement_immediately();phase('restored',g);return
  if S['phase']=='restored':
   if elapsed<.5:return
   hud('outside_restored',False);shot('outside_restored')
   check('Armor suppression released',all(not a.is_sanctuary_suppressed() for a in S['armors']))
   # Shot is queued: retain the outside world/HUD for subsequent render ticks.
   phase('restored_capture_wait',g);return
  if S['phase']=='restored_capture_wait':
   if elapsed<.4:return
   check('Restored HUD capture exists before next staging',(RUN/'outside_restored.png').is_file())
   # Reject a new target inside the room even while the player is outside.
   hear(u.Vector(-250,-3050,100));check('Room target rejected outside sanctuary',not S['armor'].has_destination())
   key(False);stage_player(-3020);phase('ending_start',g);return
  if S['phase']=='ending_start':
   if elapsed<.4:return
   result=d.flow.begin_ending(cat,d.sequences.first_camera,d.choice)
   check('Native ending controller starts',result[0] if isinstance(result,tuple) else result)
   phase('ending',g);return
  if S['phase']=='ending':
   if elapsed<.4:return
   check('Deliberate ending bars remain',d.flow.has_ending_letterbox())
   check('Ending protection remains',u.CatrunEndingDirector.is_player_in_sanctuary(S['w']))
   hud('ending',True);shot('ending_bars')
   result=d.flow.begin_player_choice(d.flow.get_playback_id(),d.sequences.quarter_view,d.leave_volume,d.stay_volume)
   check('Native choice controller opens',result[0] if isinstance(result,tuple) else result);phase('choice',g);return
  if S['phase']=='choice':
   if elapsed<.3:return
   check('Choice preserves bars and sanctuary',d.flow.has_ending_letterbox() and u.CatrunEndingDirector.is_player_in_sanctuary(S['w']))
   check('Choice releases player movement',not S['pc'].is_move_input_ignored())
   d.flow.abort_ending();phase('abort_inside',g);return
  if S['phase']=='abort_inside':
   if elapsed<.3:return
   check('Abort removes ending mask but retains physical room protection',not d.flow.has_ending_letterbox() and u.CatrunEndingDirector.is_player_in_sanctuary(S['w']))
   check('All requested whole UI captures written',all(Path(p).is_file() for p in R['shots']))
   finish()
 except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
