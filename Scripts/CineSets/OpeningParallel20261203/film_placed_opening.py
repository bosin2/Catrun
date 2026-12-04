"""Exercise only the saved MainMenu opening director, with an isolated user profile.

Does not spawn a director, create a presentation widget, start the first opening,
or save a package. Explicit replay calls the placed actor's public replay action.
"""
import hashlib,json,os,time,traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
S={'case':'boot','started':time.monotonic(),'samples':[],'checks':{},'shots':[],'refs':[]}
def protected():
    paths=[*list((ROOT/'Content').rglob('*.umap')),*list((ROOT/'Config').glob('*.ini')),
           *list((ROOT/'Saved/SaveGames').rglob('*')),ROOT/'Content/UI/WBP_MainMenu.uasset']
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
BEFORE=protected()
def check(name,value):
    S['checks'][name]=bool(value)
    if not value:raise AssertionError(name)
def widgets(w,cls):return [x for x in u.WidgetLibrary.get_all_widgets_of_class(w,cls,False) if x.is_in_viewport()]
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    after=protected()
    result={'kind':'saved_mainmenu_director_automatic_opening_and_replay','ok':error is None and bool(S['checks']) and all(S['checks'].values()) and BEFORE==after,
            'error':error,'checks':S['checks'],'samples':S['samples'],'shots':S['shots'],
            'protected_unchanged':BEFORE==after,'protected_before':BEFORE,'protected_after':after,
            'manual_director_or_widget_creation':False,'manual_first_playback_start':False,
            'director':S.get('director_path'),'wall_seconds':time.monotonic()-S['started']}
    (RUN/'placed_opening.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('CINESET_PLACED_OPENING',result['ok'],error)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def slate(name):
    if name in S['shots']:return
    target=S['opening'].capture_diagnostic_slate(u.IntPoint(960,540));check(name+'_target',bool(target))
    S['refs'].append(target);u.RenderingLibrary.export_render_target(S['world'],target,str(RUN),name+'.exr')
    p=RUN/(name+'.exr');check(name+'_exr',p.is_file() and p.read_bytes()[:4]==b'\x76\x2f\x31\x01');S['shots'].append(name)
def menu_ready():
    m=S['menu'];return m.is_in_viewport() and m.is_visible() and m.get_is_enabled() and abs(m.get_render_opacity()-1.)<.001
def replay_ready():
    return S['replay'].is_in_viewport() and S['replay'].is_visible() and S['replay'].get_is_enabled()
def viewport(name):
    p=RUN/(name+'.png')
    u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    S['capture_pending']=p;S['capture_name']=name;S['capture_since']=time.monotonic()
def tick(dt):
    try:
        now=time.monotonic();check('within_bounded_runtime',now-S['started']<210)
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
            check('new_profile_unseen',not S['session'].can_skip_opening())
            check('auto_start_enabled',director.get_editor_property('auto_start'))
            check('cannot_skip_unseen',not S['opening'].skip_opening())
            return
        opening=S['opening'];phase=str(opening.get_phase());idle=opening.get_phase()==u.CatrunOpeningPhase.IDLE;playing=opening.get_phase()==u.CatrunOpeningPhase.PLAYING
        if not S['samples'] or S['samples'][-1]['phase']!=phase or S['samples'][-1]['case']!=S['case']:
            S['samples'].append({'case':S['case'],'phase':phase,'wall_seconds':now-S['started'],'menu_enabled':S['menu'].get_is_enabled(),'menu_opacity':S['menu'].get_render_opacity(),'replay_visible':S['replay'].is_visible()})
        (RUN/'placed_opening_progress.json').write_text(json.dumps({'case':S['case'],'phase':phase,'wall_seconds':now-S['started'],'last_sample':S['samples'][-1]}))
        if S['case']=='natural':
            if playing:
                S.setdefault('playing_since',now)
                check('automatic_menu_hidden',not S['menu'].get_is_enabled() and S['menu'].get_render_opacity()==0)
                check('replay_hidden_during_movie',not S['replay'].is_visible())
                if now-S['playing_since']>8:slate('placed_opening_movie')
            if opening.get_phase()==u.CatrunOpeningPhase.REVEALING:slate('placed_opening_reveal')
            if idle:
                check('natural_play_observed','playing_since' in S)
                check('natural_seen_persisted',opening.was_seen_save_accepted() and S['session'].can_skip_opening())
                check('natural_menu_restored',menu_ready())
                S['case']='menu_wait';S['menu_since']=now
        elif S['case']=='menu_wait':
            if now-S['menu_since']<.5:return
            check('replay_available_after_natural',replay_ready());viewport('placed_menu_replay_control');S['case']='capture_menu'
        elif S['case']=='capture_menu':
            p=S['capture_pending']
            if not p.is_file() or not p.read_bytes().endswith(b'IEND\xaeB`\x82'):
                check('menu_capture_within_timeout',now-S['capture_since']<10);return
            S['shots'].append(S['capture_name']);check('menu_and_button_ui_png',p.stat().st_size>1000)
            S['director'].replay_opening();S['case']='replay';S['replay_since']=now
        elif S['case']=='replay':
            check('replay_started_within_timeout',now-S['replay_since']<20)
            if playing:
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
            finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
print('CINESET_PLACED_OPENING_ARMED')
