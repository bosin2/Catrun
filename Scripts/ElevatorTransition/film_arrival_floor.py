"""Stage2->Stage3 elevator: real -game d3d12 capture of the Stage3 arrival only, plus floor/cabin geometry probe.
Based on the 2026-11-26 redirect film.py. Saves no package. Env: FLOOR_RUN (output folder), FLOOR_EVERY (capture every n-th frame).
"""
import unreal as u, json, os, time, traceback
from pathlib import Path
RUN = Path(os.environ['FLOOR_RUN']); EVERY = int(os.environ.get('FLOOR_EVERY', '1'))
(RUN/'frames').mkdir(parents=True, exist_ok=True)
GS = u.GameplayStatics
CMD = u.SystemLibrary.get_command_line()
assert '-SaveToUserDir' in CMD and ' -game' in CMD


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


def vec(v): return [round(x, 2) for x in v.to_tuple()]


S = {'phase': 'boot', 'rows': [], 'n': 0, 'start': time.monotonic(), 'cap': False, 'probes': {}}


def save(error=None):
    (RUN/'report.json').write_text(json.dumps({'error': error, 'probes': S['probes'], 'rows': S['rows'], 'after': S.get('after'), 'bound_errors': S.get('bound_errors')}, ensure_ascii=False, indent=1), encoding='utf8')


def finish(error=None):
    S['phase'] = 'shutdown'; S['t'] = time.monotonic(); save(error)
    print('FLOOR_DONE', error)


def key(w, k, down): u.SystemLibrary.execute_console_command(w, 'Catrun.Basket.TestKey '+k+(' down' if down else ' up'))


def probe(w, d, tag):
    """Cabin parts and every primitive overlapping the cabin footprint near the dock floor."""
    out = {'tag': tag, 'cabin': [], 'near': []}
    cabin = d.get_editor_property('cabin_actors') or []
    lo = hi = None
    for a in cabin:
        if not a: continue
        o, e = a.get_actor_bounds(False)
        out['cabin'].append({'label': label(a), 'loc': vec(a.get_actor_location()), 'min': vec(o-e), 'max': vec(o+e),
                             'hidden': a.is_hidden_ed() if hasattr(a, 'is_hidden_ed') else a.get_editor_property('hidden')})
        mn, mx = o-e, o+e
        lo = mn if lo is None else u.Vector(min(lo.x, mn.x), min(lo.y, mn.y), min(lo.z, mn.z))
        hi = mx if hi is None else u.Vector(max(hi.x, mx.x), max(hi.y, mx.y), max(hi.z, mx.z))
    pivot = d.get_editor_property('cabin_pivot')
    out['pivot'] = vec(pivot.get_actor_location()) if pivot else None
    for m in ('cat_mark', 'arrival_release_mark'):
        a = d.get_editor_property(m)
        out[m] = vec(a.get_actor_location()) if a else None
    out['cabin_box'] = [vec(lo), vec(hi)] if lo else None
    names = {label(a) for a in cabin if a}
    if lo:
        for a in GS.get_all_actors_of_class(w, u.Actor):
            if label(a) in names: continue
            for c in a.get_components_by_class(u.PrimitiveComponent):
                try:
                    o, e, _r = u.SystemLibrary.get_component_bounds(c)
                except Exception as ex:
                    S.setdefault('bound_errors', str(ex)); continue
                if o.x+e.x < lo.x or o.x-e.x > hi.x or o.y+e.y < lo.y or o.y-e.y > hi.y: continue
                if o.z+e.z < -60 or o.z-e.z > 40: continue
                if e.x > 5000 or e.y > 5000: continue
                sm = None
                if isinstance(c, u.StaticMeshComponent) and c.static_mesh: sm = c.static_mesh.get_name()
                out['near'].append({'actor': label(a), 'comp': c.get_name(), 'class': c.get_class().get_name(), 'mesh': sm,
                                    'min': vec(o-e), 'max': vec(o+e), 'visible': c.is_visible(), 'hiddenInGame': c.get_editor_property('hidden_in_game'),
                                    'tags': [str(t) for t in a.tags]})
    S['probes'][tag] = out


