"""Final78 all-frame readback. All matrices use column vectors in this module.

Source native metres -> UE component cm: C=diag(100,-100,100,1).
Positions use C*p. Bone-axis conventions cancel in deformation matrices:
    D_UE = Pose_UE * inverse(Rest_UE)
    D_expected = C * Pose_source * inverse(Rest_source) * inverse(C)
This reflection is NOT converted to a quaternion directly. No actor scale is baked.
"""
import math
from contract import BLINK_BONES, CLIPS, require

POS_CM = .01
SKIN_COMPONENT = 1e-3
ANGLE_DEG = .05
SCALE_ABS = .001
PAWS = ('paw_F_L', 'paw_F_R', 'paw_H_L', 'paw_H_R')
C = [[100., 0, 0, 0], [0, -100., 0, 0], [0, 0, 100., 0], [0, 0, 0, 1]]
CI = [[.01, 0, 0, 0], [0, -.01, 0, 0], [0, 0, .01, 0], [0, 0, 0, 1]]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def inv(a):
    rows = [list(row) + [float(i == j) for j in range(4)] for i, row in enumerate(a)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda j: abs(rows[j][col]))
        require(abs(rows[pivot][col]) > 1e-12, 'Singular matrix')
        rows[col], rows[pivot] = rows[pivot], rows[col]
        divisor = rows[col][col]
        rows[col] = [v / divisor for v in rows[col]]
        for row in range(4):
            if row != col:
                coefficient = rows[row][col]
                rows[row] = [x - coefficient * y for x, y in zip(rows[row], rows[col])]
    return [row[4:] for row in rows]


def pos(m):
    return [m[i][3] for i in range(3)]


def mapped_position(m):
    return [100 * m[0][3], -100 * m[1][3], 100 * m[2][3]]


def record(t):
    row = {'t': [float(t.translation.x), float(t.translation.y), float(t.translation.z)],
           'q': [float(t.rotation.x), float(t.rotation.y), float(t.rotation.z), float(t.rotation.w)],
           's': [float(t.scale3d.x), float(t.scale3d.y), float(t.scale3d.z)]}
    require(all(math.isfinite(v) for values in row.values() for v in values) and min(row['s']) > 0, 'Nonfinite or nonpositive UE transform')
    require(abs(sum(v * v for v in row['q']) - 1) < .001, 'Invalid UE quaternion norm')
    return row


