"""Read-only consumer04 full opening, OP06-to-menu viewport, replay focus/navigation.
Requires current author AND saved connection receipts via environment; no stale fallback.
Launch film -EnableAudio only; never starts first playback or creates a widget/director.
"""
import array,hashlib,json,math,os,time,traceback,wave
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
S={'media_samples':[],'media_captures':[],'media_readiness':[],'tick_deltas':[],'case':'boot','started':time.monotonic(),'samples':[],'checks':{},'shots':[],'refs':[]}
RECEIPT=Path(os.environ['CATRUN_OPENING_CONSUMER_RECEIPT']).resolve()
CONNECTION=Path(os.environ['CATRUN_OPENING_CONNECTION_RECEIPT']).resolve()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
DATA=json.loads(RECEIPT.read_text(encoding='utf-8-sig'))
WIRED=json.loads(CONNECTION.read_text(encoding='utf-8-sig'))
assert DATA['ok'] and DATA['protected_unchanged'] and WIRED['ok'] and WIRED['map_saved']
assert WIRED['widget_class']==DATA['widget_class'] and WIRED['movie_sha256']==DATA['movie_sha256']
assert WIRED['opening_receipt_sha256']==sha(RECEIPT)
MOVIE=Path(DATA['movie_path']);assert sha(MOVIE)==DATA['movie_sha256']
assert sha(ROOT/'Content/Maps/MainMenu.umap')==WIRED['map_sha256_after']
DURATION=float(DATA['assembly']['duration_seconds'])
assert DATA['assembly']['fps']==30 and DATA['assembly']['frames']>0
assert abs(DURATION-DATA['assembly']['frames']/30)<.00001
assert DATA.get('menu_image_override'), 'Explicit matched menu image receipt required'
MATCH=DATA['menu_image_override'];assert sha(MATCH['source'])==MATCH['source_sha256']
for asset,digest in DATA['asset_hashes'].items():
    assert sha(ROOT/'Content'/(asset.split('.')[0][6:]+'.uasset'))==digest
CAPTURE_TIMES=(.5,5.,15.,22.5,25.,27.5,35.,45.,DURATION-.7)

def protected():
    paths=[*list((ROOT/'Content').rglob('*.umap')),*list((ROOT/'Config').glob('*.ini')),
           *list((ROOT/'Saved/SaveGames').rglob('*')),ROOT/'Content/UI/WBP_MainMenu.uasset',MOVIE,RECEIPT,CONNECTION]+[ROOT/'Content'/(a.split('.')[0][6:]+'.uasset') for a in DATA['asset_hashes']]
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
BEFORE=protected()
def check(name,value):
    S['checks'][name]=bool(value)
    if not value:raise AssertionError(name)
