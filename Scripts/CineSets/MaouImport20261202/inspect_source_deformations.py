"""Exact source morph and FBX bind-matrix audit; no source/export mutations."""
from array import array
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from io_scene_fbx import parse_fbx

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import SOURCE, FBX, source_snapshot, assert_sources_unchanged, write_report, utc_now


def field(element, name):
    return next((x for x in element.elems if x.id == name), None)


def identifier(element):
    value = element.props[1]
    return (value.decode("utf8", "replace") if isinstance(value, bytes) else str(value)).split("\x00", 1)[0]


def coordinates(key):
    data = array("f", [0.0]) * (len(key.data) * 3)
    key.data.foreach_get("co", data)
    return np.asarray(data, dtype=np.float64).reshape((-1, 3))


def main():
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise RuntimeError("Require isolated background process with autoexec disabled")
    if Path(bpy.data.filepath).resolve() != (SOURCE / "Blender/Maou_33_Final.blend").resolve():
        raise RuntimeError("Unexpected source blend")
    snapshot = source_snapshot()
    report = {"kind": "maou_exact_deformation_source_audit", "started_utc": utc_now(),
              "source_snapshot": snapshot, "blender": bpy.app.version_string,
              "epsilon_used": False, "blend_morphs": [], "fbx_morphs": [], "bind_poses": [],
              "source_modified": False, "fbx_reexported": False}
    face = bpy.data.objects["Face"]
    for key in face.data.shape_keys.key_blocks:
        if key.name == "Basis":
            continue
        delta = coordinates(key) - coordinates(key.relative_key)
        report["blend_morphs"].append({"name": key.name, "relative_key": key.relative_key.name,
            "vertices": int(delta.shape[0]), "nonzero_coordinates": int(np.count_nonzero(delta)),
            "nonzero_vertices": int(np.count_nonzero(np.any(delta != 0.0, axis=1))),
            "max_abs_coordinate_delta_m": float(np.max(np.abs(delta))),
            "exactly_zero": bool(np.all(delta == 0.0))})
    tree, version = parse_fbx.parse(str(FBX))
    report["fbx_version"] = version
    objects = field(tree, b"Objects").elems
    object_by_id = {x.props[0]: x for x in objects}
    for element in objects:
        if element.id == b"Geometry" and element.props[2] == b"Shape":
            row = {"name": identifier(element)}
            for prop in (b"Vertices", b"Normals", b"Indexes"):
                child = field(element, prop)
                values = np.asarray(child.props[0]) if child else np.array([])
                row[prop.decode()] = {"scalar_count": int(values.size),
                    "nonzero_scalars": int(np.count_nonzero(values)),
                    "max_abs": float(np.max(np.abs(values))) if values.size else 0.0,
                    "exactly_zero": bool(np.all(values == 0.0))}
            report["fbx_morphs"].append(row)
    # FBX records one bind pose per mesh; inspect exact repeated bone matrices.
    # Non-zero discrepancies are reported, never hidden behind an epsilon.
    matrix_by_node = {}
    for pose in objects:
        if pose.id != b"Pose":
            continue
        row = {"name": identifier(pose), "node_count": 0, "nodes": []}
        for node in pose.elems:
            if node.id != b"PoseNode":
                continue
            node_id = field(node, b"Node").props[0]
            matrix = np.asarray(field(node, b"Matrix").props[0], dtype=np.float64)
            target = object_by_id.get(node_id)
            name = identifier(target) if target else str(node_id)
            row["nodes"].append(name)
            row["node_count"] += 1
            matrix_by_node.setdefault(node_id, []).append((row["name"], matrix))
        report["bind_poses"].append(row)
    matrix_checks = []
    for node_id, samples in matrix_by_node.items():
        target = object_by_id.get(node_id)
        first = samples[0][1]
        max_delta = max(float(np.max(np.abs(value - first))) for _, value in samples)
        matrix_checks.append({"node": identifier(target) if target else str(node_id),
            "subtype": target.props[2].decode() if target and isinstance(target.props[2], bytes) else None,
            "pose_occurrences": len(samples), "max_abs_repeated_pose_matrix_delta": max_delta,
            "all_matrix_values_finite": all(bool(np.all(np.isfinite(value))) for _, value in samples)})
    report["repeated_bind_matrices"] = matrix_checks
    report["blend_exact_zero_shapes"] = [x["name"] for x in report["blend_morphs"] if x["exactly_zero"]]
    report["fbx_exact_zero_position_shapes"] = [x["name"] for x in report["fbx_morphs"] if x["Vertices"]["exactly_zero"]]
    assert_sources_unchanged(snapshot)
    report["source_unchanged"] = True
    report["finished_utc"] = utc_now()
    path = write_report(report, "source_deformation_audit.json")
    print("CINESET_MAOU_DEFORMATION " + json.dumps({"report": str(path),
        "blend_zero_shapes": report["blend_exact_zero_shapes"],
        "fbx_zero_shapes": report["fbx_exact_zero_position_shapes"],
        "bind_poses": len(report["bind_poses"]), "source_unchanged": True}))


if __name__ == "__main__":
    main()
