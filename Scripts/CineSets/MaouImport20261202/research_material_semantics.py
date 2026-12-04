"""Read extracted final Blender graph data; never launch Blender/UE or write assets."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ARTIFACTS, ROOT, assert_sources_unchanged, utc_now

MANIFEST = ARTIFACTS / "textures_20261202_205810_502/packed_source_manifest.json"
PLAN = ARTIFACTS / "material_plan01/material_conversion_plan.json"
OUT = ARTIFACTS / "material_strategy01"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def compact_graph(tree):
    incoming = {}
    for link in tree["links"]:
        incoming.setdefault((link["to_node"], link["to_socket"]), []).append(
            {"node": link["from_node"], "output": link["from_socket"]})
    rows = []
    for node in tree["nodes"]:
        row = {k: v for k, v in node.items() if k not in ("inputs", "outputs", "bl_idname")}
        row["inputs"] = {}
        for socket in node["inputs"]:
            if not socket["enabled"]:
                continue
            key = (node["name"], socket["identifier"])
            row["inputs"][socket["identifier"]] = {"display_name": socket["name"],
                "source": incoming[key] if key in incoming else {"constant": socket.get("default_value")}}
        rows.append(row)
    return rows


def main():
    from PIL import Image
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    plan = json.loads(PLAN.read_text(encoding="utf8"))
    assert_sources_unchanged(manifest["source_snapshot"])
    if digest(MANIFEST) != plan["source_manifest_sha256"]:
        raise RuntimeError("Material plan does not refer to this exact source extraction")
    OUT.mkdir(exist_ok=False)
    material_by_name = {x["name"]: x for x in manifest["materials"]}
    custom, mtoon = [], []
    for item in plan["materials"]:
        source = material_by_name[item["source_material"]]
        tree = manifest["node_trees"][source["node_tree"]]
        base = {"name": source["name"], "source_render_method": source["surface_render_method"],
            "two_sided": not source["use_backface_culling"],
            "transparency_overlap": source.get("use_transparency_overlap"),
            "transparent_back": source.get("show_transparent_back"),
            "images": item["images"], "source_properties": source["custom_properties"]}
        if item["mtoon_group_instance_inputs"]:
            base["all_instance_inputs"] = item["mtoon_group_instance_inputs"]
            base["top_level_image_bindings"] = [{"node": n["name"], "image": n["image"],
                "image_sampler": {k:n[k] for k in ("interpolation", "extension", "projection") if k in n}}
                for n in tree["nodes"] if n.get("image")]
            base["top_level_graph"] = compact_graph(tree)
            base["lighting_semantics"] = "Actual active EEVEE MToon group reads multiple Diffuse BSDF results through ShaderToRGB, then combines GI equalization, shade/lit colors, shading shift/toony, matcap, rim and emission. Generic single N dot L is not an established equivalent."
            mtoon.append(base)
        else:
            base["exact_node_graph"] = compact_graph(tree)
            base["linear_color_ramps"] = [n["color_ramp"] for n in tree["nodes"] if "color_ramp" in n]
            base["normal_nodes"] = [n for n in tree["nodes"] if n["type"] == "NORMAL_MAP"]
            base["glossy_nodes"] = [n for n in tree["nodes"] if n["type"] == "BSDF_GLOSSY"]
            custom.append(base)
    textures = []
    for row in plan["textures"]:
        item = dict(row)
        decoded = []
        for file in row["files"]:
            path = Path(file["path"])
            if digest(path) != file["sha256"]:
                raise RuntimeError("Source texture changed")
            with Image.open(path) as image:
                rgba = image.convert("RGBA")
                alpha_histogram = rgba.getchannel("A").histogram()
                decoded.append({"path": str(path), "mode": image.mode, "size": list(image.size),
                    "rgba_extrema": rgba.getextrema(), "decoded_rgba_sha256": hashlib.sha256(rgba.tobytes()).hexdigest().upper(),
                    "alpha_pixel_counts": {"zero": alpha_histogram[0], "partial": sum(alpha_histogram[1:255]), "opaque": alpha_histogram[255]},
                    "file_saved_or_reencoded": False})
        item["decoded_evidence"] = decoded
        textures.append(item)
    strategy = {
        "schema": 1, "kind": "source_faithful_material_research_no_asset_changes", "created_utc": utc_now(),
        "source_manifest": str(MANIFEST), "source_manifest_sha256": digest(MANIFEST),
        "appearance_approved": False, "ue_assets_written": 0, "source_unchanged": True,
        "source_color_management": manifest["color_management"],
        "counts": {"mtoon_materials":len(mtoon), "custom_materials":len(custom),
            "custom_shader_to_rgb_materials":len(custom)-1, "renderer_independent_outline_materials":1,
            "reachable_images":len(textures)},
        "source_families": {"mtoon":mtoon, "custom":custom}, "textures":textures,
        "custom_toon_semantics": {
            "authority":"Exact final manifest node constants/links take precedence over descriptive export stats.",
            "diffuse_input":"White Diffuse BSDF, roughness0, ordinary geometric/shading normal, evaluated by EEVEE ShaderToRGB. Its radiance drives both ColorRamp and separate RGBToBW lit-side mask.",
            "ramp":"Two stored linear-RGB colors at source positions approximately0.56 and0.66; LINEAR RGB interpolation. Keep stored float values, do not convert them from hex a second time.",
            "lit_side_mask":"saturate((RGBToBW(diffuse_radiance)-0.56)*10); retain actual source float constants.",
            "rim":"saturate((LayerWeight.Facing(blend0.5)-0.60)*(1/0.12))*lit_side_mask. Add the exact per-material stored rim color; do not use an unrestricted Fresnel glow.",
            "gloss":"White MULTI_GGX glossy ShaderToRGB; saturate((RGBToBW(gloss_radiance)-0.55)*0.20). Gold/Inset additionally saturate((previous-0.22)*12). Add exact source spec color.",
            "silk":"Only Cloth/Cloth2: T_Maou_Silk_N tangent normal strength0.10 connected only to Glossy Normal; diffuse ramp and rim normal stay unchanged. T_Maou_Silk_M modulates glossy factor by0.8+0.4*mask, followed by clamp. Actual glossy roughness0.55, anisotropy0.0.",
            "alpha":"VeilFront Transparent-to-Emission mix0.95 DITHERED/HASHED; Veil0.90 and VeilSheer0.82 BLENDED, backface/overlap suppression in source. All three have no silk texture/normal nodes in the actual final graph.",
            "outline":"M_Maou_Outline3 Emission RGB(0.0015,0.0018,0.004), strength1, backface culling; this single surface graph is independent of scene lighting. Preserve existing imported outline geometry; do not add geometry."
        },
        "exactly_replicable_subgraphs": [
            "Original texture bytes, dimensions, UV sampling transforms and color/data-space flags; edited face/body/mole/blush/hair/iris must come from final packed images.",
            "Numeric add/multiply/subtract/clamp/linear-ramp operations and fixed linear colors, once the same input quantities and Blender implicit color-to-scalar conversion are supplied.",
            "Independent emissive outline color/strength and source-sidedness, subject to scene display transform.",
            "Source material alpha constants .95/.90/.82 as parameters; not yet identical temporal coverage/sorting."
        ],
        "unresolved": [
            "EEVEE diffuse/GGX radiance including all lights, shadowing, environment and GI cannot be read back as an input to an ordinary opaque UE surface material using an established equivalent API here.",
            "MToon uses multiple diffuse probes, GI equalization and matcap. Its exact graph must be translated/reduced per instance; replacing the family with the custom .56-.66 ramp loses source semantics.",
            "LayerWeight facing, implicit Color-to-Float/explicit RGBToBW luminance, tangent normal basis and backface conventions require matching actual Blender5.2 implementation, not guessed Fresnel/green flips.",
            "Blender Standard display response and UE tone mapper/exposure are different. Material equality alone is not image equality. Controlled preview exposure/display comparison is needed without changing global game settings.",
            "Temporal dither and per-pixel nearest-transparent-surface policy differ; exact veil eye occlusion and stacked-layer motion need measured renders."
        ],
        "minimal_strategy": {
            "recommendation":"Two source families plus one exact unlit outline; share numeric material functions and preserve per-slot parameters. Keep dynamic lighting inputs explicitly unresolved until a reviewed preview is measured.",
            "candidate_only_stages":[
                {"stage":"A exact source data","work":"Import21 verified textures into a new candidate folder with source sRGB/data flags and alpha; create the source numeric/color/UV/ramp functions and one exact outline material. No mesh material reassignment yet.","review":"Pixel-decoded texture evidence, source-constant readback, no unintended compression/channel changes."},
                {"stage":"B representative source graphs","work":"Build isolated swatches for Face, main Cloth, Gold and VeilFront. Use explicit DiffuseRadianceRGB/GlossyRadianceRGB inputs so unsupported lighting is visible in the contract. Translate MToon and custom-toon math separately.","review":"Compare numeric output against source graphs for supplied fixed radiance/view/texture samples before any renderer approximation."},
                {"stage":"C scoped renderer experiment","work":"A supplied-key-direction unlit toon preview is the smallest local experiment but only an acknowledged approximation: shadows/multiple-lights/GI/GGX differ. An engine shading extension is substantially larger; a global postprocess affects other content and does not faithfully cover MToon/translucent per-material semantics.","review":"Require explicit review of lighting differences; do not label preview original-appearance equivalent or replace maps."},
                {"stage":"D veil and display matching","work":"Inspect DitherTemporalAA live function pins or native dithering and measure alpha coverage/eye occlusion at .95, compare .90/.82 nearest-layer behavior, matched camera/light/exposure, still and motion.","review":"Front/q34 face, dark fringe, pale pink skin, mouth mole and gold trim; temporal artifacts and near/far eyes; no global project overrides."}
            ],
            "optimization":"Share functions by source family; constant-fold disabled MToon emission/rim/matcap after proof; keep textures with distinct source color/data roles separate until verified; never decimate model, collapse material slots or alter alpha to save cost."
        },
        "veil_native_dither_caveat": {
            "source_alpha":0.95, "native_property":"UMaterial.DitherOpacityMask requires Masked; do not enable DitheredLODTransition by mistake.",
            "actual_engine_expression":"rawOpacityMask - opacityMaskClipValue + 0.83*blueNoise - 0.5, then clip",
            "implication":"The MaterialTemplate expected-opacity comment assumes noise0..1, but BlueNoiseCommon applies LegacyAdjustement0.83. raw0.95/clip0.5 is not proven95% coverage (uniform-noise approximation gives93.9759%). Default clip value is also not an alpha-preserving setup. No numeric compensation is authorized or applied here.",
            "next":"Use live function graph readback plus sampled visible coverage and source occlusion comparison before choosing the candidate path; keep .95 explicit and record any renderer mapping."
        },
        "project_reuse_findings": {
            "toon_reuse_verified":False,
            "scope":"Independent read-only explorer checked project plugins/source and370 stored M_/MF_/MM_ material binaries; binary strings are supporting evidence, not complete UE graph readback.",
            "blackcat":"/Game/Characters/BlackCat/Materials/MI_BlackCat_Fur references FBXLegacyPhongSurfaceMaterial; not verified toon.",
            "demonking":"/Game/Characters/DemonKing/Materials/M_DemonKing is DefaultLit with BaseColor/Normal_DX/ORM references; not verified toon.",
            "existing_postprocess":"M_PP_StairCatFocus is depth-masked background blur, not toon lighting.",
            "plugins":"No enabled toon/VRM plugin and no project .usf/.ush implementation found; only project plugin AsyncLoadingScreen. Substrate=True does not establish ShaderToRGB parity."
        },
        "local_evidence": [
            {"path":"Scripts/MaouModel/maou_lib.py","lines":[114,134,146,180,238,246,289],"supports":"Actual custom toon source, silk only glossy, veil opacity and depth-writing intent"},
            {"path":"Scripts/MaouModel/step30_base.py","lines":[104,139,185,213],"supports":"Final skin shade/tint/blush/mole and reduced hair shine/desaturated iris edits are packed source evidence"},
            {"path":"Scripts/MaouModel/render_v3.py","lines":[29,42,52,63],"supports":"Standard view transform, world color/strength, sun3.2 and camera-relative light in source review render"},
            {"path":"Engine/Source/Runtime/Engine/Public/Materials/Material.h","lines":[561,573],"supports":"TwoSided and native DitherOpacityMask properties"},
            {"path":"Engine/Source/Runtime/Engine/Private/Materials/MaterialShared.cpp","lines":[2204,2887],"supports":"Native dither only masked and shader define"},
            {"path":"Engine/Shaders/Private/MaterialTemplate.ush","lines":[449,3909,4555,4572],"supports":"Light vector valid only light-function context; masked threshold and dither expected-value caveat"},
            {"path":"Engine/Shaders/Private/BlueNoiseCommon.ush","lines":[19,23,25],"supports":"Actual0.83 noise amplitude, so simple .95 coverage equivalence is unproven"},
            {"path":"Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialTranslator.cpp","lines":[1816],"supports":"Ordinary opaque material cannot use SceneTexture except SingleLayerWater special case"}
        ]
    }
    assert_sources_unchanged(manifest["source_snapshot"])
    with (OUT / "material_strategy.json").open("x", encoding="utf8") as stream:
        json.dump(strategy, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"report":str(OUT/"material_strategy.json"),"counts":strategy["counts"],"assets_written":0,"source_unchanged":True}))


if __name__ == "__main__":
    main()
