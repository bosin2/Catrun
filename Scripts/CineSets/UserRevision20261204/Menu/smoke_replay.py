"""Bounded saved MainMenu replay/focus smoke; actual viewport, no asset saves.

Cancel initial auto playback to inspect the menu without marking it seen. Then
focus the actual replay button and use its native bound director handler. This
checks live Slate focus and explicit navigation targets, not physical key input.
"""
import hashlib, json, os, time, traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
assert '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
RECEIPT=Path(os.environ['CATRUN_OPENING_CONSUMER_RECEIPT']).resolve()
CONNECTION=Path(os.environ['CATRUN_OPENING_CONNECTION_RECEIPT']).resolve()
DATA=json.loads(RECEIPT.read_text(encoding='utf-8-sig'));WIRED=json.loads(CONNECTION.read_text(encoding='utf-8-sig'))
assert DATA['ok'] and WIRED['ok'] and WIRED['opening_receipt_sha256']==sha(RECEIPT)
assert WIRED['widget_class']==DATA['widget_class']
assert sha(ROOT/'Content/Maps/MainMenu.umap')==WIRED['map_sha256_after']
BEFORE={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file()}
if (RUN/'profile_seed.json').is_file():
    _seed=json.loads((RUN/'profile_seed.json').read_text(encoding='utf-8-sig'))
    BEFORE[_seed['source_save']]=sha(_seed['source_save'])
S={'phase':'boot','started':time.monotonic()}
R={'ok':False,'checks':{},'shots':[],'scope':__doc__,'transition_samples':[],'isolated_slate_draw_used':False,'physical_key_input_tested':False,'menu_assets_saved':False,'consumer_receipt':str(RECEIPT),'connection_receipt':str(CONNECTION),'widget_class':DATA['widget_class']}
def check(name,value):
    R['checks'][name]=bool(value);assert value,name
def widgets(w,cls):return [x for x in u.WidgetLibrary.get_all_widgets_of_class(w,cls,False) if x.is_in_viewport()]
def button(widget,name):
    items=[x for x in u.ObjectIterator(u.Button) if x.get_name()==name and x.get_path_name().startswith(widget.get_path_name()+'.')]
    assert len(items)==1,(name,[x.get_path_name() for x in items]);return items[0]
def navigation(widget,direction):
    nav=widget.get_editor_property('navigation');assert nav
    row=nav.get_editor_property(direction)
    return row.get_editor_property('rule'),row.export_text()
def shot(name):
    p=RUN/(name+'.png')
    u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    S['pending']=p;S['pending_since']=time.monotonic()
def capture_transition(now):
    wipes=[x for x in u.ObjectIterator(u.CatrunWatercolorTransitionWidget) if x.get_path_name().startswith(S['opening'].get_path_name()+'.')]
    check('one_actual_reveal_child',len(wipes)==1)
    wipe=wipes[0];index=len(R['transition_samples']);name='replay_reveal_%03d'%index
    R['transition_samples'].append({'path':str(RUN/(name+'.png')),'phase':str(S['opening'].get_phase()),'elapsed_from_skip':now-S['since'],'native_progress':wipe.get_progress(),'wipe_visible':wipe.is_visible(),'waiting_for_cover_paint':S['opening'].is_waiting_for_reveal_paint(),'prepared_cover_painted':wipe.has_prepared_picture_painted(),'scope':'Whole viewport request only; no isolated widget draw'})
    shot(name)

