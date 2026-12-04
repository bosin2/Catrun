"""Saved Stage3: real releases/gate/reveal -> E1 -> choice -> epilogue -> menu.

Disposable fixture stages the pawn near each real release interaction and places
S3_P2's statue at its geometric seat. Native APIs perform release/seating/reveals;
actual movement crosses the final 400cm trigger. No state flags, events, gate
leaves, content packages or configurations are written. This is not a complete
manual puzzle playthrough. Enemy motion is held for the bounded fixture only.
"""
import hashlib,json,math,os,re,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
ENDING=os.environ.get('CATRUN_REVIEW_ENDING','a');assert ENDING in ('a','b')
EPI=True
PLACED=True
BUNDLE=os.environ.get('CATRUN_ENDING_SEQUENCE_BUNDLE','ending_runtime_sequences01')
LABELS={k:BUNDLE+'/'+k for k in ('e1','a','b')}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
receipts={k:json.loads((ROOT/'Saved/CineSets20261202'/label/'production_sequence.json').read_text()) for k,label in LABELS.items()}
for r in receipts.values():assert r['ok'] and sha(ROOT/'Content'/(r['asset'][6:]+'.uasset'))==r['asset_sha256']
staging=json.loads((ROOT/'Saved/CineSets20261202'/LABELS['e1']/'ending_e1_staging.json').read_text())
guard=json.loads((ROOT/'Saved/CineSets20261202'/LABELS['e1']/'guard.json').read_text())
bstage=json.loads((ROOT/'Saved/CineSets20261202'/LABELS['b']/'ending_b_readback_staging.json').read_text())
protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))+[p for p in (ROOT/'Saved/SaveGames').rglob('*') if p.is_file()]
before={str(p):sha(p) for p in protected}
R={'ok':False,'kind':'real_native_final_gate_to_menu_fixture','full_manual_puzzle_playthrough':False,
   'staged_prerequisite_geometry':True,'pre_gate_player_repositions':[],'post_gate_player_teleports':0,
   'release_flag_writes':0,'puzzle_flag_writes':0,'gate_flag_writes':0,'gate_transform_writes':0,
   'gate_event_broadcasts_by_fixture':0,'native_gate_events':[],'final_reveal_events':[],
   'native_releases':[],'actual_epilogue_media':True,'packages_saved':0,'ending':ENDING,'events':[],'samples':[],'shots':[]}
R['actual_epilogue_media']=EPI
S={'phase':'boot','start':time.monotonic(),'last':None}
def transform(v):return u.Transform(u.Vector(*v['t']),u.Quat(*v['q']).rotator(),u.Vector(*v['s']))
def phase(phase,ident,ending):R['events'].append({'phase':str(phase),'id':ident,'ending':str(ending),'wall':time.monotonic()-S['start']})
def failure(reason):S['failure']=str(reason)
def epilogue(ident,ending):S['epilogue']={'id':ident,'ending':str(ending)}
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    try:
        if R.get('menu_return'):
            R['cleanup']={'world_travel_completed':True,'old_world_objects_destroyed':True}
        elif S.get('director') and u.SystemLibrary.is_valid(S['director']):
            S['director'].sequences.disarm()
            pc=S['pc'];cat=S['cat'];mesh=cat.get_component_by_class(u.SkeletalMeshComponent)
            R['cleanup']={'move_input_restored':not pc.is_move_input_ignored(),'look_input_restored':not pc.is_look_input_ignored(),'anim_instance_restored':mesh.get_anim_instance()==S.get('anim'),'flow':str(S['director'].flow.get_phase())}
    except Exception:
        error=(error or '')+'\nCleanup: '+traceback.format_exc()
    R.update(error=error,epilogue_callback=S.get('epilogue'),protected_unchanged=all(sha(Path(p))==h for p,h in before.items()))
    completed=bool(R.get('menu_return')) if EPI else bool(S.get('epilogue')) and R.get('cleanup',{}).get('move_input_restored') and R.get('cleanup',{}).get('anim_instance_restored')
    gate_phases=[e['phase'] for e in R['final_reveal_events']]
    R['native_gate_proof']={'three_native_releases':len(R['native_releases'])==3,
                          'seated_by_native_puzzle':bool(R.get('native_statue_completed')),
                          'one_native_opening_event':len(R['native_gate_events'])==1,
                          'reveal_to_gate_observed':any('TO_GATE' in p or 'TOGATE' in p for p in gate_phases),
                          'reveal_opening_observed':any('OPENING' in p for p in gate_phases),
                          'walked_into_trigger':bool(R.get('gate_walk_started')),
                          'leaves_reached_native_stops':bool(R.get('leaves_reached_native_stops'))}
    pictures={row['picture'] for row in R.get('epilogue_states',[]) if row['phase']=='Pictures'}
    R['epilogue_picture_captures_complete']=pictures==set(range(4 if ENDING=='a' else 3))
    R['ok']=not error and completed and R['protected_unchanged'] and all(R['native_gate_proof'].values()) and R['epilogue_picture_captures_complete']
    (RUN/'native_flow.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_NATIVE_GATE_ENDING_FLOW',R['ok'],error)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def capture(w,pc,label):
    p=RUN/(label+'.png');u.SystemLibrary.execute_console_command(w,'HighResShot 1920x1080 filename="'+str(p).replace('\\','/')+'"',pc);R['shots'].append(str(p))

