"""Read-only, source-specific centimeter-scale animation acceptance checks."""
import math
from maou_pose_checks import transform_record


def check_clip(u, clip, mesh, skeleton, evidence):
    reference=u.AnimPoseExtensions.get_reference_pose(skeleton)
    reference_root=transform_record(u.AnimPoseExtensions.get_ref_bone_pose(reference,u.Name("Root"),u.AnimPoseSpaces.WORLD))
    expected_bones={str(x) for x in u.AnimPoseExtensions.get_bone_names(reference)}
    if len(expected_bones)!=203 or not all(abs(x-100.0)<0.001 for x in reference_root["scale"]):
        raise RuntimeError("Expected existing203bone/root100 reference skeleton")
    if not evidence["root_and_armature_translation_rotation_constant"] or evidence["nonzero_pivot_or_prepost_rotation"]:
        raise RuntimeError("Source animation root/pivot contract changed")
    samples=[]
    for source_sample in evidence["samples"]:
        for mode,enum in (("RAW",u.AnimDataEvalType.RAW),("REQUESTED_COMPRESSED",u.AnimDataEvalType.COMPRESSED)):
            options=u.AnimPoseEvaluationOptions()
            for key,value in {"evaluation_type":enum,"should_retarget":False,"extract_root_motion":False,"optional_skeletal_mesh":mesh}.items():
                options.set_editor_property(key,value)
            pose=u.AnimPoseExtensions.get_anim_pose_at_time(clip,source_sample["seconds"],options)
            if not u.AnimPoseExtensions.is_valid(pose):raise RuntimeError("Invalid evaluated pose")
            names={str(x) for x in u.AnimPoseExtensions.get_bone_names(pose)}
            if names!=expected_bones:raise RuntimeError("Animated bone inventory differs")
            transforms={name:transform_record(u.AnimPoseExtensions.get_bone_pose(pose,u.Name(name),u.AnimPoseSpaces.WORLD)) for name in names}
            root=transforms["Root"]
            qa,qb=root["rotation_xyzw"],reference_root["rotation_xyzw"]
            cosine=abs(sum(a*b for a,b in zip(qa,qb)))/math.sqrt(sum(a*a for a in qa)*sum(b*b for b in qb))
            root_rotation_error=math.degrees(2*math.acos(min(1.0,cosine)))
            distances=[]
            for name,item in source_sample["joints"].items():
                observed=math.dist(transforms[name]["translation"],transforms[item["parent"]]["translation"])
                expected=item["expected_distance_cm"]
                distances.append({"bone":name,"parent":item["parent"],"expected_cm":expected,"observed_cm":observed,"error_cm":abs(observed-expected)})
            max_error=max(x["error_cm"] for x in distances)
            row={"seconds":source_sample["seconds"],"evaluation":mode,"bone_count":len(names),
                "root":root,"reference_root":reference_root,
                "root_translation_error_cm":math.dist(root["translation"],reference_root["translation"]),
                "root_scale_max_error":max(abs(a-b) for a,b in zip(root["scale"],reference_root["scale"])),
                "root_rotation_error_degrees":root_rotation_error,"joint_count":len(distances),
                "max_joint_distance_error_cm":max_error,"joint_distances":distances,
                "selected":{name:transforms[name] for name in ("J_Bip_C_Hips","J_Bip_C_Head","J_Bip_L_Hand","J_Bip_R_Hand","J_Bip_L_Foot","J_Bip_R_Foot")}}
            row["checks"]={"all_finite":all(x["finite_nonzero_scale"] for x in transforms.values()),
                "root_translation_restored":row["root_translation_error_cm"]<=0.001,
                "root_scale_restored":row["root_scale_max_error"]<=0.001,
                "root_rotation_preserved":root_rotation_error<=0.01,
                "all202_source_joint_distances_cm":len(distances)==202 and max_error<=0.01}
            samples.append(row)
    return {"samples":samples,"checks":{"all_source_scale_checks_pass":all(all(x["checks"].values()) for x in samples)},
        "compressed_platform_codec_proven":False,"scope":"203bones, rootT/S/Q and202sourceparent-joint distances in cm at3times, RAW and requestedCOMPRESSED; platform fallback remains possible."}
