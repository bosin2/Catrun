"""Read-only Maou duplicate/source preflight; run only under CineSets/run.ps1.

Never imports assets, creates materials, loads levels, edits packages, or saves
Content. Output is JSON under Saved/AgentCollaboration/20261202/maou_import.
"""
from collections import Counter
import gc
import json
import os
from pathlib import Path
import sys
import traceback

import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent / "MaouImport20261202"))
from maou_common import ROOT, source_snapshot, assert_sources_unchanged, utc_now, write_report, decode_import_tag


def registry_tag(data, name):
    value = u.AssetRegistryHelpers.get_tag_value(data, u.Name(name))
    # Generated Python bool/out bindings normally return str or None. Accept
    # tuple bindings too, but fail closed if the runtime API differs otherwise.
    if value is None or value is False:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], bool):
        return str(value[1]) if value[0] else ""
    raise TypeError("Unexpected GetTagValue result type: " + type(value).__name__)


def inspect_registry(snapshot):
    registry = u.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    registry.wait_for_completion()
    assets = registry.get_assets_by_path(u.Name("/Game"), True, False)
    if assets is None:
        raise RuntimeError("AssetRegistry returned no /Game data")
    imported = [x for x in snapshot["files"] if x["path"].lower().endswith(".fbx")]
    source_names = {Path(x["path"]).name.lower() for x in imported}
    source_md5 = {x["md5"].lower() for x in imported}
    classes, candidates, errors = Counter(), [], []
    provenance, unresolved, warnings = [], [], []
    tag_names = Counter()
    tag_count = 0
    no_tag_geometry_count = 0
    fallback_count = 0
    fallback_limit = 2048
    direct_read_count = 0
    gc_batches = 0

    def source_tag(data):
        # UE5.8 UObject::SourceFileTagName() returns "AssetImportData", despite
        # its C++ function name. SourceFile is retained only as a legacy fallback.
        for name in ("AssetImportData", "SourceFile"):
            value = registry_tag(data, name)
            if value:
                return name, value
        return None, ""

    def parse_sources(raw, class_name, path):
        possible_match = matched(path) or matched(raw) or any(md5 in raw.lower() for md5 in source_md5)
        rows, warning = decode_import_tag(raw, class_name, possible_match)
        if warning:
            warnings.append({"path": path, "class": class_name, "error": warning,
                             "raw_tag": raw, "reason": "Unrelated font metadata; raw name/source/MD5 has no Maou match"})
        return rows

    def matched(value):
        lowered = str(value).lower().replace("\\", "/")
        return "maou" in lowered or any(name in lowered for name in source_names)

    for data in assets:
        path = str(data.package_name) + "." + str(data.asset_name)
        class_name = str(data.asset_class_path.asset_name)
        classes[class_name] += 1
        reasons, filenames, md5_matches = [], [], []
        if matched(path):
            reasons.append("Maou name or package path")
        try:
            tag_name, raw_tag = source_tag(data)
            tag_rows = []
            if raw_tag:
                tag_count += 1
                tag_names[tag_name] += 1
                if matched(raw_tag):
                    reasons.append("AssetImportData tag references Maou/source FBX")
                tag_rows = parse_sources(raw_tag, class_name, path)
                for source in tag_rows:
                    if not isinstance(source, dict):
                        raise ValueError("AssetImportData row is not an object")
                    filenames.append(str(source.get("RelativeFilename", "")))
                    md5 = str(source.get("FileMD5", "")).lower()
                    if md5 in source_md5:
                        md5_matches.append(md5)
                if md5_matches:
                    reasons.append("AssetImportData MD5 matches pinned model/animation bytes")
            # A renamed import without a source tag still needs a direct read.
            # StaticMesh is included in case this skeletal FBX was imported as static.
            fallback = not tag_rows and class_name in ("SkeletalMesh", "AnimSequence", "StaticMesh")
            if fallback:
                no_tag_geometry_count += 1
            direct_read = bool(reasons) and class_name in ("SkeletalMesh", "AnimSequence", "StaticMesh")
            if fallback and fallback_count < fallback_limit:
                direct_read = True
                fallback_count += 1
            elif fallback:
                errors.append({"path": path, "error": "Missing import tag; direct-read limit reached"})
            if direct_read:
                direct_read_count += 1
                asset = u.AssetRegistryHelpers.get_asset(data)
                if asset is None:
                    raise RuntimeError("Matching/fallback asset could not be loaded")
                loaded_tag_name, loaded_tag = source_tag(u.AssetRegistryHelpers.create_asset_data(asset))
                if loaded_tag:
                    tag_rows = parse_sources(loaded_tag, class_name, path)
                    tag_name = "loaded:" + loaded_tag_name
                    for source in tag_rows:
                        filename = str(source.get("RelativeFilename", ""))
                        if filename and filename not in filenames:
                            filenames.append(filename)
                        md5 = str(source.get("FileMD5", "")).lower()
                        if md5 in source_md5 and md5 not in md5_matches:
                            md5_matches.append(md5)
                            reasons.append("Loaded persisted source MD5 matches pinned source bytes")
                    if matched(loaded_tag):
                        reasons.append("Loaded source tag references Maou/source FBX")
                import_data = asset.get_editor_property("asset_import_data")
                if import_data:
                    extracted = [str(x) for x in import_data.extract_filenames()]
                    filenames.extend(x for x in extracted if x not in filenames)
                    if any(matched(x) for x in extracted):
                        reasons.append("Loaded AssetImportData references Maou/source FBX")
                    # Do not hash arbitrary external files from other projects.
                    # Names + persisted registry MD5 cover this project's source match.
                if not filenames and not tag_rows:
                    unresolved.append({"path": path, "class": class_name,
                                       "reason": "No persisted source provenance (may be generated in editor)"})
                asset = import_data = None
                if direct_read_count % 64 == 0:
                    gc.collect()
                    u.SystemLibrary.collect_garbage()
                    gc_batches += 1
            if tag_rows or filenames:
                provenance.append({"path": path, "class": class_name, "tag": tag_name,
                                   "persisted_sources": tag_rows, "resolved_sources": filenames})
            if reasons:
                candidates.append({"path": path, "class": class_name,
                                   "reasons": reasons, "source_files": filenames,
                                   "source_md5_matches": md5_matches})
        except Exception as exc:
            errors.append({"path": path, "error": repr(exc)})
            if reasons:
                candidates.append({"path": path, "class": class_name,
                                   "reasons": reasons, "source_files": filenames,
                                   "inspection_error": repr(exc)})
            if len(errors) > 512:
                errors.append({"error": "Aborted after 512 inspection errors"})
                break

    loading = registry.is_loading_assets()
    return {"scope": "/Game recursively, registry metadata including in-memory assets",
            "asset_count": len(assets), "class_counts": dict(sorted(classes.items())),
            "source_file_tag_count": tag_count,
            "import_tag_names": dict(tag_names), "persisted_source_inventory": provenance,
            "unresolved_provenance_count": len(unresolved), "unresolved_provenance": unresolved,
            "direct_read_count": direct_read_count, "gc_batches": gc_batches,
            "untagged_geometry_animation_count": no_tag_geometry_count,
            "direct_fallback_reads": fallback_count, "fallback_limit": fallback_limit,
            "candidate_count": len(candidates), "candidates": candidates,
            "scan_complete": not errors and not loading, "registry_still_loading": loading,
            "error_count": len(errors), "errors": errors,
            "metadata_warning_count": len(warnings), "metadata_warnings": warnings,
            "duplicate_detection_guarantee": "Detects matching asset/package names, source filenames, or preserved model/clip MD5. Does not prove identity of renamed assets with removed/edited provenance.",
            "limits": ["Does not inspect unloaded other worktrees/projects or rename-and-edit source content without preserved import metadata.",
                       "Does not change, reimport, resave or reuse any matching asset automatically."]}


