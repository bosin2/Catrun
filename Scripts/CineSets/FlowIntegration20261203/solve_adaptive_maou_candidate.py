"""Offline adaptive kneel geometry proposal; not UE placement or runtime proof.

Projects the rejected/unvalidated StepTurn rigid root transform onto axial and
lateral approach exemplars, then puts the measured kneel eye point on the
resulting head ray at ground level. Does not edit or save Unreal packages.
"""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
T_PATH = Path('D:/CatrunCandidates/BlackCatEnding/Run_20261203_StepTurn01/QA_Opus/transform/stepturn_T.json')
FACE_PATH = ROOT/'Saved/CineSets20261202/ending_face_height02/ending_face_height.json'
AXES_PATH = ROOT/'Saved/CineSets20261202/stage3_axes01/stage3_axes.json'
AUTHOR04 = Path('D:/CatrunCandidates/BlackCatEnding/Run_20261203_Author04/QA')
POSE_PATH = AUTHOR04/'source_animation_matrices.json'
REST_PATH = AUTHOR04/'source_bones.json'
OUT = ROOT/'Saved/AgentCollaboration/20261202/cccc/adaptive_maou_candidate02.json'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def matmul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def inv_rigid_scaled(m):
    # Uniform-scale affine inverse: R^-1 = transpose(R) / s^2, t'=-R^-1*t.
    s2=sum(m[i][0]**2 for i in range(3))
    r=[[m[j][i]/s2 for j in range(3)] for i in range(3)]
    t=[-sum(r[i][j]*m[j][3] for j in range(3)) for i in range(3)]
    return [[r[i][j] for j in range(3)]+[t[i]] for i in range(3)]+[[0,0,0,1]]
def inv4(m):
    a=[list(map(float,m[i]))+[float(i==j) for j in range(4)] for i in range(4)]
    for col in range(4):
        pivot=max(range(col,4),key=lambda r:abs(a[r][col]))
        assert abs(a[pivot][col])>1e-12
        a[col],a[pivot]=a[pivot],a[col]
        q=a[col][col]; a[col]=[x/q for x in a[col]]
        for r in range(4):
            if r!=col:
                q=a[r][col]; a[r]=[a[r][k]-q*a[col][k] for k in range(8)]
    return [row[4:] for row in a]
def transform(pos,yaw,scale=1.):
    c,s=math.cos(math.radians(yaw))*scale,math.sin(math.radians(yaw))*scale
    return [[c,-s,0,pos[0]],[s,c,0,pos[1]],[0,0,scale,pos[2]],[0,0,0,1]]
def apply(m,p): return [sum(m[i][j]*p[j] for j in range(3))+m[i][3] for i in range(3)]
def unit(v):
    n=math.sqrt(sum(x*x for x in v)); return [x/n for x in v]
def yaw(v): return math.degrees(math.atan2(v[1],v[0]))
def rotate_xy(p,deg):
    c,s=math.cos(math.radians(deg)),math.sin(math.radians(deg)); return [c*p[0]-s*p[1],s*p[0]+c*p[1]]
def wrap(x): return (x+180)%360-180

assert not OUT.exists(), 'Preserve previous evidence; use a fresh label.'
assert sha(T_PATH)=='d4bc80557bf088e57d75480907db56146bee921dd2b98ae84696cb7f0b6909bf'
face=json.loads(FACE_PATH.read_text()); axes=json.loads(AXES_PATH.read_text()); T=json.loads(T_PATH.read_text())
pose=json.loads(POSE_PATH.read_text()); rest=json.loads(REST_PATH.read_text())
assert face['ok'] and face['protected_unchanged'] and face['packages_saved']==0
actors={a['label']:a for a in axes['actors']}; cat=actors['S3_Player']
mesh=next(c for c in cat['components'] if c['name']=='CharacterMesh0')
assert mesh['relative_location']==[0.,0.,-24.] and mesh['relative_rotation']==[0.,0.,-90.]

# Source-native metre coordinates to UE component cm: reflect Y and scale 100.
sign=[1.,-1.,1.]
src=T['T_root_f1_to_f44_native']
converted=[[sign[i]*sign[j]*src[i][j] for j in range(3)]+[sign[i]*100*src[i][3]] for i in range(3)] + [[0,0,0,1]]
mesh_rel=transform([0.,0.,-24.],-90.,2.)
mesh_delta=matmul(matmul(mesh_rel,converted),inv_rigid_scaled(mesh_rel))
held=pose['AN_BlackCat_Ending_HeldGazeTail'][0]['head']
head_native=[held[i][3] for i in range(3)]
head_component=[100*head_native[0],-100*head_native[1],100*head_native[2]]
held_delta=matmul(held,inv4(rest['head']['matrix']))
ray_source=[-held_delta[i][1] for i in range(3)]
ray_component=[ray_source[0],-ray_source[1],ray_source[2]]
eyes=[face['samples'][0]['bones'][n]['component_cm'] for n in ('J_Adj_L_FaceEye','J_Adj_R_FaceEye')]
eye_local=[sum(v[i] for v in eyes)/2 for i in range(3)]

