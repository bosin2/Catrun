"""Boot saved test-map prerequisites, then walk to the real native final gate."""
import sys,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
before=snapshot();S={'start':time.monotonic(),'phase':'boot'}
R={'ok':False,'package_writes':0,'runtime_flag_writes_by_fixture':0,'test_prerequisites_seeded_by_saved_bootstrap':True}
def finish(error=None):
    R.update(error=error,protected_unchanged=preserved(before))
    R['ok']=not error and R['protected_unchanged'];write('ending_test_runtime.json',R)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def shot(world,pc,name):u.SystemLibrary.execute_console_command(world,'Shot showui -nosuffix filename="'+str(RUN/(name+'.png')).replace('\\','/')+'"',pc)
def tick(dt):
    try:
        need(time.monotonic()-S['start']<180,'Test-map timeout')
        world=next((x.get_world() for x in u.ObjectIterator(u.GameInstance) if not x.get_name().startswith('Default__') and x.get_world()),None)
        if not world:return
        need(world.get_name()=='Stage3_EndingTest_20261204','Wrong map')
        pc=u.GameplayStatics.get_player_controller(world,0);cat=u.GameplayStatics.get_player_character(world,0)
        if not pc or not cat:return
        g=u.GameplayStatics.get_time_seconds(world)
        if S['phase']=='boot':
            boot=list(u.GameplayStatics.get_all_actors_of_class(world,u.CatrunEndingTestBootstrap))
            if not boot:return
            need(len(boot)==1,'Ambiguous test bootstrap')
            need(not boot[0].get_editor_property('setup_failure'),'Bootstrap failure: '+boot[0].get_editor_property('setup_failure'))
            if not boot[0].get_editor_property('ready'):return
            obj=list(u.GameplayStatics.get_all_actors_of_class(world,u.CatrunStage3Objectives))[0]
            director=list(u.GameplayStatics.get_all_actors_of_class(world,u.CatrunEndingDirector))[0]
            need(obj.all_released() and obj.puzzle.is_puzzle_seated(obj.locked_puzzle_id),'Prerequisites unavailable')
            need(not obj.final_gate_open and not obj.final_reveal_pending and director.sequences.is_armed(),'Gate prestate invalid')
            need(director.get_editor_property('enable_sanctuary'),'Copied sanctuary not enabled')
            need(not director.contains_sanctuary_point(cat.get_actor_location()),'Test should start outside room sanctuary')
            center=(obj.final_leaf_left.get_actor_location()+obj.final_leaf_right.get_actor_location())*.5
            need((cat.get_actor_location()-center).length()>410,'Player starts inside final trigger')
            need(abs(cat.get_actor_location().x+250)<3 and abs(cat.get_actor_location().y+2820)<3,'Test start is not room entrance')
            R.update(start=list(cat.get_actor_location().to_tuple()),gate=list(center.to_tuple()),all_released=True,puzzle_seated=True,director_armed=True,start_outside_sanctuary=True)
            shot(world,pc,'test_start');S.update(phase='settle',since=g,center=center,director=director,obj=obj);return
        if S['phase']=='settle':
            if g-S['since']<1:return
            S.update(phase='walk',since=g)
        if S['phase']=='walk':
            need(g-S['since']<90,'Native gate approach from room entrance timed out')
            if S['director'].contains_sanctuary_point(cat.get_actor_location()) and not R.get('sanctuary_entry'):
                R['sanctuary_entry']={'game':g,'position':list(cat.get_actor_location().to_tuple()),'source':'native ContainsSanctuaryPoint during actual movement'}
            if S['obj'].final_reveal_pending or S['obj'].final_gate_open:S.update(phase='reveal',since=g)
            else:
                direction=S['center']-cat.get_actor_location();direction.z=0;cat.add_movement_input(direction/direction.length(),.35,False)
        if S['phase']=='reveal':
            phase=S['director'].flow.get_phase()
            if phase==u.CatrunCinematicPhase.ARRIVAL:
                need(R.get('sanctuary_entry'),'Final gate reached without observed sanctuary entry')
                R.update(native_gate_open=S['obj'].final_gate_open,actual_ending_phase=str(phase),entry_player=list(cat.get_actor_location().to_tuple()))
                shot(world,pc,'test_native_arrival');S.update(phase='capture_wait',since=g)
        if S['phase']=='capture_wait' and g-S['since']>1:
            need((RUN/'test_start.png').is_file() and (RUN/'test_native_arrival.png').is_file(),'Actual captures absent');finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
