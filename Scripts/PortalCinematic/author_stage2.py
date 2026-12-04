"""Stage2 portal arrival, cork-pop 5-shot re-direction (2026-12-02, ~10 s).

Rebuilds LS_Stage2_PortalArrival from the pre-Compact base (Saved/PortalCinematic/Base, copied by run_editor.ps1).
A1 wide: black -> portal crackles open -> the cat pops out like a cork (fast parabola) and lands with a roll |
A2 medium: shake-off (+ spark ring) | A3 over the cat's shoulder: the portal pops shut with a flash, the cat startles
and looks back | A4 cat-eye pan statue -> plate -> gate | A5 crane to the orthographic 1170 gameplay view.
The Refine cat performs A1..A3 (cinematic-only); the gameplay-model CosmeticCat appears only from A5, so the model
change happens during the point-of-view shot when no cat is on screen.
Clips AN_PortalCine_RollLand / ShakeOff / StartleLookBack are used when they exist (same skeleton); otherwise the
fallback path runs (AirReach + Landing slide, Idle + transform shake, Idle + transform hop/turn). Re-run when they land.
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
import stage2_arrival_shots as old
import stage2_arrival_revision as rev

SEQ = '/Game/Cinematics/Stage2/Arrival/LS_Stage2_PortalArrival'
SEQ_FILE = pc.pristine('Content/Cinematics/Stage2/Arrival/LS_Stage2_PortalArrival.uasset')
CFG = json.loads((HERE / 'shots_s2.json').read_text(encoding='utf-8'))
OLD_END = rev.END
OLD_PORTAL_END = rev.PORTAL_END
OLD_RETURN = dict((n, a) for n, a, _ in rev.CUTS)['FaceReturn']
HANDOFF, CRANE_END, END = (CFG['handoff'][k] for k in ('frame', 'crane_end', 'end'))
assert abs(CFG['handoff']['seconds'] - HANDOFF / 30.) < 1e-6 and HANDOFF <= CRANE_END < END
assert HANDOFF + CFG['handoff']['blend'] * 30. <= CRANE_END + 6
SPARKS = 'ArrivalShakeSparkles'
OWNED = ('CompactArrivalCat', 'ArrivalExitRipple', SPARKS)
T = CFG['timing']
SPANS = {k: tuple(T[k]) for k in ('a1', 'a2', 'a3', 'a4', 'a5')}
assert SPANS['a5'][1] == END and all(SPANS[a][1] == SPANS[b][0] for a, b in zip('a1 a2 a3 a4'.split(), 'a2 a3 a4 a5'.split()))
REVEAL, TOUCH = T['reveal'], T['touchdown']
POV, RETURN = SPANS['a4'][0], SPANS['a5'][0]
PLANE_Y, X, FOOT = 3980.75, 1375., 26.2 - 24. + CFG['ground_offset']
SCALE = 2.
YAW = -180.
END_Y = CFG['end_y']
FPS = 30.


def smoother(t):
    t = min(1., max(0., t))
    return t * t * t * (t * (6. * t - 15.) + 10.)


def new_clip(key, skeleton):
    """The Blender clip if it is imported with the cinematic cat skeleton, else None (fallback path)."""
    c = CFG['clips']
    path = f"{c['folder']}/{c[key]}"
    if not u.EditorAssetLibrary.does_asset_exist(path):
        return None, 'missing'
    a = u.load_asset(path)
    if not isinstance(a, u.AnimSequence):
        return None, 'not AnimSequence'
    if a.get_editor_property('skeleton') != skeleton:
        return None, 'skeleton mismatch: ' + a.get_editor_property('skeleton').get_path_name()
    return a, 'used'


def fit(clip, first, last):
    """Play rate that fits the clip into [first, last] within the allowed range; returns (rate, real end frame)."""
    frames = clip.get_play_length() * FPS
    lo, hi = CFG['clips']['rate_range']
    rate = min(hi, max(lo, frames / float(last - first)))
    return rate, int(round(first + frames / rate))


def cat_rows(have):
    """[(frame, transform 9-tuple)] for the cinematic cat. have: {'roll','shake','startle'} -> bool."""
    L = CFG['landing']
    slide = L['roll_slide_cm'] if have['roll'] else L['fallback_slide_cm']
    y_td = END_Y + slide
    f = CFG['flight']
    n = TOUCH - REVEAL
    y0 = PLANE_Y + f['behind']
    dist = y0 - y_td
    v0 = 2. * dist / (n * (1. + f['speed_drop']))
    v1 = f['speed_drop'] * v0
    h0, rise = f['start_height'], f['apex_rise']
    s = (math.sqrt(rise) + math.sqrt(rise + h0)) / n
    c, b = s * s, 2. * math.sqrt(rise) * s
    rows = [(0, y0, FOOT + h0, 0., 0., YAW)]
    for k in range(n + 1):
        y = y0 - (v0 * k + .5 * (v1 - v0) * k * k / n)
        rows.append((REVEAL + k, y, max(FOOT, FOOT + h0 + b * k - c * k * k), 0., 0., YAW))
    assert abs(rows[-1][1] - y_td) < 1e-6 and abs(rows[-1][2] - FOOT) < 1e-6
    r0, r1 = T['roll']
    r0 = TOUCH
    for fr in range(r0 + 1, r1 + 1):
        t = (fr - r0) / (r1 - r0)
        rows.append((fr, y_td - slide * (1. - (1. - t) ** 2), FOOT, 0., 0., YAW))
    assert abs(rows[-1][1] - END_Y) < 1e-6
    a, z = T['shake']
    rows.append((a, END_Y, FOOT, 0., 0., YAW))
    if not have['shake']:
        sh = CFG['shake']
        for fr in range(a, z + 1):
            t = (fr - a) / (z - a)
            env = math.sin(math.pi * t) ** .7 * (1. - .45 * t)
            w = math.sin(2. * math.pi * (fr - a) / sh['period_frames'])
            rows.append((fr, END_Y, FOOT + sh['bob_cm'] * abs(w) * env, 0., sh['pitch_deg'] * w * env, YAW))
    rows.append((z, END_Y, FOOT, 0., 0., YAW))
    st = CFG['startle_fallback']
    if have['startle']:
        yaw = YAW + CFG['startle_clip_yaw']
        # the startle crouch puts the hind paws ~3 cm under the idle paw height: lift the actor while it holds
        lift = CFG.get('startle_clip_lift', {'cm': 0., 'frames': [T['startle'][0], T['startle'][0] + 4]})
        l0, l1 = lift['frames']
        rows += [(T['startle'][0], END_Y, FOOT, 0., 0., YAW), (T['startle'][0] + 4, END_Y, FOOT, 0., 0., yaw),
                 (l0, END_Y, FOOT, 0., 0., yaw), (l1, END_Y, FOOT + lift['cm'], 0., 0., yaw)]
        foot_end = FOOT + lift['cm']
    else:
        h0_, hp, h1 = st['hop_frames']
        t0, t1 = st['turn_frames']
        yaw = st['yaw_to']
        foot_end = FOOT
        for fr in range(min(h0_, t0), max(h1, t1) + 1):
            hop = st['hop_cm'] * (math.sin(math.pi * (fr - h0_) / (hp - h0_) / 2.) if h0_ <= fr <= hp else
                                  math.cos(math.pi * (fr - hp) / (h1 - hp) / 2.) if hp < fr <= h1 else 0.)
            # fast whip: smoothstep with most of the turn in the first half
            tt = min(1., max(0., (fr - t0) / (t1 - t0))) ** .6
            rows.append((fr, END_Y, FOOT + max(0., hop), 0., 0., st['yaw_from'] + (yaw - st['yaw_from']) * smoother(tt)))
    rows.append((END, END_Y, foot_end, 0., 0., yaw))
    rows.sort(key=lambda r: r[0])
    dedup = {}
    for r in rows:
        dedup[r[0]] = r
    rows = [dedup[k] for k in sorted(dedup)]
    return [(fr, (X, y, z_, ro, p, yw, SCALE, SCALE, SCALE)) for fr, y, z_, ro, p, yw in rows], y_td


def eased(poses, step=2):
    """[(frame, values tuple)] -> dense rows, smootherstep between consecutive poses (identical poses = hold)."""
    out = []
    for i, ((f0, v0), (f1, v1)) in enumerate(zip(poses, poses[1:])):
        n = max(1, int(math.ceil((f1 - f0) / step)))
        last = i == len(poses) - 2
        for j in range(n + (1 if last else 0)):
            f = f0 + (f1 - f0) * j / n
            t = smoother(j / n)
            out.append((f, tuple(a + (b - a) * t for a, b in zip(v0, v1))))
    return out


def look(frame, eye, aim, fov):
    r = u.MathLibrary.find_look_at_rotation(u.Vector(*eye), u.Vector(*aim))
    return frame, [*eye, 0., r.pitch, r.yaw, 1., 1., 1.], fov


def move_curve(poses):
    dense = eased([(f, (*e, *a, fov)) for f, e, a, fov in poses])
    rows, prev = [], None
    for f, v in dense:
        fr, row, fov = look(f, v[:3], v[3:6], v[6])
        if prev is not None:
            row[5] = prev + (row[5] - prev + 180.) % 360. - 180.
        prev = row[5]
        rows.append((fr, row, fov))
    return rows


def gaze_curve():
    dense = eased([(f, (p, y, fov)) for f, p, y, fov in CFG['gaze']])
    return [(f, [*rev.EYE, 0., p, y, 1., 1., 1.], fov) for f, (p, y, fov) in dense]


def return_curve(gameplay):
    """Front hold, rise, then orbit to the exact gameplay view."""
    c = CFG['return_cam']
    subject = (1375., 3690., 28.)
    front = rev.aim(RETURN, tuple(c['eye']), subject, c['width'])
    pitch1, yaw1, roll1 = gameplay['pyr']
    pitch0, yaw0 = front[1][4:6]
    yaw1 = yaw0 + (yaw1 - yaw0 + 180.) % 360. - 180.
    r0 = math.dist(subject[:2], front[1][:2])
    r1 = math.hypot(gameplay['xyz'][0] - 1375., gameplay['xyz'][1] - 3700.)
    end = [gameplay['xyz'][0] + r1 * math.cos(math.radians(yaw1)), gameplay['xyz'][1] + r1 * math.sin(math.radians(yaw1)),
           gameplay['xyz'][2] + r1 * math.tan(math.radians(pitch1))]
    hold = c['hold']
    rows = [front, (hold, list(front[1]), front[2])]
    for f in (*range(hold + 3, CRANE_END, 3), CRANE_END):
        t = (f - hold) / (CRANE_END - hold)
        s = smoother(t)
        l = smoother(min(t / c.get('lift', .5), 1.))
        w = smoother(max(0., (t - c.get('width_delay', 0.)) / (1. - c.get('width_delay', 0.))))
        yaw, pitch = yaw0 + (yaw1 - yaw0) * s, pitch0 + (pitch1 - pitch0) * l
        radius = r0 + (r1 - r0) * s
        cx, cy, cz = [a + (b - a) * s for a, b in zip(subject, end)]
        eye = [cx - radius * math.cos(math.radians(yaw)), cy - radius * math.sin(math.radians(yaw)), cz - radius * math.tan(math.radians(pitch))]
        rows.append((f, [*eye, s * roll1, pitch, yaw, 1., 1., 1.], front[2] * (gameplay['width'] / front[2]) ** w))
    rows.append((END, rows[-1][1], rows[-1][2]))
    return rows


def sparkles(seq):
    """Reuse the portal's orbit-spark ring as a small burst around the cat while it shakes."""
    sp = CFG['sparkles']
    a, z = sp['frames']
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    tmp = actors.spawn_actor_from_class(u.StaticMeshActor.static_class(), u.Vector(), u.Rotator(), transient=True)
    mesh = tmp.get_editor_property('static_mesh_component')
    mesh.set_static_mesh(u.load_asset(sp['mesh']))
    mesh.set_editor_property('cast_shadow', False)
    mesh.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    pc.no_collision(tmp, mesh)
    b = seq.add_spawnable_from_instance(tmp)
    b.set_name(SPARKS)
    b.get_object_template().set_actor_enable_collision(False)
    assert actors.destroy_actor(tmp)
    pc.spawn_range(b, a, z)
    s0, s1 = sp['scale']
    rows = []
    for f in range(a, z + 1):
        t = (f - a) / (z - a)
        k = s0 + (s1 - s0) * smoother(min(1., t / .45)) * (1. - smoother(max(0., (t - .7) / .3)))
        rows.append((f, (*sp['center'], 0., sp['spin_deg'] * t, 0., max(k, .001), max(k, .001), max(k, .001))))
    pc.transform(b, rows, END)
    return b


