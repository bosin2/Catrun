"""BlackCat Final78 ending clips for OpeningEnding.md E1 (2026-12-02, Claude). Root runs it; never edits the source.

  Brief: Saved/AgentCollaboration/20261202/blackcat_final78_source_brief.md
  blender --background --factory-startup --disable-autoexec "C:/Users/whghk/Desktop/CastleKit/BlackCat/Final/SK_BlackCat_Final.blend" ^
          --python-exit-code 1 --python author.py -- --out <NEW dir> [--side left|right]

Actions (30 fps, root fixed at the Idle f1 root, all four paws planted on Idle f1 footprints; never returns to front Idle):
  AN_BlackCat_Ending_LookBackGaze     continuous 3.0 s working action f1-91 (91 samples): turn f1-46, hold f46-91, f46
                                      shared (blackcat_final78_source_brief.md section 1). Split deliveries below, 46 keys each:
  AN_BlackCat_Ending_EarPerkLookBack  E1 4.0-5.5 s  footsteps behind -> ears snap up and swivel toward the sound ->
                                      tiny counter-anticipation -> head/neck/chest turn back over the shoulder with
                                      successive breaking, a blink in the turn, a small overshoot, settle into the gaze.
  AN_BlackCat_Ending_HeldGazeTail     E1 16.5-18 s held gaze on Maou, loopable: breath one cycle, slow tail S-sway
                                      travelling base->tip, tiny ear twitch. Frame 1 == LookBack frame 46 (same pose
                                      object) and frame 46 == frame 1 (whole periods), so LookBack->Hold->Hold... is seamless.

Preservation: source SHA pre/post, signature() of geometry/UV/weights/materials/rest78/objects/the 11 original actions
before and after (and the saved copy is verified again by verify_preservation.py). Output: a NEW folder only (refuses an
existing path), work blend SK_BlackCat_EndingE1.blend + manifest.json + QA/. Nothing is exported here (qa_export.py).
"""
import json
import math
import pathlib
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ecat_common as C  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
args = dict(zip(argv[0::2], argv[1::2]))
OUT = pathlib.Path(args['--out']).resolve()
AUTHORIZED_OUTPUT = pathlib.Path(r'C:/Users/whghk/Catrun/SourceArt/Cinematics/BlackCatEnding').resolve()
assert OUT.parent == AUTHORIZED_OUTPUT and OUT.name.startswith('Run_'), 'Use a new direct Run_* child of BlackCatEnding'
SIDE = args.get('--side', 'left')
assert SIDE in ('left', 'right'), SIDE
TURN = 1. if SIDE == 'left' else -1.   # left = toward the cat's +X (ear_L side); yaw about +Z is CCW from above

N = 46                    # frames per clip (45 intervals = 1.5 s at 30 fps)
LOOP = N - 1              # hold period in frames

# --- Pose targets (degrees). Limits keep the turn readable without an unnatural neck twist:
# total head heading ~118 deg = lumbar 6 + spine 12 + chest 20 + neck 38 + head 42; neck+head <= 80 deg.
YAW = {'lumbar': 6., 'spine': 12., 'chest': 20., 'neck': 38., 'head': 42.}
HEAD_PITCH_UP = 9.        # looking up toward a standing/kneeling Maou
HEAD_TILT = 7.            # curious head tilt
EAR_ERECT = 14.           # ears rotate toward vertical (perk) - never down/out (no flattening)
EAR_SWIVEL_SOUND = 55.    # pinnae swivel toward the sound behind before the head moves
EAR_SWIVEL_GAZE = 12.     # once the head faces the sound the ears come round to face it again


