"""Read-only: Stage2 doors/gates at game start (after 6 s) - name, class, location, bars Z, open-ish properties, distance to cat."""
import json, os
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
R = {'rows': [], 'cat': None}
state = {'t': 0.0, 'done': False}


def props(a):
    out = {}
    for n in ('bIsOpen', 'bOpen', 'bStartOpen', 'bInitiallyOpen', 'bLocked', 'bStartsOpen', 'OpenAlpha', 'bOpened'):
        try:
            out[n] = str(a.get_editor_property(n))
        except Exception:
            pass
    return out


def tick(dt):
    if state['done']:
        return
    w0 = next((g.get_world() for g in u.ObjectIterator(u.GameInstance) if not g.get_name().startswith('Default__') and g.get_world()), None)
    if not w0 or not u.GameplayStatics.get_player_character(w0, 0):
        return
    state['t'] += dt
    if state['t'] < 8.0:
        return
    state['done'] = True
    try:
        w = next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                  if not g.get_name().startswith('Default__') and g.get_world()), None)
        pc = u.GameplayStatics.get_player_character(w, 0)
        cat = pc.get_actor_location() if pc else None
        R['cat'] = [cat.x, cat.y, cat.z] if cat else None
        for a in u.GameplayStatics.get_all_actors_of_class(w, u.Actor):
            n = a.get_name(); lbl = n
            cls = a.get_class().get_name()
            if n not in ('StaticMeshActor_184', 'StaticMeshActor_183') and 'Statue' not in cls:
                continue
            l = a.get_actor_location()
            d = ((l.x - cat.x) ** 2 + (l.y - cat.y) ** 2) ** .5 if cat else -1
            R['rows'].append({'name': n, 'class': cls, 'loc': [round(l.x), round(l.y), round(l.z)], 'dist': round(d),
                              'hidden': a.get_editor_property('hidden'), 'props': props(a)})
        R['rows'].sort(key=lambda r: r['dist'])
        pass
    except Exception as e:
        import traceback; R['error'] = traceback.format_exc()
    (RUN / 'doors.json').write_text(json.dumps(R, indent=1), encoding='utf-8')
    state['quit_t'] = state['t']


def tick2(dt):
    tick(dt)
    if state['done']:
        state['after'] = state.get('after', 0.0) + dt
        if state['after'] > 3.0 and not state.get('quit'):
            state['quit'] = True
            w = next((g.get_world() for g in u.ObjectIterator(u.GameInstance) if not g.get_name().startswith('Default__') and g.get_world()), None)
            u.SystemLibrary.execute_console_command(w, 'quit')


u.register_slate_post_tick_callback(tick2)

