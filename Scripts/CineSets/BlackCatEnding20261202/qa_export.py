"""Per-frame numeric QA + animation-only FBX export for the ending clips (2026-12-02, Claude). Root runs it:

  blender --background --factory-startup --disable-autoexec "<OUT>/SK_BlackCat_EndingE1.blend" --python-exit-code 1 ^
          --python qa_export.py -- --out <OUT>

Own gates for these new clips only (the elevator ground/ring/platform QA is NOT reused). Does not save the work blend.
Writes <OUT>/FBX/<action>.fbx (refuses to overwrite), QA/numeric_qa.json, frame_samples.json,
source_animation_matrices.json (reimport reference), seams.json. Exit code 1 when any gate fails.

Every frame of LookBackGaze (f1-91), EarPerkLookBack (f1-46), HeldGazeTail (f1-46); game cm = native m * 200:
  finite all bone matrices; root location/rotation == Idle f1 root (<=1e-4 cm / deg); positive finite pose scales equal
  Idle f1 (<=1e-4), except the exact original Idle->Sleep f1 Lid_* blink blend in FULL/LOOK f16-22. HOLD has no scale
  exception. The saved work file must first pass source-preservation reload QA. Each paw WORLD position within 0.05 cm and WORLD rotation
  within 0.5 deg; paw frame-to-frame drift <= 0.05 cm; lowest mesh point not more than 0.3 cm below Idle f1;
  ears never flatten (head-local tip height >= rest - 0.15 cm, lateral splay <= rest + 0.15 cm); LookBack last-frame
  |heading| >= 100 deg; head-vs-chest twist <= 95 deg. Worst frame and bone are recorded for every metric.
Seams / identity:
  LookBackGaze f46 == EarPerkLookBack f46 == HeldGazeTail f1; LookBackGaze f1-46 == EarPerkLookBack, f46-91 ==
  HeldGazeTail (max bone-matrix component delta <= 1e-5); HeldGazeTail loop f46 == f1 (position) and loop VELOCITY
  continuity of each bone's translation AND shortest-arc quaternion angular velocity at the loop and turn->hold.
  Second-order one-sided boundary estimates allow only that bone's nearby sampling error, with absolute caps;
  another bone or a distant twitch cannot raise the tolerance. Per-bone results and the worst bone are recorded.
"""
import json
import math
import pathlib
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ecat_common as C  # noqa: E402

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
OUT = pathlib.Path(dict(zip(argv[0::2], argv[1::2]))['--out']).resolve()
GCM = C.GAME_CM_PER_NATIVE_M
FULL, LOOK, HOLD = C.NEW_PREFIX + 'LookBackGaze', C.NEW_PREFIX + 'EarPerkLookBack', C.NEW_PREFIX + 'HeldGazeTail'
LENGTH = {FULL: 91, LOOK: 46, HOLD: 46}
BLINK_WEIGHTS = {16: 0., 17: .5, 18: 1., 19: .84375, 20: .5, 21: .15625, 22: 0.}
BLINK_BONES = tuple(f'Lid_{part}_{side}_{i:02d}' for part in ('Upper', 'Lower') for side in ('L', 'R') for i in range(8))
SCALE_TOLERANCE = 1e-4


def blink_weight(action, frame):
    """Independent fixed schedule: smooth close 16->18, smooth reopen 18->22, only in the turn."""
    return BLINK_WEIGHTS.get(frame, 0.) if action in (FULL, LOOK) else 0.


def expected_scale(action, frame, bone, idle_scale, sleep_scale):
    weight = blink_weight(action, frame) if bone in BLINK_BONES else 0.
    return [idle_scale[bone][i] + weight * (sleep_scale[bone][i] - idle_scale[bone][i])
            for i in range(3)] if weight else list(idle_scale[bone])


class Worst:
    """Keeps the max (or min) value with its frame and bone."""
    def __init__(self, mode='max'):
        self.mode = mode; self.v = -1e18 if mode == 'max' else 1e18; self.at = None

    def add(self, v, frame, bone=None):
        if (self.mode == 'max' and v > self.v) or (self.mode == 'min' and v < self.v):
            self.v, self.at = v, (frame, bone)

    def out(self):
        return {'value': self.v, 'frame': self.at[0] if self.at else None, 'bone': self.at[1] if self.at else None}


