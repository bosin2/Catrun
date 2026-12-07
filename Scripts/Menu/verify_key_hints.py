"""Offscreen PIE: put the cat beside a basket (Stage1) and a Stage3 ring, take screenshots WITH UI.
Env: CATRUN_THUMB_OUT. Saves no package."""
import unreal as u, json, time, os, traceback, math
from pathlib import Path
OUT = Path(os.environ['CATRUN_THUMB_OUT']); OUT.mkdir(parents=True, exist_ok=True)
MAPS = ['Stage1', 'Stage3']
ED = u.get_editor_subsystem(u.UnrealEditorSubsystem); LE = u.get_editor_subsystem(u.LevelEditorSubsystem); GS = u.GameplayStatics
S = {'phase': 'load', 'map': 0, 't0': time.monotonic(), 'shots': [], 'log': [], 'error': None}
def persist(): (OUT / 'verify.json').write_text(json.dumps({k: v for k, v in S.items() if k != 'handle'}, indent=1, ensure_ascii=False), encoding='utf8')
def adv(p): S['phase'] = p; S['at'] = time.monotonic(); persist()
def cmd(w, c): u.SystemLibrary.execute_console_command(w, c, GS.get_player_controller(w, 0))
def tick(dt):
    if S.get('busy'): return
    try:
        assert time.monotonic() - S['t0'] < 600, 'timeout'
        el = time.monotonic() - S.get('at', S['t0'])
        name = MAPS[S['map']] if S['map'] < len(MAPS) else None
        if S['phase'] == 'load':
            if ED.get_game_world(): return
            if name is None:
                adv('done'); u.unregister_slate_post_tick_callback(S['handle'])
                u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'QUIT_EDITOR'); return
            S['busy'] = True; adv('loading')
            try: ok = LE.load_level('/Game/Maps/' + name)
            finally: S['busy'] = False
            assert ok; LE.editor_request_begin_play(); adv('wait'); return
        w = ED.get_game_world()
        if S['phase'] == 'wait':
            if not w: return
            cat = GS.get_player_character(w, 0); pc = GS.get_player_controller(w, 0)
            if not cat or not pc or GS.get_time_seconds(w) < 4: return
            if pc.is_move_input_ignored() and el < 60: return
            targets = []
            if name == 'Stage1':
                for b in GS.get_all_actors_of_class(w, u.CatrunHideBasket)[:1]:
                    c = b.get_actor_location()
                    for k in range(8):
                        a = k * math.pi / 4
                        targets.append(('basket%d' % k, u.Vector(c.x + 75 * math.cos(a), c.y + 75 * math.sin(a), cat.get_actor_location().z)))
            else:
                for o in GS.get_all_actors_of_class(w, u.CatrunStage3Objectives)[:1]:
                    for i, d in enumerate(o.get_editor_property('devices')[:1]):
                        r = d.get_editor_property('ring')
                        if r:
                            l = r.get_actor_location()
                            targets.append(('ring', u.Vector(l.x, l.y, cat.get_actor_location().z)))
            S['targets'] = [(n, list(v.to_tuple())) for n, v in targets]; S['i'] = 0; adv('place'); return
        if S['phase'] == 'place':
            if S['i'] >= len(S['targets']):
                LE.editor_request_end_play(); S['map'] += 1; adv('load'); return
            cat = GS.get_player_character(w, 0); n, p = S['targets'][S['i']]
            cat.character_movement.stop_movement_immediately()
            S['log'].append([n, cat.set_actor_location(u.Vector(*p), True, True) is not None])
            adv('shoot'); return
        if S['phase'] == 'shoot':
            if el < 2.0: return
            shot = '%s_%s' % (name, S['targets'][S['i']][0])
            cmd(w, 'shot showui')  # plain Shot keeps UMG in the image
            S['shots'].append(shot); S['i'] += 1; adv('after'); return
        if S['phase'] == 'after':
            if el < 1.5: return
            adv('place'); return
    except Exception:
        S['error'] = traceback.format_exc(); persist()
        if ED.get_game_world(): LE.editor_request_end_play()
        S['map'] = len(MAPS); S['phase'] = 'load'
S['handle'] = u.register_slate_post_tick_callback(tick); persist()
