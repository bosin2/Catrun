"""Replace editor-visible Maou mannequins with the actual Maou skeletal asset.

Narrow Stage3 authoring change. The existing marker actors keep their labels,
tags and exact transforms for sequence staging; only their mannequin component
visibility is disabled. One real Maou SkeletalMeshActor is placed at the saved
kneel marker for E3-A. It remains hidden in game until a
sequence owns visibility. The runner must back up Stage3 before this script.
"""
import hashlib
import json
import os
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve()
MAP_FILE = ROOT / "Content/Maps/Stage3.umap"
EXPECTED_MAP_SHA = "745f8ab6012c7838f1730380730e611bd738a304e95fc87db93e9b51027748e6"
MESH_PATH = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3"
MESH_SHA = "0724e42df9010115ea3b135dfdb0417f3c6f867784cc59c24acb749f300f8777"
ANIM_PATH = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/Animations/A_Maou_Idle"
ANIM_SHA = "9b9ff7b49d0f4835479c2a190405eefadadaac80f86682cac714ac7dee7dfd5c"
MARKERS = {
    "CINE_MQ_Maou_KneelSpot": {
        "location": (-250.0, -3500.0, 0.0),
        "mesh": "/Game/Cinematics/Sets/CineField/Meshes/SM_Cine_Mannequin_Kneel",
    },
    "CINE_MQ_Maou_RunStart_Standing": {
        "location": (-250.0, -2950.0, 0.0),
        "mesh": "/Game/Cinematics/Sets/CineField/Meshes/SM_Cine_Mannequin_Stand",
    },
}
NEW_LABEL = "CINE_MQ_Maou_Actor"
TAG = "CineSets20261203"
FOLDER = "Cinematics/OpeningEnding"
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
R = {"schema": "stage3_maou_preview_candidate_v1", "ok": False,
     "packages_saved": 0, "production_sequence_adoption": False,
     "runtime_art_acceptance": False, "marker_changes": [], "limits": [
         "The skeletal actor is a saved cinematic source actor, not final art approval.",
         "It is hidden in game until a reviewed sequence drives it.",
         "Run-start and kneel markers retain prior proposal transforms; entry-dependent motion/gaze remains pending.",
     ]}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def asset_disk_path(asset_path):
    return ROOT / "Content" / (asset_path.removeprefix("/Game/") + ".uasset")


def actor_summary(actor):
    loc = actor.get_actor_location()
    rot = actor.get_actor_rotation()
    return {"label": actor.get_actor_label(), "path": actor.get_path_name(),
            "class": actor.get_class().get_name(),
            "location_cm": [float(loc.x), float(loc.y), float(loc.z)],
            "rotation_deg": [float(rot.roll), float(rot.pitch), float(rot.yaw)],
            "tags": [str(x) for x in actor.tags],
            "hidden_in_game": bool(actor.get_editor_property("hidden")),
            "collision_enabled": bool(actor.get_actor_enable_collision())}