def rotation_step(ma, mb):
    """Shortest-arc angular displacement, in armature-space degrees per frame (q and -q are equivalent)."""
    qa, qb = Matrix(ma).to_quaternion(), Matrix(mb).to_quaternion()
    qa.normalize(); qb.normalize()
    dq = qb @ qa.conjugated()
    dq.normalize()
    if dq.w < 0.:
        dq.negate()
    axis = Vector((dq.x, dq.y, dq.z))
    length = axis.length
    return axis * (math.degrees(2. * math.atan2(length, dq.w)) / length) if length > 1e-12 else Vector((0., 0., 0.))


def boundary_metric(incoming, outgoing, floor, cap):
    """Both lists hold three consecutive velocity vectors, nearest seam last/first respectively.

    A quadratic trajectory's one-sided estimates agree exactly. The adjacent third differences estimate the
    remaining finite-sampling error; cap it so rough motion cannot grant itself arbitrarily large tolerance.
    This is a discrete 30 fps continuity test, not a claim of exact analytic C1 continuity.
    """
    finite = all(math.isfinite(x) for v in incoming + outgoing for x in v)
    if not finite:
        return {'pass': False, 'finite': False, 'jump': None, 'tolerance': None, 'ratio': None}
    vin = (3. * incoming[-1] - incoming[-2]) * .5
    vout = (3. * outgoing[0] - outgoing[1]) * .5
    jerk_in = (incoming[-1] - 2. * incoming[-2] + incoming[-3]).length
    jerk_out = (outgoing[2] - 2. * outgoing[1] + outgoing[0]).length
    tolerance = min(cap, floor + .5 * (jerk_in + jerk_out))
    jump = (vout - vin).length
    return {'pass': jump <= tolerance, 'finite': True, 'jump': jump, 'tolerance': tolerance,
            'ratio': jump / tolerance, 'incoming_boundary_velocity': list(vin), 'outgoing_boundary_velocity': list(vout),
            'incoming_local_third_difference': jerk_in, 'outgoing_local_third_difference': jerk_out}