def widgets(w,cls):return [x for x in u.WidgetLibrary.get_all_widgets_of_class(w,cls,False) if x.is_in_viewport()]
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    try:
        if S.get('recording'):stop_audio()
    except Exception:error=(error or '')+'\nAudio cleanup: '+traceback.format_exc()
    after=protected()
    deltas=sorted(S['tick_deltas'])
    tick_stats={'count':len(deltas),'median_seconds':deltas[len(deltas)//2] if deltas else None,
                'p95_seconds':deltas[min(len(deltas)-1,int(len(deltas)*.95))] if deltas else None,
                'max_seconds':max(deltas,default=0),'over_100ms':sum(x>.1 for x in deltas),
                'scope':'Observed Slate post-tick wall deltas during natural media playback; includes diagnostic capture overhead, not a performance benchmark.'}
    result={'kind':'saved_mainmenu_director_automatic_opening_and_replay','ok':error is None and bool(S['checks']) and all(S['checks'].values()) and BEFORE==after,
            'error':error,'checks':S['checks'],'samples':S['samples'],'shots':S['shots'],
            'protected_unchanged':BEFORE==after,'protected_before':BEFORE,'protected_after':after,
            'manual_director_or_widget_creation':False,'manual_first_playback_start':False,
            'director':S.get('director_path'),'consumer_receipt':str(RECEIPT),'connection_receipt':str(CONNECTION),
            'widget_class':DATA['widget_class'],'movie':str(MOVIE),'movie_sha256':DATA['movie_sha256'],
            'expected_duration_seconds':DURATION,'media_samples':S['media_samples'],'media_captures':S['media_captures'],'media_readiness':S['media_readiness'],
            'tick_stats':tick_stats,'audio':S.get('audio'),'media_sound':S.get('media_sound'),
            'scope':'Actual saved MainMenu auto-play, replay and skip. Sparse actual Slate captures and media-clock progression; not every decoded frame, physical speaker test or artistic approval.',
            'wall_seconds':time.monotonic()-S['started'],
            'transition_viewports':S.get('transition_viewports',[]),'menu_image_override':MATCH,
            'navigation':S.get('navigation',{}),'physical_key_input_tested':False,
            'baseline_fixture_sha256':sha(ROOT/'Scripts/CineSets/ClaudeOpening20261203/film_consumer.py')}
    (RUN/'opening_consumer_runtime.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('CINESET_PLACED_OPENING',result['ok'],error)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def slate(name):
    if name in S['shots']:return
    target=S['opening'].capture_diagnostic_slate(u.IntPoint(960,540));check(name+'_target',bool(target))
    S['refs'].append(target);u.RenderingLibrary.export_render_target(S['world'],target,str(RUN),name+'.exr')
    p=RUN/(name+'.exr');check(name+'_exr',p.is_file() and p.read_bytes()[:4]==b'\x76\x2f\x31\x01');S['shots'].append(name)
def start_audio():
    u.AudioMixerLibrary.start_recording_output(S['world'],DURATION+10)
    S['audio']={'path':str(RUN/'opening_master.wav'),'wall_start':time.monotonic(),
                'scope':'Live master PCM includes world ambience; active actual movie MediaSound is observed separately. No listening judgment.'}
    S['recording']=True

def stop_audio():
    if not S.pop('recording',False):return
    u.AudioMixerLibrary.stop_recording_output(S['world'],u.AudioRecordingExportType.WAV_FILE,'opening_master',str(RUN))
    S['audio']['wall_stop']=time.monotonic()

def verify_audio():
    row=S['audio'];path=Path(row['path'])
    if not path.is_file():return False
    try:
        with wave.open(str(path),'rb') as f:
            rate,channels,width,n=f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getnframes()
            check('master_pcm16',width==2)
            samples=array.array('h',f.readframes(n))
    except (EOFError,wave.Error):return False
    peak=max((abs(x) for x in samples),default=0)
    rms=math.sqrt(sum(float(x)*x for x in samples)/max(1,len(samples)))
    row.update(sample_rate=rate,channels=channels,frames=n,duration_seconds=n/rate,sha256=sha(path),
               nonzero_samples=sum(x!=0 for x in samples),peak_dbfs=20*math.log10(max(peak,1)/32768),
               rms_dbfs=20*math.log10(max(rms,1e-9)/32768))
    row['wall_window_seconds']=row['wall_stop']-row['wall_start']
    row['duration_error_seconds']=abs(row['duration_seconds']-row['wall_window_seconds'])
    check('master_continuous_wall_clock',row['duration_error_seconds']<.5)
    check('master_actual_nonzero_output',n>0 and row['nonzero_samples']>100 and row['rms_dbfs']>-65)
    return True

def movie_player():
    components=[c for c in u.ObjectIterator(u.MediaSoundComponent) if not c.get_name().startswith('Default__')
                and c.get_world()==S['world'] and c.get_owner()==S['pc'] and c.get_media_player()
                and c.get_media_player().get_outer()==S['opening']]
    check('one_actual_movie_media_sound',len(components)==1)
    component=components[0];player=component.get_media_player()
    check('actual_media_sound_active',component.is_active())
    check('actual_media_player_no_error',not player.has_error())
    return component,player

def observe_movie(now):
    component,player=movie_player()
    seconds=u.MathLibrary.get_total_seconds(player.get_time())
    # MediaOpened sets the native phase before the backend settles the Play
    # request. Record that state without treating an accepted request as proof
    # of decoded playback, and never hide an actual backend error/stall.
    if not player.is_playing():
        S['media_readiness'].append({'case':S['case'],'wall_seconds':now-S['started'],
            'media_seconds':seconds,'playing':False,'has_error':player.has_error()})
        if 'playing_since' not in S:
            check('initial_backend_ready_within_timeout',now-S['native_playing_since']<5)
        else:
            S.setdefault('backend_end_wait_since',now)
            check('backend_stop_is_natural_end_boundary',seconds>=DURATION-.5 and now-S['backend_end_wait_since']<1)
        return False
    S.setdefault('playing_since',now)
    S.pop('backend_end_wait_since',None)
    check('actual_media_player_playing',True)
    check('actual_movie_audio_track',player.get_num_tracks(u.MediaPlayerTrack.AUDIO)==1)
    check('actual_movie_video_track',player.get_num_tracks(u.MediaPlayerTrack.VIDEO)==1)
    check('actual_movie_url',MOVIE.name.lower() in player.get_url().lower())
    duration=u.MathLibrary.get_total_seconds(player.get_duration())
    check('actual_movie_duration',abs(duration-DURATION)<.05)
    S['media_sound']={'component':component.get_path_name(),'owner':component.get_owner().get_path_name(),
                      'player':player.get_path_name(),'player_outer_is_opening':True,'active':True,
                      'audio_tracks':1,'video_tracks':1,'url':player.get_url(),'duration_seconds':duration,
                      'registered':component.is_registered() if hasattr(component,'is_registered') else None,
                      'registration_scope':'Python registration readback when exposed; otherwise native constructor RegisterComponent and observed active/world binding only.'}
    if 'last_media_clock' in S:
        check('media_clock_monotonic',seconds+.05>=S['last_media_clock'])
        if seconds>S['last_media_clock']+.0001:S['last_media_advance']=now
        check('media_clock_not_frozen',now-S['last_media_advance']<3)
    else:S['last_media_advance']=now
    S['last_media_clock']=seconds
    if 'last_tick_wall' in S:S['tick_deltas'].append(now-S['last_tick_wall'])
    S['last_tick_wall']=now
    if not S['media_samples'] or now-S['media_samples'][-1]['wall_seconds']>=.5:
        S['media_samples'].append({'wall_seconds':now,'media_seconds':seconds,'duration_seconds':duration,
                                   'player_is_playing':True})
    for index,target in enumerate(CAPTURE_TIMES):
        label='movie_%02d'%index
        if seconds>=target and label not in S['shots']:
            slate(label)
            S['media_captures'].append({'path':str(RUN/(label+'.exr')),'media_seconds':seconds,'target_seconds':target,
                                        'wall_seconds':now,'sha256':sha(RUN/(label+'.exr'))})
            break
    return True

def menu_ready():
    m=S['menu'];return m.is_in_viewport() and m.is_visible() and m.get_is_enabled() and abs(m.get_render_opacity()-1.)<.001
def replay_ready():
    return S['replay'].is_in_viewport() and S['replay'].is_visible() and S['replay'].get_is_enabled()
def viewport(name):
    p=RUN/(name+'.png')
    u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    S['capture_pending']=p;S['capture_name']=name;S['capture_since']=time.monotonic()
def whole(name,phase,media_seconds=None,reveal_seconds=None):
    if name in S.get('whole_requested',[]) or S.get('whole_pending'):return
    p=RUN/(name+'.png')
    u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    S.setdefault('whole_requested',[]).append(name)
    S['whole_pending']={'name':name,'path':p,'phase':phase,'media_seconds':media_seconds,
        'reveal_seconds':reveal_seconds,'requested_wall':time.monotonic(),'scope':'Actual whole game viewport; no widget-only substitution'}

def button(widget,name):
    found=[x for x in u.ObjectIterator(u.Button) if x.get_name()==name and x.get_path_name().startswith(widget.get_path_name()+'.')]
    assert len(found)==1,(name,[x.get_path_name() for x in found]);return found[0]

def inspect_navigation():
    replay=button(S['replay'],'ReplayOpening');last=button(S['menu'],'EndButton')
    first=button(S['menu'],'ContinueButton')
    if not first.get_is_enabled() or not first.is_visible():first=button(S['menu'],'StartButton')
    S['navigation']={}
    for name,widget,direction,target in (
        ('End_Next_Replay',last,'next',replay),('End_Down_Replay',last,'down',replay),
        ('Replay_Previous_End',replay,'previous',last),('Replay_Up_End',replay,'up',last),
        ('Replay_Next_First',replay,'next',first),('First_Previous_Replay',first,'previous',replay)):
        nav=widget.get_editor_property('navigation');check(name+'_navigation_exists',bool(nav))
        row=nav.get_editor_property(direction);rule=row.get_editor_property('rule');exported=row.export_text()
        S['navigation'][name]={'rule':str(rule),'serialized':exported,'expected_target':target.get_path_name(),'target_readback':'Public struct export_text; private Widget direct read unavailable'}
        check(name,rule==u.UINavigationRule.EXPLICIT and target.get_path_name() in exported)
    check('replay_keyboard_focusable',replay.get_editor_property('is_focusable'))
    replay.set_user_focus(S['pc']);S['replay_button']=replay

def tick(dt):
    try:
        now=time.monotonic();check('within_bounded_runtime',now-S['started']<110)
        if S.get('whole_pending'):
            p=S['whole_pending']['path']
            if p.is_file() and p.read_bytes().endswith(b'IEND\xaeB`\x82'):
                row=S.pop('whole_pending');row['path']=str(p);row['sha256']=sha(p)
                S.setdefault('transition_viewports',[]).append(row)
            else:check('transition_capture_within_timeout',now-S['whole_pending']['requested_wall']<8)
        if S['case']=='boot':
            w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world() and i.get_world().get_name().endswith('MainMenu')),None)
            if not w:return
            pc=u.GameplayStatics.get_player_controller(w,0)
            if not pc:return
            directors=u.GameplayStatics.get_all_actors_of_class(w,u.CatrunOpeningDirector)
            check('one_saved_director',len(directors)==1)
            director=directors[0]
            check('saved_director_label',director.get_actor_label()=='CINE_Opening_Director_20261203')
            menus=[x for x in widgets(w,u.UserWidget) if x.get_class().get_name()=='WBP_MainMenu_C']
            openings=widgets(w,u.CatrunOpeningPlayerWidget);replays=widgets(w,u.CatrunOpeningReplayWidget)
            if not menus or not openings or not replays:return
            check('one_existing_menu',len(menus)==1);check('one_automatic_opening',len(openings)==1);check('one_replay_control',len(replays)==1)
            S.update(world=w,pc=pc,director=director,director_path=director.get_path_name(),menu=menus[0],opening=openings[0],replay=replays[0],session=u.CatrunLevelFlowLibrary.get_flow_session(w),case='natural')
            check('current_saved_consumer',S['opening'].get_class().get_path_name()==DATA['widget_class'] and director.get_editor_property('opening_class').get_path_name()==DATA['widget_class'])
            command=u.SystemLibrary.get_command_line().lower()
            check('audio_real_time_launch','-nosound' not in command and '-usefixedtimestep' not in command and '-audiomixer' in command)
            start_audio()
            check('new_profile_unseen',not S['session'].can_skip_opening())
            check('auto_start_enabled',director.get_editor_property('auto_start'))
            check('cannot_skip_unseen',not S['opening'].skip_opening())
            return
        opening=S['opening'];phase=str(opening.get_phase());idle=opening.get_phase()==u.CatrunOpeningPhase.IDLE;playing=opening.get_phase()==u.CatrunOpeningPhase.PLAYING
        if not S['samples'] or S['samples'][-1]['phase']!=phase or S['samples'][-1]['case']!=S['case']:
            S['samples'].append({'case':S['case'],'phase':phase,'wall_seconds':now-S['started'],'menu_enabled':S['menu'].get_is_enabled(),'menu_opacity':S['menu'].get_render_opacity(),'replay_visible':S['replay'].is_visible()})
        (RUN/'opening_consumer_progress.json').write_text(json.dumps({'case':S['case'],'phase':phase,'wall_seconds':now-S['started'],'last_sample':S['samples'][-1]}))
        if S['case']=='natural':
            if playing:
                S.setdefault('native_playing_since',now)
                check('automatic_menu_hidden',not S['menu'].get_is_enabled() and S['menu'].get_render_opacity()==0)
                check('replay_hidden_during_movie',not S['replay'].is_visible())
                observe_movie(now)
                if S.get('last_media_clock',0)>=DURATION-.4:whole('op06_last_movie',phase,S.get('last_media_clock'))
            if not playing and 'playing_since' in S:stop_audio()
            if opening.get_phase()==u.CatrunOpeningPhase.REVEALING:
                S.setdefault('reveal_since',now)
                slate('placed_opening_reveal')
                elapsed=now-S['reveal_since']
                for target,label in ((0,'op06_reveal_start'),(.7,'op06_reveal_middle'),(1.5,'op06_reveal_late')):
                    if elapsed>=target and label not in S.get('whole_requested',[]):
                        whole(label,phase,None,elapsed);break
            if idle:
                check('natural_play_observed','playing_since' in S)
                check('media_progress_to_end',S.get('last_media_clock',0)>=DURATION-.5)
                check('all_sparse_media_captures',len(S['media_captures'])==len(CAPTURE_TIMES))
                check('natural_wall_duration',DURATION-2<=now-S['playing_since']<=DURATION+15)
                check('natural_seen_persisted',opening.was_seen_save_accepted() and S['session'].can_skip_opening())
                check('natural_menu_restored',menu_ready())
                S['case']='menu_wait';S['menu_since']=now
        elif S['case']=='menu_wait':
            if now-S['menu_since']<.5:return
            check('replay_available_after_natural',replay_ready())
            if S.get('whole_pending'):return
            inspect_navigation()
            S['case']='focus_wait';S['focus_since']=now
        elif S['case']=='focus_wait':
            if now-S['focus_since']<.15:return
            check('actual_replay_slate_user_focus',S['replay_button'].has_user_focus(S['pc']))
            viewport('placed_menu_replay_control');S['case']='capture_menu'
        elif S['case']=='capture_menu':
            p=S['capture_pending']
            if not p.is_file() or not p.read_bytes().endswith(b'IEND\xaeB`\x82'):
                check('menu_capture_within_timeout',now-S['capture_since']<10);return
            S['shots'].append(S['capture_name']);check('menu_and_button_ui_png',p.stat().st_size>1000)
            S.setdefault('transition_viewports',[]).append({'name':S['capture_name'],'path':str(p),'sha256':sha(p),'phase':phase,'requested_wall':S['capture_since'],'scope':'Actual whole viewport after menu restoration, replay focused'})
            S['director'].replay_opening();S['case']='replay';S['replay_since']=now
        elif S['case']=='replay':
            check('replay_started_within_timeout',now-S['replay_since']<20)
            if playing:
                _,player=movie_player()
                if not player.is_playing():
                    S['media_readiness'].append({'case':'replay','wall_seconds':now-S['started'],
                        'media_seconds':u.MathLibrary.get_total_seconds(player.get_time()),'playing':False,'has_error':False})
                    check('replay_backend_ready_within_timeout',now-S['replay_since']<5)
                    return
                if u.MathLibrary.get_total_seconds(player.get_time())<.5:return
                check('actual_replay_media_playing',True)
                check('director_replay_hides_control',not S['replay'].is_visible())
                check('director_replay_skippable',opening.can_skip_opening() and opening.skip_opening())
                S['case']='skip';S['skip_since']=now
        elif S['case']=='skip':
            if idle:
                check('skip_restores_existing_menu',menu_ready());S['case']='final_menu';S['final_since']=now
            else:check('skip_completes_within_timeout',now-S['skip_since']<20)
        elif S['case']=='final_menu':
            if now-S['final_since']<.5:return
            check('replay_control_returns_after_skip',replay_ready())
            check('no_duplicate_menu',len([x for x in widgets(S['world'],u.UserWidget) if x.get_class().get_name()=='WBP_MainMenu_C'])==1)
            check('no_duplicate_opening',len(widgets(S['world'],u.CatrunOpeningPlayerWidget))==1)
            if not verify_audio():
                check('audio_export_within_timeout',now-S['final_since']<15);return
            names={x['name'] for x in S.get('transition_viewports',[])}
            check('actual_last_op06_and_reveal_and_menu_captured',{'op06_last_movie','op06_reveal_start','op06_reveal_middle','op06_reveal_late','placed_menu_replay_control'}<=names)
            finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
print('CINESET_PLACED_OPENING_ARMED')
