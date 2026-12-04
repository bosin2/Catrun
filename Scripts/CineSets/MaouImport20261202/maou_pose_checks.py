"""Readback only: exact no-op source exception and reference/animated poses."""
import math


def verified_zero_position_shapes(audit):
    if audit.get("epsilon_used") is not False or audit.get("source_unchanged") is not True:
        raise ValueError("Exact source audit with unchanged hashes required")
    blend = {x["name"]: x for x in audit["blend_morphs"]}
    fbx = {x["name"]: x for x in audit["fbx_morphs"]}
    expected = {"Fcl_EYE_Natural"}
    if len(blend) != 57 or set(blend) != set(fbx):
        raise ValueError("Source morph inventory changed")
    if set(audit["blend_exact_zero_shapes"]) != expected or set(audit["fbx_exact_zero_position_shapes"]) != expected:
        raise ValueError("Only the measured Fcl_EYE_Natural exception is allowed")
    for name, item in blend.items():
        positions = fbx[name]["Vertices"]
        if name in expected:
            if not (item["relative_key"] == "Basis" and item["vertices"] == 4231
                    and item["nonzero_coordinates"] == item["nonzero_vertices"] == 0
                    and item["max_abs_coordinate_delta_m"] == 0.0 and item["exactly_zero"] is True
                    and positions["nonzero_scalars"] == 0 and positions["max_abs"] == 0.0
                    and positions["exactly_zero"] is True):
                raise ValueError("No-op key is not exactly position-identical in blend and FBX")
        elif item["nonzero_coordinates"] <= 0 or positions["nonzero_scalars"] <= 0:
            raise ValueError("An unreviewed empty shape appeared: " + name)
    # FBX normals are deliberately NOT asserted zero: the actual payload has one
    # 1.1e-06 normal component. UE IMPORT_NORMALS does not import FBX morph normals
    # (LODUtilities.cpp:3132-3136). This is a zero POSITION exception, not an
    # epsilon applied to that nonzero normal payload.
    return expected


def transform_record(transform):
    t = transform.translation
    r = transform.rotation
    s = transform.scale3d
    row = {"translation": [float(t.x), float(t.y), float(t.z)],
           "rotation_xyzw": [float(r.x), float(r.y), float(r.z), float(r.w)],
           "scale": [float(s.x), float(s.y), float(s.z)]}
    values = row["translation"] + row["rotation_xyzw"] + row["scale"]
    row["finite_nonzero_scale"] = all(math.isfinite(v) for v in values) and all(v != 0.0 for v in row["scale"])
    return row


def reference_pose_checks(u, component, source_bones, skeleton):
    source = {b["name"]: b for b in source_bones}
    # Local FBX children retain metre-scale offsets under Root's imported 100x
    # scale. Compare COMPONENT-space distances after native parent rotation/scale
    # composition; do not change mesh or bone scale to satisfy this check.
    reference_pose = u.AnimPoseExtensions.get_reference_pose(skeleton)
    if not u.AnimPoseExtensions.is_valid(reference_pose):
        raise RuntimeError("Invalid reference pose readback")
    world = {name: transform_record(u.AnimPoseExtensions.get_ref_bone_pose(
        reference_pose, u.Name(name), u.AnimPoseSpaces.WORLD)) for name in source}
    rows = []
    for index in range(component.get_num_bones()):
        name = str(component.get_bone_name(index))
        if name not in source:
            continue
        bone = source[name]
        parent = str(component.get_parent_bone(u.Name(name)))
        parent = None if parent == "None" else parent
        row = {"name": name, "parent": parent, "source_parent": bone["parent"],
               "local_reference_transform": transform_record(component.get_ref_pose_transform(index)),
               "component_reference_transform": world[name]}
        row["parent_matches"] = parent == bone["parent"]
        if bone["parent"]:
            expected_cm = math.dist(bone["head"], source[bone["parent"]]["head"]) * 100.0
            actual_cm = math.dist(world[name]["translation"], world[bone["parent"]]["translation"])
            row.update({"source_joint_distance_cm": expected_cm, "ue_joint_distance_cm": actual_cm,
                        "joint_distance_error_cm": abs(expected_cm - actual_cm)})
        rows.append(row)
    distances = [x["joint_distance_error_cm"] for x in rows if "joint_distance_error_cm" in x]
    return {"bones": rows, "source_bone_count": len(source), "readback_bone_count": len(rows),
        "joint_distance_count": len(distances), "max_joint_distance_error_cm": max(distances, default=0),
        "joint_distance_tolerance_cm": 0.01,
        "checks": {"all_source_bones_read": len(rows) == len(source),
                   "parents_match": all(x["parent_matches"] for x in rows),
                   "reference_transforms_finite": all(x["local_reference_transform"]["finite_nonzero_scale"]
                        and x["component_reference_transform"]["finite_nonzero_scale"] for x in rows),
                   "joint_distances_preserved": bool(distances) and max(distances) <= 0.01},
        "scope": "Parent hierarchy and COMPONENT-space parent-to-joint distances, including inherited rotation/scale, are axis-invariant. Root 100x import scale is preserved. This is not a deformation/render pass."}


def sample_animation_poses(u, clip, mesh):
    options = u.AnimPoseEvaluationOptions()
    options.set_editor_property("evaluation_type", u.AnimDataEvalType.RAW)
    options.set_editor_property("should_retarget", False)
    options.set_editor_property("extract_root_motion", False)
    options.set_editor_property("optional_skeletal_mesh", mesh)
    seconds = float(clip.get_play_length())
    samples = []
    important = {"Root", "J_Bip_C_Hips", "J_Bip_C_Head", "J_Bip_L_Hand", "J_Bip_R_Hand",
                 "J_Bip_L_Foot", "J_Bip_R_Foot"}
    for time in (0.0, seconds * 0.5, seconds):
        pose = u.AnimPoseExtensions.get_anim_pose_at_time(clip, time, options)
        if not u.AnimPoseExtensions.is_valid(pose):
            raise RuntimeError("Invalid evaluated animation pose: " + clip.get_name())
        bones = [str(x) for x in u.AnimPoseExtensions.get_bone_names(pose)]
        all_finite = True
        selected = {}
        for name in bones:
            transform = u.AnimPoseExtensions.get_bone_pose(pose, u.Name(name), u.AnimPoseSpaces.LOCAL)
            row = transform_record(transform)
            all_finite = all_finite and row["finite_nonzero_scale"]
            if name in important or name.startswith("J_Sec_"):
                selected[name] = row
        samples.append({"seconds": time, "bone_count": len(bones),
                        "all_transforms_finite_nonzero_scale": all_finite, "selected_bones": selected})
    return {"samples": samples, "checks": {
        "valid_three_samples": len(samples) == 3,
        "all_bones_present": all(x["bone_count"] >= 203 for x in samples),
        "finite_animation_transforms": all(x["all_transforms_finite_nonzero_scale"] for x in samples)},
        "scope": "Raw poses at start/mid/end with retargeting disabled; skin deformation, compressed runtime and visual comparison still require separate checks."}