gate=[-250.,-4550.]
rows=[]
for lateral in (0.,-200.,200.):
    entry=[gate[0]+lateral,gate[1]+math.sqrt(400**2-lateral**2),26.2]
    inward=unit([gate[0]-entry[0],gate[1]-entry[1],0.])
    endpoint=[entry[0]+100*inward[0],entry[1]+100*inward[1],26.2]
    path_yaw=yaw(inward)
    actor_final=matmul(transform(endpoint,path_yaw),mesh_delta)
    final_mesh=matmul(actor_final,mesh_rel)
    head=apply(final_mesh,head_component)
    ray=unit([sum(final_mesh[i][j]*ray_component[j] for j in range(3)) for i in range(3)])
    # Ground Z is explicitly provisional until UE floor traces validate it.
    ground_z=0.
    lam=(ground_z+eye_local[2]-head[2])/ray[2]
    assert lam>0 and ray[2]>0
    eye_target=[head[i]+lam*ray[i] for i in range(3)]
    maou_yaw=yaw([-ray[0],-ray[1],0.])
    for _ in range(8):
        eye_offset=rotate_xy(eye_local,maou_yaw)
        maou_xy=[eye_target[0]-eye_offset[0],eye_target[1]-eye_offset[1]]
        maou_yaw=yaw([head[0]-maou_xy[0],head[1]-maou_xy[1],0.])
    eye_offset=rotate_xy(eye_local,maou_yaw)
    maou=[eye_target[0]-eye_offset[0],eye_target[1]-eye_offset[1],ground_z]
    final_eye=[maou[0]+eye_offset[0],maou[1]+eye_offset[1],ground_z+eye_local[2]]
    eye_residual=[final_eye[i]-eye_target[i] for i in range(3)]
    from_gate=math.hypot(maou[0]-gate[0],maou[1]-gate[1])
    rows.append({'case':'hypothetical_trigger_boundary_sample','lateral_cm':lateral,
      'entry_capsule_cm':entry,'forward_endpoint_after_100cm_cm':endpoint,
      'path_heading_deg':path_yaw,'source_endpoint_actor_translation_cm':[actor_final[j][3] for j in range(3)],
      'source_endpoint_actor_yaw_deg':yaw([actor_final[0][0],actor_final[1][0],0.]),
      'head_world_cm':head,'head_ray_world_unit':ray,'ray_pitch_deg':math.degrees(math.asin(ray[2])),
      'measured_kneel_eye_local_cm':eye_local,'adaptive_maou_actor_world_cm':maou,
      'adaptive_maou_actor_yaw_deg':maou_yaw,'solved_eye_world_cm':final_eye,
      'eye_target_residual_cm':eye_residual,'maou_to_gate_distance_cm':from_gate,
      'eye_target_distance_cm':lam})

report={'schema':'adaptive_maou_scene_candidate_geometry_v1',
 'status':'offline geometry proposal only; NOT runtime, navmesh, capsule, visual, or art acceptance',
 'inputs_sha256':{str(p):sha(p) for p in (T_PATH,FACE_PATH,AXES_PATH,POSE_PATH,REST_PATH)},
 'source_T_status':T['status'],'face_readback_kind':face['kind'],
 'measured_eye_offset_component_cm':eye_local,'formula':'Apply mesh-relative conjugated source endpoint once; intersect its actual projected head ray with the measured kneel eye height over assumed groundZ=0; subtract rotated measured eye offset.',
 'entry_cases_are_hypothetical':True,'rows':rows,
 'required_next_checks':['UE floor/nav projection at actual recorded entry and endpoint positions','capsule sweeps and support samples on the actual Stage3 map','actual skeletal component face/world ray readback after endpoint consume','camera framing and Maou run-stop-reach path','new StepTurn source is NOT_READY and must not be imported/adopted','ground Z and Maou scale/orientation must be confirmed from a placed isolated candidate']}
OUT.write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({'output':str(OUT),'sha256':sha(OUT),'rows':rows},indent=2))
