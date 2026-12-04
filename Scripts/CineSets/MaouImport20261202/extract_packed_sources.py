"""Read current final .blend and copy packed image bytes to isolated Saved only.

Run in a separate factory-startup, autoexec-disabled Blender background process.
Never unpacks, modifies/saves a .blend, exports FBX, edits geometry or calls render.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ARTIFACTS, SOURCE, source_snapshot, assert_sources_unchanged, utc_now


def serial(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bpy.types.ID):
        return {"id_type": type(value).__name__, "name": value.name}
    try:
        return [serial(x) for x in value]
    except TypeError:
        return str(value)


def socket_data(socket):
    result = {"name": socket.name, "identifier": socket.identifier, "type": socket.type,
              "linked": socket.is_linked, "enabled": socket.enabled}
    if hasattr(socket, "default_value"):
        result["default_value"] = serial(socket.default_value)
    return result


def node_manifest(tree, trees, key=None):
    # Each material's embedded node tree may share the display name "Shader
    # Nodetree". Only bpy.data.node_groups have globally unique group names.
    key = key or "group:" + tree.name
    if key in trees:
        return key
    row = {"name": tree.name, "type": tree.bl_idname, "nodes": [], "links": []}
    trees[key] = row
    for node in tree.nodes:
        item = {"name": node.name, "type": node.type, "bl_idname": node.bl_idname,
                "label": node.label, "mute": node.mute,
                "inputs": [socket_data(s) for s in node.inputs],
                "outputs": [socket_data(s) for s in node.outputs]}
        for attr in ("operation", "blend_type", "use_clamp", "clamp", "interpolation", "extension",
                     "projection", "projection_blend", "vector_type", "space", "uv_map", "attribute_name",
                     "distribution", "subsurface_method", "convert_from", "convert_to", "data_type",
                     "target", "is_active_output", "factor_mode", "clamp_factor", "clamp_result",
                     "rotation_type", "invert"):
            if hasattr(node, attr):
                item[attr] = serial(getattr(node, attr))
        if hasattr(node, "image") and node.image:
            item["image"] = node.image.name
        if hasattr(node, "node_tree") and node.node_tree:
            item["group_tree"] = node_manifest(node.node_tree, trees)
        if hasattr(node, "color_ramp"):
            ramp = node.color_ramp
            item["color_ramp"] = {"interpolation": ramp.interpolation, "color_mode": ramp.color_mode,
                                  "hue_interpolation": ramp.hue_interpolation,
                                  "elements": [{"position": e.position, "color": list(e.color)} for e in ramp.elements]}
        row["nodes"].append(item)
    for link in tree.links:
        row["links"].append({"from_node": link.from_node.name, "from_socket": link.from_socket.identifier,
                             "to_node": link.to_node.name, "to_socket": link.to_socket.identifier,
                             "valid": link.is_valid})
    return key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not bpy.app.background or bpy.context.preferences.filepaths.use_scripts_auto_execute:
        raise RuntimeError("Require background mode with automatic scripts disabled")
    if Path(bpy.data.filepath).resolve() != (SOURCE / "Blender/Maou_33_Final.blend").resolve():
        raise RuntimeError("Wrong blend: only the actual current final file may be inspected")
    output = Path(args.out).resolve(strict=True)
    output.relative_to(ARTIFACTS.resolve())
    if not re.fullmatch(r"textures_[A-Za-z0-9_]+", output.name):
        raise ValueError("Expected a new isolated textures_<run> folder")
    snapshot = source_snapshot()
    image_dir = output / "packed_images"
    image_dir.mkdir(exist_ok=False)
    report = {"schema": 1, "kind": "maou_packed_source_readback", "started_utc": utc_now(),
              "blender_version": bpy.app.version_string, "source": str(bpy.data.filepath),
              "source_snapshot": snapshot, "writes": "raw packed image bytes and JSON only",
              "scene_render_engine": bpy.context.scene.render.engine,
              "color_management": {"view_transform": bpy.context.scene.view_settings.view_transform,
                                   "look": bpy.context.scene.view_settings.look,
                                   "display_device": bpy.context.scene.display_settings.display_device},
              "material_reconstruction_status": "Source evidence only; no UE shader equivalence or visual approval claimed.",
              "blend_saved": False, "fbx_exported": False, "geometry_modified": False,
              "background": bpy.app.background, "autoexec_enabled": bpy.context.preferences.filepaths.use_scripts_auto_execute,
              "images": [], "materials": [], "node_trees": {}, "armatures": [], "mesh_objects": []}
    for index, image in enumerate(bpy.data.images):
        row = {"name": image.name, "source": image.source, "filepath": image.filepath,
               "filepath_raw": image.filepath_raw, "size": list(image.size),
               "channels": image.channels, "depth": image.depth, "alpha_mode": image.alpha_mode,
               "colorspace": image.colorspace_settings.name, "file_format": image.file_format,
               "is_float": image.is_float, "packed_files": []}
        packed = list(image.packed_files)
        entries = [(p.filepath, p.packed_file) for p in packed]
        if not entries and image.packed_file:
            entries = [(image.filepath, image.packed_file)]
        for tile, (original_path, packed_file) in enumerate(entries):
            raw = bytes(packed_file.data)
            extension = ".png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else (
                ".jpg" if raw.startswith(b"\xff\xd8\xff") else ".bin")
            safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", image.name).strip("_") or "image"
            filename = "{:03d}_{:02d}_{}{}".format(index, tile, safe_name, extension)
            path = image_dir / filename
            with path.open("xb") as stream:
                stream.write(raw)
            digest = hashlib.sha256(raw).hexdigest().upper()
            if hashlib.sha256(path.read_bytes()).hexdigest().upper() != digest:
                raise RuntimeError("Packed image checksum failed")
            item = {"original_filepath": original_path, "path": str(path), "bytes": len(raw), "sha256": digest,
                    "exact_original_packed_bytes": True}
            if extension == ".png":
                item["png_dimensions"] = list(struct.unpack_from(">II", raw, 16))
            row["packed_files"].append(item)
        report["images"].append(row)

    for material in bpy.data.materials:
        row = {"name": material.name, "diffuse_color": list(material.diffuse_color),
               "custom_properties": {k: serial(material[k]) for k in material.keys()},
               "node_tree": node_manifest(material.node_tree, report["node_trees"], "material:" + material.name) if material.node_tree else None}
        for attr in ("surface_render_method", "blend_method", "use_backface_culling", "use_transparency_overlap",
                     "show_transparent_back", "alpha_threshold", "roughness", "metallic"):
            if hasattr(material, attr):
                row[attr] = serial(getattr(material, attr))
        report["materials"].append(row)

    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            report["armatures"].append({"object": obj.name, "data": obj.data.name,
                "bone_count": len(obj.data.bones),
                "bones": [{"name": bone.name, "parent": bone.parent.name if bone.parent else None,
                           "head": list(bone.head_local), "tail": list(bone.tail_local),
                           "use_deform": bone.use_deform} for bone in obj.data.bones]})
        elif obj.type == "MESH":
            keys = obj.data.shape_keys
            report["mesh_objects"].append({"object": obj.name, "mesh": obj.data.name,
                "vertices": len(obj.data.vertices), "polygons": len(obj.data.polygons),
                "dimensions": list(obj.dimensions), "scale": list(obj.scale), "location": list(obj.location),
                "materials": [m.name if m else None for m in obj.data.materials],
                "modifiers": [{"name": m.name, "type": m.type, "show_viewport": m.show_viewport,
                               "show_render": m.show_render} for m in obj.modifiers],
                "shape_keys": [{"name": k.name, "relative_key": k.relative_key.name,
                                "value": k.value, "vertices": len(k.data)} for k in keys.key_blocks] if keys else []})

    mapping = []
    for video in snapshot["fbx_metadata"]["videos"]:
        reference = video.get("RelativeFilename") or video.get("Filename") or video.get("FileName")
        expected = reference.replace("\\", "/").rsplit("/", 1)[-1].lower()
        matches = []
        for image in report["images"]:
            # Blender's // prefix is blend-relative, not a Windows UNC share.
            aliases = {p.replace("\\", "/").rsplit("/", 1)[-1].lower()
                       for p in (image["filepath"], image["filepath_raw"], image["name"]) if p}
            aliases.update(p["original_filepath"].replace("\\", "/").rsplit("/", 1)[-1].lower()
                           for p in image["packed_files"] if p["original_filepath"])
            if expected in aliases:
                matches.extend({"image": image["name"], "path": p["path"], "sha256": p["sha256"],
                                "colorspace": image["colorspace"], "alpha_mode": image["alpha_mode"]}
                               for p in image["packed_files"])
        mapping.append({"fbx_reference": reference, "fbx_name": video["name"],
                        "match_count": len(matches), "matches": matches})
    report["fbx_texture_mapping"] = mapping
    face = next((x for x in report["mesh_objects"] if x["object"] == "Face"), None)
    report["face_shape_key_count_including_basis"] = len(face["shape_keys"]) if face else None
    report["face_shape_key_names"] = [x["name"] for x in face["shape_keys"]] if face else []
    report["basis_count"] = sum(x["name"] == "Basis" for x in face["shape_keys"]) if face else None
    report["unique_fbx_texture_mappings"] = sum(x["match_count"] == 1 for x in mapping)
    report["extracted_file_count"] = sum(len(x["packed_files"]) for x in report["images"])
    report["source_unchanged"] = False
    assert_sources_unchanged(snapshot)
    report["source_unchanged"] = True
    report["finished_utc"] = utc_now()
    target = output / "packed_source_manifest.json"
    with target.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print("CINESET_MAOU_PACKED " + json.dumps({"report": str(target),
          "images_extracted": report["extracted_file_count"],
          "fbx_textures_uniquely_mapped": report["unique_fbx_texture_mappings"],
          "face_keys_including_basis": report["face_shape_key_count_including_basis"],
          "source_unchanged": True}))


if __name__ == "__main__":
    main()
