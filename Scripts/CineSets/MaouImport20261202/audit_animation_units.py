"""Read original FBX bytes with Blender's pure parser; no bpy/UE/process launch."""
import bisect
import importlib
import json
import math
from pathlib import Path
import sys
import types

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ROOT, ARTIFACTS, source_snapshot, assert_sources_unchanged, utc_now

PARSER = Path("C:/Program Files/Blender Foundation/Blender 5.2/5.2/scripts/addons_core/io_scene_fbx")
TICKS_PER_SECOND = 46186158000


def parser():
    # Avoid addon __init__ importing bpy; these three bundled parser modules are
    # deliberately pure Python (also used by Blender's command-line fbx2json).
    package = types.ModuleType("io_scene_fbx")
    package.__path__ = [str(PARSER)]
    sys.modules["io_scene_fbx"] = package
    return importlib.import_module("io_scene_fbx.parse_fbx")


def decode(value):
    return value.decode("utf8").split("\x00", 1)[0] if isinstance(value, bytes) else value


def properties(node):
    return {decode(p.props[0]): list(p.props[4:]) for c in node.elems if c.id == b"Properties70" for p in c.elems}


def read_clip(module, motion, source_bones):
    tree, version = module.parse(motion["fbx"])
    objects = next(x for x in tree.elems if x.id == b"Objects").elems
    connections = next(x for x in tree.elems if x.id == b"Connections").elems
    by_id = {x.props[0]:x for x in objects if x.props}
    models = {decode(x.props[1]):x for x in objects if x.id == b"Model"}
    by_target = {}
    for link in connections:
        by_target.setdefault(link.props[2], []).append(link.props)
    globals = properties(next(x for x in tree.elems if x.id == b"GlobalSettings"))
    if globals["UnitScaleFactor"] != [1.0]:
        raise RuntimeError("Unexpected source FBX unit")
    armature = properties(models["Armature"])
    if armature["Lcl Scaling"] != [100.0,100.0,100.0]:
        raise RuntimeError("Unexpected Armature scale")
    if set(source_bones) != {name for name,node in models.items() if node.props[2] == b"LimbNode"}:
        raise RuntimeError("Clip skeleton differs from mesh")
    curves = {}
    for name,node in models.items():
        if name not in source_bones and name != "Armature":
            continue
        for link in by_target.get(node.props[0], []):
            if len(link) != 4 or link[0] != b"OP":
                continue
            curve_node = by_id[link[1]]
            if curve_node.id != b"AnimationCurveNode":
                continue
            for component in by_target.get(curve_node.props[0], []):
                curve = by_id[component[1]]
                if curve.id != b"AnimationCurve":
                    continue
                field = {x.id:x.props[0] for x in curve.elems if x.props}
                curves[(name,decode(link[3]),decode(component[3])[-1])] = (list(field[b"KeyTime"]),list(field[b"KeyValueFloat"]))
    def evaluate(name, prop, seconds, fallback):
        result = []
        tick = seconds*TICKS_PER_SECOND
        defaults = properties(models[name]).get(prop,fallback)
        for axis,index in zip("XYZ",range(3)):
            times,values = curves.get((name,prop,axis),([],[]))
            if not values:
                result.append(defaults[index])
                continue
            right = bisect.bisect_right(times,tick)
            if right == 0: value=values[0]
            elif right == len(times): value=values[-1]
            else:
                left=right-1
                factor=(tick-times[left])/(times[right]-times[left])
                value=values[left]*(1-factor)+values[right]*factor
            result.append(value)
        return result
    max_bone_scale_error=0.0
    for name in source_bones:
        for axis in "XYZ":
            keys=curves.get((name,"Lcl Scaling",axis),([],[]))[1]
            max_bone_scale_error=max(max_bone_scale_error,max((abs(x-1.0) for x in keys),default=0.0))
    if max_bone_scale_error > 0.0001:
        raise RuntimeError("Non-unit animated scale needs full FBX evaluator")
    for axis in "XYZ":
        if set(curves[("Armature","Lcl Scaling",axis)][1]) != {100.0}:
            raise RuntimeError("Armature scale is not constant100")
        if set(curves[("Root","Lcl Scaling",axis)][1]) != {1.0}:
            raise RuntimeError("Root local scale is not constant1")
        for name in ("Root","Armature"):
            for prop in ("Lcl Translation","Lcl Rotation"):
                if len(set(curves[(name,prop,axis)][1])) != 1:
                    raise RuntimeError("Root/Armature animated transform needs a different validation contract")
    for name in source_bones:
        values=properties(models[name])
        for prop in ("RotationOffset","RotationPivot","ScalingOffset","ScalingPivot","PreRotation","PostRotation"):
            if any(x!=0 for x in values.get(prop,[0,0,0])):
                raise RuntimeError("Nonzero FBX pivot/pre/post rotation requires full evaluator")
    parents={}
    for name,node in models.items():
        if name not in source_bones:
            continue
        parent_links=[x.props for x in connections if x.props[0]==b"OO" and x.props[1]==node.props[0] and x.props[2] in by_id and by_id[x.props[2]].id==b"Model"]
        if len(parent_links)!=1:
            raise RuntimeError("Ambiguous source parent")
        parent=decode(by_id[parent_links[0][2]].props[1])
        parents[name]=None if parent=="Armature" else parent
        if parents[name]!=source_bones[name]["parent"]:
            raise RuntimeError("Clip parent hierarchy differs")
    samples=[]
    # FBX is baked every1/30sec. UE resamples30fps then interpolates between
    # those translation keys. Distances do not depend on parent rotation; only
    # the measured near-unit scale error remains, bounded by0.01cm QA tolerance.
    for seconds in (0.0,motion["frames"]/60.0,motion["frames"]/30.0):
        joints={name:{"parent":parent,"expected_distance_cm":math.sqrt(sum(v*v for v in evaluate(name,"Lcl Translation",seconds,[0.0,0.0,0.0])))*100.0}
                for name,parent in parents.items() if parent}
        samples.append({"seconds":seconds,"parent_joint_count":len(joints),"joints":joints,
            "armature_scale":evaluate("Armature","Lcl Scaling",seconds,[1,1,1]),
            "root_local_scale":evaluate("Root","Lcl Scaling",seconds,[1,1,1]),
            "root_local_translation":evaluate("Root","Lcl Translation",seconds,[0,0,0])})
    return {"name":motion["name"],"fbx":motion["fbx"],"fbx_version":version,"unit_scale_factor":1.0,
        "armature_properties":armature,"root_properties":properties(models["Root"]),
        "max_source_bone_scale_deviation_from_one":max_bone_scale_error,
        "root_and_armature_scale_curves_constant":True,"root_and_armature_translation_rotation_constant":True,
        "nonzero_pivot_or_prepost_rotation":False,"bone_count":len(parents),"samples":samples}


