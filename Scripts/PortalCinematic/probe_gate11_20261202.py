"""Read-only: compare gate/portal actors between current Stage2 and the 11/26 copy. Saves nothing."""
import json, traceback
from pathlib import Path
import unreal as u
ROOT = Path(u.Paths.project_dir()).resolve()
LEVEL = u.get_editor_subsystem(u.LevelEditorSubsystem)
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
rep = {}
try:
    for pkg in ('/Game/Developers/ProbeTmp1202/Stage2_1126', '/Game/Maps/Stage2'):
        assert LEVEL.load_level(pkg)
        rows = []
        for a in ACT.get_all_level_actors():
            l = a.get_actor_label()
            if any(k in l for k in ('Gate', 'Portal', 'Arrival', 'BP_Cat', 'Statue', 'Plate', 'Puzzle')) or 'Puzzle' in a.get_class().get_name():
                p, r = a.get_actor_location(), a.get_actor_rotation()
                row = {'label': l, 'class': a.get_class().get_name(), 'loc': [round(p.x, 1), round(p.y, 1), round(p.z, 1)], 'yaw': round(r.yaw, 1),
                       'hidden': bool(a.get_editor_property('hidden')), 'tags': [str(t) for t in a.tags]}
                rows.append(row)
        rows.sort(key=lambda r: r['label'])
        rep[pkg] = rows
    rep['ok'] = True
except Exception:
    rep['error'] = traceback.format_exc()
(ROOT / 'Saved/PortalCinematic/probe_gate11_20261202.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print('PORTALCINE_PROBE', rep.get('ok'), str(rep.get('error'))[-800:])
