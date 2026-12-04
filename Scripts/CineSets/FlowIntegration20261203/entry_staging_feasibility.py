"""Offline scene-proposal arithmetic, never runtime/navigation or motion acceptance.

Three explicitly hypothetical points on the approach half of the 400cm trigger
circle, with one 100cm inward displacement each. They are not a measured entry
distribution. Solve heading analytically; do not sweep source animation settings.
"""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
T_PATH = Path('D:/CatrunCandidates/BlackCatEnding/Run_20261203_StepTurn01/QA_Opus/transform/stepturn_T.json')
AXES = ROOT/'Saved/CineSets20261202/stage3_axes01/stage3_axes.json'
OUT = ROOT/'Saved/AgentCollaboration/20261202/cccc/entry_staging_feasibility01.json'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def wrap(a): return (a + 180) % 360 - 180
def rot(p, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [c*p[0]-s*p[1], s*p[0]+c*p[1], p[2]]
def cross(a, b): return a[0]*b[1]-a[1]*b[0]


def main():
    assert not OUT.exists(), 'Preserve previous evidence; choose a fresh output in a revised script.'
    assert sha(T_PATH) == 'd4bc80557bf088e57d75480907db56146bee921dd2b98ae84696cb7f0b6909bf'
    t, axes = json.loads(T_PATH.read_text()), json.loads(AXES.read_text())
    actors = {a['label']: a for a in axes['actors']}
    player = actors['S3_Player']
    mesh = next(c for c in player['components'] if c['name'] == 'CharacterMesh0')
    assert mesh['relative_location'] == [0., 0., -24.]
    assert mesh['relative_rotation'] == [0., 0., -90.]
    assert mesh['world']['scale'] == [2., 2., 2.]
    # Source native metres -> UE component cm (axis reflection) -> actual MeshRel.
    p = t['head_f44']['position_native_m']
    q = rot([200*p[0], -200*p[1], 200*p[2]], -90)
    q = [q[i]+mesh['relative_location'][i] for i in range(3)]
    d = t['head_f44']['ray_world']
    d = rot([d[0], -d[1], d[2]], -90)
    n = math.hypot(d[0], d[1]); dh = [d[0]/n, d[1]/n]
    alpha = math.degrees(math.atan2(dh[1], dh[0]))
    gate = [-250., -4550.]
    target = actors['CINE_MQ_Maou_KneelSpot']['transform']['translation'][:2]
    rows = []
    for lateral in (0., -200., 200.):
        entry = [gate[0]+lateral, gate[1]+math.sqrt(400**2-lateral**2)]
        toward = [(gate[i]-entry[i])/400 for i in range(2)]
        endpoint = [entry[i]+100*toward[i] for i in range(2)]
        v = [target[i]-endpoint[i] for i in range(2)]
        r = math.hypot(*v)
        heading = wrap(math.degrees(math.atan2(v[1],v[0]))-alpha-math.degrees(math.asin(cross(dh,q)/r)))
        h = rot(q, heading); ray = rot(d, heading)
        head = [endpoint[0]+h[0], endpoint[1]+h[1], player['transform']['translation'][2]+h[2]]
        to_target = [target[i]-head[i] for i in range(2)]
        distance = math.hypot(*to_target)
        residual = wrap(math.degrees(math.atan2(to_target[1],to_target[0]))-math.degrees(math.atan2(ray[1],ray[0])))
        assert abs(residual)<1e-9
        path_heading = math.degrees(math.atan2(toward[1],toward[0]))
        rows.append(dict(hypothetical_entry_xy=entry, straight_endpoint_xy=endpoint,
            displacement_cm=100, gate_distance_cm=300, path_heading_deg=path_heading,
            solved_final_capsule_yaw_deg=heading, yaw_from_path_deg=wrap(heading-path_heading),
            final_head_world_cm=head, horizontal_residual_deg=residual,
            required_face_world_z_cm=head[2]+distance*ray[2]/math.hypot(ray[0],ray[1]),
            assumed_capsule_z_cm=player['transform']['translation'][2]))
    report = dict(kind='offline_hypothetical_entry_geometry_not_runtime_proof',
        input_sha256={str(p):sha(p) for p in (T_PATH,AXES)},
        root_consume_column_vector_formula='ActorNext = ActorEntry * MeshRel * (C * T * inverse(C)) * inverse(MeshRel)',
        C='diag(100,-100,100,1); MeshRel includes actual scale2 and relative translation, never marker origin',
        rows=rows, limits=['StepTurn01 NOT_READY; no import/adoption.',
          'Three points are hypothetical geometry, not sampled real entry poses or reachable floor.',
          'Straight inward displacement plus final heading does not prove a no-slip walking path.',
          'No capsule sweep, navmesh, actual face socket, vertical residual or animation-speed test.',
          'Character Z assumed from saved start only; runtime ground height must replace it.',
          'No fallback relocation, source-yaw rescale or production arming authorized by this report.'])
    OUT.write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({'output':str(OUT),'sha256':sha(OUT),'rows':rows},indent=2))


if __name__ == '__main__': main()
