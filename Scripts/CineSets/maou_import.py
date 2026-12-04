"""Reviewed, additive STRUCTURAL candidate only; root runs under editor lock.

No materials/textures/physics/maps are authored. Original source bytes are pinned.
Required environment: MAOU_PREFLIGHT_REPORT, MAOU_PACKED_MANIFEST,
MAOU_CANDIDATE_SUFFIX, MAOU_DEFORMATION_AUDIT,
MAOU_IMPORT_BATCH=structure_and_17_clips.
No package is saved until all structural checks pass. A failure leaves only
transient candidate objects; the caller must inspect JSON rather than exit alone.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import traceback

import unreal as u

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "MaouImport20261202"))
from maou_common import ROOT, ARTIFACTS, FBX, source_snapshot, assert_sources_unchanged, utc_now, write_report
from maou_preflight import inspect_registry, registry_tag
from maou_pose_checks import verified_zero_position_shapes, reference_pose_checks, sample_animation_poses


def set_options(obj, values):
    for name, value in values.items():
        obj.set_editor_property(name, value)


def fbx_options(animation=False):
    options = u.FbxImportUI()
    set_options(options, {"automated_import_should_detect_type": False,
        "mesh_type_to_import": u.FBXImportType.FBXIT_ANIMATION if animation else u.FBXImportType.FBXIT_SKELETAL_MESH,
        "import_as_skeletal": True, "import_mesh": not animation,
        "import_animations": animation, "import_materials": False, "import_textures": False,
        "create_physics_asset": False, "physics_asset": None, "skeleton": None,
        "override_full_name": True})
    set_options(options.get_editor_property("texture_import_data"), {
        "material_search_location": u.MaterialSearchLocation.DO_NOT_SEARCH})
    data = options.get_editor_property("anim_sequence_import_data" if animation else "skeletal_mesh_import_data")
    set_options(data, {"import_translation": u.Vector(0, 0, 0), "import_rotation": u.Rotator(0, 0, 0),
        "import_uniform_scale": 1.0, "convert_scene": True, "convert_scene_unit": True,
        "force_front_x_axis": False, "import_meshes_in_bone_hierarchy": True})
    if animation:
        set_options(data, {"animation_length": u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,
            "use_default_sample_rate": False, "custom_sample_rate": 30,
            "snap_to_closest_frame_boundary": False, "import_bone_tracks": True,
            "import_custom_attribute": False, "remove_redundant_keys": False,
            "preserve_local_transform": False})
    else:
        set_options(data, {"import_morph_targets": True, "import_mesh_lods": False,
            "update_skeleton_reference_pose": False, "use_t0_as_ref_pose": False,
            "normal_import_method": u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS,
            "normal_generation_method": u.FBXNormalGenerationMethod.MIKK_T_SPACE,
            "vertex_color_import_option": u.VertexColorImportOption.REPLACE,
            "reorder_material_to_fbx_order": True, "morph_threshold_position": 0.0})
    return options


def import_task(filename, destination, name, options):
    task = u.AssetImportTask()
    set_options(task, {"filename": str(filename), "destination_path": destination,
        "destination_name": name, "automated": True, "replace_existing": False,
        "replace_existing_settings": False, "save": False, "async_": False,
        "options": options, "factory": u.FbxFactory()})
    return task


def check_folder_object(obj, destination):
    path = obj.get_path_name()
    if not path.startswith(destination + "/"):
        raise RuntimeError("Importer returned object outside isolated destination: " + path)
    return path


def read_mesh(mesh, snapshot, destination, packed, deformation_audit):
    component = u.SkeletalMeshComponent()
    component.set_skeletal_mesh_asset(mesh)
    bones = [str(component.get_bone_name(i)) for i in range(component.get_num_bones())]
    morphs = [str(x) for x in mesh.get_all_morph_target_names()]
    source = snapshot["fbx_metadata"]
    mesh_data = u.AssetRegistryHelpers.create_asset_data(mesh)
    tags = {name: registry_tag(mesh_data, name) for name in ("Triangles", "Vertices", "LODs", "Bones", "MorphTargets")}
    bounds = mesh.get_imported_bounds()
    height = float(bounds.box_extent.z) * 2
    skeleton = mesh.get_editor_property("skeleton")
    if skeleton is None:
        raise RuntimeError("Candidate mesh has no skeleton")
    check_folder_object(skeleton, destination)
    slots = []
    for slot in mesh.get_editor_property("materials"):
        material = slot.get_editor_property("material_interface")
        path = material.get_path_name() if material else None
        if path and not path.startswith("/Engine/") and not path.startswith(destination + "/"):
            raise RuntimeError("Global/project material reused unexpectedly: " + path)
        slots.append({"slot": str(slot.get_editor_property("material_slot_name")), "material": path})
    missing_bones = sorted(set(source["bone_names"]) - set(bones))
    extra_bones = sorted(set(bones) - set(source["bone_names"]))
    expected_morphs = set(source["shape_names"])
    allowed_zero_positions = verified_zero_position_shapes(deformation_audit)
    # UE may prepend the FBX blend-shape deformer name; report original names and
    # compare exact source suffixes only when that mapping is unambiguous.
    matched_morphs = {name: [m for m in morphs if m == name or m.endswith("_" + name)] for name in expected_morphs}
    omitted = {name for name, matches in matched_morphs.items() if not matches}
    mapped_actual = {m for matches in matched_morphs.values() for m in matches}
    row = {"path": mesh.get_path_name(), "skeleton": skeleton.get_path_name(), "bones": bones,
        "bone_count": len(bones), "extra_importer_bones": extra_bones, "missing_bones": missing_bones,
        "morphs": morphs, "morph_count": len(morphs), "source_morph_mapping": matched_morphs,
        "registry_tags": tags, "height_cm": height, "material_slots": slots,
        "omitted_source_morphs": sorted(omitted), "allowed_exact_zero_position_shapes": sorted(allowed_zero_positions),
        "zero_position_source_evidence": {"blend": next(x for x in deformation_audit["blend_morphs"] if x["name"] == "Fcl_EYE_Natural"),
                                         "fbx": next(x for x in deformation_audit["fbx_morphs"] if x["name"] == "Fcl_EYE_Natural")},
        "reference_pose": reference_pose_checks(u, component, packed["armatures"][0]["bones"], skeleton),
        "lod_count": u.get_editor_subsystem(u.SkeletalMeshEditorSubsystem).get_lod_count(mesh)}
    row["checks"] = {
        "source_bones_preserved": not missing_bones,
        "only_optional_importer_root": not extra_bones or (len(extra_bones) == 1 and extra_bones[0] == bones[0]),
        "all_nontrivial_source_morphs_preserved": all(len(matched_morphs[name]) == 1 for name in expected_morphs - allowed_zero_positions),
        "only_measured_zero_position_omissions": omitted <= allowed_zero_positions and len(morphs) == len(expected_morphs) - len(omitted),
        "no_unmapped_morphs": mapped_actual == set(morphs),
        "reference_pose_invariants": all(row["reference_pose"]["checks"].values()),
        "lod0_only": row["lod_count"] == 1,
        "original_triangles": int(tags["Triangles"]) == snapshot["expectations"]["source_triangles"],
        "source_height_within_one_cm": abs(height - snapshot["expectations"]["source_height_cm"]) <= 1.0}
    return row, skeleton


def main():
    report = {"schema": 1, "kind": "maou_structural_candidate_import", "started_utc": utc_now(),
        "status": "failed", "saved_assets": [], "imported_assets": [], "appearance_verified": False,
        "existing_maps_modified": False, "materials_imported": False, "textures_imported": False}
    try:
        if Path(u.Paths.project_dir()).resolve() != ROOT.resolve() or not os.environ.get("CINESET_RUN"):
            raise RuntimeError("Use shared CineSets runner against main Catrun project")
        if not (ROOT / "Saved/ClaudeParallel/editor.lock/owner.txt").is_file():
            raise RuntimeError("Shared editor lock missing")
        if os.environ.get("MAOU_IMPORT_BATCH") != "structure_and_17_clips":
            raise RuntimeError("Concrete structural batch must be selected by root after review")
        suffix = os.environ.get("MAOU_CANDIDATE_SUFFIX", "")
        if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", suffix):
            raise ValueError("Provide a unique safe candidate suffix")
        destination = "/Game/Characters/Maou/CodexCandidate_20261202_" + suffix
        report["destination"] = destination
        on_disk = ROOT / "Content" / destination.removeprefix("/Game/")
        if on_disk.exists() or u.EditorAssetLibrary.does_directory_exist(destination):
            raise RuntimeError("Candidate destination already exists; never overwrite or reimport it")
        preflight_path = Path(os.environ["MAOU_PREFLIGHT_REPORT"]).resolve(strict=True)
        packed_path = Path(os.environ["MAOU_PACKED_MANIFEST"]).resolve(strict=True)
        audit_path = Path(os.environ["MAOU_DEFORMATION_AUDIT"]).resolve(strict=True)
        preflight_path.relative_to(ARTIFACTS.resolve())
        packed_path.relative_to(ARTIFACTS.resolve())
        audit_path.relative_to(ARTIFACTS.resolve())
        preflight = json.loads(preflight_path.read_text(encoding="utf8"))
        packed = json.loads(packed_path.read_text(encoding="utf8"))
        deformation_audit = json.loads(audit_path.read_text(encoding="utf8"))
        verified_zero_position_shapes(deformation_audit)
        assert_sources_unchanged(deformation_audit["source_snapshot"])
        if preflight["status"] != "preflight_complete" or not preflight["eligible_for_structural_candidate"]:
            raise RuntimeError("Reviewed preflight does not permit a new structural candidate")
        assert_sources_unchanged(preflight["source"])
        assert_sources_unchanged(packed["source_snapshot"])
        if not packed["source_unchanged"] or packed["unique_fbx_texture_mappings"] != 18:
            raise RuntimeError("Packed source evidence incomplete")
        for image in packed["images"]:
            for record in image["packed_files"]:
                staged = Path(record["path"]).resolve(strict=True)
                staged.relative_to(packed_path.parent)
                if hashlib.sha256(staged.read_bytes()).hexdigest().upper() != record["sha256"]:
                    raise RuntimeError("Staged image checksum changed")
        snapshot = source_snapshot()
        report["source"] = snapshot
        report["packed_source_manifest"] = str(packed_path)
        report["preflight_report"] = str(preflight_path)
        report["deformation_audit"] = str(audit_path)
        report["bind_pose_visual_verification"] = "pending: source has one incomplete stale pose and 22 complete consistent poses; require fresh readback and rendered deformation review"
        # Recheck immediately under the same editor lock, avoiding stale preflight.
        report["fresh_registry"] = inspect_registry(snapshot)
        if not report["fresh_registry"]["scan_complete"] or report["fresh_registry"]["candidate_count"]:
            raise RuntimeError("Fresh registry scan incomplete or found competing import")
        if not all(hasattr(u, name) for name in ("AnimationLibrary", "AnimPoseExtensions", "AnimPoseEvaluationOptions")):
            raise RuntimeError("Animation pose readback API unavailable")
        mesh_options = fbx_options(False)
        animation_options = [fbx_options(True) for _ in snapshot["animation_manifest"]["motions"]]
        # Build every task/config before the first import, so unavailable API names
        # fail without creating assets. Explicit factory bypasses Interchange
        # (local AssetTools.cpp:3566-3570); no project-wide settings are changed.
        mesh_task = import_task(FBX, destination, "SK_Maou_v3", mesh_options)
        clip_tasks = [import_task(m["fbx"], destination + "/Animations", m["name"], opt)
                      for m, opt in zip(snapshot["animation_manifest"]["motions"], animation_options)]
        asset_tools = u.AssetToolsHelpers.get_asset_tools()
        asset_tools.import_asset_tasks([mesh_task])
        meshes = [o for o in mesh_task.get_objects() if isinstance(o, u.SkeletalMesh)]
        if len(meshes) != 1:
            raise RuntimeError("Expected one combined original skeletal mesh")
        mesh = meshes[0]
        check_folder_object(mesh, destination)
        report["mesh"], skeleton = read_mesh(mesh, snapshot, destination, packed, deformation_audit)
        if not all(report["mesh"]["checks"].values()):
            raise RuntimeError("Mesh structural readback failed; no candidate package saved")
        for options in animation_options:
            options.set_editor_property("skeleton", skeleton)
        asset_tools.import_asset_tasks(clip_tasks)
        clips = []
        for motion, task in zip(snapshot["animation_manifest"]["motions"], clip_tasks):
            objects = [o for o in task.get_objects() if isinstance(o, u.AnimSequence)]
            if len(objects) != 1:
                raise RuntimeError("Expected exactly one animation for " + motion["name"])
            clip = objects[0]
            path = check_folder_object(clip, destination)
            clip.set_editor_property("enable_root_motion", False)
            length = float(clip.get_play_length())
            frames = int(u.AnimationLibrary.get_num_frames(clip))
            row = {"name": clip.get_name(), "path": path, "seconds": length, "frames": frames,
                "keys": int(u.AnimationLibrary.get_num_keys(clip)),
                "tracks": [str(x) for x in u.AnimationLibrary.get_animation_track_names(clip)],
                "source": motion, "skeleton": clip.get_editor_property("skeleton").get_path_name()}
            row["evaluated_poses"] = sample_animation_poses(u, clip, mesh)
            row["checks"] = {"name": row["name"] == motion["name"],
                "candidate_skeleton": row["skeleton"] == skeleton.get_path_name(),
                "source_timing_within_one_frame": abs(length - motion["seconds"]) <= 1.0 / 30 + 0.002,
                "source_frames_within_one": abs(frames - motion["frames"]) <= 1,
                "bone_tracks_present": bool(row["tracks"]),
                "evaluated_pose_checks": all(row["evaluated_poses"]["checks"].values())}
            clips.append(row)
        report["clips"] = clips
        if len(clips) != 17 or any(not all(c["checks"].values()) for c in clips):
            raise RuntimeError("Animation readback failed; no candidate package saved")
        registry = u.AssetRegistryHelpers.get_asset_registry()
        data = list(registry.get_assets_by_path(u.Name(destination), True, False) or [])
        counts = Counter(str(x.asset_class_path.asset_name) for x in data)
        report["asset_class_counts"] = dict(counts)
        if counts != Counter({"SkeletalMesh": 1, "Skeleton": 1, "AnimSequence": 17}):
            raise RuntimeError("Unexpected imported assets; refuse to save candidate")
        assert_sources_unchanged(snapshot)
        objects = [u.AssetRegistryHelpers.get_asset(d) for d in data]
        report["imported_assets"] = [check_folder_object(o, destination) for o in objects]
        for obj in objects:
            if not u.EditorAssetLibrary.save_loaded_asset(obj, False):
                raise RuntimeError("Saving isolated candidate failed: " + obj.get_path_name())
            report["saved_assets"].append(obj.get_path_name())
        report["status"] = "structural_candidate_saved_requires_fresh_readback"
        report["source_unchanged"] = True
        report["remaining"] = ["Fresh editor readback after reload", "Source-faithful material conversion and visual comparison",
            "Veil alpha/depth visual checks", "No map/sequence adoption until separately reviewed"]
    except Exception:
        report["error"] = traceback.format_exc()
    report["finished_utc"] = utc_now()
    path = write_report(report, "maou_import_report.json")
    print("CINESET_MAOU_IMPORT " + json.dumps({"report": str(path), "status": report["status"],
          "destination": report.get("destination"), "saved_count": len(report["saved_assets"])}))
    if report["status"] == "failed":
        raise RuntimeError("Maou structural import failed; inspect report and partial save list")


if __name__ == "__main__":
    main()
