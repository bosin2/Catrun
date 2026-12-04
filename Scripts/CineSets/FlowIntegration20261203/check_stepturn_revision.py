"""Read-only independent support/minimax check of Root's proposed schedule; no author approval."""
import ast,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
P=ROOT/'.claude/worktrees/claude_author03/Scripts/CineSets/BlackCatEnding20261202/author_stepturn.py'
raw=P.read_bytes();tree=ast.parse(raw)
scope={}
for node in tree.body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in ('Y','KNOTS') for t in node.targets):
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(P),'exec'),scope)
    if isinstance(node,ast.FunctionDef) and node.name=='pchip':
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(P),'exec'),scope)
psi=scope['pchip'](scope['KNOTS']);Y=scope['Y']
w={'F_I':[(3,8),(18,23),(28,33)],'F_O':[(11,16),(23,28),(33,38)],'H_O':[(6,11),(29,34)],'H_I':[(14,19),(34,39)]}
corrected='--corrected-endpoints' in sys.argv
if corrected:w.update(H_O=[(6,11),(29,33)],H_I=[(14,18),(34,39)])
diags=({'F_I','H_O'},{'F_O','H_I'});rows=[];bad=[]
for i in range(4301):
    f=1+i/100;air={p for p,ws in w.items() if any(a<f<b for a,b in ws)}
    valid=len(air)<=2 and (len(air)!=2 or air in diags) and any(d<=set(w)-air for d in diags)
    if not valid:bad.append({'frame':f,'airborne':sorted(air)})
    if i%100==0:rows.append({'frame':f,'airborne':sorted(air)})
hind={}
for p,(a,b) in {'H_O':(11,29),'H_I':(18 if corrected else 19,34)}.items():
    mid=(psi(a)+psi(b))/2
    hind[p]={'first_landing_yaw_deg':mid,'stance_root_range_deg':[psi(a),psi(b)],
             'first_stance_max_yaw_relative_to_pelvis_deg':(psi(b)-psi(a))/2,
             'final_landing_relative_yaw_deg':Y-psi(w[p][-1][1]),'source_stance_frames':[a,b]}
report={'scope':'proposed support and planar yaw only; not IK reach, evaluated motion, anatomy or visual acceptance',
 'proposal_event':'81d2112ad5a54077ac987eb9a2cfb9bc','author_code_sha256':hashlib.sha256(raw).hexdigest(),
 'root_curve_knots':scope['KNOTS'],'windows':w,'support_sample_spacing_frames':.01,'support_pass':not bad,
 'integer_support_pass':not any(abs(r['frame']-round(r['frame']))<1e-6 for r in bad),
 'continuous_support_violations':bad,
 'hind_minimax':hind,'integer_frame_support':rows,'contract_adopted':False}
out=ROOT/('Saved/AgentCollaboration/20261202/cccc/stepturn_revision_support02.json' if corrected else 'Saved/AgentCollaboration/20261202/cccc/stepturn_revision_support01.json')
assert not out.exists();out.write_text(json.dumps(report,indent=2))
print(json.dumps({'support_pass':not bad,'first_violation':bad[:1],'violation_count':len(bad),'hind_minimax':hind,'report':str(out)}))
