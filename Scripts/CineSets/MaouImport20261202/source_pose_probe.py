"""Root-run isolated Blender source-pose readback; never save/export source data.

Only a new Saved/.../maou_import/source_pose<digits> directory can receive outputs.
Opens the pinned final model and animation source in a disposable process,
checks their base geometry/skin/rest-rig/material identity, then renders exactly
two saved actions. It does not regenerate animation or repair the source.
"""
import argparse
from collections import Counter
import hashlib
import itertools
import json
import math
from pathlib import Path
import re
import struct
import sys
import traceback

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from maou_common import ROOT, SOURCE, ARTIFACTS, source_snapshot, file_fingerprint, utc_now

BLEND33 = SOURCE / "Blender/Maou_33_Final.blend"
BLEND40 = SOURCE / "Blender/Maou_40_Anim.blend"
BLEND40_SHA = "FF171779901A0FFDFAF3BC36159F87AE93CA52DE5509F872B1385818C7DF3C60"
PACKED = ARTIFACTS / "textures_20261202_205810_502/packed_source_manifest.json"
PACKED_SHA = "1D8556D091F2D4BC07ABFCE55963136A7BDF34494EAB87E08B0D2120070904F1"
POSES = [("A_Maou_KneelReach", 56.15999937), ("A_Maou_HugNuzzle", 45.0)]
UV_ANIMATION_TREE = "group:VRM Add-on MToon 1.0 UV Animation Revision 1"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf8")).hexdigest().upper()


def matrix(value):
    return [[float(x) for x in row] for row in value]


def finite_matrix(value):
    return all(math.isfinite(float(x)) for row in value for x in row)


def safe_report_value(value, path, invalid):
    """Keep failure evidence serializable without treating nonfinite data as valid."""
    if isinstance(value, float) and not math.isfinite(value):
        invalid.append(path)
        return {"non_finite_value": repr(value)}
    if isinstance(value, dict):
        return {k: safe_report_value(v, path + "/" + str(k), invalid) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe_report_value(v, path + "/" + str(i), invalid) for i, v in enumerate(value)]
    return value


def signature_differences(left, right, limit=1000):
    """Exact comparison evidence; retain array order and actual differing values."""
    entries, truncated = [], False
    def append(path, a, b):
        nonlocal truncated
        if len(entries) >= limit:
            truncated = True
            return
        entries.append({"json_pointer": path or "/", "model33": a, "animation40": b})
    def visit(a, b, path):
        nonlocal truncated
        if len(entries) >= limit:
            truncated = True
            return
        if type(a) is not type(b):
            append(path, a, b)
        elif isinstance(a, dict):
            for key in sorted(set(a) | set(b), key=str):
                child = path + "/" + str(key).replace("~", "~0").replace("/", "~1")
                if key not in a:
                    append(child, {"missing": True}, b[key])
                elif key not in b:
                    append(child, a[key], {"missing": True})
                else:
                    visit(a[key], b[key], child)
        elif isinstance(a, list):
            if len(a) != len(b):
                append(path + "/@length", len(a), len(b))
            for index in range(max(len(a), len(b))):
                child = path + "/" + str(index)
                if index >= len(a):
                    append(child, {"missing": True}, b[index])
                elif index >= len(b):
                    append(child, a[index], {"missing": True})
                else:
                    visit(a[index], b[index], child)
        elif a != b:
            append(path, a, b)
    visit(left, right, "")
    return {"entries": entries, "recorded_count": len(entries), "limit": limit, "truncated": truncated,
            "comparison": "Exact values and list ordering; no semantic normalization or ignored fields"}


def scene_fps_evidence(signature):
    import bpy
    scene = bpy.context.scene
    animation = []
    for key in sorted(signature["node_trees"]):
        kind, name = key.split(":", 1)
        tree = bpy.data.node_groups[name] if kind == "group" else bpy.data.materials[name].node_tree
        ad = tree.animation_data
        dimensions = {s.path_from_id("default_value"): s.name for n in tree.nodes for s in n.inputs
                      if s.name in {"Image Width", "Image Height"} and hasattr(s, "default_value")}
        writers = {}
        if key == UV_ANIMATION_TREE:
            for node_name, source_path in (("Scene.Render.Fps", "render.fps"), ("Scene.Render.FpsBase", "render.fps_base")):
                writers[tree.nodes[node_name].outputs[0].path_from_id("default_value")] = source_path
        drivers = []
        for curve in ad.drivers if ad else []:
            driver = curve.driver
            variables = [{"name": v.name, "type": v.type, "targets": [
                {"id_type": t.id_type, "id_name": t.id.name if t.id else None,
                 "context_property": t.context_property, "data_path": t.data_path} for t in v.targets]}
                         for v in driver.variables]
            classification = "unreviewed"
            if curve.array_index == 0 and driver.type == "SUM" and len(variables) == 1 and len(variables[0]["targets"]) == 1:
                variable, target = variables[0], variables[0]["targets"][0]
                if curve.data_path in writers and variable["type"] == "CONTEXT_PROP" and target["context_property"] == "ACTIVE_SCENE" and target["data_path"] == writers[curve.data_path]:
                    classification = "known_scene_to_disconnected_fps_record_writer"
                elif curve.data_path in dimensions and variable["type"] == "SINGLE_PROP" and target["id_type"] == "MATERIAL" and kind == "material" and target["id_name"] == name:
                    match = re.fullmatch(r'node_tree\.nodes\[("(?:\\.|[^"\\])*")\]\.image\.size\[([01])\]', target["data_path"])
                    if match and int(match[2]) == (0 if dimensions[curve.data_path] == "Image Width" else 1):
                        image_node = tree.nodes.get(json.loads(match[1]))
                        if image_node and image_node.type == "TEX_IMAGE":
                            classification = "known_static_image_dimension_writer"
            drivers.append({"data_path": curve.data_path, "array_index": curve.array_index, "muted": curve.mute,
                            "type": driver.type, "expression": driver.expression, "variables": variables,
                            "classification": classification})
        animation.append({"tree": key, "action": ad.action.name if ad and ad.action else None,
            "driver_count": len(drivers), "drivers": drivers,
            "nla_strip_count": sum(len(t.strips) for t in ad.nla_tracks) if ad else 0})
    return {"scene": scene.name, "fps": scene.render.fps, "fps_base": scene.render.fps_base,
            "effective_fps": scene.render.fps / scene.render.fps_base,
            "all_recorded_shader_tree_animation": animation}


