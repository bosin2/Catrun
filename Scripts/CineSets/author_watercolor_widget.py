"""Create one isolated Blueprint child of the shared transition widget; root-only, no consumer wiring."""
import hashlib
import json
import os
from pathlib import Path
import time
import traceback
import uuid
import unreal as u

PROJECT = Path(r"C:\Users\whghk\Catrun")
RUN = Path(os.environ["CINESET_RUN"]).resolve()
AUTHOR = PROJECT / "Saved/CineSets20261202/wipe_author01/wipe_author_report.json"
RUN_ID = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
DEST = "/Game/UI/Transitions/CodexClaude_20261202/WidgetRun_" + RUN_ID
ASSET = DEST + "/WBP_WatercolorTransition"
report = {"kind": "isolated_watercolor_widget", "run_id": RUN_ID, "asset": ASSET, "ok": False,
          "consumer_wiring": False, "seen_state_calls": False, "existing_assets_saved": False}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def asset_file(path):
    if not path.startswith("/Game/") or ".." in path:
        raise ValueError("Unexpected asset path")
    return PROJECT / ("Content/" + path[6:] + ".uasset")


before = {}
try:
    if Path(u.Paths.project_dir()).resolve() != PROJECT.resolve():
        raise RuntimeError("Wrong project")
    RUN.relative_to((PROJECT / "Saved/CineSets20261202").resolve())
    lock = PROJECT / "Saved/ClaudeParallel/editor.lock/owner.txt"
    if not lock.is_file() or not lock.read_text(encoding="utf8").startswith("cine-sets cmd " + RUN.name + " pid="):
        raise RuntimeError("Root-owned shared editor lock required")
    authored = json.loads(AUTHOR.read_text(encoding="utf8"))
    if not authored.get("ok"):
        raise RuntimeError("Successful material author report required")
    protected = [asset_file(authored[k]) for k in ("ui_material", "probe_material", "preview_texture")]
    protected += [PROJECT / ("Content/Maps/" + name + ".umap")
                  for name in ("MainMenu", "Tutorial", "Stage3", "Cinematic/Cine_Field")]
    protected += [PROJECT / "Content/UI/WBP_MainMenu.uasset"]
    protected += sorted((PROJECT / "Config").glob("Default*.ini"))
    before = {str(p): sha(p) for p in protected}
    report["protected_before"] = before
    if u.EditorAssetLibrary.does_directory_exist(DEST) or asset_file(ASSET).exists():
        raise RuntimeError("Fresh isolated destination required")
    parent = u.load_class(None, "/Script/Catrun.CatrunWatercolorTransitionWidget")
    if not parent:
        raise RuntimeError("Build the native widget before authoring")
    material = u.load_asset(authored["ui_material"])
    if not material or material.get_editor_property("MaterialDomain") != u.MaterialDomain.MD_UI:
        raise RuntimeError("Expected real UI material")
    factory = u.WidgetBlueprintFactory()
    factory.set_editor_property("ParentClass", parent)
    # UE Python cannot access protected Blueprint.WidgetTree. Use the factory's supported editable default root
    # setting, scoped to this isolated commandlet and restored immediately. No SaveConfig, no existing tree edits.
    settings_class = u.load_class(None, "/Script/UMGEditor.UMGEditorProjectSettings")
    if not settings_class:
        raise RuntimeError("Widget factory settings class unavailable")
    settings = u.get_default_object(settings_class)
    prior_root = settings.get_editor_property("DefaultRootWidget")
    prior_selector = settings.get_editor_property("bUseWidgetTemplateSelector")
    try:
        settings.set_editor_property("DefaultRootWidget", None)
        settings.set_editor_property("bUseWidgetTemplateSelector", False)
        bp = u.AssetToolsHelpers.get_asset_tools().create_asset("WBP_WatercolorTransition", DEST, u.WidgetBlueprint, factory)
    finally:
        settings.set_editor_property("DefaultRootWidget", prior_root)
        settings.set_editor_property("bUseWidgetTemplateSelector", prior_selector)
    if settings.get_editor_property("DefaultRootWidget") != prior_root or settings.get_editor_property("bUseWidgetTemplateSelector") != prior_selector:
        raise RuntimeError("Temporary factory settings were not restored")
    report["factory_settings_restored"] = True
    if not bp:
        raise RuntimeError("Widget factory failed")
    if not u.BlueprintEditorLibrary.compile_blueprint(bp):
        raise RuntimeError("Initial widget compile failed")
    cls = u.BlueprintEditorLibrary.generated_class(bp)
    if not cls:
        raise RuntimeError("No generated widget class")
    cdo = u.get_default_object(cls)
    cdo.set_editor_property("WipeMaterial", material)
    if not u.BlueprintEditorLibrary.compile_blueprint(bp):
        raise RuntimeError("Configured widget compile failed")
    cls = u.BlueprintEditorLibrary.generated_class(bp)
    cdo = u.get_default_object(cls)
    if cdo.get_editor_property("WipeMaterial") != material:
        raise RuntimeError("Material default did not survive compilation")
    if not u.EditorAssetLibrary.save_loaded_asset(bp, only_if_is_dirty=False):
        raise RuntimeError("Saving new isolated widget failed")
    report.update({"class": cls.get_path_name(), "native_parent": parent.get_path_name(),
                   "ui_material": material.get_path_name(), "asset_sha256": sha(asset_file(ASSET)),
                   "factory_requested_root_class": None,
                   "runtime_fallback_verified": False,
                   "tick_frequency": str(cdo.get_editor_property("TickFrequency")),
                   "status": "saved_requires_fresh_runtime_widget_validation"})
    report["ok"] = True
except Exception:
    report["error"] = traceback.format_exc()
    raise
finally:
    after = {p: sha(p) for p in before}
    report["protected_after"] = after
    report["protected_unchanged"] = after == before
    if after != before:
        report["ok"] = False
        report["preservation_error"] = "Protected existing asset changed"
    (RUN / "widget_author_report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print("CINESET_WATERCOLOR_WIDGET " + json.dumps({"ok": report["ok"], "asset": ASSET}))
    if after != before:
        raise RuntimeError("Protected asset changed")
