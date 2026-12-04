"""Independent arithmetic review of the V3 neck counter-rotation frame.
No animation, source QA script or acceptance limits are edited.
"""
import json,math,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3]
BASE=Path('D:/CatrunCandidates/BlackCatEnding')
REF=BASE/'Run_20261203_StepTurn01/QA_Opus/qa02'
V3=BASE/'Run_20261203_StepTurnV3_01/QA_Opus/qa'
OUT=ROOT/'Saved/AgentCollaboration/20261202/cccc/stepturn_v3_neck_basis_review01.json'
assert not OUT.exists()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def rot_z(degrees):
    a=math.radians(degrees);c,s=math.cos(a),math.sin(a)
    return np.array([[c,-s,0],[s,c,0],[0,0,1.]])
def yaw(m):return math.degrees(math.atan2(m[1,0],m[0,0]))
def counter(delta_local,parent_in_root):
    return parent_in_root@delta_local@np.linalg.inv(parent_in_root)
# A parent whose Z points down reverses local-Z yaw. The conjugation must
# recover the actual body-space sign and reject a same-sign body rotation.
parent=np.diag([1.,-1.,-1.])
local=np.linalg.inv(parent)@rot_z(-1.3)@parent
assert yaw(local)>1.2 and abs(yaw(counter(local,parent))+1.3)<1e-10
wrong=np.linalg.inv(parent)@rot_z(1.3)@parent
assert yaw(counter(wrong,parent))*2.4>0
paths=[d/f for d in (REF,V3) for f in ('source_animation_matrices.json','source_bones.json')]
old,new=[load(d/'source_animation_matrices.json')['AN_BlackCat_Ending_StepTurnToMaou'] for d in (REF,V3)]
bones=load(REF/'source_bones.json');assert bones==load(V3/'source_bones.json') and bones['neck']['parent']=='chest'
rows=[]
for i,(a,b) in enumerate(zip(old,new)):
    a={n:np.array(m) for n,m in a.items()};b={n:np.array(m) for n,m in b.items()}
    assert np.max(np.abs(a['root']-b['root']))<1e-6
    old_local=np.linalg.inv(a['chest'])@a['neck'];new_local=np.linalg.inv(b['chest'])@b['neck']
    delta=new_local[:3,:3]@np.linalg.inv(old_local[:3,:3])
    basis=np.linalg.inv(a['root'][:3,:3])@a['chest'][:3,:3]
    body=counter(delta,basis)
    trunk=np.linalg.inv(a['root'][:3,:3])@b['chest'][:3,:3]@np.linalg.inv(a['chest'][:3,:3])@a['root'][:3,:3]
    value=yaw(body);lead=yaw(trunk)
    rows.append({'frame':i+1,'old_chest_axis_yaw_degrees':yaw(delta),'root_axis_neck_yaw_degrees':value,
        'root_axis_chest_yaw_degrees':lead,'passes':abs(value)<=3.05 and (abs(value)<=.05 or value*lead<0)})
assert len(rows)==44
R={'kind':'Codex independent coordinate-basis review, not Opus or visual QA','inputs':{str(p):sha(p) for p in paths},
   'formula':'B = inverse(root_ref) * chest_ref; Dlocal = neck_local_v3 * inverse(neck_local_ref); Dbody = B * Dlocal * inverse(B)',
   'reason':'Local neck yaw is expressed in the parent chest bone axes. Transport the incremental rotation into the same body axes used for trunk yaw before comparing signs.',
   'synthetic_reversed_parent_test':True,'synthetic_wrong_counter_rejected':True,'limits_unchanged_degrees':3.,'float_tolerance_degrees':.05,
   'all_pass':all(r['passes'] for r in rows),'frames':rows}
OUT.write_text(json.dumps(R,indent=2),encoding='utf-8')
print(json.dumps({'report':str(OUT),'all_pass':R['all_pass'],'frame18':rows[17],'sha256':sha(OUT)}))