def main():
    result = {"schema": 1, "kind": "maou_read_only_preflight", "started_utc": utc_now(),
              "status": "failed", "packages_written": 0, "levels_loaded_by_script": 0,
              "eligible_for_structural_candidate": False, "eligible_for_appearance_candidate": False}
    try:
        if Path(u.Paths.project_dir()).resolve() != ROOT.resolve():
            raise RuntimeError("This script must run against the shared main Catrun project")
        if not os.environ.get("CINESET_RUN"):
            raise RuntimeError("Use the shared CineSets runner and editor lock")
        lock = ROOT / "Saved/ClaudeParallel/editor.lock/owner.txt"
        if not lock.is_file():
            raise RuntimeError("Shared editor lock is absent")
        result["engine_version"] = u.SystemLibrary.get_engine_version()
        result["project"] = str(ROOT)
        result["source"] = source_snapshot()
        result["registry"] = inspect_registry(result["source"])
        assert_sources_unchanged(result["source"])
        result["source_unchanged_after_registry_scan"] = True
        result["runtime_api_presence"] = {name: hasattr(u, name) for name in (
            "FbxFactory", "FbxImportUI", "AssetImportTask", "AssetToolsHelpers",
            "SkeletalMesh", "AnimSequence", "SkeletalMeshEditorSubsystem")}
        result["plan"] = {
            "requires_review_before_execution": True,
            "destination_pattern": "/Game/Characters/Maou/CodexCandidate_20261202_<unique_run>",
            "structural_batch": "one original LOD0 skeletal mesh, new isolated skeleton, 17 manifest animation clips",
            "mesh_import": {"import_as_skeletal": True, "import_mesh": True, "import_animations": False,
                            "import_materials": False, "import_textures": False,
                            "create_physics_asset": False, "skeleton": None,
                            "import_morph_targets": True, "import_mesh_lods": False,
                            "update_skeleton_reference_pose": False, "use_t0_as_ref_pose": False,
                            "normal_import_method": "FBXNIM_IMPORT_NORMALS", "import_uniform_scale": 1.0},
            "animation_import": {"import_mesh": False, "import_animations": True,
                                 "skeleton": "new candidate skeleton only", "sample_rate": 30,
                                 "root_motion": False, "create_physics_asset": False},
            "appearance": "blocked until current final blend packed images/node evidence is staged and reviewed",
            "no_global_material_reuse": True, "replace_existing": False,
            "decimation": False, "existing_map_or_sequence_edits": False,
            "readback_required": ["actual reference bones incl importer root handling", "57 actual FBX morph shapes",
                                  "original LOD0 triangle count", "height vs 177.62 cm", "17 clips with matching skeleton",
                                  "frame timing", "source hashes", "veil alpha/depth/appearance after materials are ready"]}
        scan = result["registry"]
        result["eligible_for_structural_candidate"] = (
            scan["scan_complete"] and scan["candidate_count"] == 0
            and all(result["runtime_api_presence"].values()))
        result["status"] = "preflight_complete" if scan["scan_complete"] else "preflight_incomplete"
        result["next_action"] = (
            "Review/reuse existing candidate assets; do not duplicate them." if scan["candidate_count"]
            else "Review structural batch separately; faithful material import remains blocked.")
    except Exception:
        result["error"] = traceback.format_exc()
    result["finished_utc"] = utc_now()
    destination = write_report(result)
    print("CINESET_MAOU_PREFLIGHT " + json.dumps({
        "report": str(destination), "status": result["status"],
        "assets_scanned": result.get("registry", {}).get("asset_count", 0),
        "existing_candidates": result.get("registry", {}).get("candidate_count", 0),
        "structural_candidate_eligible": result["eligible_for_structural_candidate"],
        "appearance_candidate_eligible": False, "packages_written": 0}))
    if result["status"] in ("failed", "preflight_incomplete"):
        raise RuntimeError("Maou preflight incomplete; inspect local JSON report")


if __name__ == "__main__":
    main()
