"""Transient MainMenu differential: same day MP4 through OpeningPlayerWidget.

Only the loaded opening class default source is swapped before widget creation.
Existing native director starts playback. No package, map or config saves.
Whole-viewport capture is completed before optional isolated Slate readback.
"""
import hashlib, json, os, time, traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
assert '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
assert '-nosound' not in u.SystemLibrary.get_command_line().lower()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
BEFORE={str(p):sha(p) for folder in ('Content','Config') for p in (ROOT/folder).rglob('*') if p.is_file()}
DAY=json.loads((ROOT/'Saved/CineSets20261202/ending_epilogue03/epilogue_candidate.json').read_text(encoding='utf8'))
OPEN=json.loads((ROOT/'Saved/CineSets20261202/claude_opening_consumer02/opening_consumer.json').read_text(encoding='utf8'))
assert DAY['ok'] and OPEN['ok'] and sha(DAY['movie_path'])==DAY['movie_sha256']
S={'started':time.monotonic(),'phase':'boot','refs':[],'captures':set()}
R={'ok':False,'packages_saved':0,'checks':[],'samples':[],'shots':[],
   'source':DAY['source'],'movie':DAY['movie_path'],'movie_sha256':DAY['movie_sha256'],
   'opening_class':OPEN['widget_class'],'expected_seconds':2.5,
   'scope':'Transient differential source swap, same saved opening widget/material/native director; no creative changes.'}

def check(name,ok,detail=None):
    R['checks'].append({'name':name,'passed':bool(ok),'detail':detail});assert ok,(name,detail)
def persist():
    (RUN/'day_opening_progress.json').write_text(json.dumps(R,ensure_ascii=False,indent=2),encoding='utf8')
def viewport(name):
    p=RUN/(name+'.png');u.SystemLibrary.execute_console_command(S['world'],'Shot showui -nosuffix filename="'+str(p).replace('\\','/')+'"',S['pc'])
    S.update(pending=p,pending_name=name,pending_since=time.monotonic())
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    if S.get('cdo'):S['cdo'].set_editor_property('opening_source',S['original'])
    changed=[p for p,h in BEFORE.items() if not Path(p).is_file() or sha(p)!=h]
    R.update(error=error,protected_unchanged=not changed,changed_protected_paths=changed,wall_seconds=time.monotonic()-S['started'])
    R['ok']=not error and not changed and all(c['passed'] for c in R['checks'])
    (RUN/'day_opening.json').write_text(json.dumps(R,ensure_ascii=False,indent=2),encoding='utf8')
    if S.get('handle'):u.unregister_slate_post_tick_callback(S['handle'])
    u.SystemLibrary.quit_editor()

try:
    # ExecCmds runs before the first Slate callback. Refuse an already-instanced
    # widget instead of silently cancelling/replaying a different initial source.
    existing=[x for x in u.ObjectIterator(u.CatrunOpeningPlayerWidget) if not x.get_name().startswith('Default__')]
    check('Source swap before any opening widget instance',not existing,[x.get_path_name() for x in existing])
    cls=u.load_class(None,OPEN['widget_class']);assert cls
    cdo=u.get_default_object(cls);source=u.load_asset(DAY['source']);assert source
    S.update(cdo=cdo,original=cdo.get_editor_property('opening_source'))
    R['original_source']=S['original'].get_path_name()
    cdo.set_editor_property('opening_source',source)
    check('Transient CDO source is exact day source',cdo.get_editor_property('opening_source')==source)
except Exception:
    finish(traceback.format_exc())

def tick(_dt):
    if S.get('done'):return
    try:
        now=time.monotonic();assert now-S['started']<50,'Bounded differential timeout'
        if S.get('pending'):
            p=S['pending']
            if p.is_file() and p.read_bytes().endswith(b'IEND\xaeB`\x82'):
                name=S.pop('pending_name');S.pop('pending');R['shots'].append({'kind':'whole_viewport','path':str(p),'sha256':sha(p)})
                if name=='day_movie_02':
                    target=S['opening'].capture_diagnostic_slate(u.IntPoint(960,540));check('Optional diagnostic target',bool(target));S['refs'].append(target)
                    u.RenderingLibrary.export_render_target(S['world'],target,str(RUN),'day_movie_isolated.exr')
                    R['shots'].append({'kind':'isolated_slate_after_whole_frame','path':str(RUN/'day_movie_isolated.exr')})
            else:
                assert now-S['pending_since']<8,'Viewport screenshot timeout'
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world() and i.get_world().get_name()=='MainMenu'),None)
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0)
        openings=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunOpeningPlayerWidget,False) if x.is_in_viewport()]
        if not pc or not openings:return
        opening=openings[0];S.update(world=w,pc=pc,opening=opening)
        if S['phase']=='boot':
            check('One actual saved opening consumer',len(openings)==1 and opening.get_class().get_path_name()==OPEN['widget_class'])
            check('Instance inherited transient day source',opening.get_editor_property('opening_source').get_path_name()==DAY['source'])
            R['runtime_movie_material']=opening.get_editor_property('movie_material').get_path_name()
            S['phase']='observe'
        phase=opening.get_phase()
        players=[c.get_media_player() for c in u.ObjectIterator(u.MediaSoundComponent) if c.get_world()==w and c.get_media_player() and c.get_media_player().get_outer()==opening]
        if players:
            player=players[0];assert not player.has_error(),'Media backend error'
            sec=u.MathLibrary.get_total_seconds(player.get_time());dur=u.MathLibrary.get_total_seconds(player.get_duration())
            if player.is_playing():
                if not S.get('playing'):
                    check('Actual field_day03 decoder playing',Path(DAY['movie_path']).name.lower() in player.get_url().lower(),player.get_url())
                    check('Actual short day duration',abs(dur-2.5)<.05,dur);S['playing']=True
                R['last_media_seconds']=sec
                for i,t in enumerate((.35,1.15)):
                    if sec>=t and i not in S['captures'] and not S.get('pending'):
                        viewport('day_movie_%02d'%(i+1));S['captures'].add(i);break
            if not R['samples'] or now-R['samples'][-1]['wall_seconds']>.15:
                textures=[t for t in u.ObjectIterator(u.MediaTexture) if t.get_outer()==opening]
                R['samples'].append({'wall_seconds':now,'phase':str(phase),'media_seconds':sec,'duration_seconds':dur,'playing':player.is_playing(),
                   'textures':[{'path':t.get_path_name(),'new_style_output':t.get_editor_property('new_style_output'),'width':t.get_width(),'height':t.get_height()} for t in textures]})
        if phase==u.CatrunOpeningPhase.IDLE and S.get('playing'):
            menus=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.UserWidget,False) if x.get_class().get_name()=='WBP_MainMenu_C' and x.is_in_viewport()]
            check('Short movie reached natural end',R.get('last_media_seconds',0)>=2.2,R.get('last_media_seconds'))
            check('Existing menu restored',len(menus)==1 and menus[0].get_is_enabled() and menus[0].get_render_opacity()>.99)
            check('Both whole movie screenshots captured',len(S['captures'])==2)
            if not S.get('menu_requested') and not S.get('pending'):
                viewport('day_menu_restored');S['menu_requested']=True;return
            if S.get('menu_requested') and not S.get('pending'):finish();return
        persist()
    except Exception:finish(traceback.format_exc())

if not S.get('done'):S['handle']=u.register_slate_post_tick_callback(tick)
