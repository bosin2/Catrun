"""Stage1 portal exit, silent-film 9-cut storyboard (2026-12-02).

Rebuilds LS_Stage1_PortalExit from the pre-Compact base (Saved/PortalCinematic/Base, copied over the package by
run_editor.ps1 before the editor starts). The gameplay pawn stays hidden and only drives position; the cinematic-only
Refine cat (existing mesh/skeleton, unchanged) is attached and animated. All cameras are world-space.

C1 cat POV, door slams | C2 startle (front) | C3 cautious walk, wide from the portal end | C4 side, ear twitch |
C5 tracking ahead of the cat, portal light grows on it | C6 rear low, portal fills the frame, seated head tilt |
C7 forepaw close-up, slow-motion touch + ripple, comic flinch | C8 side low hip wiggle | C9 slow leap -> flash -> black.

Clips that are still being made (PortalCine20261202: DoorStartle / EarTwitch / PawFlinch) fall back to existing clips
when absent; rerunning this script after they are imported picks them up. Everything tied to the portal position
(path, cameras, lights, ripples) is read from the BP_Stage1PortalPresentation actor in the map.
"""
import importlib
import json
import math
import sys
import traceback
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
ROOT = Path(u.Paths.project_dir()).resolve()
for q in (str(HERE), str(ROOT / 'Scripts/GameplayRepair'), str(ROOT / 'Scripts/Menu')):
    if q not in sys.path:
        sys.path.insert(0, q)
sys.dont_write_bytecode = True
import pcommon as pc
importlib.reload(pc)
import stage1_departure_shots as old

h = old.h
h.CAMERAS = old.CAMERA_NAMES            # DoorFace, FrontTracking, RearPortal, JumpFollow
OUT = pc.OUT
SEQ = '/Game/Cinematics/Stage1/Portal/LS_Stage1_PortalExit'
SEQ_FILE = pc.pristine('Content/Cinematics/Stage1/Portal/LS_Stage1_PortalExit.uasset')
RESTORE = u.MovieSceneCompletionMode.RESTORE_STATE
CFG = json.loads((HERE / 'shots_s1.json').read_text(encoding='utf-8'))
HAND = json.loads((HERE / 'handoff.json').read_text(encoding='utf-8'))
RIPPLES = [r['name'] for r in CFG['ripples']]
OWNED = ('CompactPortalCat', 'PortalOrbitSparks', 'PortalSurfaceEnergy', 'PortalHaloEnergy', 'PortalFXGlowLight', 'PortalFXMotes', 'S1_MagicCorridor_BlackMist_3', *RIPPLES)
NEW = '/Game/Cinematics/Stage1/Portal/PortalCine20261202/'
REFINE = '/Game/Characters/BlackCat/Refine_20261125/'
PM = {'location': [0., 0., -24. + CFG['ground_offset']], 'rotation': [0., 0., -90.], 'scale': [2., 2., 2.]}
SCALE = PM['scale'][0]
Z0 = 25.2
X0 = 101.
EPS = 1. / 800
A = CFG['anim']
CUTS = [tuple(r) for r in CFG['cut_rows']]
assert all(a[3] == b[2] for a, b in zip(CUTS, CUTS[1:])) and CUTS[0][2] == 0, CUTS
assert all(a[1] != b[1] for a, b in zip(CUTS, CUTS[1:])), 'a camera may not cut to itself'
RW = CFG['walk_rate']
V = CFG['cautious_stance_model_cm_per_frame'] * SCALE * RW          # planted-paw speed (cm / frame)
JR = A['jump_rate']
LAST_GROUND = A['takeoff'][0] + CFG['jump']['last_hind_ground_src'] / JR
AIR, AIR_END = A['air']
CONTACT = A['slow'][0] + (A['contact_src'] - A['reach'][2]) / ((A['slow'][2] - A['reach'][2]) / (A['slow'][1] - A['slow'][0]))
G = {}                                                               # filled in main(): portal geometry


def smoother(t):
    t = min(1., max(0., t))
    return t * t * t * (t * (6. * t - 15.) + 10.)