def allow_expected_scene_fps_difference(reference, current, fps33, fps40, differences):
    """Permit one proven disconnected FPS record only; never edit either graph."""
    require(not differences["truncated"], "Cannot classify a truncated signature difference")
    require(fps33["all_recorded_shader_tree_animation"] == fps40["all_recorded_shader_tree_animation"],
            "Shader animation/driver configuration differs between saved sources")
    group_name = UV_ANIMATION_TREE
    graph_rows = []
    expected_paths = {"/node_trees_sha256"}
    for signature, fps, expected_fps in ((reference, fps33, 24), (current, fps40, 30)):
        require(fps["fps"] == expected_fps and fps["fps_base"] == 1.0, "Unexpected source scene timebase")
        require(all(x["action"] is None and x["nla_strip_count"] == 0
                    and all(d["classification"] != "unreviewed" for d in x["drivers"])
                    for x in fps["all_recorded_shader_tree_animation"]),
                "Unexpected shader animation/driver; only verified scene→FPS or static image-size SUM writers allowed")
        tree = signature["node_trees"][group_name]
        matches = [(i, n) for i, n in enumerate(tree["nodes"]) if n["name"] == "Scene.Render.Fps"]
        require(len(matches) == 1, "FPS record node identity is ambiguous")
        index, node = matches[0]
        require(node["type"] == "VALUE" and node["bl_idname"] == "ShaderNodeValue" and node["label"] == "FPS"
                and not node["mute"] and node["inputs"] == [] and len(node["outputs"]) == 1, "FPS node schema changed")
        socket = node["outputs"][0]
        node_links = [l for l in tree["links"] if l["from_node"] == node["name"] or l["to_node"] == node["name"]]
        require(socket["identifier"] == "Value" and socket["type"] == "VALUE" and not socket["linked"]
                and socket["default_value"] == float(fps["fps"]) and not node_links,
                "FPS node is connected or does not exactly match its own saved scene FPS")
        path = "/node_trees/" + group_name.replace("~", "~0").replace("/", "~1") + "/nodes/" + str(index) + "/outputs/0/default_value"
        expected_paths.add(path)
        callers = []
        for key, caller_tree in signature["node_trees"].items():
            for caller in caller_tree["nodes"]:
                if caller.get("group_tree") != group_name:
                    continue
                inputs = {s["name"]: s for s in caller["inputs"]}
                rates = []
                for rate in ("Translate X", "Translate Y", "Rotation"):
                    value = inputs[rate]
                    incoming = [l for l in caller_tree["links"] if l["to_node"] == caller["name"] and l["to_socket"] == value["identifier"]]
                    require(not value["linked"] and value["default_value"] == 0.0 and not incoming,
                            "UV scrolling/rotation is not a constant exact zero")
                    rates.append({"name": rate, "identifier": value["identifier"], "value": value["default_value"], "incoming_links": incoming})
                callers.append({"tree": key, "node": caller["name"], "rates": rates})
        require(len(callers) == 14, "Unexpected MToon UV caller set; review before allowing FPS difference")
        require(signature["node_trees_sha256"] == digest(signature["node_trees"]), "Raw graph hash does not match recorded graph")
        graph_rows.append({"scene_timebase": fps, "node_index": index, "node": node,
                           "node_links": node_links, "uv_callers": callers})
    require(len(expected_paths) == 2 and {d["json_pointer"] for d in differences["entries"]} == expected_paths
            and len(differences["entries"]) == 2, "There are differences beyond the exact disconnected FPS value and derived hash")
    return {"allowed": True, "scope": "Only Scene.Render.Fps unconnected VALUE output24→30 and its derived graph hash",
            "raw_signatures_exact": False, "all_other_recorded_values_exact": True,
            "source_data_modified_for_comparison": False, "evidence": graph_rows,
            "authoring_evidence": ["Scripts/MaouModel/step40_anim.py:14 sc.render.fps = FPS", "Scripts/MaouModel/maou_anim.py:9 FPS = 30",
                "Installed VRM/common/shader.py:1953-2041 creates SUM/CONTEXT_PROP ACTIVE_SCENE writers for Fps/FpsBase; FrameCurrent disabled",
                "Installed VRM/editor/mtoon1/property_group.py:1887-1985 creates SUM/SINGLE_PROP image.size[0/1] writers only for Image Width/Height"],
            "impact": "FPS VALUE has no graph links; all14 UV group instances have unlinked exact-zero Translate X/Y and Rotation. Actual shader drivers are limited to the two known disconnected scene-FPS record destinations or static image dimensions; no other FPS reader/rate writer or action/NLA is accepted. This exception does not permit any material, UV-rate or geometry change."}


def array_hash(collection, property_name, width, dtype):
    import numpy as np
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(property_name, values)
    require(bool(np.all(np.isfinite(values))), "Non-finite source array: " + property_name)
    return hashlib.sha256(values.tobytes()).hexdigest().upper()


