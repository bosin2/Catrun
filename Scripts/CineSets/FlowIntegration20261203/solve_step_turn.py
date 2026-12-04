"""Read-only source-matrix projection into saved Stage3 bases; no UE adoption."""
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'BlackCatEndingImport20261202'))
from pose_checks import mul, inv

ROOT=Path(__file__).resolve().parents[3]
CANDIDATE=Path('D:/CatrunCandidates/BlackCatEnding/Run_20261203_Author04')
paths={k:CANDIDATE/'QA'/f'{k}.json' for k in ('source_bones','source_animation_matrices','frame_samples')}
paths['axes']=ROOT/'Saved/CineSets20261202/stage3_axes01/stage3_axes.json'
docs={k:json.loads(p.read_text()) for k,p in paths.items()}
actors={a['label']:a for a in docs['axes']['actors']}
cat=actors['CINE_MQ_Cat_Spot'];mesh=cat['components'][0]['world'];origin=mesh['translation']
target=actors['CINE_MQ_Maou_KneelSpot']['transform']['translation']
hold=docs['source_animation_matrices']['AN_BlackCat_Ending_HeldGazeTail'][0]
rest=docs['source_bones']['head']['matrix']
delta=mul(hold['head'],inv(rest))
source_forward=[-delta[i][1] for i in range(3)]

def world_vector(v,scale=False):
    # Final78 source metres -> mesh cm = diag(100,-100,100).
    component=[v[0],-v[1],v[2]]
    return [sum(mesh['basis'][axis][i]*component[j]*(100*mesh['scale'][j] if scale else 1)
                for j,axis in enumerate(('x','y','z'))) for i in range(3)]

def world_position(v):return [a+b for a,b in zip(origin,world_vector(v,True))]
def position(m):return [m[i][3] for i in range(3)]
def yaw(v):return math.degrees(math.atan2(v[1],v[0]))
def wrap(x):return (x+180)%360-180
def sub(a,b):return [x-y for x,y in zip(a,b)]
def rotate(v,degrees):
    c,s=math.cos(math.radians(degrees)),math.sin(math.radians(degrees))
    return [c*v[0]-s*v[1],s*v[0]+c*v[1],v[2]]

forward=world_vector(source_forward);head=world_position(position(hold['head']))
paws={n:world_position(position(hold[n])) for n in ('paw_H_L','paw_H_R','paw_F_L','paw_F_R')}
pivot=[(paws['paw_H_L'][i]+paws['paw_H_R'][i])/2 for i in range(3)]
def residual(angle):
    h=[a+b for a,b in zip(pivot,rotate(sub(head,pivot),angle))]
    return wrap(yaw(sub(target,h))-yaw(rotate(forward,angle)))
angle=wrap(yaw(sub(target,head))-yaw(forward))
for _ in range(12):angle+=residual(angle)
final_head=[a+b for a,b in zip(pivot,rotate(sub(head,pivot),angle))]
final_origin=[a+b for a,b in zip(pivot,rotate(sub(origin,pivot),angle))]
local_anatomical=[sum(inv(rest)[i][j]*[0,-1,0][j] for j in range(3)) for i in range(3)]
report={'kind':'source_matrices_projected_through_saved_mesh_basis_not_UE_animation_readback',
 'input_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths.values()},
 'source_anatomical_rest_forward':[0,-1,0], 'source_head_bone_local_anatomical_forward':local_anatomical,
 'source_hold_forward':source_forward,'mesh_world_basis':mesh,'hold_world_forward':forward,
 'hold_world_yaw_deg':yaw(forward),'head_world':head,'cat_origin_to_kneel_bearing_deg':yaw(sub(target,origin)),
 'head_to_kneel_bearing_deg':yaw(sub(target,head)),'fixed_origin_yaw_deficit_deg':wrap(yaw(sub(target,head))-yaw(forward)),
 'hind_paw_midpoint_world':pivot,'paws_world':paws,'pivot_aware_world_yaw_delta_deg':angle,
 'equivalent_source_positive_Z_yaw_deg':-angle,'final_head_world':final_head,'final_actor_origin_world':final_origin,
 'final_head_to_kneel_bearing_deg':yaw(sub(target,final_head)),'residual_deg':residual(angle),
 'forepaw_radius_game_cm':{n:math.hypot(*sub(p,pivot)[:2]) for n,p in paws.items() if '_F_' in n},
 'limits':['Anatomical head direction, not eyeball convergence/optical fixation.',
 'Uses established Final78 reflection; isolated new FBX all-frame readback still required.',
 'Horizontal target is current kneel marker, not yet an authored Maou eye-height target.',
 'Endpoint keeps accepted local hold pose; pivot solution does not validate intervening contacts or visibility.']}
out=ROOT/'Saved/AgentCollaboration/20261202/cccc/author04_world_eyeline01.json'
assert not out.exists()
out.write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2))