def velocity_seam(incoming_frames, outgoing_frames, incoming_label, outgoing_label):
    """Require every bone to pass independently, including rotating leaf bones whose joint position is constant."""
    assert len(incoming_frames) == len(outgoing_frames) == 4
    bones = set(incoming_frames[0])
    assert bones and all(set(f) == bones for f in incoming_frames + outgoing_frames)

    def steps(frames, bone):
        linear = [(Matrix(b[bone]).translation - Matrix(a[bone]).translation) * GCM for a, b in zip(frames, frames[1:])]
        angular = [rotation_step(a[bone], b[bone]) for a, b in zip(frames, frames[1:])]
        return linear, angular

    rows = {}
    for bone in sorted(bones):
        il, ia = steps(incoming_frames, bone); ol, oa = steps(outgoing_frames, bone)
        rows[bone] = {'linear_cm_per_frame': boundary_metric(il, ol, 1e-4, .05),
                      'angular_deg_per_frame': boundary_metric(ia, oa, .002, .5)}
    worst = {}
    for metric in ('linear_cm_per_frame', 'angular_deg_per_frame'):
        bone = max(rows, key=lambda b: rows[b][metric]['ratio'] if rows[b][metric]['finite'] else float('inf'))
        worst[metric] = {'bone': bone, 'incoming_frame': incoming_label, 'outgoing_frame': outgoing_label, **rows[bone][metric]}
    return {'pass': all(v['pass'] for row in rows.values() for v in row.values()),
            'incoming_frame': incoming_label, 'outgoing_frame': outgoing_label, 'worst': worst, 'bones': rows}


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    sc = bpy.context.scene; sc.render.fps = C.FPS; sc.render.fps_base = 1.
    arm, mesh = C.objects()
    pb = arm.pose.bones
    W = arm.matrix_world
    (OUT / 'FBX').mkdir(exist_ok=True)

    # Tie the exception to a saved work file independently proven to retain the original 11 actions.
    preservation = json.loads((OUT / 'QA/preservation_reload.json').read_text())
    assert all(preservation['checks'].get(k) is True for k in
               ('source_sha_expected', 'original_data_equal', 'source_has_exactly_the_11', 'work_actions'))
    assert preservation['source_sha256'] == C.SOURCE_SHA256
    assert preservation['source']['signature'] == preservation['work']['signature']
    assert preservation['work_blend_sha256'] == C.sha(pathlib.Path(bpy.data.filepath)), 'work blend differs from preservation QA'
    idle_pose = C.sample('AN_BlackCat_Idle', 1)
    sleep_pose = C.sample('AN_BlackCat_Sleep', 1)
    C.apply(idle_pose)
    idle_feet = {n: (W @ pb[n].matrix).translation.copy() for n in C.FEET}
    idle_feet_rot = {n: (W @ pb[n].matrix).to_quaternion() for n in C.FEET}
    idle_root = (pb['root'].location.copy(), pb['root'].rotation_quaternion.copy())
    idle_scale = {n: idle_pose[n][2].copy() for n in idle_pose}
    sleep_scale = {n: sleep_pose[n][2].copy() for n in BLINK_BONES}
    assert all(math.isfinite(v) and v > 0. for scale in idle_scale.values() for v in scale), 'invalid original Idle scale'
    assert all(math.isfinite(v) and v > 0. for scale in sleep_scale.values() for v in scale), 'invalid original eyelid Sleep scale'
    scale_contract = {
        'source_signature': preservation['source']['signature'], 'work_blend_sha256': preservation['work_blend_sha256'],
        'reference_actions': {'idle': ['AN_BlackCat_Idle', 1], 'sleep': ['AN_BlackCat_Sleep', 1]},
        'allowed_actions': [FULL, LOOK], 'blink_frame_weights': BLINK_WEIGHTS, 'component_tolerance': SCALE_TOLERANCE,
        'outside_exception': 'Every bone equals original Idle f1; HOLD has no exception; every component must be positive and finite.',
        'original_eyelid_scale_envelope': {n: {'idle': list(idle_scale[n]), 'sleep': list(sleep_scale[n]),
            'min': [min(idle_scale[n][i], sleep_scale[n][i]) for i in range(3)],
            'max': [max(idle_scale[n][i], sleep_scale[n][i]) for i in range(3)]} for n in BLINK_BONES},
    }
    dg = bpy.context.evaluated_depsgraph_get(); ev = mesh.evaluated_get(dg); me = ev.to_mesh()
    idle_min_z = min((mesh.matrix_world @ v.co).z for v in me.vertices); ev.to_mesh_clear()
    rest_ear = {side: arm.data.bones['head'].matrix_local.inverted() @ arm.data.bones['ear_tip_' + side].tail_local for side in ('L', 'R')}

    report, samples, matrices = {}, {}, {}
    for name in (FULL, LOOK, HOLD):
        a = bpy.data.actions[name]; arm.animation_data_create() if not arm.animation_data else None
        arm.animation_data.action = a
        n = LENGTH[name]
        assert [round(x) for x in a.frame_range] == [1, n], (name, list(a.frame_range))
        w = {k: Worst(m) for k, m in (('root_cm', 'max'), ('root_deg', 'max'), ('scale_dev', 'max'), ('scale_expected_error', 'max'), ('paw_cm', 'max'), ('paw_deg', 'max'),
                                       ('paw_step_cm', 'max'), ('mesh_z_cm', 'min'), ('ear_height_cm', 'min'), ('ear_splay_cm', 'max'),
                                       ('twist_deg', 'max'))}
        finite, scales_positive_finite, heading, rows, mats, prev = True, True, [], [], [], None
        for f in range(1, n + 1):
            sc.frame_set(f); bpy.context.view_layer.update()
            m = {p.name: [list(r) for r in p.matrix] for p in pb}; mats.append(m)
            finite &= all(math.isfinite(x) for mm in m.values() for r in mm for x in r)
            w['root_cm'].add((pb['root'].location - idle_root[0]).length * GCM, f, 'root')
            w['root_deg'].add(math.degrees(pb['root'].rotation_quaternion.rotation_difference(idle_root[1]).angle), f, 'root')
            for p in pb:
                w['scale_dev'].add(max(abs(p.scale[i] - idle_scale[p.name][i]) for i in range(3)), f, p.name)
                scales_positive_finite &= all(math.isfinite(v) and v > 0. for v in p.scale)
                expected = expected_scale(name, f, p.name, idle_scale, sleep_scale)
                w['scale_expected_error'].add(max(abs(p.scale[i] - expected[i]) for i in range(3)), f, p.name)
            feet = {}
            for k in C.FEET:
                wm = W @ pb[k].matrix
                feet[k] = wm.translation.copy()
                w['paw_cm'].add((feet[k] - idle_feet[k]).length * GCM, f, k)
                w['paw_deg'].add(math.degrees(wm.to_quaternion().rotation_difference(idle_feet_rot[k]).angle), f, k)
                if prev:
                    w['paw_step_cm'].add((feet[k] - prev[k]).length * GCM, f, k)
            prev = feet
            dg = bpy.context.evaluated_depsgraph_get(); ev = mesh.evaluated_get(dg); me = ev.to_mesh()
            mz = min((mesh.matrix_world @ v.co).z for v in me.vertices); ev.to_mesh_clear()
            w['mesh_z_cm'].add((mz - idle_min_z) * GCM, f)
            for side in ('L', 'R'):
                loc = pb['head'].matrix.inverted() @ pb['ear_tip_' + side].tail
                w['ear_height_cm'].add((loc.y - rest_ear[side].y) * GCM, f, 'ear_tip_' + side)     # head bone Y ~ up
                w['ear_splay_cm'].add((abs(loc.x) - abs(rest_ear[side].x)) * GCM, f, 'ear_tip_' + side)
            qh, qc = C.delta_rotation('head'), C.delta_rotation('chest')
            tw = math.degrees(qc.rotation_difference(qh).angle); w['twist_deg'].add(tw, f, 'head')
            fwd = qh @ Vector((0, -1, 0))
            hd = math.degrees(math.atan2(fwd.x, -fwd.y))      # 0 = forward (-Y), +90 = cat's left (+X)
            heading.append(round(hd, 3))
            rows.append({'frame': f, 'seconds': (f - 1) / C.FPS, 'head_heading_deg': hd, 'neck_head_twist_deg': tw,
                         'original_blink_weight': blink_weight(name, f),
                         'root_game_cm': list(pb['root'].location * GCM),
                         'paws_world_game_cm': {k: list(v * GCM) for k, v in feet.items()}, 'mesh_min_z_vs_idle_cm': (mz - idle_min_z) * GCM})
        report[name] = {'frames': n, 'finite': finite, 'scales_positive_finite': scales_positive_finite,
                        'head_heading_deg': heading, **{k: v.out() for k, v in w.items()}}
        samples[name] = rows; matrices[name] = mats
        print('ECAT_QA', name, {k: v for k, v in report[name].items() if k != 'head_heading_deg'}, flush=True)

    def mdelta(ma, mb):
        return max(abs(ma[b][i][j] - mb[b][i][j]) for b in ma for i in range(4) for j in range(4))

    H, Lk, Fu = matrices[HOLD], matrices[LOOK], matrices[FULL]
    seams = {
        'full46_vs_look46': mdelta(Fu[45], Lk[45]), 'full46_vs_hold1': mdelta(Fu[45], H[0]), 'look46_vs_hold1': mdelta(Lk[45], H[0]),
        'full_turn_vs_look_max': max(mdelta(Fu[i], Lk[i]) for i in range(46)),
        'full_hold_vs_hold_max': max(mdelta(Fu[45 + i], H[i]) for i in range(46)),
        'hold_loop_position': mdelta(H[-1], H[0]),
        'hold_loop_velocity': velocity_seam(H[-4:], H[:4], HOLD + ':46', HOLD + ':1'),
        'turn_to_hold_velocity': velocity_seam(Lk[-4:], H[:4], LOOK + ':46', HOLD + ':1'),
    }
    R = report
    allr = [R[FULL], R[LOOK], R[HOLD]]
    checks = {
        'finite': all(r['finite'] for r in allr),
        'root_fixed': max(r['root_cm']['value'] for r in allr) <= 1e-4 and max(r['root_deg']['value'] for r in allr) <= 1e-4,
        'scale_matches_idle_with_exact_original_blink_exception':
            all(r['scales_positive_finite'] for r in allr) and max(r['scale_expected_error']['value'] for r in allr) <= SCALE_TOLERANCE,
        'paws_planted_world': max(r['paw_cm']['value'] for r in allr) <= .05 and max(r['paw_deg']['value'] for r in allr) <= .5,
        'no_paw_drift': max(r['paw_step_cm']['value'] for r in allr) <= .05,
        'mesh_not_sinking': min(r['mesh_z_cm']['value'] for r in allr) >= -.3,
        'ears_never_flatten': min(r['ear_height_cm']['value'] for r in allr) >= -.15 and max(r['ear_splay_cm']['value'] for r in allr) <= .15,
        'reads_as_looking_back': abs(R[LOOK]['head_heading_deg'][-1]) >= 100.,
        'no_excess_neck_twist': max(r['twist_deg']['value'] for r in allr) <= 95.,
        'turn_end_equals_hold_start': max(seams['full46_vs_look46'], seams['full46_vs_hold1'], seams['look46_vs_hold1']) <= 1e-5,
        'continuous_equals_splits': max(seams['full_turn_vs_look_max'], seams['full_hold_vs_hold_max']) <= 1e-5,
        'hold_loop_position': seams['hold_loop_position'] <= 1e-5,
        'hold_loop_velocity': seams['hold_loop_velocity']['pass'],
        'turn_to_hold_velocity': seams['turn_to_hold_velocity']['pass'],
    }
    failed = [k for k, v in checks.items() if not v]

    exported = {}
    if not failed:
        for name in (FULL, LOOK, HOLD):
            path = OUT / 'FBX' / (name + '.fbx')
            assert not path.exists(), f'refusing to overwrite {path}'
            a = bpy.data.actions[name]; arm.animation_data.action = a
            keys_before = sum(len(c.keyframe_points) for c in C.curves(a))
            sc.frame_start = 1; sc.frame_end = LENGTH[name]
            # Bone-only FBX has no bind pose block: key a temporary identity basis at f0 so the file's default bone
            # transforms are the rest pose; Take stays f1..end; the f0 keys are removed again (new actions only).
            for p in pb:
                p.matrix_basis = Matrix.Identity(4)
                for ch in ('location', 'rotation_quaternion', 'scale'):
                    p.keyframe_insert(ch, frame=0, group=p.name)
            sc.frame_set(0); bpy.context.view_layer.update()
            bpy.ops.object.select_all(action='DESELECT'); arm.select_set(True); bpy.context.view_layer.objects.active = arm
            bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'ARMATURE'}, apply_scale_options='FBX_SCALE_UNITS',
                                     axis_forward='-Z', axis_up='Y', add_leaf_bones=False, use_armature_deform_only=True, armature_nodetype='NULL',
                                     bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                                     bake_anim_simplify_factor=0., bake_anim_step=1., use_custom_props=False)
            for c in C.curves(a):
                for k in list(c.keyframe_points):
                    if abs(k.co.x) < .01:
                        c.keyframe_points.remove(k)
            keys_after = sum(len(c.keyframe_points) for c in C.curves(a))
            assert keys_after == keys_before, (name, keys_before, keys_after)
            exported[name] = {'file': str(path), 'bytes': path.stat().st_size, 'sha256': C.sha(path), 'frames': [1, LENGTH[name]]}

    (OUT / 'QA/frame_samples.json').write_text(json.dumps(samples))
    (OUT / 'QA/source_animation_matrices.json').write_text(json.dumps(matrices))
    (OUT / 'QA/seams.json').write_text(json.dumps(seams, indent=1))
    (OUT / 'QA/numeric_qa.json').write_text(json.dumps({'report': report, 'source_blink_scale_contract': scale_contract,
                                                        'seams': seams, 'checks': checks, 'failed': failed,
                                                        'exported': exported, 'manifest': manifest}, indent=1))
    print('ECAT_QA_CHECKS', checks)
    if failed:
        print('ECAT_QA_FAIL (no FBX exported)', failed); sys.exit(1)
    print('ECAT_QA_EXPORT_OK')


try:
    main()
except SystemExit:
    raise
except Exception:
    import traceback
    traceback.print_exc(); print('ECAT_QA_EXPORT_ERROR'); sys.exit(1)