def capture_epilogue(w,pc,label):
    widgets=[widget for widget in u.ObjectIterator(u.CatrunEpilogueWidget)
             if not widget.get_name().startswith('Default__') and widget.is_in_viewport()
             and widget.get_world()==w]
    assert len(widgets)==1,'Actual epilogue widget missing'
    widget=widgets[0]
    R.setdefault('epilogue_states',[]).append({'phase':widget.get_presentation_phase(),'picture':widget.get_picture_index(),'elapsed':widget.get_presentation_elapsed(),'movie_seconds':widget.get_media_seconds()})
    target=widget.capture_diagnostic_slate(u.IntPoint(960,540));assert target
    u.RenderingLibrary.export_render_target(w,target,str(RUN),label+'.exr')
    R.setdefault('actual_slate_captures',[]).append(str(RUN/(label+'.exr')))

def poll_epilogue(w,pc,director,g):
    widgets=[widget for widget in u.ObjectIterator(u.CatrunEpilogueWidget)
             if not widget.get_name().startswith('Default__') and widget.is_in_viewport() and widget.get_world()==w]
    if not widgets:
        S.setdefault('epilogue_wait_started',g)
        assert g-S['epilogue_wait_started']<2,'Native EPILOGUE phase has no actual viewport widget'
        return
    assert len(widgets)==1,'Multiple active epilogue widgets'
    widget=widgets[0]
    if not S.get('epilogue'):
        S['epilogue']={'id':director.flow.get_playback_id(),'ending':str(director.flow.get_ending()),
                       'source':'phase_poll_and_actual_viewport_widget','widget':widget.get_path_name()}
    state={'phase':widget.get_presentation_phase(),'picture':widget.get_picture_index(),
           'elapsed':widget.get_presentation_elapsed(),'movie_seconds':widget.get_media_seconds(),'game':g}
    key=(state['phase'],state['picture'])
    if key!=S.get('last_epilogue_state'):
        R.setdefault('epilogue_observations',[]).append(state);S['last_epilogue_state']=key;persist()
    if not S.get('end_at'):
        capture(w,pc,'outcome_end');S['end_at']=g
    # Capture every real picture once after its crossfade, not a timer which can
    # miss an index or a Python multicast callback which may lose its proxy to GC.
    ready=(state['phase']=='Pictures' and state['elapsed']>=.6) or (state['phase']=='Movie' and state['movie_seconds']>=.5)
    if ready and key not in S.setdefault('captured_epilogue_states',set()):
        capture_epilogue(w,pc,'epilogue_'+state['phase'].lower()+'_'+str(state['picture']))
        S['captured_epilogue_states'].add(key);persist()

