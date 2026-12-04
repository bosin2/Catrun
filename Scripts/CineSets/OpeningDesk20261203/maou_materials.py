"""Desk: build simple Maou materials from the source-blend dump and apply them as per-actor overrides
on CINE_Opening_Maou_Field in Cine_Field (map backed up first). SK_Maou_v3 itself is not modified."""
import hashlib, json, os, shutil, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve()
DEST = "/Game/Characters/Maou/DeskMaterials_20261203"
TEX = "/Game/Characters/Maou/MaterialCandidate_20261203_ea00f8db7871/Textures/"
MAP = "/Game/Maps/Cinematic/Cine_Field"
MAP_FILE = ROOT / "Content/Maps/Cinematic/Cine_Field.umap"
EXPECT_MAP = "3e02ea612cc18b1009b39d47eb832dc58199edc1d7c6ce23cafb603687eab330"
MEL = u.MaterialEditingLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
R = {"ok": False}

TEXMAP = {"_01": "T_Source_07__01", "_02": "T_Source_08__02", "_03": "T_Source_09__03", "_04": "T_Source_10__04",
          "_06": "T_Source_12__06", "_07": "T_Source_13__07", "_09": "T_Source_14__09", "_10": "T_Source_15__10",
          "_12": "T_Source_17__12", "_14": "T_Source_19__14"}
