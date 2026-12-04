"""Read-only source inventory for the isolated Maou candidate.

No Blender dependency and no writes to SourceArt or Content. FBX metadata is read
without decompressing vertex/key arrays; this is not a substitute for UE readback.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import struct

ROOT = Path(r"C:\Users\whghk\Catrun")
SOURCE = ROOT / "SourceArt/Maou"
FBX = SOURCE / "Export/SK_Maou_v3.fbx"
EXPECTED_FBX_SHA256 = "82C99C423819EF6FAF96B20004C673F9CE2E8DEE52E80E1693E00AF16B24F105"
EXPECTED_BLEND_SHA256 = "B4B199EDB9CD0E9A6346257444760C4D3FBDE71FFE24B6A9A36165F99C3D2108"
ARTIFACTS = ROOT / "Saved/AgentCollaboration/20261202/maou_import"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def decode_import_tag(raw, class_name, possible_match=False):
    """Unrelated malformed Font metadata is advisory; geometry remains strict."""
    try:
        rows = json.loads(raw)
        if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
            raise ValueError("AssetImportData tag is not an array of source records")
        return rows, None
    except (ValueError, TypeError) as exc:
        if class_name in ("Font", "FontFace") and not possible_match:
            return [], repr(exc)
        raise


def file_fingerprint(path):
    path = Path(path).resolve(strict=True)
    before = path.stat()
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
            md5.update(block)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError("Source changed during fingerprint: " + str(path))
    return {"path": str(path), "size": after.st_size,
            "mtime_ns": after.st_mtime_ns, "sha256": sha.hexdigest().upper(),
            "md5": md5.hexdigest().upper()}


def read_fbx_metadata(path):
    """Parse FBX 7.x scalar metadata, skipping bulk arrays with bounds checks."""
    blob = Path(path).read_bytes()
    if blob[:23] != b"Kaydara FBX Binary  \x00\x1a\x00":
        raise ValueError("Expected binary FBX")
    version = struct.unpack_from("<I", blob, 23)[0]
    header = "<QQQB" if version >= 7500 else "<IIIB"
    header_size = struct.calcsize(header)
    scalar = {"Y": "<h", "C": "<?", "I": "<i", "F": "<f", "D": "<d", "L": "<q"}

    def node(offset, limit, depth=0):
        if depth > 128 or offset + header_size > limit:
            raise ValueError("Invalid FBX node bounds/depth")
        end, count, prop_size, name_len = struct.unpack_from(header, blob, offset)
        if end == count == prop_size == name_len == 0:
            return None, offset + header_size
        pos = offset + header_size
        if not (pos + name_len + prop_size <= end <= limit):
            raise ValueError("Invalid FBX node extent")
        name = blob[pos:pos + name_len].decode("utf8", "replace")
        pos += name_len
        prop_end = pos + prop_size
        props = []
        for _ in range(count):
            if pos >= prop_end:
                raise ValueError("Invalid FBX property count")
            kind = chr(blob[pos])
            pos += 1
            if kind in scalar:
                fmt = scalar[kind]
                size = struct.calcsize(fmt)
                if pos + size > prop_end:
                    raise ValueError("Truncated scalar")
                props.append(struct.unpack_from(fmt, blob, pos)[0])
                pos += size
            elif kind in ("S", "R"):
                if pos + 4 > prop_end:
                    raise ValueError("Truncated string header")
                size = struct.unpack_from("<I", blob, pos)[0]
                pos += 4
                if pos + size > prop_end:
                    raise ValueError("Truncated string")
                props.append(blob[pos:pos + size].decode("utf8", "replace") if kind == "S" else {"raw_bytes": size})
                pos += size
            elif kind in "fdilbc":
                if pos + 12 > prop_end:
                    raise ValueError("Truncated array header")
                length, encoding, byte_count = struct.unpack_from("<III", blob, pos)
                pos += 12
                if pos + byte_count > prop_end:
                    raise ValueError("Truncated array")
                props.append({"array_type": kind, "length": length, "encoding": encoding, "bytes": byte_count})
                pos += byte_count
            else:
                raise ValueError("Unknown FBX property type " + kind)
        if pos != prop_end:
            raise ValueError("FBX property extent mismatch")
        children = []
        while pos < end:
            child, pos = node(pos, end, depth + 1)
            if child is None:
                if pos != end:
                    raise ValueError("FBX null record before node end")
                break
            children.append(child)
        return {"name": name, "props": props, "children": children}, end

    roots, pos = [], 27
    while pos + header_size <= len(blob):
        item, pos = node(pos, len(blob))
        if item is None:
            break
        roots.append(item)
    objects = next((x["children"] for x in roots if x["name"] == "Objects"), [])
    if not objects:
        raise ValueError("FBX Objects section missing")
    counts = Counter(x["name"] for x in objects)
    subtypes = Counter(x["name"] + "/" + str(x["props"][2]) for x in objects if len(x["props"]) >= 3)
    videos, materials, shapes, bones = [], [], [], []
    embedded = 0
    def text_name(x):
        return str(x["props"][1]).split("\x00", 1)[0]
    for obj in objects:
        if obj["name"] == "Material":
            materials.append(text_name(obj))
        if obj["name"] == "Geometry" and obj["props"][2] == "Shape":
            shapes.append(text_name(obj))
        if obj["name"] == "Model" and obj["props"][2] == "LimbNode":
            bones.append(text_name(obj))
        if obj["name"] == "Video":
            row = {"name": text_name(obj)}
            for child in obj["children"]:
                if child["name"].lower() in ("filename", "relativefilename"):
                    row[child["name"]] = str(child["props"][0])
                if child["name"] == "Content":
                    embedded += 1
            raw = row.get("RelativeFilename") or row.get("Filename") or row.get("FileName")
            if raw:
                reference = Path(raw)
                if not reference.is_absolute():
                    reference = Path(path).parent / reference
                # Read file existence only; never create/copy the referenced texture.
                row["resolved_path"] = str(reference.resolve())
                row["exists"] = reference.is_file()
            else:
                row["exists"] = False
            videos.append(row)
    return {"version": version, "object_counts": dict(counts), "subtype_counts": dict(subtypes),
            "material_names": materials, "bone_names": bones, "shape_names": shapes,
            "videos": videos, "embedded_content_nodes": embedded,
            "missing_external_textures": [x for x in videos if not x["exists"]]}


def source_snapshot():
    stats_path = SOURCE / "Export/SK_Maou_v3_stats.json"
    manifest_path = SOURCE / "Export/Anim/A_Maou_manifest.json"
    stats = json.loads(stats_path.read_text(encoding="utf8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    motions = manifest["motions"]
    if len(motions) != 17 or len({m["name"] for m in motions}) != 17:
        raise ValueError("Expected 17 unique manifest motions")
    if manifest["fps"] != 30 or manifest["in_place"] is not True:
        raise ValueError("Animation source contract changed")
    paths = [FBX, SOURCE / "Blender/Maou_33_Final.blend", stats_path, manifest_path,
             SOURCE / "Export/SK_Maou_v3_rig.json",
             SOURCE / "Textures/T_Maou_Silk_N.png", SOURCE / "Textures/T_Maou_Silk_M.png",
             ROOT / "Scripts/MaouModel/step33_final.py", ROOT / "Scripts/MaouModel/maou_lib.py",
             ROOT / "Scripts/MaouModel/step30_base.py"]
    anim_root = (SOURCE / "Export/Anim").resolve(strict=True)
    for motion in motions:
        if not re.fullmatch(r"A_Maou_[A-Za-z0-9_]+", motion["name"]):
            raise ValueError("Unexpected animation name")
        path = Path(motion["fbx"]).resolve(strict=True)
        if path.parent != anim_root or path.name != motion["name"] + ".fbx":
            raise ValueError("Animation path outside exact manifest directory/name")
        paths.append(path)
    files = [file_fingerprint(p) for p in paths]
    model = files[0]
    if model["sha256"] != EXPECTED_FBX_SHA256:
        raise ValueError("Pinned source FBX changed")
    if files[1]["sha256"] != EXPECTED_BLEND_SHA256:
        raise ValueError("Pinned final blend changed; artist may be editing")
    alpha = stats["ue_materials"]["materials"]["M_Maou_VeilFront"]["opacity"]
    if abs(alpha - 0.95) > 0.000001:
        raise ValueError("VeilFront must preserve user-approved opacity 0.95")
    fbx = read_fbx_metadata(FBX)
    if file_fingerprint(FBX)["sha256"] != model["sha256"]:
        raise ValueError("FBX changed during metadata scan")
    return {"files": files, "fbx_metadata": fbx, "stats": stats, "animation_manifest": manifest,
            "expectations": {"document_bones": 203, "document_shape_keys": 58,
                             "actual_fbx_bones": len(fbx["bone_names"]),
                             "actual_fbx_shapes": len(fbx["shape_names"]),
                             "source_height_cm": stats["height_m"] * 100,
                             "source_triangles": stats["export_tris"], "animation_count": 17,
                             "veil_front_opacity": 0.95},
            "material_blockers": [
                "FBX external image references are missing; extract current packed images from final blend into isolated staging.",
                "Original VRM textures omit final skin tint/blush/mole/hair/iris edits; do not substitute them.",
                "Stats generic PBR hints differ from actual soft_toon node graph (cloth roughness 0.55 / silk 0.10).",
                "VeilFront uses DITHERED/HASHED depth-writing at alpha 0.95; blanket Translucent conversion is unverified.",
                "Outline modifiers are disabled for FBX but material slots remain; do not invent outline geometry/shader.",
                "Source artist ownership release and whole-model visual acceptance have not been established."
            ],
            "shape_count_note": "FBX contains 57 Shape objects/channels; documentation says 58 shape keys. Basis inclusion is a hypothesis until blend readback."}


def assert_sources_unchanged(snapshot):
    for record in snapshot["files"]:
        current = file_fingerprint(record["path"])
        if current["sha256"] != record["sha256"]:
            raise RuntimeError("Source changed after preflight: " + record["path"])


def write_report(report, name="maou_preflight_report.json"):
    run = os.environ.get("CINESET_RUN")
    label = Path(run).name if run else "local_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", label):
        raise ValueError("Unsafe run label")
    folder = ARTIFACTS / label
    folder.mkdir(parents=True, exist_ok=True)
    result = folder / name
    with result.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return result
