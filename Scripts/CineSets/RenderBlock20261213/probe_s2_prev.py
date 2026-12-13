"""Read-only: S2_Gate_11_Bars / Frame location in older Stage2 copies (temp packages under /Game/__TmpProbe)."""
import json, os
from pathlib import Path
import unreal as u
RUN = Path(os.environ['CINESET_RUN']); out = {}
for pkg in ('/Game/__TmpProbe/S2_8da90c6', '/Game/__TmpProbe/S2_b2fa6dc', '/Game/Maps/Stage2'):
    u.EditorLoadingAndSavingUtils.load_map(pkg)
    rows = {}
    for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        if a.get_actor_label().startswith(('S2_Gate_11', 'S2_Gate_02', 'S2_Gate_05')):
            l = a.get_actor_location(); rows[a.get_actor_label()] = [round(l.x, 1), round(l.y, 1), round(l.z, 1), a.get_name()]
    out[pkg] = rows
(RUN / 'prev.json').write_text(json.dumps(out, indent=1), encoding='utf-8'); print('PREV', out)