def modifier_record(modifier):
    import bpy
    from extract_packed_sources import node_manifest, serial
    record = {"name": modifier.name, "type": modifier.type}
    # Only serializable writable configuration, never runtime execution_time.
    for prop in modifier.bl_rna.properties:
        key = prop.identifier
        if prop.is_readonly or key in {"rna_type", "name", "type"}:
            continue
        value = getattr(modifier, key)
        if isinstance(value, bpy.types.ID):
            record[key] = {"type": value.bl_rna.identifier, "name": value.name}
        elif value is None or isinstance(value, (str, bool, int, float)):
            record[key] = value
        elif getattr(prop, "is_array", False):
            record[key] = list(value)
        elif prop.type == "ENUM" and isinstance(value, set):
            record[key] = sorted(value)
    # Blender5.2 GN inputs live in a nested RNA container, not the scalar
    # modifier properties above. Keep legacy ID properties as separate evidence.
    if modifier.type == "NODES":
        try:
            keys = list(modifier.keys())
        except TypeError as exc:
            # Blender5.2 may expose GN settings exclusively through the nested
            # RNA inputs below. This exception means IDProperties unsupported;
            # it must not remove the required RNA configuration/input checks.
            require("doesn't support IDProperties" in str(exc), "Unexpected GN IDProperties error: " + str(exc))
            record["id_properties_supported"] = False
            record["id_properties"] = None
        else:
            record["id_properties_supported"] = True
            record["id_properties"] = {k: serial(modifier[k]) for k in keys}
    else:
        record["id_properties_scope"] = "not queried for ordinary modifiers; writable RNA configuration recorded above"
    if modifier.type == "NODES" and modifier.node_group:
        trees = {}
        node_manifest(modifier.node_group, trees)
        record["node_group_graph_sha256"] = digest(trees)
        inputs = []
        for socket in modifier.node_group.interface.items_tree:
            if getattr(socket, "item_type", None) != "SOCKET" or socket.in_out != "INPUT":
                continue
            if socket.socket_type == "NodeSocketGeometry":
                continue
            item = getattr(modifier.properties.inputs, socket.identifier, None)
            require(item is not None, "GN modifier input cannot be read: " + socket.identifier)
            inputs.append({"identifier": socket.identifier, "name": socket.name,
                "socket_type": socket.socket_type,
                **{attr: serial(getattr(item, attr)) for attr in ("value", "type", "attribute_name") if hasattr(item, attr)}})
        record["geometry_nodes_inputs"] = inputs
    return record


def model_signature():
    import bpy
    from extract_packed_sources import node_manifest, serial
    meshes = []
    for obj in sorted((x for x in bpy.context.scene.objects if x.type == "MESH"), key=lambda x: x.name):
        mesh = obj.data
        groups = {g.index: g.name for g in obj.vertex_groups}
        weights = [[(groups[g.group], float(g.weight)) for g in v.groups] for v in mesh.vertices]
        shapes = []
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks:
                shapes.append({"name": key.name, "relative": key.relative_key.name,
                    "coordinates_sha256": array_hash(key.data, "co", 3, "<f4")})
        meshes.append({"object": obj.name, "mesh": mesh.name,
            "vertices": len(mesh.vertices), "polygons": len(mesh.polygons), "loops": len(mesh.loops),
            "coordinates_sha256": array_hash(mesh.vertices, "co", 3, "<f4"),
            "loop_indices_sha256": array_hash(mesh.loops, "vertex_index", 1, "<i4"),
            "polygon_starts_sha256": array_hash(mesh.polygons, "loop_start", 1, "<i4"),
            "polygon_sizes_sha256": array_hash(mesh.polygons, "loop_total", 1, "<i4"),
            "material_indices_sha256": array_hash(mesh.polygons, "material_index", 1, "<i4"),
            "weights_sha256": digest(weights), "vertex_group_names": groups,
            "uv_layers": [{"name": uv.name, "sha256": array_hash(uv.data, "uv", 2, "<f4")} for uv in mesh.uv_layers],
            "shape_keys": shapes, "materials": [m.name if m else None for m in mesh.materials],
            "modifiers": [modifier_record(m) for m in obj.modifiers],
            "parent": obj.parent.name if obj.parent else None, "matrix_parent_inverse": matrix(obj.matrix_parent_inverse),
            "hide_render": obj.hide_render})
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    require(len(arms) == 1 and arms[0].name == "Armature", "Unexpected source armature identity")
    arm = arms[0]
    bones = [{"name": b.name, "parent": b.parent.name if b.parent else None,
              "head": list(b.head_local), "tail": list(b.tail_local), "matrix_local": matrix(b.matrix_local),
              "deform": b.use_deform, "connected": b.use_connect} for b in arm.data.bones]
    require(len(bones) == 203, "Source must have 203 rest bones")
    trees, mats = {}, []
    for material in sorted(bpy.data.materials, key=lambda x: x.name):
        row = {"name": material.name, "custom_properties": {k: serial(material[k]) for k in material.keys()},
            "diffuse_color": list(material.diffuse_color),
            "node_tree": node_manifest(material.node_tree, trees, "material:" + material.name) if material.node_tree else None}
        for attr in ("surface_render_method", "blend_method", "use_backface_culling", "use_transparency_overlap",
                     "show_transparent_back", "alpha_threshold", "roughness", "metallic"):
            if hasattr(material, attr):
                row[attr] = serial(getattr(material, attr))
        mats.append(row)
    image_rows = []
    for image in sorted(bpy.data.images, key=lambda x: x.name):
        if image.type == "RENDER_RESULT":
            continue
        packed = list(image.packed_files)
        blobs = [bytes(x.packed_file.data) for x in packed]
        if not blobs and image.packed_file:
            blobs = [bytes(image.packed_file.data)]
        image_rows.append({"name": image.name, "filepath": image.filepath, "size": list(image.size),
            "color_space": image.colorspace_settings.name, "alpha_mode": image.alpha_mode,
            "packed_sha256": [hashlib.sha256(x).hexdigest().upper() for x in blobs]})
    return {"meshes": meshes, "bones": bones,
            "materials": mats, "node_trees_sha256": digest(trees), "node_trees": trees, "images": image_rows}


