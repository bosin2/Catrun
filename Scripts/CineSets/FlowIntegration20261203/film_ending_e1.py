"""Fresh D3D12 evaluation of the saved E1 candidate. Isolated shot staging,
not an E1/E2 gameplay traversal. No map, asset, configuration or save writes.
"""
import hashlib, json, math, os, struct, time, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
RECEIPT = ROOT / ('Saved/CineSets20261202/' + os.environ.get('CATRUN_ENDING_E1_AUTHOR','ending_e1_author01') + '/production_sequence.json')
DATA = json.loads(RECEIPT.read_text(encoding='utf-8'))
FRAMES = [0, 59, 60, 119, 120, 150, 164, 165, 187, 207, 208, 254, 255, 344, 345, 400, 434, 435, 494, 495, 539, 540, 570, 598, 599]
if os.environ.get('CATRUN_E1_FRAMES'):FRAMES=json.loads(os.environ['CATRUN_E1_FRAMES'])
LATERAL=float(os.environ.get('CATRUN_E1_LATERAL','0'));assert LATERAL in (-200.,0.,200.)
VIDEO=False
if VIDEO:FRAMES=list(range(600))
PROFILE=False
S = dict(phase='boot', start=time.monotonic(), rows=[], index=0, last=None)
R = dict(kind='saved_e1_kinematic_fixture_shot_review', actual_gameplay_branch=False,
         staged_player_entry=True, native_entry_motion_executed=False, packages_saved=0, receipt=str(RECEIPT))

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
asset_file = ROOT / 'Content' / (DATA['asset'][6:] + '.uasset')
assert DATA['ok'] and sha(asset_file) == DATA['asset_sha256']
paths = list((ROOT/'Content').rglob('*.umap')) + list((ROOT/'Config').glob('*.ini')) + [asset_file]
paths += [p for p in (ROOT/'Saved/SaveGames').rglob('*') if p.is_file()]
BEFORE = {str(p): sha(p) for p in paths}

def finish(error=None):
    if S.get('done'): return
    S['done'] = True
    R.update(error=error, rows=S['rows'], protected_unchanged=all(Path(p).is_file() and sha(Path(p)) == h for p,h in BEFORE.items()))
    enough=(S.get('played_complete',False) and len(S['rows'])>=220) if PROFILE else len(S['rows'])==len(FRAMES)
    R['ok'] = error is None and enough and R['protected_unchanged']
    R['continuous_playback_profile']=PROFILE
    R['continuous_rendered_playback']=False
    R['all_frame_sequence_evaluation']=VIDEO
    if VIDEO:R['capture_limit']='Every saved sequence frame is evaluated and captured in the real game renderer; encode at30fps for motion review. Not natural playback or performance proof.'
    if PROFILE:R['csv_files']=[str(p) for p in RUN.rglob('*.csv')]
    (RUN/'ending_e1_film.json').write_text(json.dumps(R, indent=2), encoding='utf-8')
    print('CINESET_ENDING_E1_FILM', R['ok'])
    u.unregister_slate_post_tick_callback(S['handle'])
    u.SystemLibrary.quit_editor()

