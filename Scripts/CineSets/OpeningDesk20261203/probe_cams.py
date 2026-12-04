"""Read-only: opening camera transforms + focal in Cine_Field."""
import json, os
from pathlib import Path
import unreal as u
RUN = Path(os.environ["CINESET_RUN"]); OUT = {}
u.get_editor_subsystem(u.LevelEditorSubsystem).load_level("/Game/Maps/Cinematic/Cine_Field")
for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
    if a.get_actor_label().startswith("CAM_O_"):
        l, r = a.get_actor_location(), a.get_actor_rotation()
        c = a.get_cine_camera_component()
        OUT[a.get_actor_label()] = {"loc": [round(l.x, 1), round(l.y, 1), round(l.z, 1)], "rot": [round(r.pitch, 1), round(r.yaw, 1)], "focal": c.current_focal_length}
(RUN / "cams.json").write_text(json.dumps(OUT, indent=1), encoding="utf-8")
print("CINESET_PROBE_CAMS")
