"""Stage3 quarter-view screenshots at the start and at the outermost floor tiles (outside ground visible). -game, saves nothing.
Env: FLOOR_RUN (output folder)."""
import unreal as u, json, os, time, traceback
from pathlib import Path
RUN = Path(os.environ['FLOOR_RUN']); (RUN/'views').mkdir(parents=True, exist_ok=True)
GS = u.GameplayStatics
S = {'phase': 'boot', 'start': time.monotonic(), 'i': 0, 'rows': []}


def game_world():
    best = None
    for gi in u.ObjectIterator(u.GameInstance):
        if gi.get_name().startswith('Default__'): continue
        try: best = gi.get_world() or best
        except Exception: pass
    return best


def label(a):
    try: return a.get_actor_label()
    except Exception: return a.get_name()


def plan(w, cat):
    floors = []
    for a in GS.get_all_actors_of_class(w, u.StaticMeshActor):
        if not label(a).startswith('S3_Floor_'): continue
        o, e = a.get_actor_bounds(False)
        if e.x < 20 or e.y < 20 or abs(o.z+e.z) > 3: continue
        floors.append((label(a), o))
    pts = [('start', cat.get_actor_location())]
    for name, key in [('minX', lambda f: f[1].x), ('maxX', lambda f: -f[1].x), ('minY', lambda f: f[1].y), ('maxY', lambda f: -f[1].y)]:
        f = sorted(floors, key=key)[0]
        pts.append((name+'_'+f[0], u.Vector(f[1].x, f[1].y, 26.5)))
    return pts


def tick(dt):
    try:
        if S['phase'] == 'done':
            if time.monotonic()-S['t'] > 2:
                u.unregister_slate_post_tick_callback(S['h']); u.SystemLibrary.quit_game(game_world(), None, u.QuitPreference.QUIT, False)
            return
        assert time.monotonic()-S['start'] < 900, 'timeout'
        w = game_world()
        if not w or 'Stage3' not in w.get_name(): return
        pc = GS.get_player_controller(w, 0); cat = GS.get_player_character(w, 0)
        if not pc or not cat: return
        game = GS.get_time_seconds(w)
        if S['phase'] == 'boot':
            if game < 8 or pc.is_move_input_ignored(): return
            S['pts'] = plan(w, cat); S['phase'] = 'go'; S['at'] = game - 10
        if game-S['at'] < 2.5: return
        if S.get('pending'):
            n = S.pop('pending')
            f = str(RUN/'views'/f'{n}.png').replace('\\', '/')
            u.SystemLibrary.execute_console_command(w, f'Shot showui filename="{f}"', pc)
            S['rows'].append({'name': n, 'cat': [round(x, 1) for x in cat.get_actor_location().to_tuple()],
                              'view': label(pc.get_view_target()), 'cam': [round(x, 1) for x in GS.get_player_camera_manager(w, 0).get_camera_location().to_tuple()]})
            S['at'] = game - 1.5; return
        if S['i'] >= len(S['pts']):
            (RUN/'views.json').write_text(json.dumps(S['rows'], indent=1)); S['phase'] = 'done'; S['t'] = time.monotonic(); print('FLOOR_DONE None'); return
        n, p = S['pts'][S['i']]; S['i'] += 1
        cat.character_movement.stop_movement_immediately(); cat.set_actor_location(p, False, True)
        S['pending'] = n; S['at'] = game
    except Exception:
        (RUN/'views.json').write_text(json.dumps({'error': traceback.format_exc(), 'rows': S['rows']}, indent=1))
        print('FLOOR_DONE', traceback.format_exc()); S['phase'] = 'done'; S['t'] = time.monotonic()


S['h'] = u.register_slate_post_tick_callback(tick)