def prove_completion_at_menu(w):
    polled=any('COMPLETE' in e['phase'] for e in R['events'])
    expected_id=S.get('epilogue',{}).get('id')
    logfile=RUN/'ue.log'
    # Native Complete() logs only AFTER EpiloguePlaybackFinished accepted the
    # matching ID and changed flow to Complete. Travel can happen before our next
    # Slate post-tick, so retain this explicit source rather than inventing a poll.
    lines=logfile.read_text(encoding='utf-8',errors='replace').splitlines() if logfile.is_file() else []
    pattern=r'CatrunEpilogue complete id='+str(expected_id)+r'(?:\s|$)'
    line=next((row for row in reversed(lines) if expected_id is not None and re.search(pattern,row)),None)
    session=u.CatrunLevelFlowLibrary.get_flow_session(w)
    seen=session.can_skip_ending(u.CatrunEnding.LEAVE if ENDING=='a' else u.CatrunEnding.STAY) if session else False
    R['completion_proof']={'phase_polled_complete':polled,'native_completion_log':line,
                           'observed_playback_id':expected_id,'session_ending_seen':bool(seen),
                           'source':'phase_poll' if polled else 'native_completion_log_after_accepted_flow_completion'}
    assert (polled or line) and seen,'Actual Complete and session ending-seen proof are required'
    return True

def persist():
    (RUN/'native_flow_progress.json').write_text(json.dumps(R,indent=2),encoding='utf-8')

def gate_opened():
    obj=S['objectives']
    R['native_gate_events'].append({'wall':time.monotonic()-S['start'],
                                  'open':obj.get_editor_property('final_gate_open'),
                                  'pending':obj.get_editor_property('final_reveal_pending'),
                                  'player':list(S['cat'].get_actor_location().to_tuple())})

def reveal_changed(ident,reveal_phase,session):
    R['final_reveal_events'].append({'id':str(ident),'phase':str(reveal_phase),'session':session,
                                   'wall':time.monotonic()-S['start']})

def place_before_gate(location,yaw,reason):
    assert not S['objectives'].get_editor_property('final_gate_open')
    assert not S['objectives'].get_editor_property('final_reveal_pending')
    cat=S['cat'];before=cat.get_actor_transform().export_text()
    cat.get_component_by_class(u.CharacterMovementComponent).stop_movement_immediately()
    cat.set_actor_location(location,False,True)
    cat.set_actor_rotation(u.Rotator(yaw=yaw),True)
    R['pre_gate_player_repositions'].append({'reason':reason,'before':before,'after':cat.get_actor_transform().export_text()})

def inactive(reveal):return reveal.get_editor_property('phase')==u.CatrunPuzzleRevealPhase.INACTIVE