# slot -> ("tex", image, two_sided) | ("col", rgb_linear, roughness, metallic, two_sided) | ("veil", rgb, opacity)
SLOTS = {
    "N00_000_00_Body_00_SKIN (Instance)": ("tex", "_10", False),
    "N00_000_00_HairBack_00_HAIR (Instance)": ("tex", "_12", True),
    "N00_000_00_FaceMouth_00_FACE (Instance)": ("tex", "_01", False),
    "N00_000_00_EyeIris_00_EYE (Instance)": ("tex", "_02", False),
    "N00_000_00_EyeHighlight_00_EYE (Instance)": ("tex", "_03", True),
    "N00_000_00_Face_00_SKIN (Instance)": ("tex", "_04", True),
    "N00_000_00_EyeWhite_00_EYE (Instance)": ("tex", "_06", False),
    "N00_000_00_FaceBrow_00_FACE (Instance)": ("tex", "_07", True),
    "N00_000_00_FaceEyeline_00_FACE (Instance)": ("tex", "_09", True),
    "N00_000_Hair_00_HAIR (Instance)": ("tex", "_14", True),
    "M_Maou_Cloth": ("col", (0.0044, 0.0052, 0.008), 0.38, 0.0, True),
    "M_Maou_Cloth2": ("col", (0.0075, 0.0075, 0.0116), 0.42, 0.0, True),
    "M_Maou_Gold": ("col", (0.4621, 0.3564, 0.2051), 0.3, 1.0, True),
    "M_Maou_Inset": ("col", (0.0232, 0.0144, 0.0887), 0.45, 0.0, True),
    "M_Maou_Leather": ("col", (0.0033, 0.0037, 0.0052), 0.5, 0.0, True),
    "M_Maou_Horn3": ("col", (0.0037, 0.0044, 0.0065), 0.35, 0.0, True),
    "M_Maou_VeilFront": ("col", (0.0056, 0.0056, 0.0091), 0.6, 0.0, True),
    "M_Maou_VeilSheer": ("veil", (0.0056, 0.0056, 0.0091), 0.82),
    "M_Maou_Veil": ("veil", (0.0056, 0.0056, 0.0091), 0.9),
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def new_material(name):
    m = AT.create_asset(name, DEST, u.Material, u.MaterialFactoryNew())
    return m


def build_masters():
    # Textured, masked
    mt = new_material("M_DeskMaou_Tex")
    mt.set_editor_property("blend_mode", u.BlendMode.BLEND_MASKED)
    t = MEL.create_material_expression(mt, u.MaterialExpressionTextureSampleParameter2D, -400, 0)
    t.set_editor_property("parameter_name", "Tex")
    t.set_editor_property("texture", u.load_asset(TEX + TEXMAP["_10"]))
    MEL.connect_material_property(t, "RGB", u.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(t, "A", u.MaterialProperty.MP_OPACITY_MASK)
    r = MEL.create_material_expression(mt, u.MaterialExpressionConstant, -400, 250)
    r.set_editor_property("r", 0.75)
    MEL.connect_material_property(r, "", u.MaterialProperty.MP_ROUGHNESS)
    s = MEL.create_material_expression(mt, u.MaterialExpressionConstant, -400, 350)
    s.set_editor_property("r", 0.25)
    MEL.connect_material_property(s, "", u.MaterialProperty.MP_SPECULAR)
    MEL.recompile_material(mt)
    # Flat colour
    mc = new_material("M_DeskMaou_Color")
    c = MEL.create_material_expression(mc, u.MaterialExpressionVectorParameter, -400, 0)
    c.set_editor_property("parameter_name", "Color")
    MEL.connect_material_property(c, "", u.MaterialProperty.MP_BASE_COLOR)
    for i, (pn, prop, dv) in enumerate((("Roughness", u.MaterialProperty.MP_ROUGHNESS, 0.4),
                                         ("Metallic", u.MaterialProperty.MP_METALLIC, 0.0))):
        e = MEL.create_material_expression(mc, u.MaterialExpressionScalarParameter, -400, 200 + 120 * i)
        e.set_editor_property("parameter_name", pn)
        e.set_editor_property("default_value", dv)
        MEL.connect_material_property(e, "", prop)
    MEL.recompile_material(mc)
    # Translucent veil
    mv = new_material("M_DeskMaou_Veil")
    mv.set_editor_property("blend_mode", u.BlendMode.BLEND_TRANSLUCENT)
    mv.set_editor_property("two_sided", True)
    c = MEL.create_material_expression(mv, u.MaterialExpressionVectorParameter, -400, 0)
    c.set_editor_property("parameter_name", "Color")
    MEL.connect_material_property(c, "", u.MaterialProperty.MP_BASE_COLOR)
    o = MEL.create_material_expression(mv, u.MaterialExpressionScalarParameter, -400, 200)
    o.set_editor_property("parameter_name", "Opacity")
    o.set_editor_property("default_value", 0.85)
    MEL.connect_material_property(o, "", u.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(mv)
    return mt, mc, mv


def mic(name, parent, two_sided=None):
    m = AT.create_asset(name, DEST, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(m, parent)
    if two_sided is not None:
        ov = m.get_editor_property("base_property_overrides")
        ov.set_editor_property("override_two_sided", True)
        ov.set_editor_property("two_sided", two_sided)
        m.set_editor_property("base_property_overrides", ov)
    return m


def main():
    assert sha(MAP_FILE) == EXPECT_MAP, "Cine_Field changed since Codex handoff"
    bk = RUN / "backup"
    bk.mkdir()
    shutil.copy2(MAP_FILE, bk / "Cine_Field.umap")
    assert sha(bk / "Cine_Field.umap") == EXPECT_MAP
    R["backup"] = str(bk / "Cine_Field.umap")
    mt, mc, mv = build_masters()
    made = {}
    for slot, spec in SLOTS.items():
        nm = "MI_DeskMaou_" + "".join(ch for ch in slot.split(" ")[0] if ch.isalnum() or ch == "_")
        if spec[0] == "tex":
            m = mic(nm, mt, spec[2])
            MEL.set_material_instance_texture_parameter_value(m, "Tex", u.load_asset(TEX + TEXMAP[spec[1]]))
        elif spec[0] == "col":
            m = mic(nm, mc, spec[4])
            MEL.set_material_instance_vector_parameter_value(m, "Color", u.LinearColor(*spec[1], 1.0))
            MEL.set_material_instance_scalar_parameter_value(m, "Roughness", spec[2])
            MEL.set_material_instance_scalar_parameter_value(m, "Metallic", spec[3])
        else:
            m = mic(nm, mv)
            MEL.set_material_instance_vector_parameter_value(m, "Color", u.LinearColor(*spec[1], 1.0))
            MEL.set_material_instance_scalar_parameter_value(m, "Opacity", spec[2])
        made[slot] = m
    for a in [mt, mc, mv] + list(made.values()):
        assert u.EditorAssetLibrary.save_loaded_asset(a, False)
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level(MAP)
    acts = {a.get_actor_label(): a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    comp = acts["CINE_Opening_Maou_Field"].skeletal_mesh_component
    names = [str(n) for n in comp.get_material_slot_names()]
    applied = {}
    for slot, m in made.items():
        assert slot in names, "slot missing " + slot
        comp.set_material_by_name(slot, m)
        applied[slot] = m.get_path_name()
    R["applied"] = applied
    R["unassigned_slots"] = [n for n in names if n not in made]
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level()
    R["map_after"] = sha(MAP_FILE)
    R["ok"] = True


try:
    main()
except Exception:
    R["error"] = traceback.format_exc()
(RUN / "maou_materials.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
print("CINESET_DESK_MATERIALS", R["ok"])
