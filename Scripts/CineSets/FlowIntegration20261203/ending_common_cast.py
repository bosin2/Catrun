"""Pinned E1/A/B secondary-chain bundle. New imports only; separate cold read mode.

Source-space all-frame pose checks establish technical continuity, not art approval.
Two inherited head-pose boundaries are reported with explicit relaxed limits.
"""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
DEST='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingCommonCast01/Animations'
MESH='/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3'
SPECS=[
 ('KneelReach','EndingE1_Resim01','A_Maou_KneelReach',79,'1be73b08fe1584c6b857efcba35a2a43688e4336511a2176c9726d4c81d10af0'),
 ('ReachIdleE1','EndingE1_Resim01','A_Maou_ReachIdle_Fit2x165',166,'4a6e19f1389a8b6df1bbd9756212f1c1e64600c65eb8737ee29fa50c9c1a44f2'),
 ('ReachIdleA','EndingA_Resim02','A_Maou_ReachIdle_First31',31,'95e2edab7f60780ea259351c653f8efd41984cb8907029860bdff74f013bb0d3'),
 ('EndingWithdrawNod','EndingA_Resim02','A_Maou_Ending_WithdrawNod',97,'498477ca47a9b77b5c844611e3ee1b784734724225f351d49b08f2ba5fe90bee'),
 ('WatchLeave','EndingA_Resim02','A_Maou_Ending_WatchLeave',106,'ee18e8e534baa7f34198c85cf323ca7e857ee1d6e95e73a6f11c3dfdaa0cb143'),
 ('ReachTouch','EndingB_Resim02','A_Maou_Ending_ReachTouch',31,'5f7a0c95434a5a6db742666a838b9945c288aac415ee25ab803168adfac75c69'),
 ('LiftHugCat','EndingB_Resim02','A_Maou_LiftHugCat',91,'cabf24ec6bc8b5bc56aed99de1b86d4922b32edc106eabded6cac4dba053671c'),
 ('HugNuzzleCat','EndingB_Resim02','A_Maou_HugNuzzleCat',91,'2a4ff1a1f6689d01aea47da5397ce34a241c6ec448205d27ce687ac64b80f239')]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
def setp(o,d):
    for k,v in d.items():o.set_editor_property(k,v)
def mouth(action,keys):
    times=[0.,(keys-1)/30]
    values={'Fcl_MTH_Fun':[0.,0.],'Fcl_MTH_Sorrow':[0.,0.],'Fcl_MTH_Small':[0.,0.]}
    if action=='EndingWithdrawNod':
        times=[0.,55/90*3.2,75/90*3.2,3.2]
        values={'Fcl_MTH_Sorrow':[.35,.35,0.,0.],'Fcl_MTH_Small':[.4,.4,0.,0.],'Fcl_MTH_Fun':[0.,0.,.6,.6]}
    elif action=='ReachIdleA':values.update(Fcl_MTH_Sorrow=[.35,.35],Fcl_MTH_Small=[.4,.4])
    elif action=='WatchLeave':values['Fcl_MTH_Fun']=[.6,.6]
    elif action=='LiftHugCat':values['Fcl_MTH_Fun']=[0.,.5]
    elif action=='HugNuzzleCat':values['Fcl_MTH_Fun']=[.5,.5]
    return {'times':times,'values':values}

