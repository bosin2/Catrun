"""Real game pawn and saved sequences, native E1/E2/outcome traversal.

One explicit pre-arm staging teleport and simulated final-gate notification.
Exercises actual continuous sequence playback and CharacterMovement choice input.
Epilogue callback is observed, never treated as completed real media or marked seen.
"""
import hashlib,json,math,os,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
ENDING=os.environ.get('CATRUN_REVIEW_ENDING','a');assert ENDING in ('a','b')
EPI=os.environ.get('CATRUN_REAL_EPILOGUE','1')=='1'
PLACED=os.environ.get('CATRUN_USE_PLACED_DIRECTOR','0')=='1'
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
R={'ok':False,'kind':'continuous_native_saved_sequence_game_fixture','puzzle_completion_simulated':True,'pre_arm_staging_teleports':1,'post_arm_teleports':0,'actual_epilogue_media':False,'packages_saved':0,'ending':ENDING,'events':[],'samples':[],'shots':[]}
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
    R['ok']=not error and completed and R['protected_unchanged']
    (RUN/'native_flow.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_NATIVE_ENDING_FLOW',R['ok'],error)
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
def tick(dt):
    try:
        assert time.monotonic()-S['start']<200,'Native flow timeout'
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not w:return
        if EPI and S.get('epilogue') and w.get_name()!='Stage3':
            pc=u.GameplayStatics.get_player_controller(w,0)
            if pc and u.GameplayStatics.get_time_seconds(w)>2:
                menus=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.UserWidget,False)
                       if x.get_class().get_name()=='WBP_MainMenu_C' and x.is_in_viewport()
                       and x.is_visible() and x.get_is_enabled() and abs(x.get_render_opacity()-1)<.001]
                opening=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunOpeningPlayerWidget,False)
                         if x.is_in_viewport() and x.get_phase()!=u.CatrunOpeningPhase.IDLE]
                if len(menus)!=1 or opening:return
                if not S.get('menu_at'):
                    R['menu_return']={'map':w.get_name(),'complete_event':any('COMPLETE' in e['phase'] for e in R['events']),'visible_enabled_menu':True,'active_opening':False}
                    assert R['menu_return']['map']=='MainMenu' and R['menu_return']['complete_event']
                    capture(w,pc,'menu_return');S['menu_at']=time.monotonic()
                elif time.monotonic()-S['menu_at']>.5:finish()
            return
        pc=u.GameplayStatics.get_player_controller(w,0);cat=u.GameplayStatics.get_player_character(w,0)
        if not pc or not cat:return
        g=u.GameplayStatics.get_time_seconds(w)
        if S['last']==g:return
        S['last']=g
        if S['phase']=='boot':
            if g<4 or pc.is_move_input_ignored():return
            assert w.get_name()=='Stage3'
            actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor)}
            cat.set_actor_transform(transform(staging['entry']),False,True)
            move=cat.get_component_by_class(u.CharacterMovementComponent);move.stop_movement_immediately()
            mesh=cat.get_component_by_class(u.SkeletalMeshComponent)
            S.update(pc=pc,cat=cat,actors=actors,anim=mesh.get_anim_instance(),phase='settle',since=g)
            return
        if S['phase']=='settle':
            if g-S['since']<1:return
            if PLACED:
                director=S['actors']['CINE_Ending_Director_20261203'];bridge=director.sequences
                S['director']=director
                objectives=[bridge.get_editor_property('objectives')]
                sequenceactors={k:bridge.get_editor_property(v) for k,v in {'e1':'arrival','a':'leave_outcome','b':'stay_outcome'}.items()}
                S.update(sequenceactors=sequenceactors,players={k:a.get_editor_property('sequence_player') for k,a in sequenceactors.items()})
                assert bridge.is_armed(),str(bridge.get_last_arm_failure())
            else:
                director=u.CatrunEndingDirector.spawn_runtime(w);assert director
                S['director']=director;bridge=director.sequences
                objectives=u.GameplayStatics.get_all_actors_of_class(w,u.CatrunStage3Objectives);assert len(objectives)==1
                bridge.set_editor_property('objectives',objectives[0])
                players={};sequenceactors={}
                for kind,r in receipts.items():
                    settings=u.MovieSceneSequencePlaybackSettings();settings.set_editor_property('pause_at_end',True)
                    player,seqactor=u.LevelSequencePlayer.create_level_sequence_player(w,u.load_asset(r['asset']),settings)
                    players[kind]=player;sequenceactors[kind]=seqactor
                    bridge.set_editor_property({'e1':'arrival','a':'leave_outcome','b':'stay_outcome'}[kind],seqactor)
                S.update(players=players,sequenceactors=sequenceactors)
                R['bindings_before_arm']={}
                for kind,r in receipts.items():
                    seq=u.load_asset(r['asset'])
                    R['bindings_before_arm'][kind]=[{'name':b.get_name(),'parent':b.get_parent().get_name() if b.get_parent().is_valid() else None,'objects':[x.get_path_name() for x in players[kind].get_bound_objects(seq.get_binding_id(b))]} for b in seq.get_bindings()]
                cams=list(dict.fromkeys(row[2] for r in receipts.values() for row in r['cuts']))
                bridge.set_editor_property('presentation_cameras',[S['actors'][n] for n in cams])
                bridge.set_editor_property('first_camera',S['actors']['CAM_E1_01_CatOTS_Low']);bridge.set_editor_property('quarter_view',S['actors']['CAM_E2_QuarterView_Fixed'])
                bridge.set_editor_property('step_turn_clip',u.load_asset(guard['clip_inputs']['StepTurn']['asset']))
                bridge.set_editor_property('held_gaze_clip',u.load_asset(receipts['e1']['clips']['HeldGaze']['asset']))
                leave=u.Vector(-250,-4500,30);stay=u.Vector(*bstage['fixture_entry']['t'])
                director.leave_volume.set_world_location(leave,False,True);director.leave_volume.set_box_extent(u.Vector(90,5,60),True)
                director.stay_volume.set_world_location(stay,False,True);director.stay_volume.set_box_extent(u.Vector(12,5,60),True)
                S['target']=leave if ENDING=='a' else stay
                bridge.set_editor_property('use_entry_relative_arrival',True)
                bridge.set_editor_property('arrival_reference_entry',transform(staging['entry']))
                bridge.set_editor_property('arrival_reference_first_camera',S['actors']['CAM_E1_01_CatOTS_Low'].get_actor_transform())
                bridge.set_editor_property('arrival_reference_leave_box',director.leave_volume.get_world_transform())
                bridge.set_editor_property('arrival_reference_stay_box',director.stay_volume.get_world_transform())
                bridge.set_editor_property('adapt_outcome_player',True)
                bridge.set_editor_property('stay_reference_entry',transform(bstage['fixture_entry']))
            bridge.on_failure.add_callable(failure);bridge.on_epilogue_requested.add_callable(epilogue)
            if PLACED:R['arm']='saved_auto_arm'
            elif EPI:
                ep=json.loads((ROOT/'Saved/CineSets20261202/ending_epilogue01/epilogue_candidate.json').read_text());assert ep['ok']
                director.set_editor_property('epilogue_class',u.load_class(None,ep['widget_class']))
                R['arm']=str(director.arm_configured_ending(cat))
            else:R['arm']=str(bridge.arm_for_final_gate(cat))
            assert bridge.is_armed(),str(bridge.get_last_arm_failure())
            # Explicit fixture gate opening, not puzzle completion.
            for label,offset in (('S3_FinalGate_Leaf_L',-310),('S3_FinalGate_Leaf_R',310)):
                leaf=S['actors'][label];leaf.set_actor_location(leaf.get_actor_location()+u.Vector(offset,0,0),False,True)
            objectives[0].on_final_gate_opening.broadcast()
            S.update(phase='play',since=g,lastsample=-1,choice_begin=None)
            return
        if S.get('failure'):raise RuntimeError(S['failure'])
        director=S['director'];phase_now=director.flow.get_phase()
        if str(phase_now)!=S.get('observed_phase'):
            R['events'].append({'phase':str(phase_now),'wall':time.monotonic()-S['start']})
            S['observed_phase']=str(phase_now)
        if g-S.get('lastsample',0)>=.25:
            R['samples'].append({'game':g,'phase':str(phase_now),'entry_frame':S['players']['e1'].get_current_time().time.frame_number.value,'player':list(cat.get_actor_location().to_tuple()),'view':pc.get_view_target().get_actor_label(),'move_ignored':pc.is_move_input_ignored(),'movement_mode':str(cat.get_component_by_class(u.CharacterMovementComponent).movement_mode)})
            S['lastsample']=g
            (RUN/'native_flow_progress.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
        if phase_now==u.CatrunCinematicPhase.CHOICE:
            if S['choice_begin'] is None:
                S['choice_begin']=g
                R['choice']={'entry':list(cat.get_actor_location().to_tuple()),'anim_restored':cat.get_component_by_class(u.SkeletalMeshComponent).get_anim_instance()==S['anim'],'move_enabled':not pc.is_move_input_ignored()}
                assert R['choice']['anim_restored'] and R['choice']['move_enabled']
                capture(w,pc,'choice_start')
            if g-S['choice_begin']>.5:
                target=(director.leave_volume if ENDING=='a' else director.stay_volume).get_world_location()
                d=target-cat.get_actor_location();d.z=0
                assert d.length()>1,'Choice target reached without overlap dispatch'
                cat.add_movement_input(d/d.length(),.35,False)
        if phase_now==u.CatrunCinematicPhase.OUTCOME and not S.get('outcome_shot'):
            capture(w,pc,'outcome_start');S['outcome_shot']=True
        if S.get('epilogue'):
            if not S.get('end_at'):capture(w,pc,'outcome_end');S['end_at']=g
            elif not EPI and g-S['end_at']>.5:finish()
            elif EPI and g-S.get('epishot_at',S['end_at'])>=2:
                capture_epilogue(w,pc,'epilogue_'+str(round(g-S['end_at'],1)).replace('.','_'));S['epishot_at']=g
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
