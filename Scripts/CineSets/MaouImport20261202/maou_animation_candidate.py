"""Root-only isolated17clip repair; original model/skeleton/assets remain read-only.

MAOU_ANIMATION_MODE=import|verify. Import needs MAOU_ANIMATION_SUFFIX.
Verify needs MAOU_ANIMATION_IMPORT_REPORT. Source-specific100 is pinned below.
"""
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys
import traceback

import unreal as u

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE))
from maou_common import ROOT,ARTIFACTS,assert_sources_unchanged,utc_now,write_report
from maou_import import fbx_options,import_task
from maou_verify import disk_inventory,protected_maps,sha_file
from maou_animation_units_checks import check_clip

BASE_PATH=ARTIFACTS/"maou_verify01/maou_verify_report.json"
BASE_HASH="DE8C6E68A49DB7D5B41AE8E05898400E39DD604E7A3C4E4A024C64C461512CC8"
SOURCE_PATH=ARTIFACTS/"animation_units02/source_animation_units.json"
SOURCE_HASH="F3242546CBC69B3034BC01D5BEF72D68BAB638A79E03469891A9D846B5094C62"


def require_baseline():
    if sha_file(BASE_PATH)!=BASE_HASH or sha_file(SOURCE_PATH)!=SOURCE_HASH:
        raise RuntimeError("Reviewed baseline/source unit evidence changed")
    base=json.loads(BASE_PATH.read_text(encoding="utf8"))
    units=json.loads(SOURCE_PATH.read_text(encoding="utf8"))
    if base["destination"]!="/Game/Characters/Maou/CodexCandidate_20261202_structural03":
        raise RuntimeError("Only explicit structural03 baseline is allowed")
    if len(base["candidate_files_after"])!=19:
        raise RuntimeError("Expected19 original candidate packages")
    for path,expected in base["candidate_files_after"].items():
        if sha_file(path)!=expected:raise RuntimeError("Original candidate file changed: "+path)
    assert_sources_unchanged(units["source_snapshot"])
    if units["source_clip_count"]!=17 or units["proposed_animation_import_uniform_scale"]!=100.0:
        raise RuntimeError("Unexpected source-specific correction")
    for item in units["animations"]:
        if not (item["unit_scale_factor"]==1.0 and item["armature_properties"]["Lcl Scaling"]==[100.0]*3
                and item["root_and_armature_scale_curves_constant"] and item["root_and_armature_translation_rotation_constant"]
                and item["bone_count"]==203 and not item["nonzero_pivot_or_prepost_rotation"]):
            raise RuntimeError("Source hierarchy/unit/scale guard failed")
    return base,units


