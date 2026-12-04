"""Place the actual Maou at the approved kneeling marker in Cine_Field.

The two scale mannequins remain as actors and references, but their mesh
components are hidden so they cannot appear as proxy characters. The real
Maou and existing real BlackCat meshes are the cinematic cast. The field map
is backed up in this run folder and no animation/source package is modified.
"""
import hashlib
import json
import os
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve(strict=True)
MAP = "/Game/Maps/Cinematic/Cine_Field"
MAP_FILE = ROOT / "Content/Maps/Cinematic/Cine_Field.umap"
MAP_SHA = "4f0ab4da9dbb55333638b32fac52db37bb29fdbf02aa63ae6217ed5966ec5664"
MAOU = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3"
MAOU_SHA = "0724e42df9010115ea3b135dfdb0417f3c6f867784cc59c24acb749f300f8777"
IDLE = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/Animations/A_Maou_Idle"
IDLE_SHA = "9b9ff7b49d0f4835479c2a190405eefadadaac80f86682cac714ac7dee7dfd5c"
LABEL = "CINE_Opening_Maou_Field"
MARKER = "SCALE_Mannequin_Kneel_C05"
REFS = (MARKER, "SCALE_Mannequin_170cm")
FOLDER = "Cinematics/OpeningEnding"
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
REPORT = {"schema": "opening_maou_field_place_v1", "ok": False,
          "map": MAP, "mesh": MAOU, "created": False,
          "limitations": ["Maou appearance/material review is still pending.",
                          "This is saved cast staging, not a completed opening sequence."]}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def asset_file(path):
    return ROOT / "Content" / (path.removeprefix("/Game/") + ".uasset")


def summary(actor):
    loc, rot = actor.get_actor_location(), actor.get_actor_rotation()
    skel = actor.get_components_by_class(u.SkeletalMeshComponent)
    comp = skel[0] if len(skel) == 1 else None
    return {"label": actor.get_actor_label(), "path": actor.get_path_name(),
            "class": actor.get_class().get_name(),
            "location_cm": [float(loc.x), float(loc.y), float(loc.z)],
            "rotation_deg": [float(rot.roll), float(rot.pitch), float(rot.yaw)],
            "tags": [str(x) for x in actor.tags],
            "hidden_in_game": bool(actor.get_editor_property("hidden")),
            "collision_enabled": bool(actor.get_actor_enable_collision()),
            "mesh": comp.get_skinned_asset().get_path_name() if comp and comp.get_skinned_asset() else None,
            "materials": [comp.get_material(i).get_path_name() if comp.get_material(i) else None
                          for i in range(comp.get_num_materials())] if comp else []}


