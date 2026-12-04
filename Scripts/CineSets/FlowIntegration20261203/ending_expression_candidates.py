"""Clone four expression clips, preserve every source bone, then cold-read separately."""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
source=ROOT/'Saved/CineSets20261202/ending_common_reload01/ending_common_cast.json'
src=json.loads(source.read_text());assert src['ok']
mode=os.environ.get('CATRUN_EXPRESSION_MODE','clone');assert mode in ('clone','read')
dest='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingExpression01/Animations'
changes={
 'KneelReach':{'times':[0.,2.6],'values':{'Fcl_MTH_Fun':[0.,0.],'Fcl_MTH_Sorrow':[0.,.35],'Fcl_MTH_Small':[0.,.4]}},
 'ReachIdleE1':{'times':[0.,5.5],'values':{'Fcl_MTH_Fun':[0.,0.],'Fcl_MTH_Sorrow':[.35,.35],'Fcl_MTH_Small':[.4,.4]}},
 'ReachTouch':{'times':[0.,1.],'values':{'Fcl_MTH_Fun':[0.,0.],'Fcl_MTH_Sorrow':[.35,0.],'Fcl_MTH_Small':[.4,0.]}},
 'LiftHugCat':{'times':[0.,1.,1.5,3.],'values':{'Fcl_MTH_Fun':[0.,.2,.5,.5],'Fcl_MTH_Sorrow':[0.,0.,0.,0.],'Fcl_MTH_Small':[0.,0.,0.,0.]}}}
protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Cinematics/OpeningEnding/ProductionSequences20261203').rglob('*.uasset'))
before={str(p):sha(p) for p in protected}
R={'ok':False,'mode':mode,'clips':[],'packages_saved':0,'appearance_approved':False,'nonvacuous_pose_evaluation':True,'source_receipt':str(source),'source_sha256':sha(source),'pose_comparison':{}}
try:
    cold=None
    if mode=='read':
        cold=json.loads((ROOT/'Saved/CineSets20261202/ending_expression01/ending_expression.json').read_text());assert cold['ok']
    mesh=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
    opts=u.AnimPoseEvaluationOptions()
    for k,v in {'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh}.items():opts.set_editor_property(k,v)
    def sample(c,f):
        p=u.AnimPoseExtensions.get_anim_pose_at_frame(c,f,opts);assert u.AnimPoseExtensions.is_valid(p)
        return {str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)}
    for oldrow in src['clips']:
        row=dict(oldrow);key=row['action'];assert sha(path(row['asset']))==row['sha256']
        if key in changes:
            old=u.load_asset(row['asset']);asset=dest+'/'+row['asset'].rsplit('/',1)[1]
            if mode=='clone':
                assert not path(asset).exists();clip=u.EditorAssetLibrary.duplicate_asset(row['asset'],asset);assert clip
                for name,values in changes[key]['values'].items():
                    u.AnimationLibrary.remove_curve(clip,name,False)
                    u.AnimationLibrary.add_curve(clip,name,u.RawCurveTrackTypes.RCT_FLOAT,False)
                    u.AnimationLibrary.add_float_curve_keys(clip,name,changes[key]['times'],values)
            else:
                expected=next(r for r in cold['clips'] if r['action']==key);assert sha(path(asset))==expected['sha256'];clip=u.load_asset(asset)
            assert u.AnimationLibrary.get_num_keys(clip)==row['keys']
            worst=0.;angle=0.
            for f in range(row['keys']):
                a,b=sample(old,f),sample(clip,f);assert len(a)==203 and set(a)==set(b)
                worst=max(worst,max(math.dist(a[n]['t'],b[n]['t']) for n in a));angle=max(angle,max(qangle(a[n]['q'],b[n]['q']) for n in a))
            assert worst<.001 and angle<.001
            R['pose_comparison'][key]={'frames':row['keys'],'bones':203,'max_position_cm':worst,'max_rotation_degrees':angle}
            for name,values in changes[key]['values'].items():
                ts,vs=u.AnimationLibrary.get_float_keys(clip,name)
                assert len(ts)==len(vs)==len(values) and max(abs(a-b) for a,b in zip(ts,changes[key]['times']))<1e-5 and max(abs(a-b) for a,b in zip(vs,values))<1e-5
            if mode=='clone':assert u.EditorAssetLibrary.save_loaded_asset(clip,False);R['packages_saved']+=1
            row.update(asset=asset,sha256=sha(path(asset)),mouth_keys=changes[key],bone_source_asset=oldrow['asset'])
        R['clips'].append(row)
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
(RUN/'ending_expression.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_EXPRESSION',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
