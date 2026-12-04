"""Fresh-process, read-only verification of a saved isolated Maou candidate.

Root runs via CineSets/run.ps1 -Mode cmd. Required MAOU_IMPORT_REPORT points to
the successful import report. Writes only local JSON; no assets/maps are saved.
"""
from collections import Counter
import hashlib
import json
import math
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
from maou_common import ROOT, ARTIFACTS, assert_sources_unchanged, utc_now, write_report
from maou_import import read_mesh
from maou_preflight import registry_tag
from maou_pose_checks import transform_record


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def disk_inventory(folder):
    return {str(p): sha_file(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def protected_maps():
    paths = [ROOT / "Content/Maps" / (name + ".umap") for name in ("MainMenu", "Tutorial", "Stage3")]
    paths.append(ROOT / "Content/Maps/Cinematic/Cine_Field.umap")
    return {str(p): sha_file(p) for p in paths if p.is_file()}


def evaluated_poses(clip, mesh):
    result = []
    times = (0.0, float(clip.get_play_length()) * 0.5, float(clip.get_play_length()))
    for time in times:
        records = {}
        for mode, enum_value in (("raw", u.AnimDataEvalType.RAW), ("requested_compressed", u.AnimDataEvalType.COMPRESSED)):
            options = u.AnimPoseEvaluationOptions()
            for key, value in {"evaluation_type": enum_value, "should_retarget": False,
                               "extract_root_motion": False, "optional_skeletal_mesh": mesh}.items():
                options.set_editor_property(key, value)
            pose = u.AnimPoseExtensions.get_anim_pose_at_time(clip, time, options)
            if not u.AnimPoseExtensions.is_valid(pose):
                raise RuntimeError("Invalid " + mode + " pose for " + clip.get_name())
            names = [str(n) for n in u.AnimPoseExtensions.get_bone_names(pose)]
            records[mode] = {name: transform_record(u.AnimPoseExtensions.get_bone_pose(
                pose, u.Name(name), u.AnimPoseSpaces.WORLD)) for name in names}
        raw, compressed = records["raw"], records["requested_compressed"]
        if set(raw) != set(compressed):
            raise RuntimeError("Raw/compressed-requested bone sets differ")
        max_distance = max((math.dist(raw[n]["translation"], compressed[n]["translation"]) for n in raw), default=0.0)
        angles = []
        for name in raw:
            a, b = raw[name]["rotation_xyzw"], compressed[name]["rotation_xyzw"]
            denominator = math.sqrt(sum(v*v for v in a) * sum(v*v for v in b))
            cosine = abs(sum(x*y for x, y in zip(a, b))) / denominator if denominator else 0.0
            angles.append(math.degrees(2 * math.acos(min(1.0, max(0.0, cosine)))))
        selected = [n for n in raw if n in ("Root", "J_Bip_C_Hips", "J_Bip_C_Head", "J_Bip_L_Hand", "J_Bip_R_Hand", "J_Bip_L_Foot", "J_Bip_R_Foot") or n.startswith("J_Sec_")]
        result.append({"seconds": time, "bone_count": len(raw),
            "raw_all_finite_nonzero_scale": all(v["finite_nonzero_scale"] for v in raw.values()),
            "compressed_requested_all_finite_nonzero_scale": all(v["finite_nonzero_scale"] for v in compressed.values()),
            "max_component_translation_difference_cm": max_distance,
            "max_component_rotation_difference_degrees": max(angles, default=0.0),
            "selected": {n: {"raw": raw[n], "requested_compressed": compressed[n]} for n in selected}})
    return result


def main():
    report = {"schema": 1, "kind": "maou_fresh_readback", "started_utc": utc_now(),
              "process_id": os.getpid(), "status": "failed", "packages_written": 0,
              "levels_loaded_by_script": 0, "appearance_verified": False}
    before_assets = before_maps = None
    try:
        if Path(u.Paths.project_dir()).resolve() != ROOT.resolve() or not os.environ.get("CINESET_RUN"):
            raise RuntimeError("Use shared CineSets runner on main project")
        if not (ROOT / "Saved/ClaudeParallel/editor.lock/owner.txt").is_file():
            raise RuntimeError("Shared lock required")
        import_path = Path(os.environ["MAOU_IMPORT_REPORT"]).resolve(strict=True)
        import_path.relative_to(ARTIFACTS.resolve())
        imported = json.loads(import_path.read_text(encoding="utf8"))
        if imported["status"] != "structural_candidate_saved_requires_fresh_readback" or len(imported["saved_assets"]) != 19:
            raise RuntimeError("Expected successful 19-asset structural import")
        destination = imported["destination"]
        if not re.fullmatch(r"/Game/Characters/Maou/CodexCandidate_20261202_[A-Za-z0-9_]+", destination):
            raise ValueError("Candidate path outside isolated scope")
        folder = ROOT / "Content" / destination.removeprefix("/Game/")
        before_assets, before_maps = disk_inventory(folder), protected_maps()
        report.update({"import_report": str(import_path), "destination": destination,
                       "candidate_files_before": before_assets, "protected_maps_before": before_maps})
        packed = json.loads(Path(imported["packed_source_manifest"]).read_text(encoding="utf8"))
        audit = json.loads(Path(imported["deformation_audit"]).read_text(encoding="utf8"))
        assert_sources_unchanged(imported["source"])
        assert_sources_unchanged(packed["source_snapshot"])
        assert_sources_unchanged(audit["source_snapshot"])
        registry = u.AssetRegistryHelpers.get_asset_registry()
        registry.search_all_assets(True)
        registry.wait_for_completion()
        data = list(registry.get_assets_by_path(u.Name(destination), True, True) or [])
        counts = Counter(str(x.asset_class_path.asset_name) for x in data)
        report["asset_class_counts"] = dict(counts)
        if counts != Counter({"SkeletalMesh": 1, "Skeleton": 1, "AnimSequence": 17}):
            raise RuntimeError("Saved candidate class counts differ from 19-asset contract")
        disk_paths = {str(d.package_name) + "." + str(d.asset_name) for d in data}
        if disk_paths != set(imported["saved_assets"]):
            raise RuntimeError("Saved asset inventory differs from successful import")
        mesh = u.load_asset(imported["mesh"]["path"])
        if not isinstance(mesh, u.SkeletalMesh):
            raise RuntimeError("Saved mesh failed fresh load")
        report["mesh"], skeleton = read_mesh(mesh, imported["source"], destination, packed, audit)
        if not all(report["mesh"]["checks"].values()):
            raise RuntimeError("Fresh mesh/reference-pose checks failed")
        clips = []
        for motion in imported["source"]["animation_manifest"]["motions"]:
            path = destination + "/Animations/" + motion["name"]
            clip = u.load_asset(path)
            if not isinstance(clip, u.AnimSequence):
                raise RuntimeError("Saved animation failed fresh load: " + path)
            asset_data = u.AssetRegistryHelpers.create_asset_data(clip)
            tags = {name: registry_tag(asset_data, name) for name in
                    ("Compressed Size (KB)", "Compression Ratio", "Source Frame Rate", "Target Frame Rate", "Number of Frames", "Number of Keys")}
            samples = evaluated_poses(clip, mesh)
            seconds = float(clip.get_play_length())
            frames = int(u.AnimationLibrary.get_num_frames(clip))
            row = {"name": clip.get_name(), "path": clip.get_path_name(), "seconds": seconds,
                   "frames": frames, "tags": tags, "pose_samples": samples,
                   "skeleton": clip.get_editor_property("skeleton").get_path_name(),
                   "root_motion": clip.get_editor_property("enable_root_motion"),
                   "compressed_size_reported_positive": float(tags["Compressed Size (KB)"] or 0) > 0}
            row["checks"] = {"candidate_skeleton": row["skeleton"] == skeleton.get_path_name(),
                "name": row["name"] == motion["name"], "no_root_motion": not row["root_motion"],
                "source_timing": abs(seconds - motion["seconds"]) <= 1 / 30 + 0.002,
                "source_frames": abs(frames - motion["frames"]) <= 1,
                "raw_samples_valid": all(x["bone_count"] >= 203 and x["raw_all_finite_nonzero_scale"] for x in samples),
                "requested_compressed_samples_valid": all(x["compressed_requested_all_finite_nonzero_scale"] for x in samples)}
            clips.append(row)
        report["clips"] = clips
        report["compression_scope"] = {
            "requested_path": "AnimDataEvalType.COMPRESSED, retargeting disabled, same time samples as RAW",
            "engine_evidence": "AnimPose.cpp657-660 disables raw/source flags; AnimSequence.cpp1765 can still fall back to raw if platform compressed data is invalid.",
            "strict_platform_codec_path_proven": False,
            "reason": "HasCompressedDataForPlatform/IsCompressedDataValid are not exposed as reflected Python UFUNCTIONs in inspected headers. Size tags plus requested-path evaluations are evidence, not a cooked-platform proof."}
        if any(not all(x["checks"].values()) for x in clips):
            raise RuntimeError("Fresh animation checks failed")
        assert_sources_unchanged(imported["source"])
        report["source_unchanged"] = True
        report["status"] = "fresh_readback_passed_requires_visual_review"
    except Exception:
        report["error"] = traceback.format_exc()
    finally:
        if before_assets is not None:
            after = disk_inventory(folder)
            report["candidate_files_after"] = after
            report["candidate_files_unchanged"] = after == before_assets
            if after != before_assets:
                report["status"] = "failed"
                report["preservation_error"] = "Candidate files changed during read-only verification"
        if before_maps is not None:
            report["protected_maps_unchanged"] = protected_maps() == before_maps
            if not report["protected_maps_unchanged"]:
                report["status"] = "failed"
                report["preservation_error"] = "Protected map file changed during verification"
    report["finished_utc"] = utc_now()
    path = write_report(report, "maou_verify_report.json")
    print("CINESET_MAOU_VERIFY " + json.dumps({"report": str(path), "status": report["status"],
          "clip_count": len(report.get("clips", [])), "packages_written": 0}))
    if report["status"] == "failed":
        raise RuntimeError("Maou fresh readback failed; inspect report")


if __name__ == "__main__":
    main()