def prepare_tick(w,pc,cat,g):
    obj=S['objectives'];state=S['phase']
    assert S['director'].sequences.is_armed(),str(S['director'].sequences.get_last_arm_failure())
    assert g-S['prep_started']<240,'Prerequisite native interactions exceeded 240 game seconds'
    if state=='release_position':
        index=S['release_index'];device=obj.get_editor_property('devices')[index]
        housing=device.get_editor_property('housing');ring=device.get_editor_property('ring')
        distances=(60,50,70,45,80,40,88)
        attempt=S.get('release_attempt',0);assert attempt<len(distances),'No reachable real release pose: '+str(index)
        location=ring.get_actor_location()+housing.get_actor_right_vector()*distances[attempt];location.z=26.2
        place_before_gate(location,housing.get_actor_rotation().yaw-90,'release_%d_attempt_%d'%(index,attempt))
        S.update(phase='release_settle',since=g)
    elif state=='release_settle':
        if g-S['since']<.6:return True
        index=S['release_index']
        if obj.can_release(index,cat) and obj.try_release(index,cat):
            S.update(phase='release_wait',since=g)
        else:
            S['release_attempt']=S.get('release_attempt',0)+1;S['phase']='release_position'
    elif state=='release_wait':
        index=S['release_index'];device=obj.get_editor_property('devices')[index]
        assert g-S['since']<12,'Native release did not finish: '+str(index)
        if device.get_editor_property('released') and obj.get_editor_property('active_device')==-1:
            R['native_releases'].append({'index':index,'game_completed':g,'try_release_used':True})
            S.update(release_index=index+1,release_attempt=0,phase='release_position' if index<2 else 'seat_prepare')
            persist()
    elif state=='seat_prepare':
        assert obj.all_released()
        # Keep player outside the final radius while native S3_P2 seating/reveal runs.
        center=S['gate_center'];position=u.Vector(center.x,center.y+500,26.2)
        place_before_gate(position,-90,'park_outside_final_trigger_for_native_seating')
        puzzle=obj.get_editor_property('puzzle');ident=obj.get_editor_property('locked_puzzle_id')
        link=next(l for l in puzzle.get_editor_property('links') if l.get_editor_property('puzzle_id')==ident)
        statue=link.get_editor_property('statue');plate=link.get_editor_property('plate')
        location=statue.get_actor_location();statue_origin,_=statue.get_actor_bounds(False,False);plate_origin,_=plate.get_actor_bounds(False,False)
        offset=statue_origin-location;seat=u.Vector(plate_origin.x-offset.x,plate_origin.y-offset.y,location.z)
        R['statue_position_fixture']={'puzzle_id':str(ident),'actor':statue.get_actor_label(),
                                     'before':statue.get_actor_transform().export_text(),'target':list(seat.to_tuple())}
        statue.set_actor_location(seat,False,True)
        S.update(phase='seat_wait',since=g,puzzle=puzzle,locked_id=ident)
    elif state=='seat_wait':
        assert g-S['since']<40,'Native statue seating/gate reveal timed out'
        puzzle=S['puzzle'];ident=S['locked_id']
        link=next(l for l in puzzle.get_editor_property('links') if l.get_editor_property('puzzle_id')==ident)
        if puzzle.is_puzzle_seated(ident) and link.get_editor_property('completed') and inactive(puzzle.get_editor_property('reveal')) and not pc.is_move_input_ignored():
            R['native_statue_completed']={'game':g,'seated':True,'completed':True,'reveal_returned':True}
            S.update(phase='gate_settle',since=g)
            persist()
    elif state=='gate_settle':
        if g-S['since']<.6:return True
        offset=cat.get_actor_location()-S['gate_center']
        assert math.hypot(offset.x,offset.y)>400,'Approach must start outside real trigger'
        assert not obj.get_editor_property('final_gate_open') and not obj.get_editor_property('final_reveal_pending')
        # Each real release temporarily uses single-node animation, then restores
        # the gameplay AnimBP class with a newly created instance. E1 must restore
        # THIS post-release instance, not the one that existed at world startup.
        mesh=cat.get_component_by_class(u.SkeletalMeshComponent)
        baseline=mesh.get_anim_instance()
        assert baseline and u.SystemLibrary.is_valid(baseline),'Gameplay animation instance missing after native releases'
        mode=mesh.get_editor_property('animation_mode')
        R['animation_baselines']['before_gate']={'instance':baseline.get_path_name(),
            'class':baseline.get_class().get_path_name(),'mode':str(mode),
            'instance_changed_since_boot':baseline!=S['anim'],'game':g}
        assert mode==u.AnimationMode.ANIMATION_BLUEPRINT,'Native releases did not restore gameplay animation mode'
        assert R['animation_baselines']['before_gate']['class']==R['animation_baselines']['boot']['class'],'Native releases changed the gameplay AnimBP class'
        S['anim']=baseline
        R['gate_walk_started']={'game':g,'player':list(cat.get_actor_location().to_tuple()),'center':list(S['gate_center'].to_tuple())}
        S.update(phase='gate_walk',since=g)
    elif state=='gate_walk':
        assert g-S['since']<30,'Walking into native final trigger/reveal timed out'
        if obj.get_editor_property('final_reveal_pending') or obj.get_editor_property('final_gate_open'):
            R['gate_trigger_player']=list(cat.get_actor_location().to_tuple())
            S.update(phase='play',lastsample=-1,choice_begin=None)
            persist();return False
        direction=S['gate_center']-cat.get_actor_location();direction.z=0
        assert direction.length()>1
        cat.add_movement_input(direction/direction.length(),.35,False)
    else:return False
    return True
