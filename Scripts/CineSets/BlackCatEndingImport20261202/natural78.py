"""Explicit Natural78 binding and measured-row checks. No art/scene acceptance."""
import hashlib
import json
import math

ID = 'BLACKCAT_NATURAL78_CONTRACT_v1'
SHA = '34a74974c58e0fa70878e112be9fa4286ff65a0f9074a7260dc26d0f74aece8b'
OPUS_SHA = 'addcc713d6382578a543c877aa665a547d52fac4137a065daff57993709c2f69'
DEFINITIONS_SHA = 'c7d5c6e1500375036208a33e3fae2bd745d5432c733813961400d04c42aad75a'
SCHEMA = 'blackcat_author04_contract_measure_v1'
INDEPENDENT_DEFINITIONS_SHA = 'f68916e3deacba0e25819223ce7240c50867aee0bcdeefad4179dfe38eae4acf'
YAW = dict(lumbar=0., spine=2., chest=4., neck=22., head=50.)
LIMITS = dict(hold_frames=[46,91], turn_frames=[1,46], hold_heading_deg=[74.,82.],
    hold_heading_variation_deg_max=2., peak_heading_deg_max=84., chest_local_yaw_deg_max=5.,
    neck_armature_yaw_deg_max=30., head_relative_yaw_deg_max=54., head_vs_chest_twist_deg_max=95.,
    hold_drag_over_1cm_each_side_max=0, hold_drag_max_cm=1., hold_new_foreleg_intersections_max=20,
    turn_drag_over_1cm_each_side_max=3, turn_drag_max_cm=1.1)


def require(ok, message):
    if not ok:
        raise RuntimeError('Natural78: ' + message)


def number(value, label):
    require(type(value) in (int,float) and math.isfinite(value), 'nonfinite/nonnumeric '+label)
    return value


def count(value, label):
    require(type(value) is int and value >= 0, 'invalid count '+label)
    return value


def binding(contract):
    require(contract['id'] == ID and contract['sha256'] == SHA, 'unrecognized contract')
    require(contract['opus_decision']['sha256'] == OPUS_SHA, 'wrong static decision binding')
    require(contract['yaw_split_deg'] == YAW and contract['target_heading_deg'] == 78., 'yaw split changed')
    require(contract['turn_side'].startswith('left') and contract['girdle'] == ['world',1.]
            and contract['pivot'] is None and contract['collar_follow'] == 0.
            and contract['ease_out_back_overshoot_max'] == 1.15, 'authoring configuration changed')
    require(contract['limits'] == LIMITS, 'contract limits changed')
    old = contract['replaced_heuristic']
    require(old['check'] == 'reads_as_looking_back' and '100' in old['old_rule']
            and bool(old['replaced_by']), 'heuristic replacement not explicit')


def heading(look, hold):
    """Both clips retain46keys; hold constraints include shared frame46."""
    require(len(look) == len(hold) == 46, 'heading frame inventory')
    for value in look+hold:
        require(abs(number(value,'heading')) <= 84., 'peak heading exceeds84')
    for value in [look[-1]]+hold:
        require(74. <= value <= 82. and abs(value-78.) <= 2., 'hold heading/side/variation')
        require(abs(value-look[-1]) <= 2., 'hold variation from shared pose')