mode=os.environ.get('CATRUN_COMMON_CAST_MODE','import');assert mode in ('import','read')
R={'ok':False,'mode':mode,'packages_saved':0,'appearance_approved':False,'clips':[],'seams':{}}
protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Characters/Maou').rglob('*.uasset'))
protected+=list((ROOT/'Content/Cinematics/OpeningEnding/ProductionSequences20261203').rglob('*.uasset'))
before={str(p):sha(p) for p in protected};old=None;world=None
try:
    mesh=u.load_asset(MESH);sk=mesh.get_editor_property('skeleton')
    opts=u.AnimPoseEvaluationOptions();setp(opts,{'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh})
    def sample(c,f):
        p=u.AnimPoseExtensions.get_anim_pose_at_frame(c,f,opts);assert u.AnimPoseExtensions.is_valid(p)
        return {str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)}
    baseline=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/A_Maou_ReachIdle');ref=sample(baseline,0)
    source_rows={}
    if mode=='read':
        receipt=ROOT/'Saved/CineSets20261202/ending_common_cast01/ending_common_cast.json'
        src=json.loads(receipt.read_text());assert src['ok'] and src['packages_saved']==8
        R.update(source_receipt=str(receipt),source_receipt_sha256=sha(receipt))
        source_rows={r['action']:r for r in src['clips']}
    else:
        assert not path(DEST).with_suffix('').exists()
        world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();old=u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX')
        u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    poses={};clips=[]
    for action,folder,name,keys,digest in SPECS:
        fbx=Path('D:/CatrunCandidates/Opening')/('Run_20261203_'+folder)/'FBX'/(name+'.fbx');assert sha(fbx)==digest
        asset=DEST+'/'+name;curves=mouth(action,keys)
        if mode=='import':
            assert not path(asset).exists()
            ui=u.FbxImportUI();setp(ui,{'automated_import_should_detect_type':False,'mesh_type_to_import':u.FBXImportType.FBXIT_ANIMATION,'import_as_skeletal':True,'import_mesh':False,'import_animations':True,'import_materials':False,'import_textures':False,'create_physics_asset':False,'skeleton':sk,'override_full_name':True})
            setp(ui.get_editor_property('skeletal_mesh_import_data'),{'update_skeleton_reference_pose':False,'use_t0_as_ref_pose':False})
            setp(ui.get_editor_property('anim_sequence_import_data'),{'import_uniform_scale':100.,'convert_scene':True,'convert_scene_unit':True,'force_front_x_axis':False,'animation_length':u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,'use_default_sample_rate':False,'custom_sample_rate':30,'import_bone_tracks':True,'remove_redundant_keys':False,'import_custom_attribute':False})
            task=u.AssetImportTask();setp(task,{'filename':str(fbx),'destination_path':DEST,'destination_name':name,'automated':True,'replace_existing':False,'save':False,'options':ui,'factory':u.FbxFactory()})
            u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task]);c=u.load_asset(asset)
            assert list(task.imported_object_paths)==[asset+'.'+name] and isinstance(c,u.AnimSequence)
            setp(c,{'enable_root_motion':False,'force_root_lock':False})
            for key,vals in curves['values'].items():
                u.AnimationLibrary.add_curve(c,key,u.RawCurveTrackTypes.RCT_FLOAT,False)
                u.AnimationLibrary.add_float_curve_keys(c,key,curves['times'],vals)
        else:
            assert source_rows[action]['asset']==asset and sha(path(asset))==source_rows[action]['sha256']
            c=u.load_asset(asset)
        assert c.get_editor_property('skeleton')==sk and u.AnimationLibrary.get_num_keys(c)==keys
        assert abs(c.get_play_length()-(keys-1)/30)<.001
        for key,vals in curves['values'].items():
            ts,vs=u.AnimationLibrary.get_float_keys(c,key)
            assert len(ts)==len(vs)==len(vals)
            assert max(abs(a-b) for a,b in zip(ts,curves['times']))<1e-5 and max(abs(a-b) for a,b in zip(vs,vals))<1e-5
        frames=[sample(c,f) for f in range(keys)]
        assert all(len(p)==203 and set(p)==set(ref) and max(abs(s-100) for s in p['Root']['s'])<.001 and math.dist(p['Root']['t'],ref['Root']['t'])<.001 and qangle(p['Root']['q'],ref['Root']['q'])<.01 for p in frames)
        travel=max(math.dist(p['J_Bip_C_Head']['t'],frames[0]['J_Bip_C_Head']['t']) for p in frames)
        assert travel>.01,('Vacuous animation read',action,travel)
        R['clips'].append(dict(action=action,asset=asset,source_fbx=str(fbx),source_sha256=digest,keys=keys,head_excursion_cm=travel,mouth_keys=curves))
        poses[action]=frames;clips.append(c)
    for label,a,b,soft in [('e1_kneel_idle','KneelReach','ReachIdleE1',True),('e1_a','ReachIdleE1','ReachIdleA',False),('a_idle_withdraw','ReachIdleA','EndingWithdrawNod',True),('a_withdraw_watch','EndingWithdrawNod','WatchLeave',False),('e1_b','ReachIdleE1','ReachTouch',False),('b_touch_lift','ReachTouch','LiftHugCat',False),('b_lift_loop','LiftHugCat','HugNuzzleCat',False),('b_loop','HugNuzzleCat','HugNuzzleCat',False)]:
        aa,bb=poses[a][-1],poses[b][0]
        rows={n:dict(position_cm=math.dist(aa[n]['t'],bb[n]['t']),rotation_degrees=qangle(aa[n]['q'],bb[n]['q'])) for n in aa}
        d=max(r['position_cm'] for r in rows.values());ang=max(r['rotation_degrees'] for r in rows.values())
        R['seams'][label]=dict(position_cm=d,rotation_degrees=ang,worst_position_bone=max(rows,key=lambda n:rows[n]['position_cm']),inherited_body_cut_boundary=soft,bones=rows)
        assert d<(1.5 if soft else .02) and ang<(1.5 if soft else .1),(label,d,ang)
    assert all(sha(Path(p))==h for p,h in before.items())
    for c,row in zip(clips,R['clips']):
        if mode=='import':
            assert not path(row['asset']).exists() and u.EditorAssetLibrary.save_loaded_asset(c,False)
            R['packages_saved']+=1
        row['sha256']=sha(path(row['asset']))
    R.update(ok=True,nonvacuous_pose_evaluation=True)
except Exception:R['error']=traceback.format_exc()
finally:
    if old is not None:u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX '+str(old))
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_common_cast.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_COMMON_CAST',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