def cat_animation(track, mesh, have_clips):
    """Section list for the cinematic cat; returns a report of what played where."""
    air, land = pc.clip('AN_CompactPortal_AirReach'), pc.clip('AN_BlackCat_Landing')
    idle = u.load_asset('/Game/Characters/BlackCat/Refine_20261125/AN_BlackCat_Idle')
    for c in (air, land, idle):
        assert c.get_editor_property('skeleton') == mesh.get_editor_property('skeleton'), c.get_name()
    wb = T['blend']
    out = []

    def add(clip, a, z, rate, src, ei, eo):
        pc.animation(track, clip, a, z, rate, src, ei, eo)
        out.append([clip.get_name(), a, z, round(rate, 3), src])

    actions = []
    roll = have_clips['roll']
    if roll:
        # RollLand starts on AirReach source f19 and touches down on its own f6 (root-relative pose; the transform
        # brings the actor to the floor by TOUCH). Air plays straight into that pose, so no blend at the join.
        cf, src = CFG['clips']['roll_contact_frame'], CFG['clips']['air_handoff_src']
        a = TOUCH - cf
        a0 = REVEAL - 2
        add(air, 0, REVEAL, 1., -float(src - (a - a0)), 0, 0)
        add(air, a0, a, 1., float(src - (a - a0)), 2, 0)
        z = int(round(a + roll.get_play_length() * FPS))
        add(roll, a, z, 1., 0., 0, wb)
        land_end = z
    else:
        add(air, 0, REVEAL, 1., -4., 0, 0)
        add(air, REVEAL - 2, TOUCH + 2, 1., 4., 2, 2)
        lr = CFG['landing']['fallback_landing_rate']
        z = int(TOUCH + min(36., land.get_play_length() * FPS) / lr)
        add(land, TOUCH, z, lr, 0., 2, wb)
        land_end = z
    for key in ('shake', 'startle'):
        clip = have_clips[key]
        if clip:
            a, z = T[key]
            rate, z2 = fit(clip, a, z)
            actions.append((clip, a, min(z2, POV), rate))
    gaps, cur = [], land_end
    for clip, a, z, rate in actions:
        if a > cur:
            gaps.append((cur, a))
        cur = max(cur, z)
    if cur < POV:
        gaps.append((cur, POV))
    for a, z in gaps:
        add(idle, max(0, a - wb), min(POV, z + wb), 1., 0., wb, wb if z < POV else 0)
    for clip, a, z, rate in actions:
        add(clip, a, z, rate, 0., wb, wb if z < POV else 0)
    return out


