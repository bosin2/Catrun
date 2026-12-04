"""Cold-process, read-only verification of the saved Watch02 pair and curves."""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
source=ROOT/'Saved/CineSets20261202/ending_a_cast04/ending_a_cast.json'
receipt=json.loads(source.read_text());assert receipt['ok']
protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Characters/Maou').rglob('*.uasset'))+[path(r['asset']) for r in receipt['clips']]
before={str(p):sha(p) for p in protected}
R={'ok':False,'packages_saved':0,'source_receipt':str(source),'source_receipt_sha256':sha(source),'clips':[]}
try:
    mesh=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
    opts=u.AnimPoseEvaluationOptions()
    for k,v in {'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh}.items():opts.set_editor_property(k,v)
    def sample(clip,f):
        pose=u.AnimPoseExtensions.get_anim_pose_at_frame(clip,f,opts);assert u.AnimPoseExtensions.is_valid(pose)
        return {str(n):record(u.AnimPoseExtensions.get_bone_pose(pose,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(pose)}
    samples=[]
    for row in receipt['clips']:
        assert sha(path(row['asset']))==row['sha256']
        clip=u.load_asset(row['asset']);assert u.AnimationLibrary.get_num_keys(clip)==row['keys']
        frames=[sample(clip,f) for f in range(row['keys'])];assert all(len(p)==203 for p in frames)
        # Distinct frames must evaluate differently: catches vacuous pose reads.
        head_travel=math.dist(frames[0]['J_Bip_C_Head']['t'],frames[-1]['J_Bip_C_Head']['t'])
        assert head_travel>.1
        curves={}
        for n,values in row['mouth_keys']['values'].items():
            times,actual=u.AnimationLibrary.get_float_keys(clip,n)
            assert len(times)==len(values) and len(actual)==len(values)
            assert max(abs(a-b) for a,b in zip(times,row['mouth_keys']['times']))<1e-5
            assert max(abs(a-b) for a,b in zip(actual,values))<1e-5
            curves[n]={'times':list(times),'values':list(actual),'morph_metadata':u.AnimationLibrary.get_curve_meta_data_morph_target(mesh.get_editor_property('skeleton'),n)}
        R['clips'].append(dict(asset=row['asset'],sha256=row['sha256'],keys=len(frames),head_travel_cm=head_travel,curves=curves))
        samples.append(frames)
    seam={n:dict(position_cm=math.dist(samples[0][-1][n]['t'],samples[1][0][n]['t']),rotation_degrees=qangle(samples[0][-1][n]['q'],samples[1][0][n]['q'])) for n in samples[0][-1]}
    R['seam_max_cm']=max(x['position_cm'] for x in seam.values());R['seam_max_degrees']=max(x['rotation_degrees'] for x in seam.values())
    assert R['seam_max_cm']<.02 and R['seam_max_degrees']<.1
    R.update(ok=True,seam_bones=len(seam),nonvacuous_pose_evaluation=True)
except Exception:R['error']=traceback.format_exc()
finally:
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_a_cast_readback.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_A_CAST_READBACK',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