def main():
    snapshot=source_snapshot()
    packed=json.loads((ARTIFACTS/"textures_20261202_205810_502/packed_source_manifest.json").read_text(encoding="utf8"))
    bones={x["name"]:x for x in packed["armatures"][0]["bones"]}
    module=parser()
    rows=[read_clip(module,m,bones) for m in snapshot["animation_manifest"]["motions"]]
    old=json.loads((ARTIFACTS/"maou_verify01/maou_verify_report.json").read_text(encoding="utf8"))
    evidence=[{"name":c["name"],"samples":[{"seconds":s["seconds"],"root":s["selected"]["Root"]["raw"]} for s in c["pose_samples"]]} for c in old["clips"]]
    report={"schema":1,"kind":"maou_source_animation_units","created_utc":utc_now(),"source_snapshot":snapshot,
        "source_clip_count":len(rows),"animations":rows,"old_candidate_root_readback":evidence,
        "invariant":"All17 FBX Armature100 curves are constant; Root scales1 and descendant scales are near1. UE mesh merges skipped Armature scale into root refpose but existing animation import loses it.",
        "proposed_animation_import_uniform_scale":100.0,"mesh_import_uniform_scale_unchanged":1.0,"actor_scale_unchanged":1.0,
        "distance_method":"Baked local translations at30fps (linear between baked keys), norm*100cm, checked across202parent-joint links at0/half/end. Parent rotations do not change length; tiny recorded source scale roundoff allowed by0.01cm tolerance.",
        "distance_tolerance_cm":0.01,"source_modified":False,"ue_executed":False,"source_unchanged":True}
    assert_sources_unchanged(snapshot)
    folder=ARTIFACTS/"animation_units02"
    folder.mkdir(exist_ok=False)
    with (folder/"source_animation_units.json").open("x",encoding="utf8") as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({"report":str(folder/"source_animation_units.json"),"clips":len(rows),"distance_checks":sum(sum(s["parent_joint_count"] for s in r["samples"]) for r in rows),"source_unchanged":True}))


if __name__=="__main__": main()
