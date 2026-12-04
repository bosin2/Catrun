"""Read-only continuous profile of the current Desktop-owned opening candidate."""
import hashlib,json,os,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
ASSET='/Game/Cinematics/OpeningEnding/DeskOpening20261203/Run_desk_open08/LS_Opening_Field'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Cinematics/OpeningEnding/DeskOpening20261203').rglob('*.uasset'))+list((ROOT/'Config').glob('*.ini'))
BEFORE={str(p):sha(p) for p in protected}
S={'start':time.monotonic(),'phase':'boot','last':None,'rows':[]};R={'ok':False,'packages_saved':0,'asset':ASSET,'sequence_owner':'Desktop','no_quality_changes':True}
def finish(error=None):
    if S.get('done'):return
    S['done']=True;R.update(error=error,rows=S['rows'],protected_unchanged=all(sha(Path(p))==h for p,h in BEFORE.items()),csv_files=[str(p) for p in RUN.rglob('*.csv')])
    R['ok']=error is None and len(S['rows'])>=S.get('frames',450)-2 and R['protected_unchanged']
    (RUN/'opening_profile.json').write_text(json.dumps(R,indent=2),encoding='utf-8');print('CINESET_OPENING_PROFILE',R['ok'])
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
    try:
        assert time.monotonic()-S['start']<600
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0)
        if not pc:return
        g=u.GameplayStatics.get_time_seconds(w)
        if S['last']==g:return
        S['last']=g
        if S['phase']=='boot':
            if g<4:return
            assert w.get_name()=='Cine_Field'
            for widget in u.ObjectIterator(u.UserWidget):
                if widget.get_world()==w:widget.set_visibility(u.SlateVisibility.COLLAPSED)
            actors=u.GameplayStatics.get_all_actors_of_class(w,u.Actor)
            grass=[]
            for a in actors:
                if 'Grass' in a.get_actor_label():
                    comps=a.get_components_by_class(u.StaticMeshComponent)
                    grass.append({'actor':a.get_actor_label(),'components':len(comps),'shadows':[c.get_editor_property('cast_shadow') for c in comps]})
                if isinstance(a,u.SkeletalMeshActor):a.skeletal_mesh_component.set_editor_property('visibility_based_anim_tick_option',u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            seq=u.load_asset(ASSET);frames=seq.get_playback_end();assert frames==450
            settings=u.MovieSceneSequencePlaybackSettings();settings.set_editor_property('pause_at_end',True)
            player,actor=u.LevelSequencePlayer.create_level_sequence_player(w,seq,settings);player.play();player.pause()
            S.update(phase='warm',since=g,player=player,actor=actor,frames=frames)
            R.update(actor_count=len(actors),grass=grass,environment={'resolution':[1920,1080],'fixed_simulation_rate':30,'shadow_quality':u.SystemLibrary.get_console_variable_int_value('sg.ShadowQuality'),'view_distance_quality':u.SystemLibrary.get_console_variable_int_value('sg.ViewDistanceQuality')})
        elif S['phase']=='warm' and g-S['since']>=2:
            u.SystemLibrary.execute_console_command(w,'CsvProfile STARTFILE='+RUN.name,pc);u.SystemLibrary.execute_console_command(w,'CsvProfile START',pc)
            S['player'].play();S.update(phase='play',since=g,last_wall=time.monotonic())
        elif S['phase']=='play':
            now=time.monotonic();S['rows'].append({'sequence_frame':S['player'].get_current_time().time.frame_number.value,'wall_frame_ms':(now-S['last_wall'])*1000,'view':pc.get_view_target().get_actor_label()});S['last_wall']=now
            if g-S['since']>=S['frames']/30 and not S['player'].is_playing():
                u.SystemLibrary.execute_console_command(w,'CsvProfile STOP',pc);S.update(phase='flush',since=g)
        elif S['phase']=='flush' and g-S['since']>=1:finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
