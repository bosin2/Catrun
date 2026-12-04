"""Shared helpers for the BlackCat Final78 ending clips (2026-12-02, Claude).

Only the functions actually needed are COPIED from
SourceArt/Cinematics/ElevatorCat/Production01_20261125/Scripts/author.py (curves, signature, capture/apply, smoothstep,
two-bone chain solve, solve_feet, bake). That author.py is never imported or executed: importing it would run its whole
authoring and save a scene. Changes vs. the copy: signature() covers an explicit list of original action names,
rotate_about() works in armature space so rotations do not depend on bone roll conventions.
"""
import hashlib
import json
import math
import pathlib

import bpy
from mathutils import Matrix, Quaternion, Vector

SOURCE = pathlib.Path(r'C:/Users/whghk/Desktop/CastleKit/BlackCat/Final/SK_BlackCat_Final.blend')
SOURCE_SHA256 = '07a220d70764ff0cda34e77da3344797847b77547de8df7aa88a5eb6df8c3327'
ARM_NAME, MESH_NAME = 'ARM_BlackCat_Final', 'SK_BlackCat_Final'
ORIGINAL_ACTIONS = ['AN_BlackCat_BasketEnter', 'AN_BlackCat_BellShake', 'AN_BlackCat_CautiousWalk', 'AN_BlackCat_Idle',
                    'AN_BlackCat_JumpDown', 'AN_BlackCat_Landing', 'AN_BlackCat_Run', 'AN_BlackCat_Sleep',
                    'AN_BlackCat_StandUp', 'AN_BlackCat_WakeUp', 'AN_BlackCat_Walk']
NEW_PREFIX = 'AN_BlackCat_Ending_'
FEET = ['paw_F_L', 'paw_F_R', 'paw_H_L', 'paw_H_R']
FPS = 30
GAME_CM_PER_NATIVE_M = 200.0   # native meters, game mesh scale 2 -> 1 native m = 200 game cm


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def objects():
    return bpy.data.objects[ARM_NAME], bpy.data.objects[MESH_NAME]


def curves(action):
    return [f for layer in action.layers for strip in layer.strips for bag in strip.channelbags for f in bag.fcurves]


UE_FILES = {   # read-only hash witnesses (blackcat_final78_source_brief.md section 2)
    'ue_mesh': (pathlib.Path(r'C:/Users/whghk/Catrun/Content/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final.uasset'),
                '9b5b3cf9a6e633b3ae040443c8cc956326035a616445d38e76b1d49d7dd98a4e'),
    'ue_skeleton': (pathlib.Path(r'C:/Users/whghk/Catrun/Content/Characters/BlackCat/Final/Skeletons/SKEL_BlackCat_Final.uasset'),
                    'd3e475cdc1e408c114c932fa7e6866735e14fae587cc0c6355744a28e59d9b01'),
}


def ue_hashes():
    return {k: sha(p) for k, (p, _) in UE_FILES.items()}


def _rna(obj, skip=('rna_type',)):
    """All RNA properties of a datablock/struct as strings (pointers by name), for setting-level comparison."""
    out = {}
    for prop in obj.bl_rna.properties:
        k = prop.identifier
        if k in skip or k == 'execution_time':
            continue
        try:
            v = getattr(obj, k)
        except Exception:
            continue
        if prop.type == 'POINTER':
            out[k] = getattr(v, 'name', None) if v is not None else None
        elif prop.type == 'COLLECTION':
            out[k] = len(v)
        else:
            try:
                out[k] = list(v) if hasattr(v, '__len__') and not isinstance(v, str) else v
            except Exception:
                out[k] = str(v)
    return {k: (v if isinstance(v, (int, float, str, bool, type(None), list)) else str(v)) for k, v in out.items()}


def _image_bytes(img):
    if img is None:
        return None
    if img.packed_file is not None:
        return {'packed': True, 'sha256': hashlib.sha256(bytes(img.packed_file.data)).hexdigest(), 'size': list(img.size)}
    path = pathlib.Path(bpy.path.abspath(img.filepath)) if img.filepath else None
    return {'packed': False, 'filepath': img.filepath, 'exists': bool(path and path.is_file()),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path and path.is_file() else None, 'size': list(img.size)}


def _socket_default(socket):
    """Record numeric values, never the opaque bpy_prop_array string repr."""
    if not hasattr(socket, 'default_value'):
        return None
    value = socket.default_value
    if isinstance(value, (str, int, float, bool, type(None))):
        return value
    if isinstance(value, bpy.types.ID):
        return {'id_type': value.bl_rna.identifier, 'name': value.name_full}
    if hasattr(value, '__len__'):
        values = list(value)
        if all(isinstance(x, (int, float, bool)) for x in values):
            return values
    raise TypeError('Unsupported shader socket value: ' + socket.identifier)