def lerp3(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def frame_of(token):
    if isinstance(token, (int, float)):
        return float(token)
    for name in ('contact', 'cross'):
        if token.startswith(name):
            rest = token[len(name):]
            return G[name] + (float(rest) if rest else 0.)
    raise ValueError(token)


# ---------------------------------------------------------------- pawn path
def pawn_path(hop):
    P = CFG['path']
    py = G['portal_y']
    y0 = CFG['y0']
    ws = A['startle_at'] + G['startle_frames']
    rows = [(0., y0, Z0)]
    if hop:
        a, z, height = P['hop']
        for f in range(a, z + 1):
            rows.append((float(f), y0, Z0 + height * math.sin(math.pi * (f - a) / (z - a))))
    rows += [(ws, y0, Z0), (90. - EPS, y0 - V * (90. - EPS - ws), Z0)]
    c3 = py + P['c3_y']
    rows += [(90., c3, Z0), (156. - EPS, c3 - V * (66. - EPS), Z0)]
    c4 = py + P['c4_y']
    s0, s1 = P['c4_stop']
    y = c4 - V * (s0 - 156.)
    rows += [(156., c4, Z0), (float(s0), y, Z0)]
    n = s1 - s0
    for t in range(1, n + 1):
        rows.append((float(s0 + t), y - V * (t - t * t / (2. * n)), Z0))
    stop4 = rows[-1][1]
    c5 = py + P['c5_y']
    a0, a1 = P['c5_accel']
    rows += [(a0 - EPS, stop4, Z0), (float(a0), c5, Z0)]
    m = a1 - a0
    for t in range(1, m + 1):
        rows.append((float(a0 + t), c5 - V * t * t / (2. * m), Z0))
    rows.append((282. - EPS, rows[-1][1] - V * (282. - EPS - a1), Z0))
    stop = G['stop_y']
    rows += [(282., stop, Z0), (LAST_GROUND, stop, Z0)]
    k = CFG['jump']
    t_lift = AIR - LAST_GROUND
    total = AIR_END - LAST_GROUND
    for i in range(1, int(round(total)) + 1):
        f = LAST_GROUND + i
        n_ = f - LAST_GROUND
        if n_ <= t_lift:
            dy = k['push_forward'] * (n_ / t_lift) ** 2
            up = k['push_up'] * (n_ / t_lift) ** 1.6
        else:
            s = n_ - t_lift
            v_up = k['push_up'] * 1.6 / t_lift
            v_fw = k['push_forward'] * 2. / t_lift
            air = total - t_lift
            up = k['push_up'] + v_up * s - .5 * (v_up / k['apex_frames']) * s * s
            extra = k['forward'] - k['push_forward'] - v_fw * air
            dy = k['push_forward'] + v_fw * s + extra * (s / air) ** k['forward_power']
        rows.append((f, stop - dy, Z0 + up))
    rows.append((G['end'], rows[-1][1], rows[-1][2]))
    assert all(a[0] < b[0] for a, b in zip(rows, rows[1:])), rows
    return rows


def nominal(frame, rows):
    return (h.interpolate([(f, y) for f, y, _ in rows], frame), h.interpolate([(f, z) for f, _, z in rows], frame))


def axes(section, rows, interp=pc.LINEAR):
    section.set_range(0, G['end'])
    section.set_completion_mode(RESTORE)
    for i, ch in enumerate(h.transform_channels(section)):
        pc.keys(ch, [(f, float(r[i])) for f, r in rows], interp, float(rows[0][1][i]))


def unwrap(rows):
    out, prev = [], None
    for f, r in rows:
        r = list(r)
        if prev is not None:
            r[5] = prev + (r[5] - prev + 180.) % 360. - 180.
        prev = r[5]
        out.append((f, tuple(r)))
    return out


def world(anchor, x, y, z, path=None, f=None):
    if anchor == 'abs':
        return (x, y, z)
    if anchor == 'portal':
        return (x, G['portal_y'] + y, z)
    cy, cz = nominal(f, path)
    return (X0 + x, cy + y, cz + z)


def camera_rows(cam, shakes):
    """Smootherstep between [frame, eye, aim] poses, one key per frame (LINEAR); optional deterministic shake."""
    rows = []
    for anchor, poses in cam['spans']:
        poses = [(f, world(anchor, *e), world(anchor, *a)) for f, e, a in poses]
        for (f0, e0, a0), (f1, e1, a1) in zip(poses, poses[1:]):
            last = (f1, e1, a1) == poses[-1]
            for f in range(int(f0), int(f1) + (1 if last else 0)):
                t = smoother((f - f0) / (f1 - f0))
                e, a = lerp3(e0, e1, t), lerp3(a0, a1, t)
                for s0, s1, ae, aa in shakes:
                    if s0 <= f <= s1:
                        decay = 1. - (f - s0) / (s1 - s0)
                        j = [math.sin(f * 2.7 + k * 1.9) * decay for k in range(6)]
                        e = (e[0] + ae * j[0], e[1] + ae * j[1], e[2] + ae * j[2])
                        a = (a[0] + aa * j[3], a[1] + aa * j[4], a[2] + aa * j[5])
                rows.append(h.camera_key(float(f), e, a))
    return unwrap(sorted(rows, key=lambda r: r[0]))


# ---------------------------------------------------------------- clips
def optional_clip(name, skeleton):
    path = NEW + name
    if not u.EditorAssetLibrary.does_asset_exist(path):
        return None, 'missing'
    c = u.load_asset(path)
    if not isinstance(c, u.AnimSequence) or c.get_editor_property('skeleton') != skeleton:
        return None, 'wrong skeleton/type'
    return c, 'ok'


def frames(clip):
    return float(round(clip.get_editor_property('sequence_length') * 30.))


def add_cat(seq, pawn_binding):
    END = G['end']
    b = pc.cat_spawnable(seq, 'CompactPortalCat', END)
    attach = b.add_track(u.MovieScene3DAttachTrack).add_section()
    attach.set_range(0, END)
    attach.set_completion_mode(RESTORE)
    attach.set_constraint_binding_id(seq.get_binding_id(pawn_binding))
    for p in ('attachment_location_rule', 'attachment_rotation_rule', 'attachment_scale_rule'):
        attach.set_editor_property(p, u.AttachmentRule.KEEP_RELATIVE)
    base = (*PM['location'], *PM['rotation'], *PM['scale'])
    axes(b.add_track(u.MovieScene3DTransformTrack).add_section(), [(0, base), (END, base)])
    # Hidden during the POV cut (the camera is inside its head).
    pc.visible_track(b, [(0, False), (CUTS[0][3], True)], END)   # visibility channel: True = visible
    track = b.add_track(u.MovieSceneSkeletalAnimationTrack)
    mesh = b.get_object_template().get_editor_property('skeletal_mesh_component').get_skeletal_mesh_asset()
    skel = mesh.get_editor_property('skeleton')
    idle = u.load_asset(REFINE + 'AN_BlackCat_Idle')
    walk = u.load_asset(REFINE + 'AN_BlackCat_CautiousWalk')
    sit, wig, take, air = (pc.clip('AN_CompactPortal_' + n) for n in ('SeatedListenTouch', 'HipsBackWiggle', 'SeatedTakeoff', 'AirReach'))
    for c in (idle, walk, sit, wig, take, air):
        assert isinstance(c, u.AnimSequence) and c.get_editor_property('skeleton') == skel, c.get_name()
    startle, ear, flinch = (optional_clip('AN_PortalCine_' + n, skel) for n in ('DoorStartle', 'EarTwitch', 'PawFlinch'))
    G['clips'] = {'DoorStartle': startle[1], 'EarTwitch': ear[1], 'PawFlinch': flinch[1]}
    fallback = {}
    rows = []
    sa = A['startle_at']
    if startle[0]:
        n = frames(startle[0])
        rows += [(idle, 0, sa, 1., 0., 0, 0), (startle[0], sa, sa + n, 1., 0., 0, 0)]
        walk_in = 0
    else:
        fallback['DoorStartle'] = 'AN_BlackCat_Idle + pawn hop %s + camera shake' % (CFG['path']['hop'],)
        rows += [(idle, 0, sa + G['startle_frames'] + 4, 1., 0., 0, 4)]
        walk_in = 4
    ws = sa + G['startle_frames']
    rows.append((walk, ws, A['walk_end'], RW, 0., walk_in, 4))
    e0, e1 = A['ear']
    if ear[0]:
        rows.append((ear[0], e0, e1, frames(ear[0]) / (e1 - e0), 0., 4, 6))   # ears end forward: 0.2 s blend out
    else:
        fallback['EarTwitch'] = 'AN_BlackCat_Idle'
        rows.append((idle, e0, e1, 1., 30., 4, 4))
    w0, w1 = A['walk2']
    rows.append((walk, w0, w1, RW, 0., 6, 4))
    s0, s1, src = A['sit']
    rows.append((sit, s0, s1, src / (s1 - s0), 0., 4, 0))           # src reaches `src` at the C7 boundary
    r0, r1, rsrc = A['reach']
    rows.append((sit, r0, r1, (rsrc - src) / (r1 - r0), float(src), 0, 0))
    l0, l1, lsrc = A['slow']
    rows.append((sit, l0, l1, (lsrc - rsrc) / (l1 - l0), float(rsrc), 0, 0))
    f0, f1 = A['flinch']
    if flinch[0]:
        rows.append((flinch[0], f0, f1, frames(flinch[0]) / (f1 - f0), 0., 0, 0))
    else:
        steps = [57, 55, 53, 51, 49, 47, 46, 45]
        fallback['PawFlinch'] = 'SeatedListenTouch stepped backwards %s, hold, then src 72..91' % steps
        for i, s in enumerate(steps):
            rows.append((sit, f0 + i, f0 + i + 1, 0., -float(s), 0, 0))
        hold = f0 + len(steps)
        rows.append((sit, hold, hold + 6, 0., -45., 0, 0))
        rows.append((sit, hold + 6, f1, 19. / (f1 - hold - 6), 72., 3, 0))
    g0, g1 = A['wiggle']
    rows.append((wig, g0, g1, 53. / (g1 - g0), 0., 0, 0))
    t0, t1 = A['takeoff']
    rows.append((take, t0, t1, JR, 0., 0, 0))
    rows.append((air, AIR, AIR_END, JR, 0., 0, 0))
    rows.append((air, AIR_END, END, 0., -(18. - EPS), 0, 0))
    for c, a, z, r, s, ein, eout in rows:
        pc.animation(track, c, a, z, r, s, ein, eout)
    G['fallback'] = fallback
    return [(c.get_name(), a, z, round(r, 4), s) for c, a, z, r, s, _, _ in rows]


# ---------------------------------------------------------------- portal component bindings
def component_binding(seq, portal_binding, comp_name, name):
    actor = G['portal_actor']
    comp = pc.only(c for c in actor.get_components_by_class(u.ActorComponent) if c.get_name() == comp_name)
    gid = lambda b: b.get_id().export_text()
    before = {gid(b) for b in seq.get_bindings()}
    existing = [b for b in portal_binding.get_child_possessables() if b.get_name() == name]
    if existing:
        return existing[0], comp
    child = seq.add_possessable(comp)
    auto = child.get_parent()
    assert gid(child) not in before
    if gid(auto) != gid(portal_binding):
        assert gid(auto) not in before and {gid(b) for b in auto.get_child_possessables()} == {gid(child)}
        child.set_parent(portal_binding)
        auto.remove()
    child.set_name(name)
    return child, comp


def sparks_visible(seq, portal_binding):
    """Keep the spark cards visible for the whole shot (the old insert hid them)."""
    sparks = [b for b in seq.get_bindings() if b.get_name() == 'PortalOrbitSparks']
    child = sparks[0] if sparks else component_binding(seq, portal_binding, 'PortalOrbitSparks', 'PortalOrbitSparks')[0]
    tracks = child.find_tracks_by_type(u.MovieSceneVisibilityTrack)
    t = tracks[0] if tracks else child.add_track(u.MovieSceneVisibilityTrack)
    if not tracks:
        t.set_property_name_and_path('bHiddenInGame', 'bHiddenInGame')
    for s in list(t.get_sections()):
        t.remove_section(s)
    s = t.add_section()
    s.set_range(0, G['end'])
    s.set_completion_mode(RESTORE)
    ch = h.only(s.get_all_channels())
    ch.set_default(True)                     # visibility channel value: True = visible
    ch.add_key(u.FrameNumber(0), True)
    for a, z in CFG.get('hide_sparks', []):  # e.g. the forepaw close-up, where they bloom in front of the lens
        ch.add_key(u.FrameNumber(int(a)), False)
        ch.add_key(u.FrameNumber(int(z)), True)


def hide_motes(seq, portal_binding):
    """PortalFXMotes float right in front of cameras placed between the cat and the portal (C3, C5) and bloom
    into big out-of-focus orbs; hide them only there (component visibility track; BP untouched)."""
    comps = [c.get_name() for c in G['portal_actor'].get_components_by_class(u.SceneComponent)]
    if 'PortalFXMotes' not in comps:
        return 'missing'
    child, _ = component_binding(seq, portal_binding, 'PortalFXMotes', 'PortalFXMotes')
    t = child.add_track(u.MovieSceneVisibilityTrack)
    t.set_property_name_and_path('bHiddenInGame', 'bHiddenInGame')
    s = t.add_section()
    s.set_range(0, G['end'])
    s.set_completion_mode(RESTORE)
    ch = h.only(s.get_all_channels())
    ch.set_default(True)                     # visibility channel value: True = visible
    rows = [(0, True)]
    for a, z in CFG['hide_motes']:
        rows += [(a, False), (z, True)]
    for f, v in rows:
        ch.add_key(u.FrameNumber(int(f)), v)
    return rows


def scalar_value(material, name):
    E = u.MaterialEditingLibrary
    if isinstance(material, u.MaterialInstance):
        return float(E.get_material_instance_scalar_parameter_value(material, name))
    return float(E.get_material_default_scalar_parameter_value(material, name))


def portal_energy(seq, portal_binding):
    """Sequence-only PortalEnergy ramp on the portal surface / halo (material and BP assets untouched)."""
    out = {}
    for comp_name, name in (('Surface', 'PortalSurfaceEnergy'), ('PortalAetherHalo', 'PortalHaloEnergy')):
        child, comp = component_binding(seq, portal_binding, comp_name, name)
        mat = comp.get_material(0)
        names = [str(x) for x in u.MaterialEditingLibrary.get_scalar_parameter_names(mat)]
        if 'PortalEnergy' not in names:
            out[comp_name] = 'no PortalEnergy parameter'
            continue
        base = scalar_value(mat, 'PortalEnergy')
        t = child.add_track(u.MovieSceneComponentMaterialTrack)
        t.set_material_info(u.ComponentMaterialInfo(material_slot_index=0, material_type=u.ComponentMaterialType.INDEXED_MATERIAL))
        s = t.add_section()
        s.set_range(0, G['end'])
        s.set_completion_mode(RESTORE)
        info = u.MaterialParameterInfo(name='PortalEnergy')
        keys = sorted((frame_of(f), base * m) for f, m in CFG['light']['energy'])
        for f, v in keys:
            s.add_scalar_parameter_key(info, u.FrameNumber(pc.tick(f)), v, '', '', pc.LINEAR)
        out[comp_name] = {'material': mat.get_path_name(), 'base': base, 'peak': max(v for _, v in keys)}
    return out


def _custom(m, pos, desc, code, out_type, inputs):
    e = u.MaterialEditingLibrary
    node = e.create_material_expression(m, u.MaterialExpressionCustom, *pos)
    node.set_editor_property('description', desc)
    node.set_editor_property('output_type', out_type)
    items = []
    for n, _ in inputs:
        it = u.CustomInput()
        it.set_editor_property('input_name', n)
        items.append(it)
    node.set_editor_property('inputs', items)
    node.set_editor_property('code', code)
    for n, src in inputs:
        assert e.connect_material_expressions(src, '', node, n)
    return node


MPC = '/Game/Cinematics/Stage1/Portal/PortalFX20261202/MPC_PortalFX'


def portal_fx(seq, portal_binding):
    """MPC_PortalFX.PortalEnergy (drives surface, halo, runes, stone, floor pool, rays, motes) + the BP's
    PortalFXGlowLight intensity, which does not follow the MPC. Sequence tracks only; no asset is edited."""
    out = {}
    keys = sorted((frame_of(f), float(v)) for f, v in CFG['light']['mpc_energy'])
    if u.EditorAssetLibrary.does_asset_exist(MPC):
        mpc = u.load_asset(MPC)
        names = [str(p.get_editor_property('parameter_name')) for p in mpc.get_editor_property('scalar_parameters')]
        assert 'PortalEnergy' in names, names
        vnames = [str(p.get_editor_property('parameter_name')) for p in mpc.get_editor_property('vector_parameters')]
        assert 'PortalTouch' in names and 'PortalTouchUV' in vnames, (names, vnames)
        t = seq.add_track(u.MovieSceneMaterialParameterCollectionTrack)
        t.set_editor_property('mpc', mpc)
        s = t.add_section()
        s.set_range(0, G['end'])
        s.set_completion_mode(RESTORE)
        try:
            info = u.MaterialParameterInfo(name='PortalEnergy')
            for f, v in keys:
                s.add_scalar_parameter_key(info, u.FrameNumber(pc.tick(f)), v, '', '', pc.LINEAR)
            api = 'info'
        except Exception:
            for f, v in keys:
                s.add_scalar_parameter_key('PortalEnergy', u.FrameNumber(pc.tick(f)), v)
            api = 'name'
        out['mpc'] = {'asset': MPC, 'keys': keys, 'api': api}
        # Contact wave in the portal surface shader: PortalTouchUV from the real forepaw palm (portal-local), PortalTouch ramp.
        T_ = CFG['touch']
        dx, dz = CFG['paw_contact_model_cm']
        paw = u.Vector(X0 - dx, G['portal_y'], -0.8 + dz)
        loc = u.MathLibrary.inverse_transform_location(G['portal_tf'], paw)
        uv = (0.5 + loc.x / 105., 1. - loc.z / 180.)
        uvc = u.LinearColor(uv[0], uv[1], 0., 0.)
        for f in (0., float(G['end'])):
            try:
                s.add_color_parameter_key('PortalTouchUV', u.FrameNumber(pc.tick(f)), uvc)
            except Exception:
                s.add_color_parameter_key(u.MaterialParameterInfo(name='PortalTouchUV'), u.FrameNumber(pc.tick(f)), uvc, '', '', pc.LINEAR)
        segs = [(frame_of(a), frame_of(z), v0, v1, pw) for a, z, v0, v1, pw in T_['segments']]
        tk = [(0., 0.), (segs[0][0], segs[0][2])]
        for a, z, v0, v1, pw in segs:
            n = int(round(z - a))
            for i in range(1, n + 1):
                tk.append((a + i, v0 + (v1 - v0) * (i / n) ** pw))
        tk += [(segs[-1][1] + 1., 0.), (float(G['end']), 0.)]
        for f, v in tk:
            s.add_scalar_parameter_key('PortalTouch', u.FrameNumber(pc.tick(f)), v)
        out['touch'] = {'paw_world': [paw.x, paw.y, paw.z], 'paw_local': [loc.x, loc.y, loc.z], 'uv': uv, 'keys': tk}
    else:
        out['mpc'] = 'missing'
    comps = [c.get_name() for c in G['portal_actor'].get_components_by_class(u.PointLightComponent)]
    if 'PortalFXGlowLight' in comps:
        child, comp = component_binding(seq, portal_binding, 'PortalFXGlowLight', 'PortalFXGlowLight')
        base = float(comp.get_editor_property('intensity'))
        t = child.add_track(u.MovieSceneFloatTrack)
        t.set_property_name_and_path('Intensity', 'Intensity')
        s = t.add_section()
        s.set_range(0, G['end'])
        s.set_completion_mode(RESTORE)
        k = CFG['light']['glow_per_energy']
        rows = [(f, base * (1. + k * (v - 1.))) for f, v in keys]
        pc.keys(h.only(s.get_all_channels()), rows, pc.LINEAR, base)
        out['glow'] = {'base': base, 'keys': rows}
    else:
        out['glow'] = 'missing'
    return out


def hide_mist(seq):
    """BlackMist planes that the seated / leaping cat would visibly cut through are hidden from a frame on
    (sequence visibility track on a possessable; the map actor itself is untouched and restored afterwards)."""
    out = {}
    actors = {a.get_actor_label(): a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    for label, first in CFG.get('hide_mist', []):
        a = actors.get(label)
        if not a:
            out[label] = 'missing'
            continue
        b = seq.add_possessable(a)
        b.set_name(label)
        t = b.add_track(u.MovieSceneVisibilityTrack)
        t.set_property_name_and_path('bHidden', 'bHidden')
        s = t.add_section()
        s.set_range(0, G['end'])
        s.set_completion_mode(RESTORE)
        ch = h.only(s.get_all_channels())
        ch.set_default(True)
        ch.add_key(u.FrameNumber(0), True)
        ch.add_key(u.FrameNumber(int(first)), False)
        out[label] = int(first)
    return out


def ring_material():
    created = not pc.AS.does_asset_exist(pc.RING)
    return pc.ring_material(_custom), created


def ripples(seq):
    mat, created = ring_material()
    dx, dz = CFG['paw_contact_model_cm']
    out = []
    for r in CFG['ripples']:
        first = frame_of(r['start'])
        if r.get('entry'):
            _, z = nominal(G['cross'], G['path'])
            loc = (X0, G['portal_y'] + CFG['ripple_offset_y'], z - Z0 + 30.)
        else:
            # Left forepaw palm: model +x maps to world -x (yaw -180 in total), height above the mesh root.
            loc = (X0 - dx, G['portal_y'] + CFG['ripple_offset_y'], -0.8 + dz)
        first_i = int(round(first))
        pc.ring(seq, mat, r['name'], first_i, r['frames'], loc, r['scales'], r['opacity'], G['end'])
        out.append([r['name'], first_i, r['frames'], [round(v, 1) for v in loc]])
    made = [mat] if created else []
    return out, made


# ---------------------------------------------------------------- door
def slam_door(seq):
    """Both leaves start open (map pose) and slam shut early in C1 with a small bounce."""
    D = CFG['door']
    c0, c1 = D['close']
    out = {}
    for tag in (old.DOOR_TAG, old.RIGHT_TAG):
        b = pc.only(b for b in seq.get_bindings() if tag in map(str, b.get_binding_tags()))
        sec = pc.only(pc.only(b.find_tracks_by_type(u.MovieScene3DTransformTrack)).get_sections())
        sec.set_range(0, G['end'])
        sec.set_completion_mode(RESTORE)
        chans = h.transform_channels(sec)
        first = [ch.get_keys()[0].get_value() if ch.get_keys() else ch.get_default() for ch in chans]
        yaw = first[5]
        assert abs(abs(yaw) - 100.) < 1., yaw
        rows = [(0., yaw), (float(c0), yaw)]
        for i in range(1, 9):
            t = i / 8.
            rows.append((c0 + (c1 - c0) * t, yaw * (1. - t * t)))
        rows += [(float(f), yaw * k) for f, k in D['bounce']]
        rows.append((float(G['end']), 0.))
        for i, ch in enumerate(chans):
            pc.keys(ch, rows if i == 5 else [(0., first[i]), (float(G['end']), first[i])], pc.LINEAR, first[i])
        out[tag] = {'binding': b.get_name(), 'open_yaw': yaw, 'closed_at': c1}
    return out


def cinematic_timeout():
    actor = pc.only(a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
                    if a.get_class().get_name() == 'BP_Stage1PortalExit_C')
    return float(actor.get_editor_property('CinematicTimeout'))


def main():
    rep = {'success': False, 'mode': pc.mode(), 'preexisting': pc.dirty()}
    assert pc.mode() == 'dry' or not pc.dirty(), pc.dirty()
    ed_ = u.get_editor_subsystem(u.UnrealEditorSubsystem)
    if ed_.get_editor_world().get_path_name().split('.')[0] != '/Game/Maps/Stage1':
        assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage1')
    assert not pc.dirty(), pc.dirty()
    try:
        portal = pc.only(a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
                         if a.get_class().get_name() == 'BP_Stage1PortalPresentation_C')
        surface = pc.only(c for c in portal.get_components_by_class(u.StaticMeshComponent) if c.get_name() == 'Surface')
        G['portal_actor'] = portal
        G['portal_tf'] = portal.get_actor_transform()
        G['portal_y'] = surface.get_world_location().y
        assert abs(surface.get_world_location().x - X0) < 1., surface.get_world_location()
        G['stop_y'] = G['portal_y'] - SCALE * 100. * HAND['contact']['portal_plane_y_m']
        G['contact'] = CONTACT
        skel = u.load_asset(REFINE + 'SK_BlackCat_Refine').get_editor_property('skeleton')
        st = optional_clip('AN_PortalCine_DoorStartle', skel)[0]
        G['startle_frames'] = round(frames(st)) if st else 39
        G['end'] = CUTS[-1][3]
        assert AIR_END <= G['end'], ('AirReach must end inside C9', AIR_END, G['end'])
        path = pawn_path(hop=st is None)
        G['path'] = path
        G['cross'] = next(f for f in range(int(LAST_GROUND), int(G['end'])) if nominal(f, path)[0] <= G['portal_y'] + 8.)
        fade = [frame_of(x) for x in CFG['fade']]
        assert fade[1] <= G['end'] - 2, ('fade must finish inside C9', fade, G['end'])
        END = G['end']
        rep['cinematic_timeout_s'] = cinematic_timeout()
        assert rep['cinematic_timeout_s'] > END / 30. + 1., ('BP CinematicTimeout too short for the new length', rep['cinematic_timeout_s'])
        seq = u.load_asset(SEQ)
        parts = h.sequence_parts(seq)
        before = {'end': seq.get_playback_end(), 'bindings': {b.get_name(): b.get_id().export_text() for b in parts['bindings']}}
        assert before['end'] == 312, before['end']
        seq.modify()
        pc.drop(seq, OWNED)
        seq.set_playback_end(END)
        for b in seq.get_bindings():
            for t in b.get_tracks():
                for s in t.get_sections():
                    if s.get_end_frame() == before['end']:
                        s.set_end_frame(END)
        pawn = parts['bindings'][0]
        anims = sorted(parts['anim_track'].get_sections(), key=h.span)
        for s in anims[1:]:
            parts['anim_track'].remove_section(s)
        anims[0].set_range(0, END)
        h.EASING.set_ease_out_duration(anims[0], 0)
        hidden = h.only(h.property_section(pawn, u.MovieSceneVisibilityTrack).get_all_channels())
        for k in list(hidden.get_keys()):
            hidden.remove_key(k)
        hidden.set_default(False)
        hidden.add_key(u.FrameNumber(0), False)
        # ---- pawn: X/Y/Z keyed from frame 0 (translation section) and yaw (heading section); both ease in from
        # wherever the cat really crossed the threshold and converge inside C1, where the cinematic cat is hidden.
        ease = CFG['pawn_ease_in']
        assert ease <= CUTS[0][3], 'pawn convergence must finish inside the POV cut'
        ch = h.transform_channels(parts['cat'])
        pc.keys(ch[0], [(0., X0), (float(END), X0)], pc.LINEAR, X0)
        pc.keys(ch[1], [(f, y) for f, y, _ in path])
        pc.keys(ch[2], [(f, z) for f, _, z in path])
        h.EASING.set_ease_in_duration(parts['cat'], h.tick(ease))
        heading = [s for s in h.property_track(pawn, u.MovieScene3DTransformTrack).get_sections() if not h.transform_channels(s)[1].get_keys()]
        rep['pawn_heading_sections'] = len(heading)
        for s in heading:
            hc = h.transform_channels(s)
            yaw = hc[5].get_default() if hc[5].has_default() else -90.
            pc.keys(hc[5], [(0., yaw), (float(END), yaw)], pc.LINEAR, yaw)
            s.set_range(0, END)
            h.EASING.set_ease_in_duration(s, h.tick(ease))
            rep['pawn_yaw'] = yaw
        rep['animation'] = add_cat(seq, pawn)
        rep['clips'] = G['clips']
        rep['fallback'] = G['fallback']
        rep['door'] = slam_door(seq)
        # ---- cameras: world space only, 9 cuts over the 4 existing bindings
        cams = dict(zip(old.CAMERA_NAMES, parts['bindings'][3:]))
        comps = dict(zip(old.CAMERA_NAMES, parts['camera_components']))
        secs = dict(zip(old.CAMERA_NAMES, parts['camera_sections']))
        rep['cameras'] = {}
        curves = {}
        for name, b in cams.items():
            for t in b.find_tracks_by_type(u.MovieScene3DAttachTrack):
                b.remove_track(t)
            c = CFG['cameras'][name]
            shakes = list(c['shake']) + (CFG['fallback_shake'].get(name, []) if 'DoorStartle' in G['fallback'] else [])
            curve = camera_rows(c, shakes)
            curves[name] = curve
            axes(secs[name], curve)
            comp = comps[name]
            comp.modify()
            comp.set_field_of_view(c['fov'])
            pc.lens(comp, focus=c['focus'], fstop=c['fstop'], blur=.03, exposure=c['exposure'])
            spawn = h.property_section(b, u.MovieSceneSpawnTrack)
            spawn.set_range(0, END)
            rep['cameras'][name] = {'fov': c['fov'], 'keys': len(curve), 'shake': shakes}
        cut_track = pc.only(t for t in seq.get_tracks() if isinstance(t, u.MovieSceneCameraCutTrack))
        for s in list(cut_track.get_sections()):
            cut_track.remove_section(s)
        rep['cuts'] = []
        rep['distance_cm'] = {}
        for label, name, a, z in CUTS:
            s = cut_track.add_section()
            s.set_range(a, z)
            s.set_camera_binding_id(seq.get_binding_id(cams[name]))
            s.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE)
            rep['cuts'].append([label, name, a, z, round(a / 30., 2), round((z - a) / 30., 2)])
            f = (a + z) / 2.
            e = [h.interpolate([(k[0], k[1][i]) for k in curves[name]], f) for i in range(3)]
            y, zz = nominal(f, path)
            rep['distance_cm'][label] = round(math.dist(e, (X0, y, zz - 15.)), 1)
        # ---- lights, parented to the portal actor (read its transform; no hard-coded portal position)
        L = CFG['light']
        tf = G['portal_tf']

        def local(p3):
            v = u.MathLibrary.inverse_transform_location(tf, u.Vector(*p3))
            return (v.x, v.y, v.z, 0., 0., 0., 1., 1., 1.)

        def light_rows(spec):
            rows = []
            spec = [(frame_of(r[0]), r[1], r[2:]) for r in spec]
            for (f0, an0, p0), (f1, an1, p1) in zip(spec, spec[1:]):
                if an0 == 'cat' and an1 == 'cat':
                    for f in range(int(f0), int(f1)):
                        rows.append((float(f), local(world('cat', *p0, path=path, f=f))))
                else:
                    rows.append((f0, local(world(an0, *p0, path=path, f=f0))))
            f, an, p = spec[-1]
            rows.append((f, local(world(an, *p, path=path, f=f))))
            return rows
        axes(parts['light_transform'], light_rows(L['blue_pos']))
        fill_b = old.fill_binding(seq)
        axes(h.property_section(fill_b, u.MovieScene3DTransformTrack), light_rows(L['fill_pos']))
        parts['light'].set_range(0, END)
        blue = sorted((frame_of(f), float(v)) for f, v in L['blue'])
        pc.keys(h.only(parts['light'].get_all_channels()), blue, pc.LINEAR, 300.)
        fs = h.property_section(fill_b, u.MovieSceneFloatTrack)
        fs.set_range(0, END)
        fill = sorted((frame_of(f), float(v)) for f, v in L['fill'])
        pc.keys(h.only(fs.get_all_channels()), fill, pc.LINEAR, 280.)
        a, z = fade
        parts['fade'].set_range(int(a), END)
        pc.keys(h.only(parts['fade'].get_all_channels()), [(a, 0.), (z, 1.), (END, 1.)])
        sparks_visible(seq, parts['bindings'][1])
        rep['portal_energy'] = portal_energy(seq, parts['bindings'][1]) if CFG['portal_energy_track'] else 'off'
        rep['portal_fx'] = portal_fx(seq, parts['bindings'][1])
        rep['mist_hidden'] = hide_mist(seq)
        rep['motes_hidden'] = hide_motes(seq, parts['bindings'][1])
        rep['ripples'], made = ripples(seq)
        now = {'bindings': {b.get_name(): b.get_id().export_text() for b in parts['bindings']}}
        assert now['bindings'] == before['bindings'], 'An existing binding GUID changed'
        pc.finish(seq, tuple(made), rep)
        rep.update(success=True, end=END, seconds=END / 30., materials_created=[m.get_path_name() for m in made],
                   portal_y=G['portal_y'], stop_y=G['stop_y'], contact_frame=CONTACT, cross_frame=G['cross'], fade=fade,
                   speed_cm_per_frame=V, last_ground=LAST_GROUND, air=[AIR, AIR_END],
                   path=path, sequence_sha256=pc.sha(SEQ_FILE), bindings=now['bindings'])
    except Exception:
        rep['error'] = traceback.format_exc()
        raise
    finally:
        (OUT / ('author_stage1_dry.json' if pc.mode() == 'dry' else 'author_stage1.json')).write_text(json.dumps(rep, indent=1, default=str), encoding='utf-8')
        print('PORTALCINE_S1', rep['success'], rep.get('end'), rep.get('clips'), str(rep.get('error'))[-1200:])


main()
