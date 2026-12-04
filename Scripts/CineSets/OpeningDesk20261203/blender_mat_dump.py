"""Read-only: dump Maou material -> main color image / colors / alpha. Saves nothing to the blend."""
import bpy, json, sys

out = sys.argv[sys.argv.index("--") + 1]


def upstream_images(sock, seen=None):
    seen = seen or set()
    res = []
    for l in sock.links:
        n = l.from_node
        if n.name in seen:
            continue
        seen.add(n.name)
        if n.type == "TEX_IMAGE" and n.image:
            res.append(n.image.name)
        for s in n.inputs:
            res += upstream_images(s, seen)
    return res


def val(s):
    try:
        v = s.default_value
        return [round(x, 4) for x in v] if hasattr(v, "__len__") else round(float(v), 4)
    except Exception:
        return None


mats = {}
for ob in bpy.data.objects:
    if ob.type != "MESH":
        continue
    for slot in ob.material_slots:
        m = slot.material
        if not m or m.name in mats:
            continue
        d = {"objects": [], "blend": getattr(m, "blend_method", None), "surface_render_method": getattr(m, "surface_render_method", None),
             "backface": not m.use_backface_culling, "diffuse": [round(x, 4) for x in m.diffuse_color], "groups": [], "images": []}
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    d["images"].append({"node": n.name, "image": n.image.name, "cs": n.image.colorspace_settings.name})
                if n.type in ("GROUP", "BSDF_PRINCIPLED", "EMISSION", "BSDF_DIFFUSE"):
                    g = {"node": n.name, "type": n.type, "tree": n.node_tree.name if n.type == "GROUP" and n.node_tree else None, "inputs": {}}
                    for s in n.inputs:
                        if s.name in ("Lit Color", "Lit Color Texture Color", "Lit Color Alpha", "Lit Color Texture Alpha", "Shade Color",
                                      "Base Color", "Color", "Alpha", "Alpha Mode", "Alpha Cutoff", "Emission Color", "Emissive Factor", "Metallic", "Roughness") \
                                or s.type == "RGBA":
                            g["inputs"][s.name] = {"linked": s.is_linked, "value": val(s), "images": upstream_images(s) if s.is_linked else []}
                    d["groups"].append(g)
        mats[m.name] = d
    for slot in ob.material_slots:
        if slot.material:
            mats[slot.material.name]["objects"].append(ob.name)
json.dump(mats, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("MATDUMP_OK", len(mats))