def finish(error=None):
    if S.get('done'):return
    S['done']=True
    if S.get('opening'):S['opening'].cancel_opening()
    changes=[p for p,h in BEFORE.items() if not Path(p).is_file() or sha(p)!=h]
    R.update(error=error,protected_unchanged=not changes,changed_files=changes,wall_seconds=time.monotonic()-S['started'])
    R['ok']=not error and not changes and bool(R['checks']) and all(R['checks'].values())
    (RUN/'replay_smoke.json').write_text(json.dumps(R,ensure_ascii=False,indent=2),encoding='utf8')
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(_dt):
    if S.get('done'):return
    try:
        now=time.monotonic();assert now-S['started']<50,'Bounded menu smoke timeout'
        if S.get('pending'):
            p=S['pending']
            if not p.is_file() or not p.read_bytes().endswith(b'IEND\xaeB`\x82'):
                assert now-S['pending_since']<8,'Screenshot timeout';return
            R['shots'].append({'path':str(p),'sha256':sha(p)});S.pop('pending')
        if S['phase']=='boot':
            w=next((x.get_world() for x in u.ObjectIterator(u.GameInstance) if not x.get_name().startswith('Default__') and x.get_world() and x.get_world().get_name().endswith('MainMenu')),None)
            if not w:return
            pc=u.GameplayStatics.get_player_controller(w,0)
            menus=[x for x in widgets(w,u.UserWidget) if x.get_class().get_name()=='WBP_MainMenu_C']
            replay=widgets(w,u.CatrunOpeningReplayWidget)
            opening=widgets(w,u.CatrunOpeningPlayerWidget)
            directors=u.GameplayStatics.get_all_actors_of_class(w,u.CatrunOpeningDirector)
            if not pc or not menus or not replay:return
            check('one_saved_menu_and_director',len(menus)==1 and len(directors)==1 and len(replay)==1)
            S.update(world=w,pc=pc,menu=menus[0],replay=replay[0],director=directors[0],session=u.CatrunLevelFlowLibrary.get_flow_session(w))
            R['opening_seen_before']=S['session'].can_skip_opening()
            if (RUN/'profile_seed.json').is_file():
                R['profile_seed']=json.loads((RUN/'profile_seed.json').read_text(encoding='utf-8-sig'))
                check('genuine_completed_profile_loaded',R['opening_seen_before'])
            if opening:
                S['opening']=opening[0]
                check('actual_current_consumer',opening[0].get_class().get_path_name()==DATA['widget_class'])
                opening[0].cancel_opening()
            S.update(phase='menu_wait',since=now);return
        if S['phase']=='menu_wait':
            if now-S['since']<.75:return
            check('menu_and_replay_enabled',S['menu'].is_visible() and S['menu'].get_is_enabled() and S['replay'].is_visible())
            replay=button(S['replay'],'ReplayOpening');last=button(S['menu'],'EndButton')
            first=button(S['menu'],'ContinueButton')
            if not first.get_is_enabled() or not first.is_visible():first=button(S['menu'],'StartButton')
            R['navigation']={}
            for name,widget,direction,target in (
                ('End_Next_Replay',last,'next',replay),('End_Down_Replay',last,'down',replay),
                ('Replay_Previous_End',replay,'previous',last),('Replay_Up_End',replay,'up',last),
                ('Replay_Next_First',replay,'next',first),('First_Previous_Replay',first,'previous',replay)):
                rule,exported=navigation(widget,direction)
                R['navigation'][name]={'rule':str(rule),'serialized':exported,'expected_target':target.get_path_name(),'target_readback':'Public struct export_text; private Widget direct read unavailable'}
                check(name,rule==u.UINavigationRule.EXPLICIT and target.get_path_name() in exported)
            check('replay_keyboard_focusable',replay.get_editor_property('is_focusable'))
            replay.set_user_focus(S['pc']);S['button']=replay
            S.update(phase='focused',since=now);return
        if S['phase']=='focused':
            if now-S['since']<.1:return
            check('actual_replay_slate_user_focus',S['button'].has_user_focus(S['pc']))
            shot('mainmenu_replay_focused');S['phase']='start_replay';return
        if S['phase']=='start_replay':
            S['director'].replay_opening();S.update(phase='playing',since=now);return
        if S['phase']=='playing':
            openings=widgets(S['world'],u.CatrunOpeningPlayerWidget)
            if not openings:return
            check('one_actual_replay_player',len(openings)==1);S['opening']=openings[0]
            players=[x.get_media_player() for x in u.ObjectIterator(u.MediaSoundComponent)
                     if x.get_world()==S['world'] and x.get_media_player() and x.get_media_player().get_outer()==S['opening']]
            if not players or not players[0].is_playing():
                assert now-S['since']<10,'Replay backend did not start';return
            player=players[0];seconds=u.MathLibrary.get_total_seconds(player.get_time())
            if seconds<2.0:return
            check('actual_replay_media_advancing',not player.has_error())
            check('replay_hides_menu_control',not S['replay'].is_visible())
            R['movie_url']=player.get_url();R['replay_media_seconds']=seconds
            R['opening_seen_after']=S['session'].can_skip_opening()
            check('no_seen_state_mutation',R['opening_seen_before']==R['opening_seen_after'])
            shot('mainmenu_replay_movie');S['phase']='skip';return
        if S['phase']=='skip':
            check('replay_skippable_after_genuine_prior_completion',S['opening'].can_skip_opening())
            check('actual_replay_skip_accepted',S['opening'].skip_opening())
            S.update(phase='skip_wait',since=now)
            capture_transition(now);return
        if S['phase']=='skip_wait':
            assert now-S['since']<10,'Skip completion timeout'
            if S['opening'].get_phase()==u.CatrunOpeningPhase.REVEALING:
                capture_transition(now);return
            if S['opening'].get_phase()!=u.CatrunOpeningPhase.IDLE or now-S['since']<.5:return
            check('paint_handoff_wait_observed',any(x['waiting_for_cover_paint'] for x in R['transition_samples']))
            check('paint_handoff_completed_before_wipe_end',any(not x['waiting_for_cover_paint'] and x['native_progress']<1 for x in R['transition_samples']))
            check('skip_menu_and_replay_restored',S['menu'].get_is_enabled() and S['menu'].get_render_opacity()==1 and S['replay'].is_visible())
            check('one_menu_after_skip',len([x for x in widgets(S['world'],u.UserWidget) if x.get_class().get_name()=='WBP_MainMenu_C'])==1)
            shot('mainmenu_after_replay_skip');S['phase']='finish';return
        if S['phase']=='finish':finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
