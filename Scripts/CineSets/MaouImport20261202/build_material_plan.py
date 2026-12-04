"""Pure JSON/source analysis. Produces a review plan; never imports/edits UE assets."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ARTIFACTS, assert_sources_unchanged, utc_now

MANIFEST = ARTIFACTS / "textures_20261202_205810_502/packed_source_manifest.json"
DESTINATION = ARTIFACTS / "material_plan01"


class Graph:
    def __init__(self, manifest):
        self.trees = manifest["node_trees"]
        self.nodes = {key: {x["name"]: x for x in tree["nodes"]} for key, tree in self.trees.items()}
        self.links = {}
        for key, tree in self.trees.items():
            for link in tree["links"]:
                self.links.setdefault((key, link["to_node"], link["to_socket"]), []).append(link)

    def contexts(self, key, parent=None, caller=None, path="root", depth=0):
        if depth > 16:
            raise ValueError("Recursive/unexpected material group nesting")
        ctx = {"tree": key, "parent": parent, "caller": caller, "path": path}
        yield ctx
        for node in self.nodes[key].values():
            if node.get("group_tree") and not node["mute"]:
                yield from self.contexts(node["group_tree"], ctx, node["name"], path + "/" + node["name"], depth + 1)

    def trace(self, material):
        contexts = list(self.contexts(material["node_tree"]))
        all_outputs = [(ctx, n) for ctx in contexts for n in self.nodes[ctx["tree"]].values()
                       if n["type"] == "OUTPUT_MATERIAL" and n.get("is_active_output")]
        explicit = [(c, n) for c, n in all_outputs if n.get("target") == "EEVEE"]
        selected = explicit or [(c, n) for c, n in all_outputs if n.get("target") == "ALL" and c["parent"] is None]
        if len(selected) != 1:
            raise ValueError("Ambiguous active EEVEE material output: " + material["name"])
        ctx, output = selected[0]
        visited, reachable, constants, issues = set(), {}, [], []

        def input_value(context, node, socket):
            key = (context["tree"], node["name"], socket["identifier"])
            links = self.links.get(key, [])
            if links:
                for link in links:
                    visit(context, link["from_node"], link["from_socket"])
            elif "default_value" in socket:
                constants.append({"instance": context["path"], "node": node["name"],
                    "socket": socket["identifier"], "socket_name": socket["name"], "value": socket["default_value"]})

        def visit(context, name, socket_id=None):
            unique = (context["path"], name, socket_id)
            if unique in visited:
                return
            visited.add(unique)
            node = self.nodes[context["tree"]][name]
            record_key = context["path"] + "::" + name
            reachable[record_key] = {"tree": context["tree"], "instance": context["path"], "node": node}
            if node["mute"]:
                issues.append("Muted node requires internal-link readback: " + record_key)
                return
            if node["type"] == "GROUP_INPUT":
                if context["parent"] is None:
                    raise ValueError("Root group input without caller")
                caller = self.nodes[context["parent"]["tree"]][context["caller"]]
                socket = next((s for s in caller["inputs"] if s["identifier"] == socket_id), None)
                if socket is None:
                    raise ValueError("Group input interface mismatch")
                input_value(context["parent"], caller, socket)
                return
            if node["type"] == "GROUP":
                child = {"tree": node["group_tree"], "parent": context, "caller": name,
                         "path": context["path"] + "/" + name}
                outputs = [n for n in self.nodes[child["tree"]].values() if n["type"] == "GROUP_OUTPUT" and n.get("is_active_output")]
                if len(outputs) != 1:
                    raise ValueError("Ambiguous active group output")
                socket = next((s for s in outputs[0]["inputs"] if s["identifier"] == socket_id), None)
                if socket is None:
                    raise ValueError("Group output interface mismatch")
                input_value(child, outputs[0], socket)
                return
            sockets = [s for s in node["inputs"] if s["enabled"]]
            if node["type"] == "MIX_SHADER":
                factor = next(s for s in sockets if s["identifier"] == "Fac")
                if not factor["linked"] and factor.get("default_value") in (0.0, 1.0):
                    chosen = "Shader" if factor["default_value"] == 0.0 else "Shader_001"
                    sockets = [factor] + [s for s in sockets if s["identifier"] == chosen]
            for socket in sockets:
                input_value(context, node, socket)

        # Trace only the selected material Surface graph; no Cycles/compatibility
        # output or disconnected images are used as look-conversion evidence.
        surface = next(x for x in output["inputs"] if x["identifier"] == "Surface")
        input_value(ctx, output, surface)
        types = Counter(x["node"]["type"] for x in reachable.values())
        images = sorted({x["node"]["image"] for x in reachable.values() if x["node"].get("image")})
        dynamic = [{"instance": x["instance"], "name": x["node"]["name"], "type": x["node"]["type"]}
                   for x in reachable.values() if x["node"]["type"] in
                   ("SHADERTORGB", "BSDF_DIFFUSE", "BSDF_GLOSSY", "LIGHT_PATH", "NEW_GEOMETRY", "LAYER_WEIGHT")]
        return {"selected_output": {"tree": ctx["tree"], "instance": ctx["path"], "node": output["name"], "target": output["target"]},
                "excluded_outputs": [{"tree": c["tree"], "node": n["name"], "target": n["target"]}
                                     for c, n in all_outputs if (c, n) != (ctx, output)],
                "reachable_node_count": len(reachable), "reachable_type_counts": dict(types),
                "reachable_images": images, "renderer_dependent_nodes": dynamic,
                "reachable_nodes": list(reachable.values()), "constants": constants, "issues": issues}


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    assert_sources_unchanged(manifest["source_snapshot"])
    if manifest["scene_render_engine"] != "BLENDER_EEVEE":
        raise ValueError("Source render engine changed")
    DESTINATION.mkdir(exist_ok=False)
    graph = Graph(manifest)
    materials = {x["name"]: x for x in manifest["materials"]}
    image_by_name = {x["name"]: x for x in manifest["images"]}
    rows = []
    all_images = set()
    full_graphs = {}
    for name in manifest["source_snapshot"]["fbx_metadata"]["material_names"]:
        material = materials[name]
        traced = graph.trace(material)
        all_images.update(traced["reachable_images"])
        full_graphs[name] = traced
        source_tree = manifest["node_trees"][material["node_tree"]]
        mtoon = [n for n in source_tree["nodes"] if n.get("group_tree", "").endswith("MToon 1.0 Output Revision 1")]
        mtoon_inputs = [{"name": s["name"], "identifier": s["identifier"], "linked": s["linked"], "value": s.get("default_value")}
                        for n in mtoon for s in n["inputs"] if s["identifier"] != "__extend__"]
        alpha = [x for x in traced["constants"] if x["socket"] == "Fac" and
                 any(y["node"]["name"] == x["node"] and y["node"]["type"] == "MIX_SHADER" for y in traced["reachable_nodes"])]
        blockers = list(traced["issues"])
        if traced["reachable_type_counts"].get("SHADERTORGB"):
            blockers.append("ShaderToRGB reads Blender EEVEE lighting/BSDF results. No equivalent node exists in the inspected ordinary UE surface-material API; exact lighting conversion is not established.")
        if name == "M_Maou_VeilFront":
            blockers.append("Preserve alpha0.95 and depth-writing coverage. A masked+DitherTemporalAA candidate is only a proposed implementation; TAA coverage/eye occlusion must be visually matched, not claimed identical to Blender HASHED.")
        if material["surface_render_method"] == "BLENDED":
            blockers.append("Blender transparency overlap/back-face sorting policy differs from UE translucency; compare overlapping veil layers in motion.")
        rows.append({"source_material": name, "source_tree": material["node_tree"],
            "selected_output": traced["selected_output"], "excluded_outputs": traced["excluded_outputs"],
            "reachable_node_count": traced["reachable_node_count"], "reachable_type_counts": traced["reachable_type_counts"],
            "images": traced["reachable_images"], "source_custom_properties": material["custom_properties"],
            "source_diffuse_display_color_not_final_shader": material["diffuse_color"],
            "source_surface_render_method": material["surface_render_method"],
            "two_sided_from_source_culling": not material["use_backface_culling"],
            "source_transparency_overlap": material.get("use_transparency_overlap"),
            "source_show_transparent_back": material.get("show_transparent_back"),
            "mtoon_group_instance_inputs": mtoon_inputs, "shader_mix_alpha_constants": alpha,
            "conversion_blockers": blockers, "exact_surface_conversion_ready": not blockers,
            "adoption": "candidate-only; no existing map/material replacement"})
    textures = []
    for name in sorted(all_images):
        image = image_by_name[name]
        files = image["packed_files"] or [{"path": image["filepath"], "sha256": next(
            x["sha256"] for x in manifest["source_snapshot"]["files"] if x["path"] == image["filepath"])}]
        for item in files:
            path = Path(item["path"])
            if hashlib.sha256(path.read_bytes()).hexdigest().upper() != item["sha256"]:
                raise ValueError("Source/staged texture changed: " + str(path))
        textures.append({"name": name, "files": files, "source_colorspace": image["colorspace"],
            "source_alpha_mode": image["alpha_mode"], "dimensions": image["size"],
            "proposed_ue_srgb": image["colorspace"] == "sRGB" if image["colorspace"] in ("sRGB", "Non-Color") else None,
            "texture_adjustments": "none; retain raw packed bytes, alpha, UVs and edited skin/hair/iris",
            "normal_conversion": "No automatic green flip or normal compression until source tangent convention is verified"})
    plan = {"schema": 1, "kind": "reviewable_material_conversion_plan_no_asset_mutations", "created_utc": utc_now(),
        "source_manifest": str(MANIFEST), "source_manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest().upper(),
        "source_eevee_selection": "Unique active EEVEE-target output in each material/group instance; otherwise root active ALL output. Cycles/compatibility branches are excluded. Only connected Surface nodes are traced; constant0/1 MixShader branches are pruned.",
        "source_image_policy": "Current final packed images only; original VRM is not a substitute. Face/Body texture edits preserve mole/blush/tint and Hair/Iris edits.",
        "materials": rows, "textures": textures,
        "ue_local_api_evidence": {
            "MaterialEditingLibrary.h": "CreateMaterialExpression168, ConnectMaterialProperty232, ConnectMaterialExpressions242, RecompileMaterial267 returns compile errors",
            "Materials/Material.h": "opacity_mask_clip_value536, two_sided561, blend_mode/shading_model properties; no ShaderToRGB conversion provided",
            "Engine/Texture.h": "compression_none1332, flip_green_channel1391, mip_gen_settings1427, compression_settings1512, srgb1573",
            "DitherTemporalAA": "/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA exists on disk; live function inputs/output must be inspected before graph construction"},
        "concrete_next_batches": [
            {"batch": "texture_candidate", "scope": "new candidate/Textures only", "count": len(textures),
             "settings": "sRGB matches source metadata; retain original dimensions and alpha; no brightness/color changes; exact RGBA decode validation before evaluating compression"},
            {"batch": "material_review_candidate", "scope": "new candidate/Materials only; separate reviewed script",
             "count": len(rows), "gate": "Source graph math/texture/alpha may be translated. Renderer-dependent ShaderToRGB/toon/rim/gloss must have an explicit reviewed approximation or remain blocked; never silently use generic PBR defaults."},
            {"batch": "isolated_visual_review", "scope": "new candidate preview only",
             "checks": ["match step44 face reference: dark fringe/veil hides eyes, pale pink skin, mouth mole, gold edge",
                        "veil_front opacity0.95 with depth occlusion", "silk/gloss/rim response under matched views/lights",
                        "sleep/wake and locomotion deformation; no original map/sequence edits"]}],
        "source_unchanged": True, "ue_assets_written": 0, "appearance_equivalence_claimed": False}
    for name, data in (("material_conversion_plan.json", plan), ("reachable_eevee_graphs.json", full_graphs)):
        with (DESTINATION / name).open("x", encoding="utf8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"plan": str(DESTINATION / "material_conversion_plan.json"), "materials": len(rows),
        "reachable_textures": len(textures), "shader_to_rgb_materials": sum(bool(x["reachable_type_counts"].get("SHADERTORGB")) for x in rows),
        "assets_written": 0}))


if __name__ == "__main__":
    main()
