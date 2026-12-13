"""Read-only (cmd mode): Stage2 actors within 900 cm of the start (1375,3700) whose label/class mentions a gate or door."""
import json, os
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
u.EditorLoadingAndSavingUtils.load_map('/Game/Maps/Stage2')
ES = u.get_editor_subsystem(u.EditorActorSubsystem)
rows = []
for a in ES.get_all_level_actors():
    lbl = a.get_actor_label(); cls = a.get_class().get_name()
    l = a.get_actor_location()
    d = ((l.x - 1375) ** 2 + (l.y - 3700) ** 2) ** .5
    if d > 900 or not any(k in (lbl + cls).lower() for k in ('gate', 'door', 'bars', 'statue')):
        continue
    r = {'label': lbl, 'name': a.get_name(), 'class': cls, 'loc': [round(l.x), round(l.y), round(l.z)], 'dist': round(d),
         'rot': round(a.get_actor_rotation().yaw), 'hidden_game': a.get_editor_property('hidden') if hasattr(a, 'hidden') else None}
    p = {}
    for prop in u.ObjectIterator if False else []:
        pass
    for n in dir(a):
        if n.startswith(('b_', 'is_')):
            continue
    for n in ('start_open', 'b_start_open', 'initially_open', 'open', 'is_open', 'locked', 'start_closed', 'open_amount',
              'gate', 'target_gate', 'linked_gate', 'gates'):
        try:
            v = a.get_editor_property(n); p[n] = v.get_name() if hasattr(v, 'get_name') else str(v)
        except Exception:
            pass
    r['props'] = p
    comps = []
    for c in a.get_components_by_class(u.StaticMeshComponent):
        m = c.get_editor_property('static_mesh')
        cl = c.get_world_location()
        comps.append([c.get_name(), m.get_name() if m else None, [round(cl.x), round(cl.y), round(cl.z)]])
    r['comps'] = comps
    rows.append(r)
rows.sort(key=lambda r: r['dist'])
(RUN / 'gate.json').write_text(json.dumps(rows, indent=1), encoding='utf-8')
print('GATES', len(rows))

