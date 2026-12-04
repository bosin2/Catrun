"""Read-only probe: Maou mesh slots, Cine_Field actors/cameras. Writes probe.json, saves nothing."""
import json, os
from pathlib import Path
import unreal as u

RUN = Path(os.environ["CINESET_RUN"])
OUT = {"ok": False}
try:
    mesh = u.load_asset("/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3")
    OUT["maou_slots"] = [
        {"i": i, "slot": str(m.get_editor_property("material_slot_name")),
         "imported": str(m.get_editor_property("imported_material_slot_name")),
         "mat": m.get_editor_property("material_interface").get_path_name() if m.get_editor_property("material_interface") else None}
        for i, m in enumerate(mesh.get_editor_property("materials"))]
    cat = u.load_asset("/Game/Characters/BlackCat/Final/SK_BlackCat_Final") if u.EditorAssetLibrary.does_asset_exist("/Game/Characters/BlackCat/Final/SK_BlackCat_Final") else None
    OUT["cat_mesh"] = cat.get_path_name() if cat else None
    u.get_editor_subsystem(u.LevelEditorSubsystem).load_level("/Game/Maps/Cinematic/Cine_Field")
    acts = []
    for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        t = a.get_actor_transform()
        d = {"label": a.get_actor_label(), "class": a.get_class().get_name(),
             "loc": [round(v, 1) for v in (t.translation.x, t.translation.y, t.translation.z)],
             "rot": [round(v, 2) for v in (t.rotation.rotator().roll, t.rotation.rotator().pitch, t.rotation.rotator().yaw)],
             "scale": [round(v, 3) for v in (t.scale3d.x, t.scale3d.y, t.scale3d.z)],
             "hidden": a.is_hidden_ed()}
        sk = a.get_component_by_class(u.SkeletalMeshComponent)
        if sk and sk.get_skeletal_mesh_asset():
            d["skm"] = sk.get_skeletal_mesh_asset().get_path_name()
        cc = a.get_component_by_class(u.CineCameraComponent)
        if cc:
            d["focal"] = cc.get_editor_property("current_focal_length")
        acts.append(d)
    OUT["actors"] = acts
    OUT["ok"] = True
except Exception as e:
    import traceback
    OUT["error"] = traceback.format_exc()
(RUN / "probe.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
print("CINESET_PROBE_DONE", OUT["ok"])