def tick(dt):
    try:
        if S['phase'] == 'shutdown':
            if time.monotonic()-S['t'] > 2.5:
                u.unregister_slate_post_tick_callback(S['h']); u.SystemLibrary.quit_game(game_world(), None, u.QuitPreference.QUIT, False)
            return
        assert time.monotonic()-S['start'] < 2400, 'timeout'
        w = game_world()
        if not w: return
        pc = GS.get_player_controller(w, 0); cat = GS.get_player_character(w, 0)
        if not pc or not cat: return
        ds = GS.get_all_actors_of_class(w, u.CatrunElevatorTransition)
        if not ds: return
        d = ds[0]; st = d.get_transition_state().name; game = GS.get_time_seconds(w); cm = GS.get_player_camera_manager(w, 0)
        if S.get('world') == w.get_name() and game == S.get('game'): return
        S['world'], S['game'] = w.get_name(), game
        if S['phase'] == 'boot':
            if game < 6 or pc.is_move_input_ignored(): return
            mark = d.get_editor_property('cat_mark')
            p = mark.get_actor_location()+u.Vector(0, 0, 2) if mark else u.Vector(715, -1530, 26.2)
            cat.character_movement.stop_movement_immediately(); cat.set_actor_location(p, False, True)
            S['at'] = game; S['phase'] = 'cabin'; print('FLOOR_CABIN', vec(p)); return
        if S['phase'] == 'cabin':
            if game-S['at'] > 2.4:
                key(w, 'F', True); S['phase'] = 'run'; S['at'] = game
            return
        if S['phase'] == 'run':
            key(w, 'F', False)
            if game-S['at'] > 4 and st == 'WAITING' and 'Stage2' in w.get_name():
                print('FLOOR_TRYBEGIN', d.try_begin(cat)); S['at'] = game
            if 'Stage3' in w.get_name():
                S['phase'] = 'arrival'; S['cap'] = True; probe(w, d, 'stage3_load'); print('FLOOR_STAGE3', st)
            else:
                return
        if S['phase'] == 'arrival':
            if st == 'ARRIVAL' and 'arrival_start' not in S['probes']: probe(w, d, 'arrival_start')
            if st in ('ARRIVAL_WALK', 'ARRIVALWALK') and 'walk_start' not in S['probes']: probe(w, d, 'walk_start')
            if st == 'FINISHED':
                if 'done' not in S:
                    S['done'] = game; probe(w, d, 'finished')
                if game-S['done'] > 1.0 and 'after' not in S:
                    cmv = cat.character_movement
                    floor = cmv.current_floor
                    S['after'] = {'cat': vec(cat.get_actor_location()), 'capsule_half': cat.capsule_component.get_scaled_capsule_half_height(),
                                  'mode': str(cmv.movement_mode), 'walkable': bool(floor.walkable_floor) if hasattr(floor, 'walkable_floor') else None,
                                  'floor_dist': floor.floor_dist if hasattr(floor, 'floor_dist') else None,
                                  'move_ignored': pc.is_move_input_ignored(), 'look_ignored': pc.is_look_input_ignored(), 'view': label(pc.get_view_target())}
                    S['after_start'] = vec(cat.get_actor_location()); S['after_t'] = game
                    key(w, 'W', True)
                if 'after' in S and game-S['after_t'] > 1.2 and 'moved' not in S['after']:
                    key(w, 'W', False)
                    S['after']['moved_to'] = vec(cat.get_actor_location())
                    S['after']['moved'] = round((cat.get_actor_location()-u.Vector(*S['after_start'])).length(), 2)
                    S['after']['mode_after_move'] = str(cat.character_movement.movement_mode)
                if game-S['done'] > 3.0: finish(); return
        if not S['cap']: return
        S['n'] += 1
        S['rows'].append({'i': S['n'], 'game': round(game, 3), 'state': st, 'clip': d.get_active_clip_index(), 't': round(d.get_timeline_seconds(), 3),
                          'view': label(pc.get_view_target()), 'cam': vec(cm.get_camera_location()), 'rot': vec(cm.get_camera_rotation()), 'fov': round(cm.get_fov_angle(), 2),
                          'cat': vec(cat.get_actor_location()), 'mesh_z': round(cat.mesh.get_world_location().z, 2),
                          'pivot': vec(d.get_editor_property('cabin_pivot').get_actor_location()) if d.get_editor_property('cabin_pivot') else None})
        if S['n'] % EVERY == 0:
            f = str(RUN/'frames'/f'f{S["n"]:05d}.png').replace('\\', '/')
            u.SystemLibrary.execute_console_command(w, f'Shot showui filename="{f}"', pc)
        if S['n'] % 60 == 0: save()
    except Exception:
        finish(traceback.format_exc())


S['h'] = u.register_slate_post_tick_callback(tick)
