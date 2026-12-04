"""Disposable -game D3D12 structural captures on /Engine/Maps/Entry only.

Requires MAOU_VERIFY_REPORT from a successful fresh readback. Spawns runtime
candidate/cameras/lights/floor; saves no UE asset or map. Uses the candidate's
initial engine materials unchanged: these images are NOT appearance approval.
Root executes via run.ps1 -Mode film -Map /Engine/Maps/Entry.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import traceback

import unreal as u

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "MaouImport20261202"))
from maou_common import ROOT, ARTIFACTS, assert_sources_unchanged, write_report, utc_now
from maou_pose_checks import transform_record
from maou_verify import disk_inventory, protected_maps, sha_file

GS = u.GameplayStatics
S = {"phase": "boot", "start": time.monotonic(), "shots": [], "created_actors": [],
     "last_game_time": None, "status": "failed", "packages_written": 0,
     "scope": "STRUCTURE ONLY: initial engine materials; source EEVEE appearance has not been converted or approved."}


def game_world():
    for instance in u.ObjectIterator(u.GameInstance):
        if not instance.get_name().startswith("Default__"):
            try:
                world = instance.get_world()
                if world:
                    return world
            except Exception:
                pass
    return None


def spawn(world, actor_class, position):
    transform = u.Transform()
    transform.set_editor_property("translation", position)
    transform.set_editor_property("scale3d", u.Vector(1, 1, 1))
    # GameplayStatics.h:67/71 mark both UFUNCTIONs BlueprintInternalUseOnly;
    # UE5.8 omits normal Python glue. The documented UObject.call_method API
    # builds reflection glue (PyWrapperObject.cpp:1051-1112). This same pattern
    # is used by Stage3/GothicRevision/dock_regression.py:168-189.
    spawning = u.load_object(None, "/Script/Engine.Default__GameplayStatics")
    if not spawning:
        raise RuntimeError("GameplayStatics reflection object unavailable")
    scale_method = u.SpawnActorScaleMethod.MULTIPLY_WITH_ROOT
    actor = spawning.call_method("BeginDeferredActorSpawnFromClass", args=(
        world, actor_class.static_class(), transform,
        u.SpawnActorCollisionHandlingMethod.ALWAYS_SPAWN, None, scale_method))
    if not actor:
        raise RuntimeError("Runtime actor spawn failed")
    finished = spawning.call_method("FinishSpawningActor", args=(actor, transform, scale_method))
    if finished != actor or actor.get_world() != world:
        raise RuntimeError("Deferred spawn returned wrong actor or world")
    actor.set_actor_enable_collision(False)
    S["created_actors"].append(actor)
    return actor


def setup(world, controller):
    command_line = u.SystemLibrary.get_command_line().lower()
    if "-d3d12" not in command_line or "-nullrhi" in command_line:
        raise RuntimeError("D3D12 film mode is required")
    if world.get_name() != "Entry" or not world.get_path_name().startswith("/Engine/Maps/Entry."):
        raise RuntimeError("Use /Engine/Maps/Entry; existing Catrun maps must not be used")
    if Path(u.Paths.project_dir()).resolve() != ROOT.resolve():
        raise RuntimeError("Wrong project")
    if not (ROOT / "Saved/ClaudeParallel/editor.lock/owner.txt").is_file():
        raise RuntimeError("Shared editor lock required")
    verify_path = Path(os.environ["MAOU_VERIFY_REPORT"]).resolve(strict=True)
    verify_path.relative_to(ARTIFACTS.resolve())
    verified = json.loads(verify_path.read_text(encoding="utf8"))
    if verified["status"] != "fresh_readback_passed_requires_visual_review":
        raise RuntimeError("Successful fresh readback report required")
    imported = json.loads(Path(verified["import_report"]).read_text(encoding="utf8"))
    assert_sources_unchanged(imported["source"])
    destination = verified["destination"]
    if not re.fullmatch(r"/Game/Characters/Maou/CodexCandidate_20261202_[A-Za-z0-9_]+", destination):
        raise ValueError("Candidate path outside isolated scope")
    folder = ROOT / "Content" / destination.removeprefix("/Game/")
    if disk_inventory(folder) != verified["candidate_files_after"]:
        raise RuntimeError("Candidate changed after fresh readback")
    dependencies=verified.get("dependency_files_before", {})
    if any(sha_file(p)!=h for p,h in dependencies.items()):
        raise RuntimeError("Original mesh/skeleton dependency changed")
    S.update({"destination": destination, "folder": folder, "verified": verified,
              "source": imported["source"], "before_assets": disk_inventory(folder),
              "before_maps": protected_maps(), "verify_report": str(verify_path),
              "dependency_files": dependencies,
              "world": world.get_path_name(), "d3d12_requested": True, "process_id": os.getpid()})
    run_label = Path(os.environ["CINESET_RUN"]).name
    shots = ARTIFACTS / run_label / "shots"
    shots.mkdir(parents=True, exist_ok=False)
    S["shots_dir"] = shots
    mesh = u.load_asset(verified["mesh"]["path"])
    if not isinstance(mesh, u.SkeletalMesh):
        raise RuntimeError("Candidate mesh load failed")
    anchor = u.Vector(20000, 20000, 5000)
    actor = spawn(world, u.SkeletalMeshActor, anchor)
    actor.set_actor_hidden_in_game(False)
    component = actor.get_component_by_class(u.SkeletalMeshComponent)
    component.set_skeletal_mesh_asset(mesh)
    component.set_editor_property("visibility_based_anim_tick_option", u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
    component.set_component_tick_enabled(True)
    component.set_hidden_in_game(False, True)
    component.set_visibility(True, True)
    component.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE, True)
    S["actor"], S["component"] = actor, component
    S["initial_materials"] = [component.get_material(i).get_path_name() if component.get_material(i) else None
                              for i in range(component.get_num_materials())]
    # Engine geometry is referenced only by disposable runtime actors.
    floor = spawn(world, u.StaticMeshActor, anchor + u.Vector(0, 0, -5))
    floor.static_mesh_component.set_mobility(u.ComponentMobility.MOVABLE)
    floor.static_mesh_component.set_static_mesh(u.load_asset("/Engine/BasicShapes/Cube"))
    floor.set_actor_scale3d(u.Vector(12, 12, 0.05))
    S["floor"]=floor
    S["lights"]=[]
    # Python Rotator positional order is roll,pitch,yaw. Use explicit axes;
    # the previous positional fill pointed upward (pitch135) and left the mesh in shadow.
    # Rays travel from the three-quarter camera side toward the character, with an opposing fill.
    for rotation, intensity in ((u.Rotator(pitch=-35, yaw=135, roll=0), 4.0),
                                (u.Rotator(pitch=-25, yaw=-45, roll=0), 1.5)):
        light = spawn(world, u.DirectionalLight, anchor + u.Vector(0, 0, 500))
        light_component=light.get_component_by_class(u.DirectionalLightComponent)
        light_component.set_mobility(u.ComponentMobility.MOVABLE)
        light.set_actor_rotation(rotation, False)
        light_component.set_intensity(intensity)
        S["lights"].append(light)
    camera = spawn(world, u.CameraActor, anchor + u.Vector(450, -500, 210))
    camera_component = camera.get_component_by_class(u.CameraComponent)
    if not camera_component:
        raise RuntimeError("Runtime camera component missing")
    camera_component.set_field_of_view(40.0)
    post = camera_component.get_editor_property("post_process_settings")
    for key, value in {"override_auto_exposure_method": True,
        "auto_exposure_method": u.AutoExposureMethod.AEM_MANUAL,
        "override_auto_exposure_apply_physical_camera_exposure": True,
        "auto_exposure_apply_physical_camera_exposure": False,
        "override_auto_exposure_bias": True, "auto_exposure_bias": 0.0,
        "override_bloom_intensity": True, "bloom_intensity": 0.0,
        "override_vignette_intensity": True, "vignette_intensity": 0.0}.items():
        post.set_editor_property(key, value)
    camera_component.set_editor_property("post_process_settings", post)
    camera_component.set_editor_property("post_process_blend_weight", 1.0)
    S["camera"], S["anchor"] = camera, anchor
    S["controller"]=controller
    S["camera_component"]=camera_component
    manager=controller.get_editor_property("player_camera_manager")
    if manager:
        manager.stop_camera_fade()
    S["fade_fixture_action"]="stop_camera_fade on disposable Entry controller; FadeAmount itself is not reflected (PlayerCameraManager.h233)"
    queue = []
    for name, fraction in (("A_Maou_Idle", 0.5), ("A_Maou_KneelReach", 0.72),
                           ("A_Maou_Run", 0.33), ("A_Maou_HugNuzzle", 0.5)):
        clip = u.load_asset(destination + "/Animations/" + name)
        if not isinstance(clip, u.AnimSequence):
            raise RuntimeError("Representative clip unavailable: " + name)
        for view, offset in (("three_quarter", u.Vector(450, -500, 210)), ("side", u.Vector(650, 0, 170))):
            queue.append({"name": name, "clip": clip, "seconds": float(clip.get_play_length()) * fraction,
                          "view": view, "camera_offset": offset})
    S.update({"queue": queue, "job_index": 0, "frame": 0, "phase": "shoot"})
    controller.set_view_target_with_blend(camera, 0.0)
    u.SystemLibrary.execute_console_command(world, "r.ScreenPercentage 100", controller)
    u.AutomationLibrary.finish_loading_before_screenshot()
    S["assets_finished_before_capture"] = True
    print("CINESET_MAOU_FILM_QUEUE " + json.dumps({"shots": len(queue), "world": S["world"], "scope": "structure_only"}))


def runtime_readback():
    component = S["component"]
    actor = S["actor"]
    root = component.get_bone_name(0)
    origin, extent, radius = u.SystemLibrary.get_component_bounds(component)
    selected = {}
    for name in (str(root), "J_Bip_C_Hips", "J_Bip_C_Head", "J_Bip_L_Hand", "J_Bip_R_Hand", "J_Bip_L_Foot", "J_Bip_R_Foot"):
        selected[name] = transform_record(component.get_bone_transform(u.Name(name), u.RelativeTransformSpace.RTS_COMPONENT))
    record = {"actor_transform": transform_record(actor.get_actor_transform()),
            "mesh": component.get_skeletal_mesh_asset().get_path_name(),
            "animation_position": float(component.get_position()), "bone_count": component.get_num_bones(),
            "root_and_limbs_component_space": selected,
            "bounds_origin": list(origin.to_tuple()), "bounds_extent": list(extent.to_tuple()), "bounds_radius": radius,
            "recently_rendered": component.was_recently_rendered(0.5)}
    reference_root=next(x["component_reference_transform"] for x in S["verified"]["mesh"]["reference_pose"]["bones"] if x["name"]==str(root))
    record["root_scale_max_error"]=max(abs(a-b) for a,b in zip(selected[str(root)]["scale"],reference_root["scale"]))
    record["root_translation_error_cm"]=math.dist(selected[str(root)]["translation"],reference_root["translation"])
    record["checks"] = {
        "candidate_mesh": record["mesh"] == S["verified"]["mesh"]["path"],
        "bone_count": record["bone_count"] == 203,
        "actor_unit_scale": all(abs(x - 1.0) <= 1e-6 for x in record["actor_transform"]["scale"]),
        "actor_identity_rotation": all(abs(x) <= 1e-6 for x in record["actor_transform"]["rotation_xyzw"][:3]),
        "selected_bones_finite": all(x["finite_nonzero_scale"] for x in selected.values()),
        "nonzero_finite_bounds": math.isfinite(radius) and radius > 0,
        "root_scale_matches_reference": record["root_scale_max_error"]<=0.001,
        "root_translation_matches_reference": record["root_translation_error_cm"]<=0.001,
    }
    if not all(record["checks"].values()):
        raise RuntimeError("Runtime structural guard failed: " + json.dumps(record))
    return record


def fixture_readback():
    lighting=[]
    for actor in S["lights"]:
        component=actor.get_component_by_class(u.DirectionalLightComponent)
        rotation=actor.get_actor_rotation()
        lighting.append({"transform":transform_record(actor.get_actor_transform()),
            "rotation_pitch_yaw_roll":[rotation.pitch,rotation.yaw,rotation.roll],
            "mobility":str(component.get_editor_property("mobility")),
            "intensity":float(component.get_editor_property("intensity"))})
    manager=S["controller"].get_editor_property("player_camera_manager")
    camera={"requested_actor":S["camera"].get_path_name(),
        "requested_transform":transform_record(S["camera"].get_actor_transform()),
        "postprocess_blend_weight":float(S["camera_component"].get_editor_property("post_process_blend_weight")),
        "fade_action":S["fade_fixture_action"]}
    if manager:
        rotation=manager.get_camera_rotation()
        camera.update({"manager_location":list(manager.get_camera_location().to_tuple()),
            "manager_rotation_pitch_yaw_roll":[rotation.pitch,rotation.yaw,rotation.roll],"manager_fov":manager.get_fov_angle()})
    return {"lights":lighting,"floor_mobility":str(S["floor"].static_mesh_component.get_editor_property("mobility")),"view":camera}


def finish(error=None):
    if S.get("phase") == "shutdown":
        return
    report = {"schema": 1, "kind": "maou_structural_runtime_captures", "status": "failed" if error else "captured_requires_visual_review",
              "scope": S["scope"], "packages_written": 0, "existing_maps_saved": False,
              "world": S.get("world"), "process_id": os.getpid(), "d3d12_requested": S.get("d3d12_requested", False),
              "assets_finished_before_capture": S.get("assets_finished_before_capture", False),
              "verify_report": S.get("verify_report"), "destination": S.get("destination"),
              "initial_materials": S.get("initial_materials"), "shots": S["shots"],
              "error": error, "finished_utc": utc_now(), "appearance_verified": False,
              "compressed_runtime_path_proven": False}
    if "before_assets" in S:
        try:
            report["candidate_files_unchanged"] = disk_inventory(S["folder"]) == S["before_assets"]
            report["protected_maps_unchanged"] = protected_maps() == S["before_maps"]
            assert_sources_unchanged(S["source"])
            report["sources_unchanged"] = True
            report["dependency_files_unchanged"]=all(sha_file(p)==h for p,h in S["dependency_files"].items())
            if not report["dependency_files_unchanged"]:
                raise RuntimeError("Original mesh/skeleton dependency changed")
            if "initial_materials" in S:
                component = S["component"]
                report["final_materials"] = [component.get_material(i).get_path_name() if component.get_material(i) else None
                    for i in range(component.get_num_materials())]
                report["initial_materials_unchanged"] = report["final_materials"] == S["initial_materials"]
            if not report["candidate_files_unchanged"] or not report["protected_maps_unchanged"] or report.get("initial_materials_unchanged") is False:
                raise RuntimeError("Candidate files, protected maps or runtime material assignments changed")
        except Exception:
            report["status"] = "failed"
            report["preservation_error"] = traceback.format_exc()
    path = write_report(report, "maou_film_report.json")
    print("CINESET_MAOU_FILM " + json.dumps({"report": str(path), "status": report["status"], "shots": len(S["shots"])}))
    S.update({"phase": "shutdown", "shutdown_time": time.monotonic()})


def tick(delta):
    try:
        world = game_world()
        if S["phase"] == "shutdown":
            if time.monotonic() - S["shutdown_time"] > 2:
                u.unregister_slate_post_tick_callback(S["callback"])
                if world:
                    u.SystemLibrary.quit_game(world, None, u.QuitPreference.QUIT, False)
            return
        if time.monotonic() - S["start"] > 300:
            raise RuntimeError("Maou film timeout")
        if not world:
            return
        controller = GS.get_player_controller(world, 0)
        if not controller:
            return
        game_time = GS.get_time_seconds(world)
        if game_time == S["last_game_time"]:
            return
        S["last_game_time"] = game_time
        if S["phase"] == "boot":
            if game_time >= 2:
                setup(world, controller)
            return
        job = S["queue"][S["job_index"]]
        if S["frame"] == 0:
            component = S["component"]
            component.play_animation(job["clip"], False)
            component.set_play_rate(0.0)
            component.set_position(job["seconds"], False)
            position = S["anchor"] + job["camera_offset"]
            S["camera"].set_actor_location(position, False, False)
            S["camera"].set_actor_rotation(u.MathLibrary.find_look_at_rotation(position, S["anchor"] + u.Vector(0, 0, 90)), False)
            controller.set_view_target_with_blend(S["camera"], 0.0)
        S["frame"] += 1
        if S["frame"] == 40:
            filename = "structural_only_" + job["name"] + "_" + job["view"] + ".png"
            path = S["shots_dir"] / filename
            if path.exists():
                raise RuntimeError("Capture destination already exists")
            S["pending"] = {"path": str(path), "clip": job["name"], "requested_seconds": job["seconds"],
                            "view": job["view"], "runtime": runtime_readback(),
                            "fixture":fixture_readback(),
                            "camera_transform": transform_record(S["camera"].get_actor_transform()), "horizontal_fov": 40.0}
            escaped = str(path).replace("\\", "/")
            u.SystemLibrary.execute_console_command(world, 'HighResShot 1 filename="' + escaped + '"', controller)
        if S["frame"] >= 48:
            path = Path(S["pending"]["path"])
            if not path.is_file() or path.stat().st_size == 0:
                if S["frame"] < 80:
                    return
                raise RuntimeError("Screenshot file was not produced")
            raw = path.read_bytes()
            if not raw.startswith(b"\x89PNG\r\n\x1a\n") or not raw.endswith(b"IEND\xaeB`\x82"):
                if S["frame"] < 80:
                    return
                raise RuntimeError("Screenshot PNG incomplete")
            S["pending"].update({"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest().upper()})
            S["shots"].append(S["pending"])
            S["job_index"] += 1
            S["frame"] = 0
            if S["job_index"] == len(S["queue"]):
                finish()
    except Exception:
        error = traceback.format_exc()
        try:
            finish(error)
        except Exception:
            print("CINESET_MAOU_FILM_REPORT_ERROR " + traceback.format_exc())
            S.update({"phase": "shutdown", "shutdown_time": time.monotonic()})


S["callback"] = u.register_slate_post_tick_callback(tick)