def run():
    assert MAP_FILE.is_file() and sha(MAP_FILE).lower() == MAP_SHA, "Cine_Field changed; refresh the bound map hash"
    assert (RUN / "backups").is_dir() is False, "Backup directory already exists"
    backup_dir = RUN / "backups"
    backup_dir.mkdir(exist_ok=False)
    backup = backup_dir / "Cine_Field.umap"
    backup.write_bytes(MAP_FILE.read_bytes())
    assert sha(backup).lower() == MAP_SHA and sha(MAP_FILE).lower() == MAP_SHA
    assert sha(asset_file(MAOU)).lower() == MAOU_SHA, "Maou source mesh changed"
    assert sha(asset_file(IDLE)).lower() == IDLE_SHA, "Maou idle clip changed"
    mesh, idle = u.load_asset(MAOU), u.load_asset(IDLE)
    assert isinstance(mesh, u.SkeletalMesh) and isinstance(idle, u.AnimSequence)
    assert mesh.get_editor_property("skeleton") == idle.get_editor_property("skeleton")
    assert LE.load_level(MAP)
    assert u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_path_name().startswith(MAP + ".")
    actors = ACT.get_all_level_actors()
    by = {}
    for actor in actors:
        by.setdefault(actor.get_actor_label(), []).append(actor)
    assert len(by.get(MARKER, [])) == 1, "Kneel placement marker missing or duplicated"
    assert not by.get(LABEL), f"Maou field actor already exists: {LABEL}"
    assert all(len(by.get(label, [])) == 1 for label in REFS), "Scale reference actors missing/duplicated"
    assert len(by.get("SCALE_Cat_PlayMesh", [])) == 1, "Existing cinematic BlackCat actor missing or duplicated"
    cat = by["SCALE_Cat_PlayMesh"][0]
    cat_components = cat.get_components_by_class(u.SkeletalMeshComponent)
    assert len(cat_components) == 1, "Cinematic BlackCat must have one skeletal mesh component"
    cat_comp = cat_components[0]
    cat_mesh = cat_comp.get_skinned_asset()
    assert cat_mesh and cat_mesh.get_path_name().split(".")[0] == "/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final", "Cinematic cat is not the real final mesh"
    cat_before = {"transform": cat.get_actor_transform().export_text(),
                  "mesh": cat_mesh.get_path_name(),
                  "materials": [cat_comp.get_material(i).get_path_name() if cat_comp.get_material(i) else None
                                for i in range(cat_comp.get_num_materials())]}
    marker = by[MARKER][0]
    assert marker.get_class() == u.StaticMeshActor.static_class()
    marker_mesh = marker.get_editor_property("static_mesh_component").get_editor_property("static_mesh")
    assert marker_mesh and marker_mesh.get_path_name().startswith("/Game/Cinematics/Sets/CineField/Meshes/SM_Cine_Mannequin_Kneel.")
    marker_transform = marker.get_actor_transform()
    kneel_loc, kneel_rot = marker.get_actor_location(), marker.get_actor_rotation()
    changes = []
    ref_transforms = {label: by[label][0].get_actor_transform().export_text() for label in REFS}
    for label in REFS:
        actor = by[label][0]
        comp = actor.get_editor_property("static_mesh_component")
        visible = bool(comp.get_editor_property("visible"))
        if visible:
            comp.modify()
            comp.set_visibility(False, False)
        assert not bool(comp.get_editor_property("visible"))
        changes.append({"label": label, "component": comp.get_path_name(),
                        "visible_before": visible, "visible_after": False,
                        "transform_unchanged": actor.get_actor_transform().export_text() == ref_transforms[label]})
    new = ACT.spawn_actor_from_class(u.SkeletalMeshActor, kneel_loc, kneel_rot)
    assert new
    new.set_actor_label(LABEL)
    new.set_folder_path(FOLDER)
    new.tags = list(new.tags) + [u.Name("CineField20261203")]
    comp = new.get_editor_property("skeletal_mesh_component")
    comp.set_skeletal_mesh_asset(mesh)
    comp.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE, True)
    comp.override_animation_data(idle, True, True, 0.0, 1.0)
    comp.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    new.set_actor_enable_collision(False)
    new.set_actor_hidden_in_game(False)
    assert comp.get_skinned_asset().get_path_name().startswith(MAOU + ".")
    new_loc = new.get_actor_location()
    assert ((new_loc.x-kneel_loc.x)**2 + (new_loc.y-kneel_loc.y)**2 + (new_loc.z-kneel_loc.z)**2)**0.5 < 0.01
    assert max(abs(a-b) for a,b in zip([new.get_actor_rotation().roll,new.get_actor_rotation().pitch,new.get_actor_rotation().yaw],
                                      [kneel_rot.roll,kneel_rot.pitch,kneel_rot.yaw])) < 0.01
    selected = {LABEL, *REFS}
    before_other = {a.get_path_name(): a.get_actor_transform().export_text() for a in actors if a.get_actor_label() not in selected}
    after_other = {a.get_path_name(): a.get_actor_transform().export_text() for a in ACT.get_all_level_actors() if a.get_actor_label() not in selected}
    assert before_other == after_other, "Unrelated Cine_Field actor transforms changed"
    assert all(row["transform_unchanged"] for row in changes), "A mannequin reference transform changed"
    assert cat_before == {"transform": cat.get_actor_transform().export_text(),
                          "mesh": cat_comp.get_skinned_asset().get_path_name(),
                          "materials": [cat_comp.get_material(i).get_path_name() if cat_comp.get_material(i) else None
                                        for i in range(cat_comp.get_num_materials())]}, "The existing cat actor changed"
    assert LE.save_current_level(), "Cine_Field save failed"
    after_sha = sha(MAP_FILE)
    assert after_sha.lower() != MAP_SHA and sha(backup).lower() == MAP_SHA
    assert sha(asset_file(MAOU)).lower() == MAOU_SHA and sha(asset_file(IDLE)).lower() == IDLE_SHA
    REPORT.update({"ok": True, "status": "saved_cast_requires_sequence_and_visual_review",
                   "map_before_sha256": MAP_SHA, "map_backup": str(backup), "map_backup_sha256": sha(backup),
                   "map_after_sha256": after_sha, "maou": summary(new),
                   "maou_mesh_sha256": sha(asset_file(MAOU)), "maou_idle": IDLE,
                   "scale_references": changes,
                   "cat_actor": summary(by["SCALE_Cat_PlayMesh"][0]) if by.get("SCALE_Cat_PlayMesh") else None,
                   "other_actor_transforms_unchanged": True,
                   "source_assets_unchanged": True})


try:
    run()
    print("OPENING_MAOU_FIELD_OK")
except Exception:
    REPORT["error"] = traceback.format_exc()
    print("OPENING_MAOU_FIELD_FAIL", REPORT["error"])
finally:
    (RUN / "opening_maou_field.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")
if not REPORT["ok"]:
    raise RuntimeError(REPORT.get("error", "Opening Maou field placement failed"))
