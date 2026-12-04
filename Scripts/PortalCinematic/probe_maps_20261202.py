"""Read-only survey (2026-12-02): Stage1 portal corridor surroundings + Stage2 arrival portal surroundings.
Writes Saved/PortalCinematic/probe_maps_20261202.json. Saves nothing."""
import json
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
OUT = ROOT / 'Saved/PortalCinematic'
OUT.mkdir(parents=True, exist_ok=True)
LEVEL = u.get_editor_subsystem(u.LevelEditorSubsystem)
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
BOXES = {'/Game/Maps/Stage1': ((-400., -1200., -300.), (600., 400., 600.)),
         '/Game/Maps/Stage2': ((900., 3300., -400.), (1900., 4700., 700.))}


def v3(p):
    if isinstance(p, u.Rotator):
        return [round(p.roll, 1), round(p.pitch, 1), round(p.yaw, 1)]
    return [round(p.x, 1), round(p.y, 1), round(p.z, 1)]


def comp_rows(a):
    rows = []
    for c in a.get_components_by_class(u.PrimitiveComponent):
        r = {'name': c.get_name(), 'class': c.get_class().get_name(), 'loc': v3(c.get_world_location()),
             'rot': v3(c.get_world_rotation()) if hasattr(c, 'get_world_rotation') else None,
             'scale': v3(c.get_world_scale()), 'hidden_game': bool(c.get_editor_property('hidden_in_game')),
             'visible': bool(c.is_visible()), 'collision': str(c.get_collision_profile_name())}
        try:
            o, e = c.bounds.origin, c.bounds.box_extent
            r['bounds'] = [v3(o), v3(e)]
        except Exception:
            pass
        if isinstance(c, u.StaticMeshComponent):
            m = c.get_editor_property('static_mesh')
            r['mesh'] = m.get_path_name() if m else None
            r['mats'] = [(x.get_path_name() if x else None) for x in c.get_materials()]
            if isinstance(c, u.InstancedStaticMeshComponent):
                r['instances'] = c.get_instance_count()
        rows.append(r)
    return rows


def survey(pkg):
    assert LEVEL.load_level(pkg)
    lo, hi = BOXES[pkg]
    rows = []
    for a in ACT.get_all_level_actors():
        o, e = a.get_actor_bounds(False)
        if any(o_ + e_ < l or o_ - e_ > h_ for o_, e_, l, h_ in zip((o.x, o.y, o.z), (e.x, e.y, e.z), lo, hi)):
            continue
        if e.x > 5000 or e.y > 5000:
            continue
        r = {'label': a.get_actor_label(), 'name': a.get_name(), 'class': a.get_class().get_name(),
             'loc': v3(a.get_actor_location()), 'rot': v3(a.get_actor_rotation()), 'scale': v3(a.get_actor_scale3d()),
             'bounds': [v3(o), v3(e)], 'tags': [str(t) for t in a.tags], 'hidden': bool(a.get_editor_property('hidden')),
             'folder': str(a.get_folder_path()), 'comps': comp_rows(a)}
        for prop in ('CinematicTimeout', 'PortalPresentation', 'CinematicActor', 'Trigger'):
            try:
                val = a.get_editor_property(prop)
                if hasattr(val, 'get_path_name'):
                    val = val.get_path_name()
                r.setdefault('props', {})[prop] = str(val)
            except Exception:
                pass
        rows.append(r)
    rows.sort(key=lambda r: (r['loc'][1], r['loc'][0]))
    return rows


rep = {}
try:
    for pkg in BOXES:
        rep[pkg] = survey(pkg)
    rep['ok'] = True
except Exception:
    rep['error'] = traceback.format_exc()
(OUT / 'probe_maps_20261202.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print('PORTALCINE_PROBE', rep.get('ok'), str(rep.get('error'))[-800:])
