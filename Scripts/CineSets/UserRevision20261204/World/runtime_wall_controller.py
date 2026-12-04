"""Actual Stage3 viewport: controlled gameplay rays, native E1/A, abort and restoration.

Uses the existing native-gate fixture only for its real release/sequence lifecycle.
Does not claim a full ending playthrough: deliberately aborts during Outcome.
"""
import sys,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
before=snapshot()
source=ROOT/'Scripts/CineSets/UserRevision20261204/film_epilogue_ui.py'
N={'__name__':'__wall_controller_probe__','__file__':str(source)}
exec(compile(source.read_text(encoding='utf-8-sig'),str(source),'exec'),N)
base=N['ns'];flow_state=N['S'];u.unregister_slate_post_tick_callback(flow_state['handle'])
S={'start':time.monotonic(),'phase':'boot'}
R={'ok':False,'map_saved':False,'full_ending_playthrough':False,'method':'Actual game viewport, saved controller, nine-ray gameplay probe then native E1/Outcome and explicit abort','samples':[],'shots':[]}

def finish(error=None):
    if S.get('done'):return
    S['done']=True
    try:
        if flow_state.get('director') and u.SystemLibrary.is_valid(flow_state['director']):flow_state['director'].sequences.disarm()
        restore_probe()
    except Exception:error=(error or '')+'\nCleanup: '+traceback.format_exc()
    R.update(error=error,protected_unchanged=preserved(before),native_events=N['R'].get('events',[]))
    R['ok']=not error and R['protected_unchanged'] and bool(R.get('restored_after_destroy'))
    R['screenshot_hashes']={p:sha(p) for p in R['shots'] if Path(p).is_file()}
    write('wall_controller_runtime.json',R)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
base['finish']=finish;N['finish']=finish

def shot(label):
    p=RUN/(label+'.png')
    u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    R['shots'].append(str(p))

def material_counts():
    opaque=faded=other=0
    for c,slot,pair,original in S['bindings']:
        current=c.get_material(slot)
        if current==pair[0]:opaque+=1
        elif current==pair[1]:faded+=1
        else:other+=1
    row={'opaque':opaque,'faded':faded,'other':other,'managed':S['controller'].get_editor_property('managed_slot_count'),
        'native_faded':S['controller'].get_editor_property('faded_slot_count')}
    need(not other and opaque+faded==row['managed'],'Controller inventory disagrees with actual slots')
    return row

def start_probe():
    cat=S['cat'];cam=S['camera'];cc=cam.get_component_by_class(u.CameraComponent);move=cat.get_component_by_class(u.CharacterMovementComponent)
    S['probe_backup']={'cat':cat.get_actor_transform(),'cat_tick':cat.is_actor_tick_enabled(),'move_tick':move.is_component_tick_enabled(),
        'camera':cam.get_actor_transform(),'projection':cc.get_editor_property('projection_mode'),'width':cc.get_editor_property('ortho_width'),
        'target':S['pc'].get_view_target(),'mpc':u.MaterialLibrary.get_vector_parameter_value(S['world'],S['collection'],'CatPosition')}
    cat.set_actor_tick_enabled(False);move.stop_movement_immediately();move.set_component_tick_enabled(False)
    center=S['center'];location=center+u.Vector(300,300,300)
    cam.set_actor_location(location,False,True);cam.set_actor_rotation(u.MathLibrary.find_look_at_rotation(location,center),True)
    cc.set_editor_property('projection_mode',u.CameraProjectionMode.ORTHOGRAPHIC);cc.set_editor_property('ortho_width',800.)
    S['pc'].set_view_target_with_blend(cam,0.)
    S['probe_stage']='solid';S['since']=time.monotonic()

def restore_probe():
    backup=S.pop('probe_backup',None)
    if not backup:return
    cat=S['cat'];cam=S['camera'];cc=cam.get_component_by_class(u.CameraComponent)
    cat.set_actor_transform(backup['cat'],False,True);cat.set_actor_tick_enabled(backup['cat_tick'])
    cat.get_component_by_class(u.CharacterMovementComponent).set_component_tick_enabled(backup['move_tick'])
    cam.set_actor_transform(backup['camera'],False,True)
    cc.set_editor_property('projection_mode',backup['projection']);cc.set_editor_property('ortho_width',backup['width'])
    S['pc'].set_view_target_with_blend(backup['target'],0.)
    u.MaterialLibrary.set_vector_parameter_value(S['world'],S['collection'],'CatPosition',backup['mpc'])

def probe_tick(prefix):
    center=S['center'];p=center+(u.Vector(350,350,350) if S['probe_stage']=='solid' else u.Vector(-150,-150,-150))
    S['cat'].set_actor_location(p,False,True)
    u.MaterialLibrary.set_vector_parameter_value(S['world'],S['collection'],'CatPosition',u.LinearColor(p.x,p.y,p.z,1.))
    elapsed=time.monotonic()-S['since']
    if elapsed<4:return False
    label=prefix+'_'+S['probe_stage']
    if label not in S.setdefault('recorded',set()):
        row=material_counts();row.update(label=label,cat=list(p.to_tuple()),group_center=list(center.to_tuple()),cpd=S['cpd'])
        target=[c.get_material(slot)==pair[1] for c,slot,pair,original in S['bindings'] if c==S['wall_component']]
        need(target and all(target)==(S['probe_stage']=='faded') and (S['probe_stage']=='faded' or not any(target)), 'Actual target-wall material does not follow controlled ray')
        row['target_faded_slots']=sum(target);row['target_slots']=len(target)
        R['samples'].append(row);shot(label);S['recorded'].add(label)
    if elapsed<4.5:return False
    need((RUN/(label+'.png')).is_file(),'Viewport screenshot absent')
    if S['probe_stage']=='solid':S.update(probe_stage='faded',since=time.monotonic());return False
    return True