def main():
    assert pathlib.Path(bpy.data.filepath).resolve() == C.SOURCE.resolve(), bpy.data.filepath
    source_sha_before = C.sha(C.SOURCE)
    assert source_sha_before == C.SOURCE_SHA256, source_sha_before
    assert not OUT.exists(), f'output exists, refusing: {OUT}'
    assert C.original_action_set_exact(), sorted(a.name for a in bpy.data.actions)   # exactly the 11, nothing else
    ue_before = C.ue_hashes()
    for k, (_, expected) in C.UE_FILES.items():
        assert ue_before[k] == expected, (k, ue_before[k])
    OUT.mkdir(parents=True); (OUT / 'QA').mkdir()
    sc = bpy.context.scene; sc.render.fps = C.FPS; sc.render.fps_base = 1.
    arm, mesh = C.objects()
    assert len(arm.data.bones) == 78, len(arm.data.bones)
    before = C.signature()
    (OUT / 'QA/source_bones.json').write_text(json.dumps(C.rest_bones()))

    idle = C.sample('AN_BlackCat_Idle', 1)
    sleep = C.sample('AN_BlackCat_Sleep', 1)       # closed lids (the elevator C09 uses the same source for eyes)
    # breathing range from the original Idle: frame of greatest breath_rib_L displacement vs frame 1
    idle_frames = [C.sample('AN_BlackCat_Idle', f) for f in range(1, 242)]
    breath_names = [n for n in idle if n.startswith('breath_')]
    def breath_mag(p): return sum((p[n][0] - idle[n][0]).length + (p[n][1].rotation_difference(idle[n][1])).angle * .01 for n in breath_names)
    breath_peak = max(idle_frames, key=breath_mag)
    C.apply(idle)
    pb = arm.pose.bones
    feet = {n: pb[n].head.copy() for n in C.FEET}
    foot_rot = {n: pb[n].matrix.to_quaternion() for n in C.FEET}
    root_idle = (pb['root'].location.copy(), pb['root'].rotation_quaternion.copy())

    def breath(phase):
        """0..1 periodic; 0 = Idle frame-1 breath state."""
        k = .5 - .5 * math.cos(2 * math.pi * phase)
        out = {}
        for n in breath_names:
            a, b = idle[n], breath_peak[n]
            out[n] = (a[0].lerp(b[0], k), a[1].slerp(b[1], k), a[2].lerp(b[2], k))
        return out

    def head_axes():
        q = C.delta_rotation('head')
        up = q @ Vector((0, 0, 1)); fwd = q @ Vector((0, -1, 0)); lat = q @ Vector((1, 0, 0))
        return up, fwd, lat

    def ears(erect, swivel):
        """Head-relative ear motion: erect (toward vertical, medial) and swivel (pinna opening rotates outward/back)."""
        q = C.delta_rotation('head')
        for side, sgn in (('L', 1.), ('R', -1.)):
            pivot = pb['ear_' + side].head.copy()
            C.rotate_about('ear_' + side, q @ Vector((0, 1, 0)), -sgn * erect, pivot)       # tip moves medially/up
            C.rotate_about('ear_' + side, q @ Vector((0, 0, 1)), sgn * swivel, pivot)       # opening turns outward/back

    def lids(closed):
        if closed <= 0.:
            return
        for n in pb.keys():
            if n.startswith('Lid_'):
                a = pb[n]; o, c_ = idle[n], sleep[n]
                a.location = o[0].lerp(c_[0], closed); a.rotation_quaternion = o[1].slerp(c_[1], closed); a.scale = o[2].lerp(c_[2], closed)
        bpy.context.view_layer.update()

    def tail(sway_phase, sway_amp, flick=0.):
        """S-wave travelling base->tip, sideways (axis = bone direction x X), plus an optional reaction flick."""
        for i in range(1, 8):
            n = 'tail_%02d' % i
            bpy.context.view_layer.update()
            d = (pb[n].tail - pb[n].head).normalized()
            axis = d.cross(Vector((1, 0, 0)))
            if axis.length < 1e-6:
                continue
            w = .35 + .65 * (i - 1) / 6.                      # more motion toward the tip
            ang = sway_amp * w * math.sin(2 * math.pi * sway_phase - (i - 1) * .55) + flick * w * (1 if i > 3 else .4)
            C.rotate_about(n, axis, ang)
            if i >= 5:                                        # slight tip curl breathing with the sway
                C.rotate_about(n, d.cross(Vector((0, 0, 1))) if d.cross(Vector((0, 0, 1))).length > 1e-6 else Vector((1, 0, 0)),
                               2.5 * math.sin(2 * math.pi * sway_phase - 1.2))

    def body(turn, pitch, tilt, anticip):
        """turn: 0..~1.06 per-bone fractions dict; anticipation is a small opposite heading (deg) before the turn."""
        for name in ('lumbar', 'spine', 'chest', 'neck', 'head'):
            C.rotate_about(name, (0, 0, 1), TURN * YAW[name] * turn[name])
        if anticip:
            C.rotate_about('neck', (0, 0, 1), -TURN * anticip * .4); C.rotate_about('head', (0, 0, 1), -TURN * anticip * .6)
        if pitch:
            _, _, lat = head_axes()
            # right-hand rule: +angle about the lateral (+X-like) axis turns the -Y face DOWN, so look up = -pitch
            C.rotate_about('head', lat, -pitch)
        if tilt:
            _, fwd, _ = head_axes()
            C.rotate_about('head', fwd, -TURN * tilt)

    def pose(turn, pitch, tilt, anticip, erect, swivel, closed, sway_phase, sway_amp, flick, breath_phase, twitch=0.):
        C.apply(idle)
        b = breath(breath_phase)
        for n, v in b.items():
            pb[n].location, pb[n].rotation_quaternion, pb[n].scale = v
        pb['root'].location, pb['root'].rotation_quaternion = root_idle[0].copy(), root_idle[1].copy()
        bpy.context.view_layer.update()
        body(turn, pitch, tilt, anticip)
        ears(erect, swivel)
        if twitch:
            C.rotate_about('ear_tip_L', C.delta_rotation('head') @ Vector((1, 0, 0)), twitch)
        lids(closed)
        tail(sway_phase, sway_amp, flick)
        C.solve_feet(feet, foot_rot)
        return C.capture()

    full = {k: 1. for k in YAW}

    def gaze(k):
        """Held gaze pose, k = frame index within the loop (0..45); k=0 and k=45 are identical."""
        ph = k / LOOP
        twitch = 4. * C.bump(k, 26, 28, 32)                   # one tiny ear-tip twitch per loop
        return pose(full, HEAD_PITCH_UP, HEAD_TILT, 0., EAR_ERECT, EAR_SWIVEL_GAZE, 0., ph, 6., 0., ph, twitch)

    hold0 = gaze(0)

    look = []
    for f in range(1, N + 1):
        if f == N:
            look.append(hold0); continue                       # exact seam: the very same pose object
        # ears lead (f5-10, quick perk with a little overshoot), then come round to the gaze as the head arrives
        erect = EAR_ERECT * C.ease_out_back((f - 5) / 5., 1.6)
        swivel = EAR_SWIVEL_SOUND * C.ease_out_back((f - 5) / 6., 1.4)
        swivel = swivel + (EAR_SWIVEL_GAZE - EAR_SWIVEL_SOUND) * C.s((f - 18) / 14.)
        anticip = 6. * C.bump(f, 9, 12, 15)                   # small counter-turn before the move
        starts = {'lumbar': 13, 'spine': 13, 'chest': 13, 'neck': 14, 'head': 15}   # successive breaking
        turn = {k: C.ease_out_back((f - st) / 13., 1.15) for k, st in starts.items()}
        pitch = HEAD_PITCH_UP * C.s((f - 16) / 16.)
        tilt = HEAD_TILT * C.s((f - 22) / 14.)
        closed = C.bump(f, 16, 18, 22)                        # blink inside the turn
        flick = 7. * C.bump(f, 6, 10, 20)                     # tail reacts to the sound
        # tail/breath blend into the held loop's phase-0 state by the last frames
        # Reach the periodic hold amplitude by f40. The final six frames use
        # the exact hold curve, preserving local velocity across the clip cut.
        blend = C.s((f - 30) / 10.)
        ph_end = (f - N) / LOOP                               # ends at 0 on the last frame
        look.append(pose(turn, pitch, tilt, anticip, erect, swivel, closed,
                         ph_end, 6. * blend, flick * (1 - blend), ph_end))
    hold = [hold0] + [gaze(k) for k in range(1, LOOP)] + [hold0]
    assert len(look) == N and len(hold) == N
    # Continuous 3.0 s working action f1-91 (91 samples, 90 intervals): turn f1-46, hold f46-91, f46 shared.
    full_clip = look + hold[1:]
    assert len(full_clip) == 2 * N - 1 == 91

    a0 = C.bake(C.NEW_PREFIX + 'LookBackGaze', full_clip)
    a1 = C.bake(C.NEW_PREFIX + 'EarPerkLookBack', look)
    a2 = C.bake(C.NEW_PREFIX + 'HeldGazeTail', hold)
    after = C.signature()
    assert after == before, 'original geometry, rig, objects or actions changed'
    assert C.sha(C.SOURCE) == source_sha_before
    assert C.ue_hashes() == ue_before, 'UE mesh/skeleton files changed during authoring'
    blend_path = OUT / 'SK_BlackCat_EndingE1.blend'
    assert not blend_path.exists()
    sc.frame_start = 1; sc.frame_end = N; sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    assert C.sha(C.SOURCE) == source_sha_before, 'source file changed on disk'
    (OUT / 'QA/preservation_author.json').write_text(json.dumps({
        'source': str(C.SOURCE), 'source_sha256_before': source_sha_before, 'source_sha256_after': C.sha(C.SOURCE),
        'signature_before': before, 'signature_after': after, 'bones': len(arm.data.bones),
        'original_actions': C.ORIGINAL_ACTIONS, 'new_actions': [a0.name, a1.name, a2.name], 'geometry_or_rig_changed': False,
        'ue_hashes_before': ue_before, 'ue_hashes_after': C.ue_hashes(), 'work_blend_sha256': C.sha(blend_path)}, indent=1))
    manifest = {
        'created': time.strftime('%Y-%m-%dT%H:%M:%S'), 'fps': C.FPS, 'turn_side': SIDE, 'native_to_game_scale': 2,
        'coordinates': 'Blender native meters, -Y forward, +Z up. root bone fixed at the Idle root (no translation track change).',
        'clips': [
            {'action': a0.name, 'frames': [1, 2 * N - 1], 'seconds': 2 * LOOP / C.FPS, 'loop': False,
             'use': 'continuous working action: turn f1-46 + hold f46-91 (f46 shared)', 'split': {'turn': [1, N], 'hold': [N, 2 * N - 1]}},
            {'action': a1.name, 'frames': [1, N], 'seconds': LOOP / C.FPS, 'loop': False, 'use': 'OpeningEnding.md E1 4.0-5.5 s',
             'events': {'ears_perk_start': 5, 'ears_up': 10, 'anticipation': [9, 15], 'turn_start': 13, 'blink': [16, 22],
                        'head_arrives_overshoot': [27, 31], 'settled_into_gaze': 46}},
            {'action': a2.name, 'frames': [1, N], 'seconds': LOOP / C.FPS, 'loop': True, 'source_frames_in_continuous': [N, 2 * N - 1], 'use': 'OpeningEnding.md E1 16.5-18 s (loop if held longer)',
             'events': {'ear_twitch': 28, 'breath_cycle_frames': LOOP, 'tail_cycle_frames': LOOP}}],
        'seam': 'LookBackGaze f46 == EarPerkLookBack f46 == HeldGazeTail f1 (same pose object); HeldGazeTail f46 == f1; LookBackGaze f46-91 == HeldGazeTail f1-46. Never returns to the front Idle.',
        'turn': {'side': SIDE, 'direction': 'yaw about +Z, CCW from above = toward the cat left side (+X, ear_L)' if SIDE == 'left' else 'yaw about +Z, clockwise = toward the cat right side (-X, ear_R)',
                 'note': 'Initial proposal chosen from the rest skeleton; confirm against the source joint range/silhouette in render_review.py. Not the Refine 120 deg number.'},
        'root': 'root location/rotation identical to Idle f1 on every frame; Actor/component offsets (0,0,-24), yaw -90, scale 2 are NOT baked in.',
        'pose_limits_deg': {'yaw': YAW, 'neck_plus_head_yaw': YAW['neck'] + YAW['head'], 'head_pitch_up': HEAD_PITCH_UP,
                            'head_tilt': HEAD_TILT, 'ear_erect': EAR_ERECT, 'ear_swivel_sound': EAR_SWIVEL_SOUND, 'ear_swivel_gaze': EAR_SWIVEL_GAZE},
        'work_blend': str(blend_path)}
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=1))
    print('ECAT_AUTHOR_OK', OUT)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print('ECAT_AUTHOR_FAIL')
    raise