def _material(m):
    if m is None:
        return None
    nt = m.node_tree
    nodes = []
    if nt:
        for n in nt.nodes:
            nodes.append({'name': n.name, 'type': n.type, 'props': _rna(n, ('rna_type', 'location', 'location_absolute', 'select', 'dimensions', 'width', 'height', 'internal_links')),
                          'inputs': [(i.identifier, _socket_default(i)) for i in n.inputs],
                          'outputs': [(i.identifier, _socket_default(i)) for i in n.outputs],
                          'image': _image_bytes(getattr(n, 'image', None))})
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in nt.links) if nt else []
    return {'name': m.name, 'diffuse': list(m.diffuse_color), 'use_nodes': m.use_nodes, 'blend': str(getattr(m, 'surface_render_method', '')),
            'nodes': nodes, 'links': links}


def signature(action_names=ORIGINAL_ACTIONS, detail=False):
    """Hash of everything that must not change. Covers: vertices/edges/faces, UV layers, every mesh attribute (name,
    domain, type, data), vertex groups + weights, shape keys (explicitly 'absent' when none: the source has none),
    modifiers with ALL settings, materials with node settings, node links and image bytes (packed or file), bones
    (name/parent/rest/deform/inherit/roll axes), object transforms/parents, and every key + handle of the exact
    original action set. detail=True also returns the dict for diffing."""
    arm, mesh = objects()
    md = mesh.data
    attrs = []
    for at in md.attributes:
        if at.name.startswith('.'):
            continue
        try:
            vals = [tuple(x.vector) if hasattr(x, 'vector') else (tuple(x.color) if hasattr(x, 'color') else x.value) for x in at.data]
        except Exception:
            vals = None
        attrs.append((at.name, at.domain, at.data_type, hashlib.sha256(repr(vals).encode()).hexdigest()))
    if md.shape_keys:
        shape = {'absent': False, 'reference': md.shape_keys.reference_key.name,
                 'keys': [(k.name, k.value, k.slider_min, k.slider_max, k.relative_key.name, k.vertex_group, k.mute,
                           hashlib.sha256(repr([tuple(p.co) for p in k.data]).encode()).hexdigest()) for k in md.shape_keys.key_blocks]}
    else:
        shape = {'absent': True}
    d = {'verts': [list(v.co) for v in md.vertices], 'faces': [list(p.vertices) for p in md.polygons],
         'edges': [list(e.vertices) for e in md.edges],
         'face_materials': [p.material_index for p in md.polygons], 'face_smooth': [p.use_smooth for p in md.polygons],
         'uv': {layer.name: [list(x.uv) for x in layer.data] for layer in md.uv_layers},
         'attributes': sorted(attrs),
         'weights': [[[g.group, g.weight] for g in v.groups] for v in md.vertices],
         'groups': [g.name for g in mesh.vertex_groups],
         'shape_keys': shape,
         'modifiers': [{'name': m.name, 'type': m.type, 'settings': _rna(m)} for m in mesh.modifiers] or 'absent',
         'arm_modifiers_constraints': {'arm_constraints': [(c.name, c.type) for c in arm.constraints],
                                       'bone_constraints': {p.name: [(c.name, c.type) for c in p.constraints] for p in arm.pose.bones if p.constraints}},
         'materials': [_material(m) for m in md.materials],
         'bones': [(b.name, b.parent.name if b.parent else None, [list(r) for r in b.matrix_local], b.use_deform, b.inherit_scale,
                    b.use_inherit_rotation, b.use_connect, list(b.head_local), list(b.tail_local)) for b in arm.data.bones],
         'objects': [(o.name, list(o.location), list(o.rotation_euler), list(o.scale), o.parent.name if o.parent else None,
                      o.parent_type, [list(r) for r in o.matrix_parent_inverse]) for o in (arm, mesh)],
         'actions': {name: [(c.data_path, c.array_index,
                             [(list(k.co), k.interpolation, list(k.handle_left), list(k.handle_right), k.handle_left_type, k.handle_right_type, k.easing)
                              for k in c.keyframe_points])
                            for c in curves(bpy.data.actions[name])] for name in action_names}}
    h = hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()
    return (h, d) if detail else h


def original_action_set_exact():
    """The source must contain exactly the 11 original actions (no prefix-based exceptions)."""
    return sorted(a.name for a in bpy.data.actions) == sorted(ORIGINAL_ACTIONS)


def rest_bones():
    arm, _ = objects()
    return {b.name: {'parent': b.parent.name if b.parent else None, 'matrix': [list(r) for r in b.matrix_local]} for b in arm.data.bones}


def capture():
    arm, _ = objects()
    return {p.name: (p.location.copy(), p.rotation_quaternion.copy(), p.scale.copy()) for p in arm.pose.bones}


def apply(pose):
    arm, _ = objects()
    for p in arm.pose.bones:
        p.rotation_mode = 'QUATERNION'
        p.location, p.rotation_quaternion, p.scale = pose[p.name]
    bpy.context.view_layer.update()


