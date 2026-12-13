"""2026-12-13 user: Stage2's first gate stood open. 8da90c6 moved S2_Gate_11_Bars from its frame (1375,3210,-20) to
(1375,3950,-20), behind the start. Put it back in the frame (value from 8da90c6^). Backup: Saved/RenderBlock20261213/Before/Stage2.umap"""
import json, os
from pathlib import Path
import unreal as u
RUN = Path(os.environ['CINESET_RUN'])
u.EditorLoadingAndSavingUtils.load_map('/Game/Maps/Stage2')
a = next(a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors() if a.get_actor_label() == 'S2_Gate_11_Bars')
before = a.get_actor_location()
assert round(before.y) == 3950, before
a.modify()
a.set_actor_location(u.Vector(1375., 3210., -20.), False, False)
after = a.get_actor_location()
w = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
w.modify()
assert u.EditorLoadingAndSavingUtils.save_map(w, '/Game/Maps/Stage2')
(RUN / 'fix.json').write_text(json.dumps({'before': [before.x, before.y, before.z], 'after': [after.x, after.y, after.z]}), encoding='utf-8')
print('GATE11_FIXED', before, after)