def main():
    report={"schema":1,"kind":"maou_source_specific_animation_scale_candidate","started_utc":utc_now(),
        "status":"failed","saved_assets":[],"appearance_verified":False,"existing_maps_modified":False,
        "mesh_imported":False,"materials_modified":False,"actor_or_component_scale_compensation":False}
    baseline=None
    try:
        if Path(u.Paths.project_dir()).resolve()!=ROOT.resolve() or not os.environ.get("CINESET_RUN"):
            raise RuntimeError("Main project shared runner required")
        if not (ROOT/"Saved/ClaudeParallel/editor.lock/owner.txt").is_file():raise RuntimeError("Shared lock required")
        baseline,units=require_baseline()
        before_maps=protected_maps()
        mode=os.environ["MAOU_ANIMATION_MODE"]
        if mode not in ("import","verify"):raise ValueError("Explicit import or verify mode required")
        report.update({"mode":mode,"source":units["source_snapshot"],"source_unit_audit":str(SOURCE_PATH),
            "source_unit_audit_sha256":SOURCE_HASH,"baseline_verify_report":str(BASE_PATH),"baseline_verify_sha256":BASE_HASH,
            "dependency_files_before":baseline["candidate_files_after"],"protected_maps_before":before_maps,
            "mesh":baseline["mesh"],"animation_import_uniform_scale":100.0})
        if mode=="import":
            suffix=os.environ["MAOU_ANIMATION_SUFFIX"]
            if not re.fullmatch(r"[A-Za-z0-9_]{1,64}",suffix):raise ValueError("Unsafe suffix")
            destination="/Game/Characters/Maou/CodexCandidate_20261202_"+suffix
            folder=ROOT/"Content"/destination.removeprefix("/Game/")
            if folder.exists() or u.EditorAssetLibrary.does_directory_exist(destination):raise RuntimeError("Never overwrite candidate")
        else:
            import_path=Path(os.environ["MAOU_ANIMATION_IMPORT_REPORT"]).resolve(strict=True)
            import_path.relative_to(ARTIFACTS.resolve())
            imported=json.loads(import_path.read_text(encoding="utf8"))
            if imported["status"]!="animation_candidate_saved_requires_fresh_readback" or len(imported["saved_assets"])!=17:
                raise RuntimeError("Expected successful17clip import")
            destination=imported["destination"]
            folder=ROOT/"Content"/destination.removeprefix("/Game/")
            if not re.fullmatch(r"/Game/Characters/Maou/CodexCandidate_20261202_[A-Za-z0-9_]+",destination):raise ValueError("Unexpected folder")
            if disk_inventory(folder)!=imported["candidate_files_after"]:raise RuntimeError("Candidate changed after import")
            report["import_report"]=str(import_path)
            report["candidate_files_before"]=disk_inventory(folder)
        report["destination"]=destination
        mesh=u.load_asset(baseline["mesh"]["path"])
        skeleton=mesh.get_editor_property("skeleton")
        if skeleton.get_path_name()!=baseline["mesh"]["skeleton"]:raise RuntimeError("Unexpected dependency skeleton")
        motions=units["source_snapshot"]["animation_manifest"]["motions"]
        evidence={x["name"]:x for x in units["animations"]}
        clips=[]
        objects=[]
        for motion in motions:
            if mode=="import":
                options=fbx_options(True)
                options.set_editor_property("skeleton",skeleton)
                options.get_editor_property("anim_sequence_import_data").set_editor_property("import_uniform_scale",100.0)
                task=import_task(motion["fbx"],destination+"/Animations",motion["name"],options)
                u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
                found=[x for x in task.get_objects() if isinstance(x,u.AnimSequence)]
                if len(found)!=1:raise RuntimeError("Expected one source clip")
                clip=found[0]
                # The first Idle must pass every scale guard before importing16 more.
            else:clip=u.load_asset(destination+"/Animations/"+motion["name"])
            if not isinstance(clip,u.AnimSequence):raise RuntimeError("Animation load/import failed")
            if not clip.get_path_name().startswith(destination+"/Animations/"):raise RuntimeError("Clip outside new folder")
            unit_qa=check_clip(u,clip,mesh,skeleton,evidence[motion["name"]])
            row={"name":clip.get_name(),"path":clip.get_path_name(),"seconds":float(clip.get_play_length()),
                "frames":int(u.AnimationLibrary.get_num_frames(clip)),"unit_qa":unit_qa,
                "checks":{"source_name":clip.get_name()==motion["name"],
                    "existing_skeleton_identity":clip.get_editor_property("skeleton")==skeleton,
                    "root_motion_disabled":not clip.get_editor_property("enable_root_motion"),
                    "source_time":abs(float(clip.get_play_length())-motion["frames"]/30.0)<0.002,
                    "source_frames":abs(int(u.AnimationLibrary.get_num_frames(clip))-motion["frames"])<=1,
                    "all_source_unit_checks":all(unit_qa["checks"].values())}}
            clips.append(row)
            report["clips"]=clips
            if not all(row["checks"].values()):raise RuntimeError("Source unit guard failed before any save: "+motion["name"])
            objects.append(clip)
        registry=u.AssetRegistryHelpers.get_asset_registry()
        if mode=="verify":
            registry.search_all_assets(True)
            registry.wait_for_completion()
        data=list(registry.get_assets_by_path(u.Name(destination),True,mode=="verify") or [])
        counts=Counter(str(x.asset_class_path.asset_name) for x in data)
        if counts!=Counter({"AnimSequence":17}):raise RuntimeError("Only17 new clips allowed")
        report["asset_class_counts"]=dict(counts)
        require_baseline()
        if protected_maps()!=before_maps:raise RuntimeError("Protected map changed")
        if mode=="import":
            for clip in objects:
                if not u.EditorAssetLibrary.save_loaded_asset(clip,False):raise RuntimeError("Could not save new clip")
                report["saved_assets"].append(clip.get_path_name())
            report["status"]="animation_candidate_saved_requires_fresh_readback"
        else:report["status"]="fresh_readback_passed_requires_visual_review"
        report["candidate_files_after"]=disk_inventory(folder)
        if mode=="verify" and report["candidate_files_after"]!=report["candidate_files_before"]:raise RuntimeError("Read-only verification changed clip files")
        report["source_unchanged"]=True
        report["dependency_files_unchanged"]=True
        report["protected_maps_unchanged"]=True
        report["strict_platform_codec_path_proven"]=False
    except Exception:
        report["status"]="failed"
        report["error"]=traceback.format_exc()
    finally:
        if baseline:
            report["dependency_files_unchanged"]=all(sha_file(p)==h for p,h in baseline["candidate_files_after"].items())
            if not report["dependency_files_unchanged"]:report["status"]="failed"
    report["finished_utc"]=utc_now()
    path=write_report(report,"maou_animation_candidate_report.json")
    print("CINESET_MAOU_ANIMATION_CANDIDATE "+json.dumps({"report":str(path),"status":report["status"],"saved":len(report["saved_assets"])}))
    if report["status"]=="failed":raise RuntimeError("Animation candidate failed; inspect report")


if __name__=="__main__":main()