def main():
    rep = {'success': False, 'mode': pc.mode(), 'preexisting': pc.dirty()}
    assert pc.mode() == 'dry' or not pc.dirty(), pc.dirty()
    try:
        seq = u.load_asset(SEQ)
        bs = old.bindings(seq)
        previous_end = seq.get_playback_end()
        assert previous_end == OLD_END, previous_end
        guids = {n: old.guid(b) for n, b in bs.items() if n not in (*OWNED, 'ArrivalExitRippleMaterial')}
        fr = old.section(bs['FaceReturn'], u.MovieScene3DTransformTrack)
        last = [sorted((old.frameof(k), k.get_value()) for k in ch.get_keys())[-1] for ch in pc.doubles(fr)]
        wch, = old.section(bs['FaceReturnLens'], u.MovieSceneFloatTrack).get_channels_by_type(u.MovieSceneScriptingFloatChannel)
        width = sorted((old.frameof(k), k.get_value()) for k in wch.get_keys())[-1]
        v = [x for _, x in last]
        gameplay = {'xyz': v[:3], 'pyr': [v[4], v[5], v[3]], 'width': width[1]}
        rep['gameplay_view'] = gameplay
        assert abs(gameplay['width'] - 1170.) < .5, gameplay
        seq.modify()
        pc.drop(seq, OWNED)
        bs = old.bindings(seq)
        seq.set_playback_end(END)
        extended = []
        cosmetic_anim = pc.only(bs['CosmeticCat'].find_tracks_by_type(u.MovieSceneSkeletalAnimationTrack))
        shift = RETURN - OLD_RETURN
        hold_end = CFG['portal_hold_end']
        for b in seq.get_bindings():
            for t in b.get_tracks():
                for sec in list(t.get_sections()):
                    a, z = sec.get_start_frame(), sec.get_end_frame()
                    if t == cosmetic_anim:
                        # gameplay-model cat: move its idle / gentle head reaction into the A5 crane
                        if a >= 250:
                            sec.set_range(a + shift, END if z >= OLD_END else z + shift)
                        elif z >= OLD_END - 120:
                            sec.set_end_frame(END if z >= OLD_END else z + shift)
                        extended.append([b.get_name(), 'anim', a, z, sec.get_start_frame(), sec.get_end_frame()])
                    elif z == OLD_END:
                        sec.set_end_frame(END)
                    elif z == OLD_PORTAL_END:
                        sec.set_end_frame(hold_end)
                        # keys that switched the portal off at the old end move to the new end
                        for ch in sec.get_all_channels():
                            for key in list(ch.get_keys()):
                                kf = key.get_time(u.MovieSceneTimeUnit.DISPLAY_RATE).frame_number.value
                                if OLD_PORTAL_END - 3 <= kf <= OLD_PORTAL_END:
                                    key.set_time(u.FrameNumber(kf - OLD_PORTAL_END + hold_end), 0., u.MovieSceneTimeUnit.DISPLAY_RATE)
                                    extended.append([b.get_name(), 'key', kf, kf - OLD_PORTAL_END + hold_end, str(key.get_value())])
                        extended.append([b.get_name(), t.get_class().get_name(), a, z, sec.get_start_frame(), sec.get_end_frame()])
                    elif z > END and a < END:
                        sec.set_end_frame(END)
        for t in seq.get_tracks():
            for sec in t.get_sections():
                if sec.get_end_frame() > END and sec.get_start_frame() < END:
                    sec.set_end_frame(END)
        # the portal used to switch off at 87 (planes hidden) / 91 (actor despawn): keep it until it has popped shut
        shift_keys = hold_end - OLD_PORTAL_END
        for b in seq.get_bindings():
            if b.get_name() not in ('ArrivalPortal', 'Surface', 'PortalDepthCore', 'PortalAetherHalo', 'PortalOrbitSparks'):
                continue
            for t in b.get_tracks():
                if not isinstance(t, (u.MovieSceneVisibilityTrack, u.MovieSceneSpawnTrack)):
                    continue
                for sec in t.get_sections():
                    for ch in sec.get_all_channels():
                        for key in list(ch.get_keys()):
                            kf = key.get_time(u.MovieSceneTimeUnit.DISPLAY_RATE).frame_number.value
                            if 80 <= kf <= OLD_PORTAL_END:
                                key.set_time(u.FrameNumber(kf + shift_keys), 0., u.MovieSceneTimeUnit.DISPLAY_RATE)
                                extended.append([b.get_name(), 'key', kf, kf + shift_keys, str(key.get_value())])
        rep['retimed_sections'] = extended
        # ---- black start (director holds black from BeginPlay), quick fade-in on the crackling portal
        for t in [t for t in seq.get_tracks() if isinstance(t, u.MovieSceneFadeTrack)]:
            seq.remove_track(t)
        fade = seq.add_track(u.MovieSceneFadeTrack).add_section()
        fade.set_range(0, CFG['fade'][-1][0] + 2)
        fade.set_completion_mode(pc.RESTORE)
        pc.keys(pc.only(fade.get_all_channels()), CFG['fade'], pc.LINEAR, 1.)
        # ---- cinematic cat
        cat = pc.cat_spawnable(seq, 'CompactArrivalCat', END)
        mesh = cat.get_object_template().get_editor_property('skeletal_mesh_component').get_skeletal_mesh_asset()
        skeleton = mesh.get_editor_property('skeleton')
        have_clips, rep['clips'] = {}, {}
        for key in ('roll', 'shake', 'startle'):
            have_clips[key], rep['clips'][key] = new_clip(key, skeleton)
        rows, y_td = cat_rows({k: bool(c) for k, c in have_clips.items()})
        pc.transform(cat, rows, END)
        pc.visible_track(cat, [(0, False), (REVEAL, True), (POV, False)], END)
        track = cat.add_track(u.MovieSceneSkeletalAnimationTrack)
        rep['cat_anim'] = cat_animation(track, mesh, have_clips)
        pc.visible_track(bs['CosmeticCat'], [(0, False), (RETURN, True)], END)
        sparkles(seq)
        # ---- cuts
        master = pc.only(t for t in seq.get_tracks() if isinstance(t, u.MovieSceneCameraCutTrack))
        cuts = sorted(master.get_sections(), key=lambda p: p.get_start_frame())
        names = ('Entrance', 'RearWalk', 'Face', 'Puzzle', 'FaceReturn')
        span_of = dict(zip(names, (SPANS[k] for k in ('a1', 'a2', 'a3', 'a4', 'a5'))))
        for part, name in zip(cuts, names, strict=True):
            assert part.get_camera_binding_id().export_text() == seq.get_binding_id(bs[name]).export_text()
            part.set_range(*span_of[name])
        curves = {n_: move_curve(CFG['cams'][n_]) for n_ in ('Entrance', 'RearWalk', 'Face')}
        curves['Puzzle'] = gaze_curve()
        curves['FaceReturn'] = return_curve(gameplay)
        rep['distance_cm'] = {}
        for name, curve in curves.items():
            comp = bs[name].get_object_template().get_editor_property('CameraComponent')
            interp = pc.AUTO if name == 'FaceReturn' else pc.LINEAR
            pc.transform(bs[name], [(f, r) for f, r, _ in curve], END, interp)
            persp = name != 'FaceReturn'
            comp.modify()
            if persp:
                comp.set_editor_property('projection_mode', u.CameraProjectionMode.PERSPECTIVE)
                comp.set_editor_property('field_of_view', curve[0][2])
            else:
                comp.set_editor_property('ortho_width', curve[0][2])
            if name + 'Lens' in bs:
                ch, = old.section(bs[name + 'Lens'], u.MovieSceneFloatTrack).get_channels_by_type(u.MovieSceneScriptingFloatChannel)
                pc.keys(ch, [(f, w) for f, _, w in curve], interp, curve[0][2])
            o = CFG['lens'].get(name, {})
            if o:
                pc.lens(comp, **o)
            if name in CFG['cams']:
                a, z = span_of[name]
                mid = min(curve, key=lambda r: abs(r[0] - (a + z) / 2.))
                cy = min(rows, key=lambda r: abs(r[0] - mid[0]))[1][1]
                rep['distance_cm'][name] = round(math.dist(mid[1][:3], (X, cy, FOOT + 12.)), 1)
        rep['lens_bindings'] = sorted(n_ for n_ in bs if n_.endswith('Lens'))
        # ---- lights
        for name, L in CFG['lights'].items():
            c = bs[name].get_object_template().get_editor_property('PointLightComponent')
            c.modify()
            c.set_light_color(u.LinearColor(*L['color'], 1.))
            c.set_attenuation_radius(L['radius'])
            c.set_editor_property('source_radius', L.get('source', 24.))
            c.set_intensity(max(k[1] for k in L['keys']))
            pc.transform(bs[name], [(f, (*p, 0., 0., 0., 1., 1., 1.)) for f, p in L['path']], END)
            ch, = old.section(bs[name + 'Bulb'], u.MovieSceneFloatTrack).get_channels_by_type(u.MovieSceneScriptingFloatChannel)
            old.section(bs[name + 'Bulb'], u.MovieSceneFloatTrack).set_range(0, END)
            pc.keys(ch, [(f, float(v_)) for f, v_ in L['keys']], pc.LINEAR, float(L['keys'][0][1]))
        bl = old.section(bs['BlueLight'], u.MovieSceneFloatTrack)
        # afterglow: the portal actor (and its BlueLight) outlives the closed planes until the POV cut
        glow_end = CFG.get('portal_glow_end', hold_end)
        assert glow_end >= hold_end and CFG['portal_light'][-1][0] <= glow_end
        if glow_end > hold_end:
            bl.set_end_frame(glow_end)
            spawn = old.section(bs['ArrivalPortal'], u.MovieSceneSpawnTrack)
            for ch_ in spawn.get_all_channels():
                for key in list(ch_.get_keys()):
                    if key.get_time(u.MovieSceneTimeUnit.DISPLAY_RATE).frame_number.value == hold_end and not key.get_value():
                        key.set_time(u.FrameNumber(glow_end), 0., u.MovieSceneTimeUnit.DISPLAY_RATE)
                        rep.setdefault('glow', []).append(['ArrivalPortal despawn', hold_end, glow_end])
            # every portal section that ended with the despawn must keep its closed state (hidden / tiny) until then,
            # otherwise RESTORE_STATE would pop the full portal back for the glow frames
            for n_ in ('ArrivalPortal', 'Surface', 'PortalDepthCore', 'PortalAetherHalo', 'PortalOrbitSparks', 'Stone'):
                for t_ in bs[n_].get_tracks():
                    for sec_ in t_.get_sections():
                        if sec_.get_end_frame() == hold_end:
                            sec_.set_end_frame(glow_end)
                            rep.setdefault('glow', []).append([n_, t_.get_class().get_name(), hold_end, glow_end])
        ch, = bl.get_channels_by_type(u.MovieSceneScriptingFloatChannel)
        pc.keys(ch, [(f, float(v_)) for f, v_ in CFG['portal_light']], pc.LINEAR, float(CFG['portal_light'][0][1]))
        # portal crackles open in A1, holds, pops shut (swell -> 0) in A3
        C = CFG['portal_scale']
        assert C[-1][0] <= hold_end - 4, 'portal must be shut before its planes are hidden'
        for name in (*old.PLANES, old.STYLE_COMPONENT):
            sec = old.section(bs[name], u.MovieScene3DTransformTrack)
            tr = pc.doubles(sec)
            base = [sorted((old.frameof(k), k.get_value()) for k in c.get_keys())[0][1] if c.get_keys() else c.get_default() for c in tr[6:9]]
            rep.setdefault('portal_scale_base', {})[name] = base
            for c, b in zip(tr[6:9], base):
                flat = abs(b - 1.) < 1e-4 and c is not tr[6] and name in old.PLANES and c is tr[8]
                depth = name == old.STYLE_COMPONENT and c is tr[7]
                pc.keys(c, [(f, b if (flat or depth) else b * s) for f, s in C], pc.LINEAR, b)
            rep.setdefault('portal_ranges', {})[name] = [sec.get_start_frame(), sec.get_end_frame()]
        # nothing in this sequence may move or show the Gate11 bars (map fix keeps them at Y 3210)
        rep['bindings'] = sorted(b.get_name() for b in seq.get_bindings())
        rep['gate_bindings'] = [n_ for n_ in rep['bindings'] if 'gate' in n_.lower() and 'key' not in n_.lower() or 'bars' in n_.lower()]
        assert not rep['gate_bindings'], rep['gate_bindings']
        after = {n_: old.guid(b) for n_, b in old.bindings(seq).items()}
        assert all(after[n_] == g for n_, g in guids.items()), 'An existing binding GUID changed'
        pc.finish(seq, (), rep)
        rep.update(success=True, end=END, seconds=END / 30., spans=span_of, touchdown_y=y_td, cosmetic_shift=shift,
                   rows=[(f, r[1], r[2], r[3], r[4], r[5]) for f, r in rows], timing=T,
                   foot_z=FOOT, handoff=CFG['handoff'], sequence_sha256=pc.sha(SEQ_FILE))
    except Exception:
        rep['error'] = traceback.format_exc()
        raise
    finally:
        (pc.OUT / ('author_stage2_dry.json' if pc.mode() == 'dry' else 'author_stage2.json')).write_text(json.dumps(rep, indent=1, default=str), encoding='utf-8')
        print('PORTALCINE_S2', rep['success'], rep.get('end'), rep.get('clips'), str(rep.get('error'))[-1200:])


main()
