"""Fresh D3D12 evaluation of the saved E3-B candidate. Isolated shot staging,
not an E1/E2 gameplay traversal. No map, asset, configuration or save writes.
"""
import hashlib, json, os, struct, time, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
RECEIPT = ROOT / ('Saved/CineSets20261202/' + os.environ.get('CATRUN_ENDING_B_AUTHOR','ending_b_author01') + '/production_sequence.json')
DATA = json.loads(RECEIPT.read_text(encoding='utf-8'))
FRAMES = [0, 12, 19, 29, 30, 45, 60, 75, 90, 119, 120, 150, 180, 209]
VIDEO=os.environ.get('CATRUN_ENDING_VIDEO')=='1'
if VIDEO:FRAMES=list(range(210))
PROFILE=False
S = dict(phase='boot', start=time.monotonic(), rows=[], index=0, last=None)
R = dict(kind='saved_ending_b_runtime_contact_review', actual_gameplay_branch=False,
         staged_player_entry=True, packages_saved=0, receipt=str(RECEIPT))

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
    (RUN/'ending_b_film.json').write_text(json.dumps(R, indent=2), encoding='utf-8')
    print('CINESET_ENDING_B_FILM', R['ok'])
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
            staging=json.loads((RECEIPT.parent/'ending_b_readback_staging.json').read_text())
            entry=staging['fixture_entry']
            cat.set_actor_location(u.Vector(*entry['t']),False,True)
            cat.set_actor_rotation(u.Quat(*entry['q']).rotator(),True)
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
            assert seq.get_playback_end() == 210
            st = u.MovieSceneSequencePlaybackSettings()
            st.set_editor_property('pause_at_end',True)
            player,actor = u.LevelSequencePlayer.create_level_sequence_player(w,seq,st)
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