def saved_evaluated_state():
    import bpy
    rows = []
    for obj in sorted((o for o in bpy.context.scene.objects if o.type in {"MESH", "ARMATURE"}), key=lambda o: o.name):
        keys = obj.data.shape_keys if obj.type == "MESH" else None
        shape_ad = keys.animation_data if keys else None
        rows.append({"object": obj.name, "matrix_basis": matrix(obj.matrix_basis), "matrix_world": matrix(obj.matrix_world),
            "action": obj.animation_data.action.name if obj.animation_data and obj.animation_data.action else None,
            "object_driver_count": len(obj.animation_data.drivers) if obj.animation_data else 0,
            "shape_values": [{"name": k.name, "value": k.value} for k in keys.key_blocks] if keys else [],
            "shape_animation_data_present": bool(shape_ad),
            "shape_animation_affects_values": bool(shape_ad and (shape_ad.action or len(shape_ad.drivers)
                                                   or any(not t.mute and len(t.strips) for t in shape_ad.nla_tracks)))})
    return {"frame": bpy.context.scene.frame_current, "subframe": bpy.context.scene.frame_subframe, "objects": rows}


def action_inventory():
    import bpy
    rows = []
    arm = bpy.data.objects["Armature"]
    for action in sorted(bpy.data.actions, key=lambda x: x.name):
        slots = [{"identifier": s.identifier, "handle": s.handle, "target_id_type": s.target_id_type}
                 for s in action.slots]
        curves, interpolations, key_count, curve_digest = [], Counter(), 0, hashlib.sha256()
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        if action.name.startswith("A_Maou_"):
                            resolved = arm.path_resolve(curve.data_path)
                            require(curve.data_path.startswith('pose.bones['), "Unexpected non-bone action channel")
                            require(0 <= curve.array_index < len(resolved), "Invalid action array index")
                        keys = [(list(k.co), k.interpolation, list(k.handle_left), list(k.handle_right)) for k in curve.keyframe_points]
                        require(all(math.isfinite(v) for k in keys for v in k[0]), "Nonfinite action key")
                        key_count += len(keys)
                        interpolations.update(k[1] for k in keys)
                        row = {"slot": bag.slot.identifier, "data_path": curve.data_path, "index": curve.array_index,
                               "keys": len(keys), "modifiers": [m.type for m in curve.modifiers]}
                        curves.append(row)
                        curve_digest.update(digest({"curve": row, "keys": keys}).encode("ascii"))
        rows.append({"name": action.name, "frame_range": list(action.frame_range), "slots": slots,
            "layer_count": len(action.layers), "curves": curves, "curve_count": len(curves), "key_count": key_count,
            "interpolation_counts": dict(interpolations), "key_data_sha256": curve_digest.hexdigest().upper(),
            "maou_frames": action.get("maou_frames"), "maou_loop": action.get("maou_loop")})
    return rows


def bind_pose(name, frame):
    import bpy
    arm = bpy.data.objects["Armature"]
    action = bpy.data.actions[name]
    require(arm.animation_data is not None, "Saved animation data missing; do not create it")
    require(len(action.slots) == 1 and action.slots[0].target_id_type == "OBJECT", "Ambiguous saved action slot")
    require(not any(not t.mute and len(t.strips) for t in arm.animation_data.nla_tracks), "Active NLA would alter saved action pose")
    arm.animation_data.action = action
    arm.animation_data.action_slot = action.slots[0]
    bpy.context.scene.frame_set(math.floor(frame), subframe=frame - math.floor(frame))
    bpy.context.view_layer.update()
    return arm