def tick(dt):
    try:
        assert time.monotonic()-S['start']<540,'Native gate/ending flow timeout'
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not w:return
        ending_observed=any('EPILOGUE' in e['phase'] or 'COMPLETE' in e['phase'] for e in R['events'])
        if EPI and ending_observed and w.get_name()!='Stage3':
            pc=u.GameplayStatics.get_player_controller(w,0)
            if pc and u.GameplayStatics.get_time_seconds(w)>2:
                menus=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.UserWidget,False)
                       if x.get_class().get_name()=='WBP_MainMenu_C' and x.is_in_viewport()
                       and x.is_visible() and x.get_is_enabled() and abs(x.get_render_opacity()-1)<.001]
                opening=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunOpeningPlayerWidget,False)
                         if x.is_in_viewport() and x.get_phase()!=u.CatrunOpeningPhase.IDLE]
                if len(menus)!=1 or opening:return
                if not S.get('menu_at'):
                    R['menu_return']={'map':w.get_name(),'complete_event':prove_completion_at_menu(w),'visible_enabled_menu':True,'active_opening':False}
                    assert R['menu_return']['map']=='MainMenu' and R['menu_return']['complete_event']
                    path=RUN/'menu_return.png'
                    u.SystemLibrary.execute_console_command(w,'Shot showui -nosuffix filename="'+str(path).replace('\\','/')+'"',pc)
                    R['shots'].append(str(path));R['menu_return']['capture_method']='Shot showui includes actual Slate menu'
                    S['menu_at']=time.monotonic()
                elif time.monotonic()-S['menu_at']>.5:
                    path=RUN/'menu_return.png'
                    assert path.is_file() and path.stat().st_size>0,'Actual menu UI screenshot was not written'
                    R['menu_return']['screenshot_sha256']=sha(path);finish()
            return
        pc=u.GameplayStatics.get_player_controller(w,0);cat=u.GameplayStatics.get_player_character(w,0)
        if not pc or not cat:return
        g=u.GameplayStatics.get_time_seconds(w)
        if S['last']==g:return
        S['last']=g
        if S['phase']=='boot':
            if g<4 or pc.is_move_input_ignored():return
            assert w.get_name()=='Stage3'
            command=u.SystemLibrary.get_command_line().lower()
            assert '-savetouserdir' in command and '-userdir=' in command,'Isolated save directory required'
            actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor)}
            director=actors['CINE_Ending_Director_20261203'];bridge=director.sequences
            assert bridge.is_armed(),str(bridge.get_last_arm_failure())
            obj=bridge.get_editor_property('objectives')
            assert not obj.get_editor_property('final_gate_open') and not obj.get_editor_property('final_reveal_pending')
            devices=obj.get_editor_property('devices')
            assert len(devices)==3 and not any(d.get_editor_property('released') for d in devices),'Fresh native devices required'
            leaves=[obj.get_editor_property(n) for n in ('final_leaf_left','final_leaf_right')]
            assert all(leaves)
            leaf_start=[leaf.get_actor_location() for leaf in leaves]
            center=(leaf_start[0]+leaf_start[1])*.5
            seqactors={k:bridge.get_editor_property(v) for k,v in {'e1':'arrival','a':'leave_outcome','b':'stay_outcome'}.items()}
            assert all(a.get_sequence().get_path_name().split('.')[0]==receipts[k]['asset'] for k,a in seqactors.items())
            S.update(pc=pc,cat=cat,actors=actors,director=director,objectives=obj,
                     anim=cat.get_component_by_class(u.SkeletalMeshComponent).get_anim_instance(),
                     players={k:a.get_editor_property('sequence_player') for k,a in seqactors.items()},
                     sequenceactors=seqactors,leaves=leaves,leaf_start=leaf_start,gate_center=center,
                     prep_started=g,release_index=0,release_attempt=0,phase='release_position')
            assert S['anim'],'Gameplay animation instance missing at startup'
            R['animation_baselines']={'boot':{'instance':S['anim'].get_path_name(),
                'class':S['anim'].get_class().get_path_name(),
                'mode':str(cat.get_component_by_class(u.SkeletalMeshComponent).get_editor_property('animation_mode')),'game':g}}
            bridge.on_failure.add_callable(failure);bridge.on_epilogue_requested.add_callable(epilogue)
            obj.on_final_gate_opening.add_callable(gate_opened)
            reveal=obj.get_editor_property('final_reveal')
            assert reveal.get_editor_property('enabled') and inactive(reveal),'Real native final reveal must be available'
            reveal.on_phase_changed.add_callable(reveal_changed)
            R['arm']='saved_auto_arm';R['hostiles_frozen_for_fixture']=[]
            for actor in list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunArmor))+list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunCandle)):
                R['hostiles_frozen_for_fixture'].append(actor.get_path_name())
                actor.set_actor_tick_enabled(False)
                for movement in actor.get_components_by_class(u.PawnMovementComponent):
                    movement.stop_movement_immediately();movement.set_component_tick_enabled(False)
            persist();return
        if S['phase']!='play':
            if prepare_tick(w,pc,cat,g):return
        if S.get('failure'):raise RuntimeError(S['failure'])
        director=S['director'];phase_now=director.flow.get_phase()
        if str(phase_now)!=S.get('observed_phase'):
            R['events'].append({'phase':str(phase_now),'wall':time.monotonic()-S['start']})
            S['observed_phase']=str(phase_now)
        if g-S.get('lastsample',0)>=.25:
            leaf_deltas=[leaf.get_actor_location()-initial for leaf,initial in zip(S['leaves'],S['leaf_start'])]
            if abs(leaf_deltas[0].x+310)<.1 and abs(leaf_deltas[1].x-310)<.1 and all(abs(v.y)<.1 and abs(v.z)<.1 for v in leaf_deltas):
                R['leaves_reached_native_stops']={'game':g,'delta_cm':[list(v.to_tuple()) for v in leaf_deltas]}
            R['samples'].append({'game':g,'phase':str(phase_now),'entry_frame':S['players']['e1'].get_current_time().time.frame_number.value,'player':list(cat.get_actor_location().to_tuple()),'view':pc.get_view_target().get_actor_label(),'move_ignored':pc.is_move_input_ignored(),'movement_mode':str(cat.get_component_by_class(u.CharacterMovementComponent).movement_mode)})
            S['lastsample']=g
            (RUN/'native_flow_progress.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
        if phase_now==u.CatrunCinematicPhase.CHOICE:
            if S['choice_begin'] is None:
                S['choice_begin']=g
                current_anim=cat.get_component_by_class(u.SkeletalMeshComponent).get_anim_instance()
                R['choice']={'entry':list(cat.get_actor_location().to_tuple()),'anim_restored':current_anim==S['anim'],
                             'anim_instance':current_anim.get_path_name() if current_anim else None,
                             'anim_class':current_anim.get_class().get_path_name() if current_anim else None,
                             'move_enabled':not pc.is_move_input_ignored()}
                assert R['choice']['anim_restored'] and R['choice']['move_enabled']
                capture(w,pc,'choice_start')
            if g-S['choice_begin']>.5:
                target=(director.leave_volume if ENDING=='a' else director.stay_volume).get_world_location()
                d=target-cat.get_actor_location();d.z=0
                assert d.length()>1,'Choice target reached without overlap dispatch'
                cat.add_movement_input(d/d.length(),.35,False)
        if phase_now==u.CatrunCinematicPhase.OUTCOME and not S.get('outcome_shot'):
            capture(w,pc,'outcome_start');S['outcome_shot']=True
        if phase_now==u.CatrunCinematicPhase.EPILOGUE:
            poll_epilogue(w,pc,director,g)
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