def tick(dt):
    try:
        assert time.monotonic()-S['start'] < 600, 'Film timeout'
        w = next((i.get_world() for i in u.ObjectIterator(u.GameInstance)
                  if not i.get_name().startswith('Default__') and i.get_world()), None)
        if not w: return
        pc = u.GameplayStatics.get_player_controller(w,0)
        cat = u.GameplayStatics.get_player_character(w,0)
        if not pc or not cat: return
        g = u.GameplayStatics.get_time_seconds(w)
        if g == S['last']: return
        S['last'] = g
        if S['phase'] == 'boot':
            if g < 4: return
            assert w.get_name() == 'Stage3'
            u.SystemLibrary.execute_console_command(w,'r.SetRes 1920x1080w',pc)
            actors = {a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor)}
            for widget in u.ObjectIterator(u.UserWidget):
                if widget.get_world() == w:
                    widget.set_visibility(u.SlateVisibility.COLLAPSED)
            pc.set_ignore_move_input(True)
            pc.set_ignore_look_input(True)
            move = cat.get_component_by_class(u.CharacterMovementComponent)
            move.stop_movement_immediately()
            move.set_component_tick_enabled(False)
            staging=json.loads((RECEIPT.parent/'ending_e1_staging.json').read_text())
            entry=staging['entry'];S['staging']=staging
            reference=u.Transform(u.Vector(*entry['t']),u.Quat(*entry['q']).rotator(),u.Vector(1,1,1))
            pos=u.Vector(-250+LATERAL,-4550+math.sqrt(400**2-LATERAL**2),26.2)
            heading=math.degrees(math.atan2(-4550-pos.y,-250-pos.x))
            actual=u.Transform(pos,u.Rotator(roll=0,pitch=0,yaw=heading),u.Vector(1,1,1))
            S['origin']=reference.inverse()*actual
            R.update(hypothetical_lateral_entry_cm=LATERAL,scene_origin=S['origin'].export_text())
            cat.set_actor_location(actual.translation,False,True)
            cat.set_actor_rotation(actual.rotation.rotator(),True)
            # Explicit open-gate shot fixture; no puzzle completion or ending save.
            for label, offset in (('S3_FinalGate_Leaf_L',-310),('S3_FinalGate_Leaf_R',310)):
                leaf = actors[label]
                leaf.set_actor_location(leaf.get_actor_location()+u.Vector(offset,0,0),False,True)
            maou = actors['CINE_MQ_Maou_Actor']
            card = actors['CINE_HallLight_20261202_214230_8578587f72bb']
            # Authored visibility must reveal the card; do not mask a broken track.
            assert card.get_editor_property('hidden')
            for cast in (cat,maou):
                comp = cast.get_component_by_class(u.SkeletalMeshComponent)
                comp.set_editor_property('visibility_based_anim_tick_option',u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            seq = u.load_asset(DATA['asset'])
            assert seq.get_playback_end() == 600
            st = u.MovieSceneSequencePlaybackSettings()
            st.set_editor_property('pause_at_end',True)
            player,actor = u.LevelSequencePlayer.create_level_sequence_player(w,seq,st)
            data=u.DefaultLevelSequenceInstanceData(outer=actor)
            data.set_editor_property('transform_origin',S['origin'])
            actor.set_editor_property('default_instance_data',data)
            actor.set_editor_property('override_instance_data',True)
            actor.set_binding_by_tag('CatrunEndingPlayer',[cat],False)
            player.play(); player.pause()
            S.update(player=player,actor=actor,cat=cat,maou=maou,phase='set')
            if PROFILE:S.update(phase='profile_warm',since=g)
            R['cast'] = {'player':cat.get_path_name(),'maou':maou.get_path_name()}
            return
        if S['phase']=='profile_warm':
            if g-S['since']<2:return
            u.SystemLibrary.execute_console_command(w,'CsvProfile STARTFILE='+RUN.name,pc)
            u.SystemLibrary.execute_console_command(w,'CsvProfile START',pc)
            S['player'].play()
            S.update(phase='profile_play',since=g,last_wall=time.monotonic())
            R['profile_environment']={'fixed_simulation_rate':30,'resolution':[1920,1080],
                'screen_percentage':u.SystemLibrary.get_console_variable_float_value('r.ScreenPercentage'),
                'shadow_quality':u.SystemLibrary.get_console_variable_int_value('sg.ShadowQuality'),
                'view_distance_quality':u.SystemLibrary.get_console_variable_int_value('sg.ViewDistanceQuality')}
            return
        if S['phase']=='profile_play':
            now=time.monotonic()
            S['rows'].append({'sequence_frame':S['player'].get_current_time().time.frame_number.value,
                'wall_frame_ms':(now-S['last_wall'])*1000,'player_cm':list(cat.get_actor_location().to_tuple()),
                'view':pc.get_view_target().get_actor_label()})
            S['last_wall']=now
            if g-S['since']>=7.5 and not S['player'].is_playing():
                u.SystemLibrary.execute_console_command(w,'CsvProfile STOP',pc)
                S.update(phase='profile_flush',since=g,played_complete=True)
            return
        if S['phase']=='profile_flush':
            if g-S['since']>=1:finish()
            return
        if S['phase'] == 'set':
            f = FRAMES[S['index']]
            staging=S['staging'];entry=staging['entry']
            if f>=208:
                pose=staging['endpoint'];xyz=pose['t'];rot=u.Quat(*pose['q']).rotator()
            else:
                xyz=list(entry['t']);xyz[1]-=100*max(0.,min(1.,(f-60)/60));rot=u.Quat(*entry['q']).rotator()
            actual=u.Transform(u.Vector(*xyz),rot,u.Vector(1,1,1))*S['origin']
            cat.set_actor_location(actual.translation,False,True);cat.set_actor_rotation(actual.rotation.rotator(),True)
            p = u.MovieSceneSequencePlaybackParams()
            p.set_editor_property('frame',u.FrameTime(u.FrameNumber(f)))
            p.set_editor_property('position_type',u.MovieScenePositionType.FRAME)
            p.set_editor_property('update_method',u.UpdatePositionMethod.SCRUB)
            S['player'].set_playback_position(p)
            S.update(phase='settle',since=g)
            return
        if S['phase'] == 'settle' and g-S['since'] >= .6:
            f=FRAMES[S['index']]
            target=RUN/('f%04d.png'%f)
            maou=S['maou']; cat=S['cat']
            row=dict(frame=f,path=str(target),view=pc.get_view_target().get_actor_label(),
                     player_cm=list(cat.get_actor_location().to_tuple()),player_scale=list(cat.get_actor_scale3d().to_tuple()),
                     player_rotation=cat.get_actor_rotation().export_text(),
                     mesh_relative=cat.get_component_by_class(u.SkeletalMeshComponent).get_relative_transform().export_text(),
                     maou_hidden=maou.get_editor_property('hidden'),
                     maou_curves={n:maou.skeletal_mesh_component.get_anim_instance().get_curve_value(n) for n in ('Fcl_MTH_Fun','Fcl_MTH_Sorrow','Fcl_MTH_Small')},
                     cat_bones={n:list(cat.get_component_by_class(u.SkeletalMeshComponent).get_socket_location(n).to_tuple()) for n in ('head','pelvis','tail_01','paw_F_L','paw_F_R','paw_H_L','paw_H_R')},
                     head_cm=list(maou.skeletal_mesh_component.get_socket_location('J_Bip_C_Head').to_tuple()),
                     maou_hands={n:list(maou.skeletal_mesh_component.get_socket_location(n).to_tuple()) for n in ('J_Bip_L_Hand','J_Bip_R_Hand')})
            S['rows'].append(row)
            u.SystemLibrary.execute_console_command(w,'HighResShot 1 filename="'+str(target).replace('\\','/')+'"',pc)
            S.update(phase='capture',since=g)
        elif S['phase'] == 'capture' and g-S['since'] >= .2:
            p=Path(S['rows'][-1]['path']); raw=p.read_bytes() if p.is_file() else b''
            if not (raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82')): return
            size=struct.unpack('>II',raw[16:24]); assert size==(1920,1080),size
            S['rows'][-1].update(size=size,sha256=hashlib.sha256(raw).hexdigest())
            S['index']+=1
            if S['index']==len(FRAMES): finish(); return
            S['phase']='set'
    except Exception: finish(traceback.format_exc())

S['handle']=u.register_slate_post_tick_callback(tick)