def run():
    assert MAP_FILE.is_file(), MAP_FILE
    pre_map_sha = sha(MAP_FILE)
    assert pre_map_sha.lower() == EXPECTED_MAP_SHA, f"Stage3 changed before authoring: {pre_map_sha}"
    backup_info_path = RUN / "backup.json"
    assert backup_info_path.is_file(), "Runner did not make a Stage3 backup"
    backup_info = json.loads(backup_info_path.read_text(encoding="utf-8-sig"))
    assert backup_info["sha256"].lower() == EXPECTED_MAP_SHA
    backup_path = Path(backup_info["backup"])
    assert backup_path.is_file() and sha(backup_path).lower() == EXPECTED_MAP_SHA

    mesh_file = asset_disk_path(MESH_PATH)
    assert mesh_file.is_file() and sha(mesh_file).lower() == MESH_SHA, "Maou mesh hash changed"
    mesh = u.load_asset(MESH_PATH)
    assert isinstance(mesh, u.SkeletalMesh), f"Not a skeletal mesh: {mesh}"
    anim_file = asset_disk_path(ANIM_PATH)
    assert anim_file.is_file() and sha(anim_file).lower() == ANIM_SHA, f"Maou idle clip missing or changed: {anim_file}"
    anim = u.load_asset(ANIM_PATH)
    assert isinstance(anim, u.AnimSequence), f"Not an animation sequence: {anim}"
    mesh_skeleton = mesh.get_editor_property("skeleton")
    anim_skeleton = anim.get_editor_property("skeleton")
    assert mesh_skeleton and anim_skeleton and mesh_skeleton.get_path_name() == anim_skeleton.get_path_name(), \
        "Idle preview animation does not use the mesh skeleton"

    assert LE.load_level("/Game/Maps/Stage3"), "Failed to load Stage3"
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == "/Game/Maps/Stage3.Stage3", world.get_path_name()
    actors = ACT.get_all_level_actors()
    by_label = {}
    for actor in actors:
        by_label.setdefault(actor.get_actor_label(), []).append(actor)
    for label in MARKERS:
        assert len(by_label.get(label, [])) == 1, f"Expected exactly one marker: {label}"
    assert not by_label.get(NEW_LABEL), f"Already-authored Maou actor found: {NEW_LABEL}"

    selected = set(MARKERS) | {NEW_LABEL}
    before_other = {a.get_path_name(): {"class": a.get_class().get_name(),
                   "transform": a.get_actor_transform().export_text(),
                   "tags": [str(x) for x in a.tags]} for a in actors if a.get_actor_label() not in selected}
    changed_markers = []
    for label, spec in MARKERS.items():
        marker = by_label[label][0]
        assert marker.get_class().get_name() == "StaticMeshActor"
        actual_loc = marker.get_actor_location().to_tuple()
        assert all(abs(float(a) - float(b)) < 0.01 for a, b in zip(actual_loc, spec["location"])), \
            f"Marker transform changed: {label} {actual_loc}"
        comp = marker.get_editor_property("static_mesh_component")
        old_mesh = comp.get_editor_property("static_mesh")
        assert old_mesh and old_mesh.get_path_name().startswith(spec["mesh"] + "."), \
            f"Unexpected proxy mesh on {label}: {old_mesh}"
        assert bool(marker.get_editor_property("hidden")) and not marker.get_actor_enable_collision()
        was_visible = bool(comp.get_editor_property("visible"))
        assert was_visible, f"Expected currently visible editor mannequin on {label}"
        comp.modify()
        comp.set_visibility(False, False)
        assert not bool(comp.get_editor_property("visible")), f"Proxy still visible: {label}"
        changed_markers.append({"before": actor_summary(marker), "old_mesh": old_mesh.get_path_name(),
                                "editor_visible_before": was_visible, "editor_visible_after": False,
                                "game_hidden": True, "collision": False})

    start = by_label["CINE_MQ_Maou_KneelSpot"][0]
    transform = start.get_actor_transform()
    new_actor = ACT.spawn_actor_from_class(u.SkeletalMeshActor, start.get_actor_location(),
                                          start.get_actor_rotation())
    assert new_actor, "Failed to spawn Maou SkeletalMeshActor"
    new_actor.set_actor_label(NEW_LABEL)
    new_actor.set_folder_path(FOLDER)
    new_actor.tags = list(new_actor.tags) + [u.Name(TAG)]
    comp = new_actor.get_editor_property("skeletal_mesh_component")
    comp.set_skeletal_mesh_asset(mesh)
    comp.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE, True)
    comp.override_animation_data(anim, True, True, 0.0, 1.0)
    comp.set_editor_property("visibility_based_anim_tick_option", u.VisibilityBasedAnimTickOption.ONLY_TICK_POSE_WHEN_RENDERED)
    comp.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    comp.set_editor_property("cast_shadow", False)
    comp.set_visibility(True, False)
    # Actor visibility is controlled by Sequencer. Do not retain a second hidden
    # component flag that would keep the actor invisible after a visibility cut.
    comp.set_hidden_in_game(False, False)
    new_actor.set_actor_hidden_in_game(True)
    new_actor.set_actor_enable_collision(False)
    assert (new_actor.get_actor_location() - start.get_actor_location()).length() < 0.01
    assert comp.get_skinned_asset().get_path_name().startswith(MESH_PATH + ".")
    assert comp.get_editor_property("visible")
    assert bool(new_actor.get_editor_property("hidden")) and not new_actor.get_actor_enable_collision()

    # Only the two selected proxy components and the new actor may differ.
    after_other = {a.get_path_name(): {"class": a.get_class().get_name(),
                  "transform": a.get_actor_transform().export_text(),
                  "tags": [str(x) for x in a.tags]} for a in ACT.get_all_level_actors()
                   if a.get_actor_label() not in selected}
    assert before_other == after_other, "Unrelated Stage3 actors changed"

    R.update({"status": "saved_preview_pending_reloaded_readback", "map_before_sha256": pre_map_sha,
        "backup": str(backup_path), "backup_sha256": sha(backup_path),
        "mesh": MESH_PATH, "mesh_sha256": sha(mesh_file),
        "skeleton": mesh_skeleton.get_path_name(), "idle_animation": ANIM_PATH,
        "idle_animation_sha256": sha(anim_file),
        "idle_skeleton": anim_skeleton.get_path_name(), "markers": changed_markers,
        "maou_actor": actor_summary(new_actor), "maou_component": comp.get_path_name(),
        "maou_materials": [comp.get_material(i).get_path_name() if comp.get_material(i) else None
                           for i in range(comp.get_num_materials())],
        "unrelated_actor_count_unchanged": len(before_other),
        "only_map_package_modified": True})
    assert LE.save_current_level(), "Stage3 save failed"
    R["packages_saved"] = 1
    post_sha = sha(MAP_FILE)
    assert post_sha.lower() != pre_map_sha.lower(), "Stage3 package was not changed"
    assert sha(mesh_file).lower() == MESH_SHA, "Maou source mesh changed during map save"
    assert sha(backup_path).lower() == EXPECTED_MAP_SHA, "Stage3 backup changed during save"
    R.update({"map_after_sha256": post_sha, "ok": True})


try:
    run()
    print("CINESET_STAGE3_MAOU_PREVIEW_OK")
except Exception:
    R["error"] = traceback.format_exc()
    print("CINESET_STAGE3_MAOU_PREVIEW_FAIL", R["error"])
finally:
    (RUN / "stage3_maou_preview.json").write_text(json.dumps(R, ensure_ascii=False, indent=2), encoding="utf-8")
if not R["ok"]:
    raise RuntimeError(R.get("error", "Maou preview authoring failed"))
