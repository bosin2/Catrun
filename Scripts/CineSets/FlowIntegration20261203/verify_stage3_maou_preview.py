"""Reload and read back the isolated Stage3 Maou preview save; performs no save."""
import hashlib
import json
import os
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve()
AUTHOR_REPORT = ROOT / "Saved/CineSets20261202/maou_preview_author02/stage3_maou_preview.json"
EXPECTED_MAP_SHA = "745f8ab6012c7838f1730380730e611bd738a304e95fc87db93e9b51027748e6"
MESH_PATH = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3"
MESH_SHA = "0724e42df9010115ea3b135dfdb0417f3c6f867784cc59c24acb749f300f8777"
LABEL = "CINE_MQ_Maou_Actor"
MARKER_LABELS = ("CINE_MQ_Maou_KneelSpot", "CINE_MQ_Maou_RunStart_Standing")
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
R = {"schema": "stage3_maou_preview_reloaded_readback_v1", "ok": False,
     "packages_saved": 0, "limits": [
         "This confirms saved actor/component references and visibility settings, not in-game Sequencer playback.",
         "The actual entry path, Maou placement/gaze and final visual acceptance remain pending.",
     ]}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run():
    assert AUTHOR_REPORT.is_file(), AUTHOR_REPORT
    author = json.loads(AUTHOR_REPORT.read_text(encoding="utf-8"))
    assert author.get("ok") and author.get("packages_saved") == 1
    assert author["map_before_sha256"].lower() == EXPECTED_MAP_SHA
    map_file = ROOT / "Content/Maps/Stage3.umap"
    map_sha = sha(map_file)
    assert map_sha.lower() == author["map_after_sha256"].lower()
    assert author["backup_sha256"].lower() == EXPECTED_MAP_SHA
    backup = Path(author["backup"])
    assert backup.is_file() and sha(backup).lower() == EXPECTED_MAP_SHA
    mesh_file = ROOT / "Content/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3.uasset"
    assert mesh_file.is_file() and sha(mesh_file).lower() == MESH_SHA

    assert LE.load_level("/Game/Maps/Stage3"), "Stage3 reload failed"
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == "/Game/Maps/Stage3.Stage3"
    by_label = {}
    for actor in ACT.get_all_level_actors():
        by_label.setdefault(actor.get_actor_label(), []).append(actor)
    assert all(len(by_label.get(label, [])) == 1 for label in MARKER_LABELS)
    assert len(by_label.get(LABEL, [])) == 1, "Expected one real Maou actor after reload"
    actor = by_label[LABEL][0]
    comp = actor.get_editor_property("skeletal_mesh_component")
    mesh = comp.get_skinned_asset()
    assert mesh and mesh.get_path_name().startswith(MESH_PATH + ".")
    assert bool(comp.get_editor_property("visible")), "Maou not visible in editor"
    assert bool(actor.get_editor_property("hidden")) and not actor.get_actor_enable_collision()
    assert str(u.Name("CineSets20261203")) in [str(x) for x in actor.tags]

    markers = []
    for label in MARKER_LABELS:
        marker = by_label[label][0]
        c = marker.get_editor_property("static_mesh_component")
        expected = next(x for x in author["markers"] if x["before"]["label"] == label)
        assert not bool(c.get_editor_property("visible")), f"Mannequin still visible: {label}"
        assert bool(marker.get_editor_property("hidden")) and not marker.get_actor_enable_collision()
        before = expected["before"]
        actual_loc = marker.get_actor_location().to_tuple()
        actual_rot = marker.get_actor_rotation()
        expected_rot = before["rotation_deg"]
        assert all(abs(float(a) - float(b)) < 1e-4 for a, b in zip(actual_loc, before["location_cm"])), \
            f"Marker location changed on reload: {label}"
        assert all(abs(float(a) - float(b)) < 1e-4 for a, b in zip(
            (actual_rot.roll, actual_rot.pitch, actual_rot.yaw), expected_rot)), \
            f"Marker rotation changed on reload: {label}"
        assert [str(x) for x in marker.tags] == before["tags"], f"Marker tags changed on reload: {label}"
        markers.append({"label": label, "path": marker.get_path_name(),
                        "mesh": c.get_editor_property("static_mesh").get_path_name(),
                        "editor_visible": False, "game_hidden": bool(marker.get_editor_property("hidden")),
                        "location_cm": list(marker.get_actor_location().to_tuple()),
                        "rotation_deg": [marker.get_actor_rotation().roll, marker.get_actor_rotation().pitch,
                                         marker.get_actor_rotation().yaw]})

    R.update({"status": "saved_map_reload_verified_pending_sequence_runtime", "map": "/Game/Maps/Stage3",
        "map_sha256": map_sha, "author_report": str(AUTHOR_REPORT),
        "author_report_sha256": sha(AUTHOR_REPORT), "backup": str(backup),
        "backup_sha256": sha(backup), "maou_actor_path": actor.get_path_name(),
        "maou_component_path": comp.get_path_name(), "maou_mesh_path": mesh.get_path_name(),
        "maou_mesh_sha256": sha(mesh_file), "maou_editor_visible": True,
        "maou_hidden_in_game": bool(actor.get_editor_property("hidden")), "maou_collision": False,
        "markers": markers, "readback_saved_packages": 0, "ok": True})


try:
    run()
    print("CINESET_STAGE3_MAOU_READBACK_OK")
except Exception:
    R["error"] = traceback.format_exc()
    print("CINESET_STAGE3_MAOU_READBACK_FAIL", R["error"])
finally:
    (RUN / "stage3_maou_preview_readback.json").write_text(json.dumps(R, ensure_ascii=False, indent=2), encoding="utf-8")
if not R["ok"]:
    raise RuntimeError(R.get("error", "Maou preview readback failed"))