def tick(dt):
    try:
        need(time.monotonic()-S['start']<540,'Controller runtime timeout')
        if S['phase']=='boot':
            world=next((x.get_world() for x in u.ObjectIterator(u.GameInstance) if not x.get_name().startswith('Default__') and x.get_world()),None)
            if not world or u.GameplayStatics.get_time_seconds(world)<4:return
            pc=u.GameplayStatics.get_player_controller(world,0);cat=u.GameplayStatics.get_player_character(world,0)
            if not pc or not cat or pc.is_move_input_ignored():return
            controllers=list(u.GameplayStatics.get_all_actors_of_class(world,u.CatrunWallTransparencyController));need(len(controllers)==1,'One saved controller required')
            controller=controllers[0];need(controller.get_editor_property('managed_slot_count')>0,'Controller did not initialize')
            pairs=[(p.get_editor_property('opaque'),p.get_editor_property('translucent')) for p in controller.get_editor_property('material_pairs')]
            rows=list(u.GameplayStatics.get_all_actors_of_class(world,u.Actor));bindings=[]
            for actor in rows:
                for c in actor.get_components_by_class(u.PrimitiveComponent):
                    for slot in range(c.get_num_materials()):
                        material=c.get_material(slot)
                        pair=next((p for p in pairs if material in p),None)
                        if pair:bindings.append((c,slot,pair,pair[0]))
            wall=next(a for a in rows if a.get_actor_label()=='S3_Wall_0003');c=wall.get_component_by_class(u.StaticMeshComponent)
            center,extent=wall.get_actor_bounds(False,False)
            # CPD is private in this engine's Python wrapper. For this representative
            # wall the author uses its exact AABB for CPD16/20 (occlusion.py:192-213).
            # Do not invent a runtime getter or modify CPD to make the probe pass.
            cpd={'source':'representative wall exact actor AABB per occlusion.py:192-213; native controller reads actual internal CPD',
                'runtime_cpd_readback_available':False,'center':list(center.to_tuple()),'extent':list(extent.to_tuple())}
            S.update(world=world,pc=pc,cat=cat,controller=controller,bindings=bindings,wall_component=c,center=center,cpd=cpd,
                camera=next(a for a in rows if a.get_actor_label()=='E23_Shot_StepOff'),collection=u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion'))
            R.update(controller=controller.get_path_name(),pairs=len(pairs),slots=len(bindings),target_extent=list(extent.to_tuple()),
                radii={p[1].get_path_name():u.MaterialEditingLibrary.get_material_instance_scalar_parameter_value(p[1],'CameraClearRadius') for p in pairs})
            start_probe();S['phase']='before';return
        if S['phase']=='before':
            if probe_tick('gameplay'):
                restore_probe();S['phase']='native'
            return
        if S['phase']=='native':
            N['tick'](dt)
            if S.get('done'):return
            director=flow_state.get('director')
            if not director:return
            phase=director.flow.get_phase()
            key='e1' if phase==u.CatrunCinematicPhase.ARRIVAL else ('a' if phase==u.CatrunCinematicPhase.OUTCOME else None)
            if key:
                frame=flow_state['players'][key].get_current_time().time.frame_number.value
                target=180 if key=='e1' else 30
                label='controller_'+key+'_'+str(target)
                if frame>=target and label not in S.setdefault('recorded',set()):
                    row=material_counts();need(row['faded']==0 and row['native_faded']==0,'Cinematic architecture must use opaque companions')
                    row.update(label=label,phase=str(phase),observed_frame=frame);R['samples'].append(row);shot(label);S['recorded'].add(label)
                    if key=='a':S.update(phase='abort_wait',since=time.monotonic())
            return
        if S['phase']=='abort_wait' and time.monotonic()-S['since']>.5:
            need('controller_e1_180' in S['recorded'],'E1 comparison camera not captured')
            # Native Disarm retires/restores sequence evaluation first, then calls
            # BoundFlow->AbortEnding when bStarted (true throughout Outcome).
            # Calling flow.abort_ending alone would not prove sequence restoration.
            flow_state['director'].sequences.disarm()
            need(flow_state['director'].flow.get_phase()==u.CatrunCinematicPhase.IDLE,'Abort did not restore gameplay flow')
            need(not flow_state['director'].sequences.is_armed(),'Abort left sequence bridge armed')
            R['abort_api']='UCatrunEndingSequenceComponent::Disarm -> BoundFlow::AbortEnding -> Cleanup/Idle'
            start_probe();S['phase']='after';return
        if S['phase']=='after' and probe_tick('after_abort'):
            restore_probe();S['controller'].destroy_actor();S.update(phase='destroy_wait',since=time.monotonic());return
        if S['phase']=='destroy_wait' and time.monotonic()-S['since']>.5:
            need(all(c.get_material(slot)==original for c,slot,pair,original in S['bindings']),'EndPlay did not restore exact map materials')
            R['restored_after_destroy']=True
            need(all(Path(p).is_file() for p in R['shots']),'Actual screenshots incomplete');finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
