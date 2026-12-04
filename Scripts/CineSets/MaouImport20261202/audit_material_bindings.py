"""Audit final FBX/material metadata; read-only inputs, no UE/bpy or asset writes.

The sole output is a new material_binding01 JSON report. FBX parsing uses the
installed Blender add-on's pure-Python parser, never Blender or its live scene.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_animation_units import parser, decode, PARSER
from build_material_plan import Graph
from maou_common import ROOT, ARTIFACTS, utc_now

MANIFEST = ARTIFACTS / "textures_20261202_205810_502/packed_source_manifest.json"
STRUCTURAL = ARTIFACTS / "maou_structural03/maou_import_report.json"
READBACK = ARTIFACTS / "maou_verify01/maou_verify_report.json"
FBX = ROOT / "SourceArt/Maou/Export/SK_Maou_v3.fbx"
DESTINATION = ARTIFACTS / "material_binding01"
# Full source hash is deliberately pinned rather than accepting the current file.
FBX_SHA = "82C99C423819EF6FAF96B20004C673F9CE2E8DEE52E80E1693E00AF16B24F105"
MANIFEST_SHA = "1D8556D091F2D4BC07ABFCE55963136A7BDF34494EAB87E08B0D2120070904F1"
EXPECTED_UNUSED = {"N00_001_01_Shoes_01_CLOTH (Instance)", "M_Maou_Outline3"}


def fingerprint(path):
    path = Path(path)
    stat = path.stat()
    return {"path": str(path), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest().upper()}


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf8")).hexdigest().upper()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def audit_fbx(module):
    tree, version = module.parse(str(FBX))
    objects = next(x for x in tree.elems if x.id == b"Objects").elems
    connections = next(x for x in tree.elems if x.id == b"Connections").elems
    by_id = {x.props[0]: x for x in objects if x.props}
    materials = [x for x in objects if x.id == b"Material"]
    catalog = [decode(x.props[1]) for x in materials]
    require(len(catalog) == len(set(catalog)) == 21, "Unexpected material catalog")
    material_ids = {x.props[0]: decode(x.props[1]) for x in materials}
    incoming, outgoing = {}, {}
    for link in connections:
        if link.props[0] == b"OO":
            incoming.setdefault(link.props[2], []).append(link.props[1])
            outgoing.setdefault(link.props[1], []).append(link.props[2])
    polygons, triangles = Counter({x: 0 for x in catalog}), Counter({x: 0 for x in catalog})
    geometry_rows = []
    for geometry in objects:
        if geometry.id != b"Geometry" or geometry.props[2] != b"Mesh":
            continue
        models = [by_id[x] for x in outgoing.get(geometry.props[0], [])
                  if x in by_id and by_id[x].id == b"Model"]
        require(len(models) == 1, "Instanced or unbound geometry needs explicit analysis")
        model = models[0]
        slots = [material_ids[x] for x in incoming.get(model.props[0], []) if x in material_ids]
        require(slots and len(slots) == len(set(slots)), "Missing or duplicate local material connections")
        layers = [x for x in geometry.elems if x.id == b"LayerElementMaterial"]
        require(len(layers) == 1 and layers[0].props == [0], "Multiple/nonzero material layers need review")
        fields = {x.id: x.props[0] for x in layers[0].elems if x.props}
        require(fields[b"ReferenceInformationType"] == b"IndexToDirect", "Unsupported material reference mode")
        poly_indices = next(x.props[0] for x in geometry.elems if x.id == b"PolygonVertexIndex")
        polygon_sizes, count = [], 0
        for index in poly_indices:
            count += 1
            if index < 0:
                require(count >= 3, "Degenerate source polygon")
                polygon_sizes.append(count)
                count = 0
        require(count == 0, "Unterminated FBX polygon")
        local_indices = list(fields[b"Materials"])
        if fields[b"MappingInformationType"] == b"AllSame":
            require(len(local_indices) == 1, "Invalid AllSame material index array")
            assigned = local_indices * len(polygon_sizes)
        else:
            require(fields[b"MappingInformationType"] == b"ByPolygon", "Unsupported material mapping mode")
            require(len(local_indices) == len(polygon_sizes), "Material/polygon array length mismatch")
            assigned = local_indices
        local_polygons, local_triangles = Counter(), Counter()
        for material_index, vertices in zip(assigned, polygon_sizes):
            require(0 <= material_index < len(slots), "FBX polygon material index out of range")
            name = slots[material_index]
            local_polygons[material_index] += 1
            local_triangles[material_index] += vertices - 2
            polygons[name] += 1
            triangles[name] += vertices - 2
        geometry_rows.append({"geometry": decode(geometry.props[1]), "model": decode(model.props[1]),
            "geometry_id": geometry.props[0], "model_id": model.props[0],
            "mapping": decode(fields[b"MappingInformationType"]), "reference": "IndexToDirect",
            "polygon_count": len(polygon_sizes), "triangle_count_n_minus_2": sum(x - 2 for x in polygon_sizes),
            "local_slots": [{"local_slot": i, "source_material": name,
                             "polygon_count": local_polygons[i], "triangle_count_n_minus_2": local_triangles[i]}
                            for i, name in enumerate(slots)]})
    unused = {name for name in catalog if polygons[name] == 0}
    require(unused == EXPECTED_UNUSED, "Source unused-material set changed")
    require(sum(triangles.values()) == 158188, "Unexpected triangulated source count")
    return catalog, polygons, triangles, geometry_rows, version


def main():
    require(not DESTINATION.exists(), "Refusing to replace an existing audit run")
    started = utc_now()
    inputs_before = {str(p): fingerprint(p) for p in (MANIFEST, STRUCTURAL, READBACK, FBX)}
    require(inputs_before[str(MANIFEST)]["sha256"] == MANIFEST_SHA, "Packed manifest changed")
    require(inputs_before[str(FBX)]["sha256"] == FBX_SHA, "Final mesh FBX changed")
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    structural = json.loads(STRUCTURAL.read_text(encoding="utf8"))
    readback = json.loads(READBACK.read_text(encoding="utf8"))
    require(manifest["scene_render_engine"] == "BLENDER_EEVEE", "Source renderer changed")
    catalog, polygons, triangles, geometries, fbx_version = audit_fbx(parser())
    require(catalog == manifest["source_snapshot"]["fbx_metadata"]["material_names"], "Manifest/FBX catalog order mismatch")
    active = [name for name in catalog if polygons[name] > 0]
    slots = structural["mesh"]["material_slots"]
    require(len(active) == 19, "Expected 19 used source materials")
    require([x["slot"] for x in slots] == active, "UE imported slot order/name differs from used FBX catalog")
    require(readback["mesh"]["material_slots"] == slots, "Fresh readback slot metadata differs")
    require(all(x["material"] is None for x in slots), "Material assignment was added; this report must be revised")
    require(structural["source_unchanged"] and readback["source_unchanged"], "Prior report source guards failed")
    require(readback["candidate_files_unchanged"] and readback["protected_maps_unchanged"], "Prior readback preservation failed")
    graph = Graph(manifest)
    materials = {x["name"]: x for x in manifest["materials"]}
    images = {x["name"]: x for x in manifest["images"]}
    traces = {name: graph.trace(materials[name]) for name in catalog}
    all_images = sorted({image for traced in traces.values() for image in traced["reachable_images"]})
    active_images = sorted({image for name in active for image in traces[name]["reachable_images"]})
    texture_rows = {}
    source_files = {str(Path(x["path"])): x for x in manifest["source_snapshot"]["files"]}
    for name in all_images:
        source = images[name]
        records = source["packed_files"]
        origin = "exact_original_packed_bytes"
        if not records:
            records = [source_files[str(Path(source["filepath"]))]]
            origin = "external_final_source_texture"
        files = []
        for record in records:
            path = Path(record["path"])
            current = fingerprint(path)
            require(current["sha256"] == record["sha256"], "Texture bytes changed: " + name)
            if origin == "exact_original_packed_bytes":
                require(record["exact_original_packed_bytes"], "Packed extraction provenance missing")
            inputs_before[str(path)] = current
            files.append(current)
        texture_rows[name] = {"image": name, "files": files, "origin": origin,
            "dimensions": source["size"], "channels": source["channels"],
            "source_color_space": source["colorspace"], "source_alpha_mode": source["alpha_mode"],
            "used_by_active_materials": [n for n in active if name in traces[n]["reachable_images"]],
            "used_by_catalog_materials": [n for n in catalog if name in traces[n]["reachable_images"]],
            "conversion_applied": False}
    rows = []
    for catalog_index, name in enumerate(catalog):
        source, traced = materials[name], traces[name]
        require(not traced["issues"], "Unresolved graph traversal: " + name)
        image_nodes = []
        for item in traced["reachable_nodes"]:
            node = item["node"]
            if not node.get("image"):
                continue
            reachable_names = {x["node"]["name"] for x in traced["reachable_nodes"]
                               if x["instance"] == item["instance"] and x["tree"] == item["tree"]}
            links = [x for x in manifest["node_trees"][item["tree"]]["links"]
                     if x["from_node"] == node["name"] and x["to_node"] in reachable_names]
            image_nodes.append({"tree": item["tree"], "instance": item["instance"], "node": node["name"],
                "image": node["image"], "source_interpolation": node.get("interpolation"),
                "source_extension": node.get("extension"), "source_projection": node.get("projection"),
                "outgoing_links_with_reachable_target": links})
        # Preserve exact mix-node context and factor; do not infer alpha from UI
        # diffuse_color or silently interpret a texture's channel-packed alpha.
        mixes = [{"tree": x["tree"], "instance": x["instance"], "node": x["node"]["name"],
                  "factor": [s for s in x["node"]["inputs"] if s["identifier"] == "Fac"]}
                 for x in traced["reachable_nodes"] if x["node"]["type"] == "MIX_SHADER"]
        rows.append({"fbx_catalog_index": catalog_index, "source_material": name,
            "used_by_polygons": polygons[name] > 0, "ue_slot_index": active.index(name) if name in active else None,
            "ue_imported_slot_name": name if name in active else None,
            "polygon_count": polygons[name], "triangle_count_n_minus_2": triangles[name],
            "geometry_slot_bindings": [{"geometry": g["geometry"], "model": g["model"], **s}
                for g in geometries for s in g["local_slots"] if s["source_material"] == name],
            "source_graph": {"tree": source["node_tree"], "selected_output": traced["selected_output"],
                "reachability_scope": "Connected Surface graph from selected EEVEE output; direct constant MixShader factors pruned. Upstream computed constant factors are not evaluated, so image/node reachability is conservative, not proof of per-pixel contribution.",
                "excluded_outputs": traced["excluded_outputs"], "reachable_trace_sha256": canonical_sha(traced),
                "reachable_node_count": traced["reachable_node_count"],
                "reachable_type_counts": traced["reachable_type_counts"],
                "renderer_dependent_nodes": traced["renderer_dependent_nodes"],
                "image_node_bindings": image_nodes, "mix_shader_factors": mixes},
            "source_transparency": {key: source.get(key) for key in
                ("surface_render_method", "blend_method", "use_backface_culling", "use_transparency_overlap",
                 "show_transparent_back", "alpha_threshold")},
            "source_custom_properties": source["custom_properties"],
            "textures": [texture_rows[image] for image in traced["reachable_images"]],
            "renderer_conversion_implemented": False,
            "preservation_rule": "Retain catalog metadata; do not invent polygons/slots for unused materials" if name not in active
                                 else "Preserve source name, UE slot index, textures, alpha and graph; no material assigned"})
    inputs_after = {path: fingerprint(path) for path in inputs_before}
    require(inputs_after == inputs_before, "Read-only input preservation check failed")
    report = {"schema": 1, "kind": "read_only_fbx_material_binding_audit", "started_utc": started,
        "finished_utc": utc_now(), "status": "pass", "ue_executed": False, "blender_executed": False,
        "assets_written": 0, "appearance_verified": False, "material_conversion_implemented": False,
        "fbx": str(FBX), "fbx_version": fbx_version, "pure_parser_module": str(PARSER / "parse_fbx.py"),
        "packed_manifest": str(MANIFEST), "structural_report": str(STRUCTURAL), "fresh_readback_report": str(READBACK),
        "ue_slot_evidence_scope": "Previously saved UE structural/fresh-readback reports; no live asset loading in this audit",
        "counts": {"material_catalog": len(catalog), "active_materials_and_ue_slots": len(active),
                   "unused_catalog_materials": len(catalog) - len(active), "geometries": len(geometries),
                   "polygons": sum(polygons.values()), "triangles_n_minus_2": sum(triangles.values()),
                   "catalog_reachable_images": len(all_images), "active_reachable_images": len(active_images)},
        "checks": {"fbx_manifest_catalog_order_exact": True, "active_ue_slot_names_and_order_exact": True,
                   "structural_and_fresh_readback_slots_exact": True, "all_ue_material_interfaces_unassigned": True,
                   "unused_materials_exact": True, "input_bytes_and_metadata_unchanged": True,
                   "texture_checksums_match_manifest": True},
        "active_slot_order": active, "unused_catalog_materials": sorted(EXPECTED_UNUSED),
        "materials": rows, "textures": list(texture_rows.values()), "geometry_material_layers": geometries,
        "fbx_compatibility_texture_mapping": manifest["fbx_texture_mapping"],
        "fbx_texture_mapping_scope": "Legacy exported reference mapping retained as evidence; actual EEVEE reachable graph determines material texture use",
        "inputs_before": list(inputs_before.values()), "inputs_after": list(inputs_after.values()),
        "limits": ["No style conversion or material assignment is implemented/approved.",
                   "19 used materials still depend on EEVEE ShaderToRGB; current UE candidate has placeholder materials.",
                   "Material catalog count21 is not a requirement to create21 UE slots or extra outline geometry.",
                   "Hash checks establish texture byte identity, not rendered color/coverage equivalence.",
                   "Graph traversal conservatively includes branches whose MixShader factor is computed by upstream nodes, including MToon Is Outline=false. It is not an exact per-pixel contribution analysis.",
                   "Previously verified source blend is not reopened or altered in this audit."]}
    DESTINATION.mkdir(exist_ok=False)
    output = DESTINATION / "material_binding_report.json"
    with output.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "pass", "report": str(output), "sha256": fingerprint(output)["sha256"],
                      "counts": report["counts"], "assets_written": 0}))


if __name__ == "__main__":
    main()