def sample(action_name, frame):
    arm, _ = objects()
    if not arm.animation_data:
        arm.animation_data_create()
    arm.animation_data.action = bpy.data.actions[action_name]
    bpy.context.scene.frame_set(int(frame), subframe=frame - int(frame))
    pose = capture()
    arm.animation_data.action = None
    return pose


def s(t):
    t = max(0., min(1., t))
    return t * t * (3 - 2 * t)


def ease_out_back(t, overshoot=1.2):
    """0..1 with a small overshoot before settling (cartoon settle). Exactly 0 at t<=0 and 1 at t>=1."""
    if t <= 0.:
        return 0.
    if t >= 1.:
        return 1.
    c1 = overshoot; c3 = c1 + 1.
    return 1. + c3 * (t - 1.) ** 3 + c1 * (t - 1.) ** 2


def bump(f, a, b, c):
    """0 before a, rises to 1 at b, falls back to 0 at c (smooth)."""
    if f <= a or f >= c:
        return 0.
    return s((f - a) / (b - a)) if f <= b else 1. - s((f - b) / (c - b))


def rotate_about(name, axis, degrees, pivot=None):
    """Rotate a pose bone in ARMATURE space about `axis` through `pivot` (default: its current head)."""
    if abs(degrees) < 1e-12:
        return
    arm, _ = objects()
    p = arm.pose.bones[name]
    bpy.context.view_layer.update()
    pv = Vector(pivot) if pivot is not None else p.head.copy()
    r = Quaternion(Vector(axis).normalized(), math.radians(degrees)).to_matrix().to_4x4()
    p.matrix = Matrix.Translation(pv) @ r @ Matrix.Translation(-pv) @ p.matrix
    bpy.context.view_layer.update()


def delta_rotation(name):
    """Armature-space rotation of a pose bone relative to its rest orientation."""
    arm, _ = objects()
    return arm.pose.bones[name].matrix.to_quaternion() @ arm.data.bones[name].matrix_local.to_quaternion().inverted()


def solve(chain, target, paw, paw_rotation):
    """Copied two/three-segment FABRIK from the elevator author (no spread option)."""
    arm, _ = objects()
    pb = arm.pose.bones
    bpy.context.view_layer.update()
    pts = [pb[n].head.copy() for n in chain] + [pb[chain[-1]].tail.copy()]
    anchor = pts[0].copy()
    lens = [arm.data.bones[n].length for n in chain]
    target = Vector(target)
    if (target - anchor).length >= sum(lens) * .9999:
        direction = (target - anchor).normalized(); pts = [anchor.copy()]
        for le in lens:
            pts.append(pts[-1] + direction * le)
    else:
        for _ in range(60):
            pts[-1] = target.copy()
            for i in reversed(range(len(lens))):
                pts[i] = pts[i + 1] + (pts[i] - pts[i + 1]).normalized() * lens[i]
            pts[0] = anchor.copy()
            for i, le in enumerate(lens):
                pts[i + 1] = pts[i] + (pts[i + 1] - pts[i]).normalized() * le
            if (pts[-1] - target).length < 1e-9:
                break
    for i, n in enumerate(chain):
        p = pb[n]; q = p.matrix.to_quaternion(); direction = (pts[i + 1] - pts[i]).normalized()
        q = (q @ Vector((0, 1, 0))).rotation_difference(direction) @ q
        p.matrix = Matrix.LocRotScale(pts[i], q, Vector((1, 1, 1))); bpy.context.view_layer.update()
    p = pb[paw]; p.matrix = Matrix.LocRotScale(pts[-1], paw_rotation, Vector((1, 1, 1))); bpy.context.view_layer.update()
    return (p.head - target).length


def solve_feet(targets, rotations):
    errs = {}
    for side in ('L', 'R'):
        n = 'paw_F_' + side; errs[n] = solve(['upperarm_' + side, 'forearm_' + side], targets[n], n, rotations[n])
        n = 'paw_H_' + side; errs[n] = solve(['thigh_' + side, 'shin_' + side, 'hock_' + side], targets[n], n, rotations[n])
    return errs


def bake(name, poses):
    """One key per bone channel per frame (frames 1..N), LINEAR, fake user. Leaves no active action."""
    arm, _ = objects()
    assert name not in bpy.data.actions, f'action exists: {name}'
    a = bpy.data.actions.new(name); a.use_fake_user = True
    if not arm.animation_data:
        arm.animation_data_create()
    arm.animation_data.action = a
    for f, pose in enumerate(poses, 1):
        apply(pose)
        for p in arm.pose.bones:
            p.keyframe_insert('location', frame=f, group=p.name)
            p.keyframe_insert('rotation_quaternion', frame=f, group=p.name)
            p.keyframe_insert('scale', frame=f, group=p.name)
    for c in curves(a):
        for k in c.keyframe_points:
            k.interpolation = 'LINEAR'
    arm.animation_data.action = None
    return a