def mat(r):
    x, y, z, w = r['q']
    rotation = [[1 - 2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                [2*(x*y+z*w), 1 - 2*(x*x+z*z), 2*(y*z-x*w)],
                [2*(x*z-y*w), 2*(y*z+x*w), 1 - 2*(x*x+y*y)]]
    return [[rotation[i][j] * r['s'][j] for j in range(3)] + [r['t'][i]] for i in range(3)] + [[0, 0, 0, 1]]


def qangle(a, b):
    denominator = math.sqrt(sum(v*v for v in a) * sum(v*v for v in b))
    require(math.isfinite(denominator) and denominator > 1e-12, 'Invalid quaternion comparison')
    return math.degrees(2 * math.acos(min(1., abs(sum(x*y for x, y in zip(a, b))) / denominator)))


def rangle(a, b):
    # Remove small source matrix column-length drift before the rotation angle.
    aa = [[a[i][j] / math.sqrt(sum(a[k][j]**2 for k in range(3))) for j in range(3)] for i in range(3)]
    bb = [[b[i][j] / math.sqrt(sum(b[k][j]**2 for k in range(3))) for j in range(3)] for i in range(3)]
    trace = sum(aa[i][j] * bb[i][j] for i in range(3) for j in range(3))
    return math.degrees(math.acos(max(-1., min(1., (trace - 1) / 2))))


def options(u, mesh, kind):
    value = u.AnimPoseEvaluationOptions()
    for key, item in {'evaluation_type': kind, 'extract_root_motion': False,
                      'incorporate_root_motion_into_pose': False, 'should_retarget': False,
                      'optional_skeletal_mesh': mesh}.items():
        value.set_editor_property(key, item)
    return value


def evaluated(u, clip, mesh, names, frame, kind):
    pose = u.AnimPoseExtensions.get_anim_pose_at_frame(clip, frame, options(u, mesh, kind))
    require(u.AnimPoseExtensions.is_valid(pose), 'Invalid evaluated pose: ' + clip.get_name())
    actual = [str(n) for n in u.AnimPoseExtensions.get_bone_names(pose)]
    require(len(actual) == len(names) == 78 and {n.casefold() for n in actual} == {n.casefold() for n in names}, 'Evaluated bone inventory differs')
    return {n: {label: record(u.AnimPoseExtensions.get_bone_pose(pose, u.Name(n), space))
                for label, space in [('local', u.AnimPoseSpaces.LOCAL), ('component', u.AnimPoseSpaces.WORLD)]} for n in names}


def reference(u, mesh, skeleton, idle, source):
    component = u.SkeletalMeshComponent()
    component.set_skeletal_mesh_asset(mesh)
    names = [str(component.get_bone_name(i)) for i in range(component.get_num_bones())]
    require(len(names) == 78 and {n.casefold() for n in names} == {n.casefold() for n in source}, 'Existing mesh is not source Final78')
    names_by_fold = {n.casefold(): n for n in source}
    reference_pose = u.AnimPoseExtensions.get_reference_pose(skeleton)
    require(u.AnimPoseExtensions.is_valid(reference_pose), 'Invalid skeleton reference pose')
    skeleton_names = [str(n) for n in u.AnimPoseExtensions.get_bone_names(reference_pose)]
    require(len(skeleton_names) == 78 and {n.casefold() for n in skeleton_names} == {n.casefold() for n in source},
            'Existing skeleton is not exactly source Final78')
    rows = {}
    for index, raw in enumerate(names):
        n = names_by_fold[raw.casefold()]
        p = str(component.get_parent_bone(u.Name(raw)))
        p = None if p == 'None' else names_by_fold[p.casefold()]
        require(p == source[n]['parent'], 'Parent mismatch: ' + n)
        local = record(component.get_ref_pose_transform(index))
        skeleton_local = record(u.AnimPoseExtensions.get_ref_bone_pose(reference_pose, u.Name(raw), u.AnimPoseSpaces.LOCAL))
        require(math.dist(local['t'], skeleton_local['t']) <= .001
                and qangle(local['q'], skeleton_local['q']) <= .01
                and max(abs(x-y) for x,y in zip(local['s'], skeleton_local['s'])) <= SCALE_ABS,
                'Existing mesh/skeleton local reference differs: ' + n)
        world = record(u.AnimPoseExtensions.get_ref_bone_pose(reference_pose, u.Name(raw), u.AnimPoseSpaces.WORLD))
        rows[n] = {'parent': p, 'local': local, 'component': world,
                   'source_joint_error_cm': math.dist(world['t'], mapped_position(source[n]['matrix']))}
    max_error = max(r['source_joint_error_cm'] for r in rows.values())
    require(max_error <= POS_CM, 'Point/axis mapping not confirmed by all78 reference joints: ' + str(max_error))
    idle_pose = evaluated(u, idle, mesh, source, 0, u.AnimDataEvalType.SOURCE)
    root = idle_pose['root']['local']
    require(max(abs(x - 100) for x in root['s']) <= SCALE_ABS and max(abs(x - 100) for x in rows['root']['local']['s']) <= SCALE_ABS, 'Expected measured Final78 root100 contract absent')
    return {'bones': rows, 'idle_root': root, 'idle_pose': idle_pose,
            'max_reference_joint_error_cm': max_error,
            'point_mapping': '[100*x,-100*y,100*z] verified against all78 rest joint positions',
            'rotation_mapping': 'C * source_pose * inverse(source_rest) * inverse(C); per-frame checks required'}


def worst_add(metrics, key, value, frame, bone):
    require(math.isfinite(value), 'Nonfinite metric: ' + key)
    if key not in metrics or value > metrics[key]['value']:
        metrics[key] = {'value': value, 'frame': frame, 'bone': bone}


def audit_clip(u, clip, mesh, skeleton, docs, ref, kind, hypothetical_factor=1):
    name = clip.get_name()
    require(name in CLIPS and hypothetical_factor in (1, 100), 'Only two clips and measured exact100 hypothesis permitted')
    source = docs['source_animation_matrices'][name]
    bones = docs['source_bones']
    tracks = [str(t) for t in u.AnimationLibrary.get_animation_track_names(clip)]
    require(len(tracks) == 78 and len({t.casefold() for t in tracks}) == 78 and {t.casefold() for t in tracks} == {n.casefold() for n in bones}, 'Imported tracks must be exactly78')
    require(clip.get_editor_property('skeleton') == skeleton, 'Existing Final skeleton identity mismatch')
    require(u.AnimationLibrary.get_num_keys(clip) == 46 and abs(float(clip.get_play_length()) - 1.5) <= .001, 'Expected46keys/1.5s (30Hz)')
    # UE5.8 DataModel is a deprecated upgrade-only pointer; the active object is
    # the reflected DataModelInterface (same interface wrapping as Controller).
    data_model = clip.get_editor_property('data_model_interface')
    rate = data_model.get_frame_rate()
    require(rate.numerator == 30 and rate.denominator == 1
            and data_model.get_number_of_frames() == 45 and data_model.get_number_of_keys() == 46,
            'Source data model must be exactly30fps/45 intervals/46 keys')
    require(clip.get_editor_property('additive_anim_type') == u.AdditiveAnimationType.AAT_NONE,
            'Ending delivery must be nonadditive')
    require(abs(float(clip.get_editor_property('rate_scale')) - 1) <= 1e-8 and not clip.get_editor_property('enable_root_motion') and not clip.get_editor_property('force_root_lock'), 'Rate/root motion flags changed')
    source_inverse = {n: inv(bones[n]['matrix']) for n in bones}
    reference_inverse = {n: inv(mat(ref['bones'][n]['component'])) for n in bones}
    metrics, frames = {}, []
    for index, expected_frame in enumerate(source):
        data = evaluated(u, clip, mesh, bones, index, kind)
        # A PRE-SAVE hypothesis only. No actor/component changes. Full78 data
        # must validate before the narrow root-only normalization is permitted.
        if hypothetical_factor != 1:
            for row in data.values():
                row['component']['t'] = [v * hypothetical_factor for v in row['component']['t']]
                row['component']['s'] = [v * hypothetical_factor for v in row['component']['s']]
            data['root']['local']['t'] = [v * hypothetical_factor for v in data['root']['local']['t']]
            data['root']['local']['s'] = [v * hypothetical_factor for v in data['root']['local']['s']]
        deltas = {}
        for n, row in data.items():
            actual_matrix = mat(row['component'])
            delta = mul(actual_matrix, reference_inverse[n])
            expected_delta = mul(mul(mul(C, expected_frame[n]), source_inverse[n]), CI)
            deltas[n] = delta
            worst_add(metrics, 'joint_error_cm', math.dist(row['component']['t'], mapped_position(expected_frame[n])), index + 1, n)
            worst_add(metrics, 'skin_linear_component_error', max(abs(delta[i][j] - expected_delta[i][j]) for i in range(3) for j in range(3)), index + 1, n)
            worst_add(metrics, 'skin_translation_error_cm', math.dist(pos(delta), pos(expected_delta)), index + 1, n)
            worst_add(metrics, 'skin_rotation_error_deg', rangle(delta, expected_delta), index + 1, n)
            # Source Sleep-derived Lid_* blink legitimately changes scale.
            # Those bones remain subject to the complete source deformation 3x3
            # comparison above (including anisotropic stretch), not an Idle-scale
            # constraint. Author QA must independently prove the exact source
            # blink weight and permitted frame/bone scope before delivery sealing.
            if not (n in BLINK_BONES and name == CLIPS[0] and 16 <= index + 1 <= 22):
                baseline = ref['idle_pose'][n]['local']['s']
                worst_add(metrics, 'non_blink_local_scale_error', max(abs(x - y) for x, y in zip(row['local']['s'], baseline)), index + 1, n)
        root = data['root']['local']
        worst_add(metrics, 'root_idle_translation_error_cm', math.dist(root['t'], ref['idle_root']['t']), index + 1, 'root')
        worst_add(metrics, 'root_idle_rotation_error_deg', qangle(root['q'], ref['idle_root']['q']), index + 1, 'root')
        for n in PAWS:
            expected_game = docs['frame_samples'][name][index]['paws_world_game_cm'][n]
            actual_game = [2 * v for v in data[n]['component']['t']]
            expected_ue_game = [expected_game[0], -expected_game[1], expected_game[2]]
            worst_add(metrics, 'paw_source_error_game_cm', math.dist(actual_game, expected_ue_game), index + 1, n)
            idle_paw = ref['idle_pose'][n]['component']
            worst_add(metrics, 'paw_idle_drift_game_cm', 2 * math.dist(data[n]['component']['t'], idle_paw['t']), index + 1, n)
            worst_add(metrics, 'paw_idle_rotation_deg', qangle(data[n]['component']['q'], idle_paw['q']), index + 1, n)
            if frames:
                worst_add(metrics, 'paw_frame_step_game_cm', 2 * math.dist(data[n]['component']['t'], frames[-1]['bones'][n]['component']['t']), index + 1, n)
        heading = math.degrees(math.atan2(deltas['head'][0][1], deltas['head'][1][1]))
        expected_heading = docs['frame_samples'][name][index]['head_heading_deg']
        heading_error = abs((heading - expected_heading + 180) % 360 - 180)
        worst_add(metrics, 'head_heading_error_deg', heading_error, index + 1, 'head')
        frames.append({'frame': index + 1, 'seconds': index / 30, 'head_heading_deg': heading, 'bones': data})
    limits = {'joint_error_cm': POS_CM, 'skin_linear_component_error': SKIN_COMPONENT,
              'skin_translation_error_cm': POS_CM, 'skin_rotation_error_deg': ANGLE_DEG,
              'non_blink_local_scale_error': SCALE_ABS, 'root_idle_translation_error_cm': .001,
              'root_idle_rotation_error_deg': ANGLE_DEG, 'paw_source_error_game_cm': 2 * POS_CM,
              'paw_idle_drift_game_cm': .05, 'paw_idle_rotation_deg': .5,
              'paw_frame_step_game_cm': .05, 'head_heading_error_deg': ANGLE_DEG}
    checks = {key: metrics[key]['value'] <= limit for key, limit in limits.items()}
    return {'path': clip.get_path_name(), 'keys': 46, 'source_frame_rate': [rate.numerator, rate.denominator],
            'seconds': float(clip.get_play_length()), 'tracks': tracks,
            'hypothetical_root_factor': hypothetical_factor, 'metrics': metrics, 'limits': limits,
            'checks': checks, 'passed': all(checks.values()), 'frames': frames}


def seam_audit(look, hold, natural_contract=None):
    lf, hf = look['frames'], hold['frames']
    def pose_error(a, b):
        return {'position_cm': max(math.dist(a[n]['component']['t'], b[n]['component']['t']) for n in a),
                'rotation_deg': max(qangle(a[n]['component']['q'], b[n]['component']['q']) for n in a),
                'scale': max(abs(x-y) for n in a for x,y in zip(a[n]['component']['s'], b[n]['component']['s']))}
    joined = pose_error(lf[-1]['bones'], hf[0]['bones'])
    loop = pose_error(hf[-1]['bones'], hf[0]['bones'])
    loop_velocity = velocity_seam(hf[-4:], hf[:4])
    transition_velocity = velocity_seam(lf[-4:], hf[:4])
    checks = {prefix + '_pose': row['position_cm'] <= .001 and row['rotation_deg'] <= .01 and row['scale'] <= SCALE_ABS for prefix, row in [('turn_hold', joined), ('hold_loop', loop)]}
    checks.update(hold_loop_velocity=loop_velocity['passed'], turn_hold_velocity=transition_velocity['passed'],
                  lookback_heading=abs(lf[-1]['head_heading_deg']) >= 100,
                  held_gaze=all(abs(f['head_heading_deg']) >= 100 for f in hf))
    if natural_contract:
        import natural78
        natural78.binding(natural_contract)
        try:
            natural78.heading([f['head_heading_deg'] for f in lf], [f['head_heading_deg'] for f in hf])
            checks['lookback_heading'] = checks['held_gaze'] = True
        except RuntimeError:
            checks['lookback_heading'] = checks['held_gaze'] = False
    return {'turn_to_hold': joined, 'hold_loop': loop, 'loop_velocity': loop_velocity,
            'turn_hold_velocity': transition_velocity, 'checks': checks, 'passed': all(checks.values())}


def qmul(a, b):
    x, y, z, w = a; X, Y, Z, W = b
    return [w*X+x*W+y*Z-z*Y, w*Y-x*Z+y*W+z*X, w*Z+x*Y-y*X+z*W, w*W-x*X-y*Y-z*Z]


def angular_step(a, b):
    a = [v / math.sqrt(sum(x*x for x in a)) for v in a]
    b = [v / math.sqrt(sum(x*x for x in b)) for v in b]
    dq = qmul(b, [-a[0], -a[1], -a[2], a[3]])
    if dq[3] < 0:
        dq = [-v for v in dq]
    length = math.sqrt(sum(v*v for v in dq[:3]))
    if length <= 1e-12:
        return [0., 0., 0.]
    angle = math.degrees(2 * math.atan2(length, dq[3]))
    return [v * angle / length for v in dq[:3]]


def boundary_metric(incoming, outgoing, floor, cap):
    # Same per-bone one-sided quadratic estimates and local jerk budget as the
    # revised source QA. A fast unrelated bone never expands another's tolerance.
    vin = [(3*a-b)*.5 for a,b in zip(incoming[-1], incoming[-2])]
    vout = [(3*a-b)*.5 for a,b in zip(outgoing[0], outgoing[1])]
    jin = math.sqrt(sum((a-2*b+c)**2 for a,b,c in zip(incoming[-1], incoming[-2], incoming[-3])))
    jout = math.sqrt(sum((a-2*b+c)**2 for a,b,c in zip(outgoing[2], outgoing[1], outgoing[0])))
    limit = min(cap, floor + .5 * (jin + jout))
    jump = math.dist(vin, vout)
    require(all(math.isfinite(x) for x in vin + vout + [jin, jout, jump, limit]), 'Nonfinite velocity metric')
    return {'jump': jump, 'tolerance': limit, 'ratio': jump / limit, 'passed': jump <= limit,
            'incoming_velocity': vin, 'outgoing_velocity': vout, 'incoming_jerk': jin, 'outgoing_jerk': jout}


def velocity_seam(incoming, outgoing):
    require(len(incoming) == len(outgoing) == 4, 'Four frames on either side of seam required')
    def steps(frames, name):
        rows = [f['bones'][name]['component'] for f in frames]
        linear = [[2*(y-x) for x,y in zip(a['t'], b['t'])] for a,b in zip(rows, rows[1:])]
        angular = [angular_step(a['q'], b['q']) for a,b in zip(rows, rows[1:])]
        return linear, angular
    bones = {}
    for name in incoming[0]['bones']:
        il, ia = steps(incoming, name); ol, oa = steps(outgoing, name)
        bones[name] = {'linear_game_cm_per_frame': boundary_metric(il, ol, 1e-4, .05),
                       'angular_deg_per_frame': boundary_metric(ia, oa, .002, .5)}
    require(len(bones) == 78, 'Velocity seam must inspect all78 including leaf bones')
    return {'bones': bones, 'passed': all(metric['passed'] for row in bones.values() for metric in row.values())}