def independent(report, contract, work_sha, master, clips):
    """Normalize the inspected independent QA schema; do not accept author-shaped reports."""
    binding(contract)
    require(report['schema'] == SCHEMA and report['producer'] ==
            'qa_export.py + contract_qa.py (independent QA recomputation on the saved work blend)', 'independent producer')
    require(report['contract']['sha256'] == SHA and report['work_blend_sha256'] == work_sha, 'fresh work/contract binding')
    require(hashlib.sha256(report['definitions'].encode()).hexdigest() == INDEPENDENT_DEFINITIONS_SHA,
            'independent definitions changed')
    require(report['limits'] == dict(LIMITS,target_heading_deg=78.,yaw_split_deg=YAW,girdle=['world',1.],
        ease_out_back_overshoot_max=1.15,turn_side='left'), 'independent limits changed')
    frames=report['per_frame']
    require(set(frames)=={master,*clips}, 'independent action inventory')
    angle_limits={'head_heading_deg':84.,'head_vs_chest_twist_deg':95.,'chest_local_yaw_deg':5.,
                  'neck_armature_yaw_deg':30.,'head_relative_yaw_deg':54.}
    for name, count_expected in [(master,91),(clips[0],46),(clips[1],46)]:
        require(len(frames[name])==count_expected,'independent action frame count')
        for i,row in enumerate(frames[name],1):
            require(type(row['frame']) is int and row['frame']==i, 'independent ordered frames')
            for key,limit in angle_limits.items():
                require(abs(number(row[key],key))<=limit, 'independent '+name+' '+key)
    heading([r['head_heading_deg'] for r in frames[clips[0]]], [r['head_heading_deg'] for r in frames[clips[1]]])
    # The producer omits time/phase flags because30fps and phase ranges are fixed.
    # These are deterministic contract coordinates, not newly measured evidence.
    rows=[dict(r,seconds=(r['frame']-1)/30,in_turn=r['frame']<=46,in_hold=r['frame']>=46) for r in frames[master]]
    schema_payload=dict(report,contract=contract,definitions={},baked_config={},per_frame=rows)
    validate_rows(schema_payload)
    shared=rows[45]['head_heading_deg']
    require(all(abs(r['head_heading_deg']-shared)<=2. for r in rows[45:]), 'master hold variation from shared pose')
    return rows


def measurement(report, contract):
    binding(contract)
    require(report['schema'] == SCHEMA and report['contract'] == contract, 'measurement binding differs')
    definitions = json.dumps(report['definitions'],sort_keys=True,separators=(',',':')).encode()
    require(hashlib.sha256(definitions).hexdigest() == DEFINITIONS_SHA, 'measurement definitions changed')
    config = report['baked_config']
    require(config['yaw_deg'] == YAW and config['girdle'] == ['world',1.]
            and config['pivot'] is None and config['collar_follow'] == 0.
            and config['scapula_counter'] == 0. and config['side'] == 'left'
            and number(config['ease_out_back_overshoot'],'overshoot') <= 1.15,
            'baked configuration differs')
    return validate_rows(report)


def validate_rows(report):
    rows = report['per_frame']
    require(len(rows) == 91, 'must measure all91frames')
    for i, row in enumerate(rows,1):
        require(type(row['frame']) is int and row['frame'] == i
                and abs(number(row['seconds'],'time')-(i-1)/30) < 1e-9, 'frame/time inventory')
        require(row['in_turn'] is (i<=46) and row['in_hold'] is (i>=46), 'phase flags differ')
        h = number(row['head_heading_deg'],'heading')
        require(abs(h) <= 84., 'peak heading at frame'+str(i))
        if i>=46:
            require(74. <= h <= 82. and abs(h-78.) <= 2., 'hold heading at frame'+str(i))
        for key, limit in [('head_vs_chest_twist_deg',95.), ('chest_local_yaw_deg',5.),
                           ('neck_armature_yaw_deg',30.), ('head_relative_yaw_deg',54.)]:
            require(abs(number(row[key],key)) <= limit, key+' at frame'+str(i))
        for side, verts in [('L',473),('R',443)]:
            drag = row['leg_drag_cm_'+side]
            require(count(drag['verts'],'region vertices') == verts, 'source region changed')
            maximum = number(drag['max'],'drag max')
            over = count(drag['over_1p0'],'drag count')
            require(0. <= number(drag['mean'],'drag mean') <= maximum
                    and over <= count(drag['over_0p5'],'drag over.5') <= verts, 'drag inventory inconsistent')
            if i<=46:
                require(maximum<=1.1 and over<=3, 'turn drag frame'+str(i)+' '+side)
            if i>=46:
                require(maximum<=1. and over==0, 'hold drag frame'+str(i)+' '+side)
        intersections = count(row['new_intersections_foreleg'],'foreleg intersections')
        if i>=46:
            require(intersections<=20, 'hold intersections frame'+str(i))
    require(report['all_pass'] is True and report['failed'] == [] and bool(report['checks'])
            and all(row['pass'] is True for row in report['checks'].values()), 'reported QA failed')
    return {'frames':91, 'passed':True, 'scope':'reported values checked; not independent mesh measurement or visual approval'}
