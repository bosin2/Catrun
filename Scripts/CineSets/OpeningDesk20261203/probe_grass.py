"""Read-only: grass/vegetation actors in Cine_Field (mesh, bounds, instance counts) + light values."""
import json, os
from pathlib import Path
import unreal as u

RUN = Path(os.environ["CINESET_RUN"])
OUT = {"ok": False}
try:
    u.get_editor_subsystem(u.LevelEditorSubsystem).load_level("/Game/Maps/Cinematic/Cine_Field")
    rows = []
    for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        lab = a.get_actor_label()
        o, e = a.get_actor_bounds(False)
        d = {"label": lab, "class": a.get_class().get_name(), "origin": [round(o.x), round(o.y), round(o.z)],
             "extent": [round(e.x), round(e.y), round(e.z)], "comps": []}
        for c in a.get_components_by_class(u.StaticMeshComponent):
            sm = c.get_editor_property("static_mesh")
            cd = {"comp": c.get_name(), "class": c.get_class().get_name(), "mesh": sm.get_path_name() if sm else None}
            if isinstance(c, u.InstancedStaticMeshComponent):
                cd["instances"] = c.get_instance_count()
            if sm:
                b = sm.get_bounds()
                cd["mesh_extent"] = [round(b.box_extent.x, 1), round(b.box_extent.y, 1), round(b.box_extent.z, 1)]
                cd["mats"] = [m.get_path_name() if m else None for m in c.get_materials()]
            d["comps"].append(cd)
        for lc in a.get_components_by_class(u.LightComponent):
            d["light"] = {"intensity": lc.get_editor_property("intensity"), "color": str(lc.get_editor_property("light_color"))}
        for sc in a.get_components_by_class(u.SkyLightComponent):
            d["sky"] = {"intensity": sc.get_editor_property("intensity")}
        if d["comps"] or "light" in d or "sky" in d or "Fog" in lab or "Post" in lab:
            rows.append(d)
    OUT["actors"] = rows
    reg = u.AssetRegistryHelpers.get_asset_registry()
    OUT["grass_assets"] = [str(x.package_name) for x in reg.get_assets_by_path("/Game", True)
                           if str(x.asset_class_path.asset_name) == "StaticMesh" and any(k in str(x.asset_name).lower() for k in ("grass", "tuft", "meadow", "clump", "weed"))]
    OUT["ok"] = True
except Exception:
    import traceback
    OUT["error"] = traceback.format_exc()
(RUN / "probe_grass.json").write_text(json.dumps(OUT, indent=1), encoding="utf-8")
print("CINESET_PROBE_GRASS", OUT["ok"])