def evaluate_pose(name, frame):
    import bpy
    import numpy as np
    from mathutils import Vector
    arm = bind_pose(name, frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bones = []
    evaluated_arm = arm.evaluated_get(depsgraph)
    for bone in evaluated_arm.pose.bones:
        require(finite_matrix(bone.matrix), "Nonfinite evaluated bone: " + bone.name)
        bones.append({"name": bone.name, "parent": bone.parent.name if bone.parent else None,
            "matrix_armature_space": matrix(bone.matrix), "head_armature_space": list(bone.head),
            "tail_armature_space": list(bone.tail), "scale": list(bone.matrix.to_scale())})
    meshes, bounds = [], []
    for obj in sorted((o for o in bpy.context.scene.objects if o.type == "MESH"), key=lambda x: x.name):
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        try:
            coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", coords)
            require(coords.size > 0 and bool(np.all(np.isfinite(coords))), "Nonfinite/empty evaluated mesh: " + obj.name)
            coords = coords.reshape((-1, 3))
            mw = np.array(matrix(ev.matrix_world), dtype=np.float64)
            world = coords @ mw[:3, :3].T + mw[:3, 3]
            require(bool(np.all(np.isfinite(world))), "Nonfinite world vertices")
            lo, hi = world.min(axis=0), world.max(axis=0)
            corner_points = [Vector(p) for p in itertools.product(*zip(lo.tolist(), hi.tolist()))]
            if not obj.hide_render:
                bounds.append((obj.name, corner_points))
            meshes.append({"object": obj.name, "vertices": len(mesh.vertices), "polygons": len(mesh.polygons),
                "triangles_n_minus_2": sum(len(p.vertices) - 2 for p in mesh.polygons),
                "finite": True, "world_min_m": lo.tolist(), "world_max_m": hi.tolist(),
                "evaluated_local_coordinates_sha256": hashlib.sha256(coords.tobytes()).hexdigest().upper(),
                "matrix_world": matrix(ev.matrix_world), "hide_render": obj.hide_render})
        finally:
            ev.to_mesh_clear()
    return {"action": name, "frame": frame, "seconds_at_30fps": frame / 30.0,
            "bones": bones, "meshes": meshes, "evaluation_mode": "depsgraph viewport evaluation; original show_viewport/show_render flags recorded separately"}, bounds


def prevent_external_render_writes(scene):
    tree = getattr(scene, "compositing_node_group", None)
    seen, file_nodes = set(), []
    def visit(group):
        if not group or group.as_pointer() in seen:
            return
        seen.add(group.as_pointer())
        for node in group.nodes:
            if node.bl_idname == "CompositorNodeOutputFile":
                file_nodes.append(group.name + "/" + node.name)
            visit(getattr(node, "node_tree", None))
    visit(tree)
    require(not file_nodes, "Compositor File Output nodes could write elsewhere: " + str(file_nodes))
    sequence = scene.sequence_editor
    require(not sequence or not len(sequence.strips), "Source sequencer needs explicit render-path review")
    require(not scene.render.use_multiview, "Multi-view output would violate two-image scope")
    require(not scene.render.use_border, "Source render border requires explicit camera-framing review")


def fixture(scene, allow_fallback):
    import bpy
    from mathutils import Vector
    cameras = [o for o in scene.objects if o.type == "CAMERA"]
    lights = [o for o in scene.objects if o.type == "LIGHT" and not o.hide_render]
    actions = []
    # These values come verbatim from Scripts/MaouModel/anim_sheet.py, the
    # original author's source-animation review fixture, not a new art style.
    if not cameras:
        require(allow_fallback, "Source has no camera; original-preview-fixture fallback was not enabled")
        cd = bpy.data.cameras.new("SourcePose01_OriginalPreviewCamera")
        cd.type, cd.ortho_scale = "ORTHO", 2.25
        cam = bpy.data.objects.new(cd.name, cd)
        scene.collection.objects.link(cam)
        center, angle = Vector((0, 0, 0.92)), math.radians(35)
        cam.location = center + Vector((math.sin(angle) * 6, -math.cos(angle) * 6, 0.6))
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        cameras.append(cam)
        scene.camera = cam
        # Original preview380x420 at2x output resolution; same composition.
        scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 760, 840, 100
        actions.append("Created temporary original anim_sheet.py camera at35deg/ortho2.25; original aspect380:420 at2x resolution")
    if not lights:
        require(allow_fallback, "Source has no visible light; original-preview-fixture fallback was not enabled")
        lamp = bpy.data.lights.new("SourcePose01_OriginalPreviewSun", "SUN")
        lamp.energy = 3.2
        sun = bpy.data.objects.new(lamp.name, lamp)
        scene.collection.objects.link(sun)
        sun.rotation_euler = (-Vector((0, -1, 0.9))).to_track_quat("-Z", "Y").to_euler()
        lights.append(sun)
        actions.append("Created temporary original anim_sheet.py SUN energy3.2/direction(0,-1,.9)")
    if scene.world is None:
        require(allow_fallback, "Source has no world; original-preview-fixture fallback was not enabled")
        world = bpy.data.worlds.new("SourcePose01_OriginalPreviewWorld")
        world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value = (0.42, 0.40, 0.46, 1)
        scene.world = world
        actions.append("Created original anim_sheet.py world(.42,.40,.46); no existing world replaced")
    bpy.context.view_layer.update()
    return cameras, {"fallback_enabled": allow_fallback, "fallback_actions": actions,
        "existing_world_kept": not any("world" in x.lower() for x in actions),
        "world": scene.world.name, "lights": [{"name": o.name, "type": o.data.type,
            "energy": o.data.energy, "color": list(o.data.color), "matrix_world": matrix(o.matrix_world)} for o in lights],
        "source_fixture_reference": str(ROOT / "Scripts/MaouModel/anim_sheet.py"),
        "ue_camera_match_claimed": False}


def assert_static_fixture(scene, cameras):
    """Reject animated/constraint-dependent original fixtures instead of freezing them."""
    seen = set()
    def check(datablock):
        if datablock is None or datablock.as_pointer() in seen:
            return
        seen.add(datablock.as_pointer())
        ad = getattr(datablock, "animation_data", None)
        require(not ad or (ad.action is None and not len(ad.drivers) and not any(len(t.strips) for t in ad.nla_tracks)),
                "Animated source fixture needs pose-specific camera/light review: " + datablock.name)
        require(not len(getattr(datablock, "constraints", [])), "Constrained source fixture needs review: " + datablock.name)
        check(getattr(datablock, "parent", None))
        check(getattr(datablock, "data", None))
        tree = getattr(datablock, "node_tree", None)
        if tree:
            check(tree)
        if hasattr(datablock, "nodes"):
            for node in datablock.nodes:
                check(getattr(node, "node_tree", None))
    for obj in cameras + [o for o in scene.objects if o.type == "LIGHT"]:
        check(obj)
    check(scene.world)


def fixture_state(scene, cameras):
    import bpy
    from extract_packed_sources import node_manifest
    depsgraph = bpy.context.evaluated_depsgraph_get()
    trees = {}
    if scene.world and scene.world.node_tree:
        node_manifest(scene.world.node_tree, trees, "world:" + scene.world.name)
    return {"cameras": [{"name": c.name, "matrix_world": matrix(c.evaluated_get(depsgraph).matrix_world),
                "type": c.data.type, "lens": c.data.lens, "ortho_scale": c.data.ortho_scale,
                "shift_x": c.data.shift_x, "shift_y": c.data.shift_y,
                "clip_start": c.data.clip_start, "clip_end": c.data.clip_end,
                "sensor_width": c.data.sensor_width, "sensor_height": c.data.sensor_height,
                "sensor_fit": c.data.sensor_fit} for c in cameras],
            "lights": [{"name": o.name, "matrix_world": matrix(o.evaluated_get(depsgraph).matrix_world),
                "energy": o.data.energy, "color": list(o.data.color)} for o in scene.objects if o.type == "LIGHT"],
            "world_node_graph_sha256": digest(trees)}


def select_camera(scene, cameras, all_bounds):
    from bpy_extras.object_utils import world_to_camera_view
    def measure(cam):
        require(cam.data.type in {"PERSP", "ORTHO"}, "Unsupported original camera projection")
        pose_rows = []
        for name, bounds in all_bounds:
            projected = [world_to_camera_view(scene, cam, p) for _, corners in bounds for p in corners]
            lo = [min(p[i] for p in projected) for i in range(3)]
            hi = [max(p[i] for p in projected) for i in range(3)]
            fits = lo[0] >= 0 and lo[1] >= 0 and hi[0] <= 1 and hi[1] <= 1 and lo[2] > cam.data.clip_start and hi[2] < cam.data.clip_end
            pose_rows.append({"action": name, "projected_bbox_min": lo, "projected_bbox_max": hi,
                              "full_mesh_world_bounding_boxes_fit": fits})
        return {"camera": cam.name, "was_active": scene.camera == cam, "poses": pose_rows,
                "fits_both": all(x["full_mesh_world_bounding_boxes_fit"] for x in pose_rows)}
    choices = [measure(cam) for cam in cameras]
    adjustment = None
    candidates = [x for x in choices if x["fits_both"]]
    if not candidates:
        # Approved preview-only repair: keep the original view position and
        # orientation, expand only its orthographic window for both poses.
        orthographic = [c for c in cameras if c.data.type == "ORTHO" and c.data.shift_x == 0 and c.data.shift_y == 0]
        require(orthographic, "No centered orthographic camera supports the reviewed framing adjustment")
        cam = next((c for c in orthographic if c == scene.camera), orthographic[0])
        before = next(x for x in choices if x["camera"] == cam.name)
        require(all(p["projected_bbox_min"][2] > cam.data.clip_start and p["projected_bbox_max"][2] < cam.data.clip_end
                    for p in before["poses"]), "Orthographic expansion cannot repair clipping/behind-camera geometry")
        margin = 0.03
        factor = max([1.0] + [abs(p[key][axis] - 0.5) / (0.5 - margin)
                     for p in before["poses"] for key in ("projected_bbox_min", "projected_bbox_max") for axis in (0, 1)])
        old_scale, old_transform = cam.data.ortho_scale, matrix(cam.matrix_world)
        # Round outward to1mm, avoiding a boundary rounded inward by float RNA.
        cam.data.ortho_scale = math.ceil(old_scale * factor * 1000.0) / 1000.0
        after = measure(cam)
        require(matrix(cam.matrix_world) == old_transform, "Framing adjustment changed camera transform")
        require(after["fits_both"] and all(p["projected_bbox_min"][0] >= margin and p["projected_bbox_min"][1] >= margin
                    and p["projected_bbox_max"][0] <= 1 - margin and p["projected_bbox_max"][1] <= 1 - margin
                    for p in after["poses"]), "Expanded orthographic window does not contain both poses with margin")
        adjustment = {"scope": "Disposable in-memory preview only; no source camera saved", "camera": cam.name,
            "only_changed_property": "Camera.ortho_scale", "original_ortho_scale": old_scale,
            "expanded_ortho_scale": cam.data.ortho_scale, "fixed_frame_margin": margin,
            "basis": "Combined world AABBs of actual evaluated mesh vertices at both requested poses",
            "before": before, "after": after, "camera_transform_unchanged": True}
        choices = [after if x["camera"] == cam.name else x for x in choices]
        candidates = [after]
    require(candidates, "No existing/original-preview camera frames both poses fully: " + json.dumps(choices))
    selected = next((x for x in candidates if x["was_active"]), candidates[0])
    cam = next(c for c in cameras if c.name == selected["camera"])
    scene.camera = cam
    return {"candidates": choices, "framing_adjustment": adjustment, "selected": cam.name, "matrix_world": matrix(cam.matrix_world),
            "type": cam.data.type, "lens": cam.data.lens, "ortho_scale": cam.data.ortho_scale,
            "shift_x": cam.data.shift_x, "shift_y": cam.data.shift_y,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
            "pixel_aspect": [scene.render.pixel_aspect_x, scene.render.pixel_aspect_y],
            "occlusion_verified": False}


def main():
    args_parser = argparse.ArgumentParser()
    args_parser.add_argument("--allow-original-preview-fixture", action="store_true")
    args_parser.add_argument("--run-label", default="source_pose01")
    args = args_parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    require(re.fullmatch(r"source_pose[0-9]+", args.run_label), "Run label must match source_pose<digits>")
    output = (ARTIFACTS / args.run_label).resolve()
    require(output.parent == ARTIFACTS.resolve(), "Output must remain directly under the Maou artifacts directory")
    require(not output.exists(), "Refusing to overwrite existing source pose output: " + str(output))
    output.mkdir(exist_ok=False)
    report = {"schema": 1, "kind": "source_saved_action_pose_probe", "started_utc": utc_now(),
              "status": "failed", "blend_saved": False, "fbx_exported": False, "source_geometry_edited": False,
              "source_materials_edited": False, "animation_rebaked": False, "shots": [], "source_preserved": False,
              "appearance_approved": False, "import_deformation_equivalence_proven": False,
              "run_label": args.run_label, "output_directory": str(output)}
    snapshot, extra_before, error = None, {}, None
    try:
        import bpy
        sys.path.insert(0, r"C:\Users\whghk\.codex\skills\blender-core\scripts")
        import env_report
        report["environment_before_load"] = env_report.run()
        require(bpy.app.background and not bpy.context.preferences.filepaths.use_scripts_auto_execute,
                "Require factory-startup background Blender with autoexec disabled")
        require(not bpy.data.filepath, "Start with factory scene; script owns guarded read-only source opening")
        require(bpy.app.version[:2] == (5, 2), "Reviewed Blender5.2 source/API contract required")
        snapshot = source_snapshot()
        require(len(snapshot["files"]) == 27, "Unexpected source protection set")
        for path in (BLEND40, PACKED, ROOT / "Scripts/MaouModel/step40_anim.py",
                     ROOT / "Scripts/MaouModel/maou_anim.py", ROOT / "Scripts/MaouModel/anim_sheet.py"):
            extra_before[str(path)] = file_fingerprint(path)
        require(extra_before[str(BLEND40)]["sha256"] == BLEND40_SHA, "Animation source changed; investigate before rendering")
        require(extra_before[str(PACKED)]["sha256"] == PACKED_SHA, "Packed source evidence changed")
        packed = json.loads(PACKED.read_text(encoding="utf8"))
        require({x["path"]: x["sha256"] for x in snapshot["files"]} ==
                {x["path"]: x["sha256"] for x in packed["source_snapshot"]["files"]}, "Current27 sources differ from approved source manifest")
        report["protected_sources_before"] = snapshot["files"] + list(extra_before.values())
        require(bpy.ops.wm.open_mainfile(filepath=str(BLEND33), load_ui=False, use_scripts=False) == {"FINISHED"}, "Cannot open pinned33 source")
        reference = model_signature()
        digest(reference)  # Fail before retaining any nonfinite source scalar.
        report["model33_scene_fps"] = scene_fps_evidence(reference)
        report["model33_action_names"] = [a.name for a in bpy.data.actions]
        report["model33_signature"] = reference
        report["model33_saved_evaluated_state"] = saved_evaluated_state()
        require(bpy.ops.wm.open_mainfile(filepath=str(BLEND40), load_ui=False, use_scripts=False) == {"FINISHED"}, "Cannot open pinned40 source")
        current = model_signature()
        digest(current)
        report["animation40_scene_fps"] = scene_fps_evidence(current)
        report["animation40_signature"] = current
        report["animation40_saved_evaluated_state"] = saved_evaluated_state()
        if reference != current:
            report["signature_differences"] = signature_differences(reference, current)
            report["expected_fps_record_difference"] = allow_expected_scene_fps_difference(
                reference, current, report["model33_scene_fps"], report["animation40_scene_fps"], report["signature_differences"])
        report["recorded_base_geometry_skin_rest_rig_material_signature_exact"] = reference == current
        report["base_geometry_skin_rest_rig_exact"] = all(reference[key] == current[key] for key in ("meshes", "bones"))
        require({x["name"] for x in current["bones"]} == set(snapshot["fbx_metadata"]["bone_names"]), "Source bone names differ from source FBX")
        source_objects = {x["object"]: (x["vertices"], x["polygons"], x["materials"]) for x in packed["mesh_objects"]}
        require(source_objects == {x["object"]: (x["vertices"], x["polygons"], x["materials"]) for x in current["meshes"]}, "Source manifest mesh metadata differs")
        inventory = action_inventory()
        report["actual_saved_actions"] = inventory
        motions = {m["name"]: m for m in snapshot["animation_manifest"]["motions"]}
        require({a["name"] for a in inventory if a["name"].startswith("A_Maou_")} == set(motions), "Saved17 action names differ from FBX manifest")
        for action in inventory:
            if action["name"] not in motions:
                continue
            expected = motions[action["name"]]
            require(action["frame_range"] == [0.0, float(expected["frames"])] and action["maou_frames"] == expected["frames"]
                    and action["maou_loop"] == expected["loop"] and action["curve_count"] > 0 and action["key_count"] > 0
                    and len(action["slots"]) == 1 and action["slots"][0]["target_id_type"] == "OBJECT",
                    "Saved action frame/schema mismatch: " + action["name"])
        # All17 saved actions above contain only pose.bones channels. Object
        # basis transforms and unanimated shape values are checked separately;
        # evaluated world/pose matrices are never folded into base identity.
        old_states = {x["object"]: x for x in report["model33_saved_evaluated_state"]["objects"]}
        for row in report["animation40_saved_evaluated_state"]["objects"]:
            old = old_states[row["object"]]
            require(not old["object_driver_count"] and not row["object_driver_count"], "Object transform drivers require review")
            require(old["matrix_basis"] == row["matrix_basis"], "Non-bone object basis changed between33 and40")
            require(not old["shape_animation_affects_values"] and not row["shape_animation_affects_values"], "Unexpected shape animation requires review")
            require(old["shape_values"] == row["shape_values"], "Unanimated source shape values changed")
        report["saved_state_scope"] = "Base signature excludes current shape values and object/world/pose transforms. Actual17 actions have only bone channels; unanimated shape values/object basis checked separately. Saved evaluated world state is evidence only."
        scene = bpy.context.scene
        require(scene.render.fps == 30 and scene.render.fps_base == 1.0, "Source action timebase must be30fps")
        require(scene.render.engine == "BLENDER_EEVEE", "Source EEVEE renderer must be preserved")
        require(scene.view_settings.view_transform == "Standard" and scene.view_settings.look == "None", "Source color-management drift")
        report["source_render_settings"] = {"engine": scene.render.engine, "view": scene.view_settings.view_transform,
            "look": scene.view_settings.look, "exposure": scene.view_settings.exposure, "gamma": scene.view_settings.gamma,
            "display": scene.display_settings.display_device, "camera": scene.camera.name if scene.camera else None,
            "world": scene.world.name if scene.world else None,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
            "film_transparent": scene.render.film_transparent, "use_compositing": scene.render.use_compositing,
            "use_sequencer": scene.render.use_sequencer, "use_border": scene.render.use_border}
        prevent_external_render_writes(scene)
        cameras, report["fixture"] = fixture(scene, args.allow_original_preview_fixture)
        assert_static_fixture(scene, cameras)
        poses, all_bounds = [], []
        camera_light_states = []
        for name, frame in POSES:
            pose, bounds = evaluate_pose(name, frame)
            poses.append(pose)
            all_bounds.append((name, bounds))
            camera_light_states.append(fixture_state(scene, cameras))
        require(camera_light_states[0] == camera_light_states[1], "Camera/light/world state differs between target poses")
        report["fixture_state_each_pose_before_framing"] = camera_light_states
        report["poses"] = poses
        report["camera"] = select_camera(scene, cameras, all_bounds)
        original_light_state = camera_light_states[0]
        camera_light_states = []
        for name, frame in POSES:
            bind_pose(name, frame)
            state = fixture_state(scene, cameras)
            require(state["lights"] == original_light_state["lights"] and
                    state["world_node_graph_sha256"] == original_light_state["world_node_graph_sha256"],
                    "Camera framing changed original lighting/world")
            camera_light_states.append(state)
        require(camera_light_states[0] == camera_light_states[1], "Framed camera differs between requested poses")
        report["fixture_state_each_pose"] = camera_light_states
        require(max(scene.render.resolution_x, scene.render.resolution_y) <= 4096, "Unexpected expensive source resolution requires review")
        # The only render output settings changed are file destination/PNG format.
        scene.render.image_settings.file_format = "PNG"
        scene.render.use_file_extension = True
        for name, frame in POSES:
            bind_pose(name, frame)
            require(fixture_state(scene, cameras) == camera_light_states[0], "Fixture differs at actual render frame")
            path = output / (name + "_source.png")
            require(not path.exists(), "Refusing PNG overwrite")
            scene.render.filepath = str(path)
            require(bpy.ops.render.render(write_still=True) == {"FINISHED"}, "Source render failed")
            require(path.is_file() and path.stat().st_size > 1000, "Missing/empty source PNG")
            raw = path.read_bytes()
            require(raw[:8] == b"\x89PNG\r\n\x1a\n", "Render output is not PNG")
            report["shots"].append({**file_fingerprint(path), "action": name, "frame": frame,
                                    "dimensions": list(struct.unpack_from(">II", raw, 16))})
        require(model_signature() == current, "Pose/render changed base geometry/skin/rest rig/materials")
        require(action_inventory() == inventory, "Pose/render changed saved action key data")
        report["source_data_after_pose_and_render_unchanged"] = True
        report["status"] = "source_pose_rendered_requires_visual_comparison"
    except Exception:
        error = traceback.format_exc()
        report["error"] = error
    finally:
        try:
            before = (snapshot["files"] if snapshot else []) + list(extra_before.values())
            after = [file_fingerprint(x["path"]) for x in before]
            report["protected_sources_after"] = after
            report["source_preserved"] = bool(before) and before == after
            require(report["source_preserved"], "Protected source bytes/metadata changed or preflight incomplete")
        except Exception:
            report["preservation_error"] = traceback.format_exc()
            report["status"] = "failed"
            error = error or report["preservation_error"]
        report["finished_utc"] = utc_now()
        report["limits"] = ["No same-camera UE/source skin deformation equality is established by these two PNGs.",
            "Source outline modifiers remain enabled; FBX export disabled them. Source render topology may differ intentionally.",
            "KneelReach frame56.15999937 is fractional: source Bezier and baked FBX interpolation can differ between integer frames.",
            "Finite vertices/bones do not establish aesthetic quality, absence of self-intersection, or acceptable cloth folds.",
            "Viewport depsgraph numeric evaluation and original render modifier flags are reported; final PNG is the render evidence."]
        invalid = []
        safe = safe_report_value(report, "report", invalid)
        if invalid:
            safe["status"] = "failed"
            safe["nonfinite_report_fields"] = invalid
            error = error or "Nonfinite source/report fields; invalid values retained as explicit markers"
        serialized = json.dumps(safe, ensure_ascii=False, indent=2, allow_nan=False)
        target = output / "source_pose_report.json"
        with target.open("x", encoding="utf8") as stream:
            stream.write(serialized)
        print("MAOU_SOURCE_POSE " + json.dumps({"report": str(target), "status": safe["status"],
              "shots": len(report["shots"]), "source_preserved": report["source_preserved"]}))
    if error:
        raise RuntimeError("Source pose probe failed; see isolated JSON report")


if __name__ == "__main__":
    main()
