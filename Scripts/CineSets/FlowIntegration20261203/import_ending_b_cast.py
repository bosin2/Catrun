"""Import the continuous-chain B cast into fresh packages; reject discontinuous seams."""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
BASE=Path('D:/CatrunCandidates/Opening/Run_20261203_EndingB_Resim01')
DEST='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingBCast01/Animations'
SPECS=[('A_Maou_Ending_ReachTouch',31,'2aecae2df5fae856dccb8849e4bf5053715eb28fd01957a092bf1a84d9672974'),
       ('A_Maou_LiftHugCat',91,'26348b0fbf0a058ab81177d6751318f960ee43e8ede9bef6193c210df044052a'),
       ('A_Maou_HugNuzzleCat',91,'fe28de0db99e8a5fe0f955b70e8a37f81799ac22e28a22263da2d44038983fff')]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
def setp(o,d):
    for k,v in d.items():o.set_editor_property(k,v)
R={'ok':False,'packages_saved':0,'appearance_approved':False,'clips':[]};old=None;world=None
before={str(p):sha(p) for p in list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Characters/Maou').rglob('*.uasset'))}
try:
    assert not path(DEST).with_suffix('').exists()
    mesh=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3');sk=mesh.get_editor_property('skeleton')
    opts=u.AnimPoseEvaluationOptions();setp(opts,{'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh})
    def sample(c,f):
        p=u.AnimPoseExtensions.get_anim_pose_at_frame(c,f,opts);assert u.AnimPoseExtensions.is_valid(p)
        return {str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)}
    def seam(a,b):
        assert set(a)==set(b)
        rows={n:dict(position_cm=math.dist(a[n]['t'],b[n]['t']),rotation_degrees=qangle(a[n]['q'],b[n]['q'])) for n in a}
        return dict(bones=len(rows),position_cm=max(x['position_cm'] for x in rows.values()),rotation_degrees=max(x['rotation_degrees'] for x in rows.values()),worst_position_bone=max(rows,key=lambda n:rows[n]['position_cm']))
    baseline=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/A_Maou_ReachIdle');ref=sample(baseline,0)
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();old=u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX')
    u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    clips=[];poses=[]
    for i,(name,keys,digest) in enumerate(SPECS):
        fbx=BASE/'FBX'/(name+'.fbx');assert sha(fbx)==digest
        ui=u.FbxImportUI();setp(ui,{'automated_import_should_detect_type':False,'mesh_type_to_import':u.FBXImportType.FBXIT_ANIMATION,'import_as_skeletal':True,'import_mesh':False,'import_animations':True,'import_materials':False,'import_textures':False,'create_physics_asset':False,'skeleton':sk,'override_full_name':True})
        setp(ui.get_editor_property('skeletal_mesh_import_data'),{'update_skeleton_reference_pose':False,'use_t0_as_ref_pose':False})
        setp(ui.get_editor_property('anim_sequence_import_data'),{'import_uniform_scale':100.,'convert_scene':True,'convert_scene_unit':True,'force_front_x_axis':False,'animation_length':u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,'use_default_sample_rate':False,'custom_sample_rate':30,'import_bone_tracks':True,'remove_redundant_keys':False,'import_custom_attribute':False})
        t=u.AssetImportTask();asset=DEST+'/'+name;setp(t,{'filename':str(fbx),'destination_path':DEST,'destination_name':name,'automated':True,'replace_existing':False,'save':False,'options':ui,'factory':u.FbxFactory()})
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t]);c=u.load_asset(asset)
        assert list(t.imported_object_paths)==[asset+'.'+name] and isinstance(c,u.AnimSequence)
        setp(c,{'enable_root_motion':False,'force_root_lock':False})
        assert c.get_editor_property('skeleton')==sk and u.AnimationLibrary.get_num_keys(c)==keys
        assert abs(c.get_play_length()-(keys-1)/30)<.001
        frames=[sample(c,f) for f in range(keys)]
        assert all(len(p)==203 and max(abs(s-100) for s in p['Root']['s'])<.001 and math.dist(p['Root']['t'],ref['Root']['t'])<.001 and qangle(p['Root']['q'],ref['Root']['q'])<.01 for p in frames)
        travel=max(math.dist(p['J_Bip_C_Head']['t'],frames[0]['J_Bip_C_Head']['t']) for p in frames);assert travel>.01
        times=[0.,(keys-1)/30];vals=[0.,0.] if i==0 else ([0.,.5] if i==1 else [.5,.5])
        u.AnimationLibrary.add_curve(c,'Fcl_MTH_Fun',u.RawCurveTrackTypes.RCT_FLOAT,False)
        u.AnimationLibrary.add_float_curve_keys(c,'Fcl_MTH_Fun',times,vals)
        R['clips'].append(dict(asset=asset,source_fbx=str(fbx),source_sha256=digest,keys=keys,head_excursion_cm=travel,mouth_keys={'times':times,'values':{'Fcl_MTH_Fun':vals}}))
        clips.append(c);poses.append(frames)
    R['seams']={'reach_lift':seam(poses[0][-1],poses[1][0]),'lift_loop':seam(poses[1][-1],poses[2][0]),'loop_closure':seam(poses[2][-1],poses[2][0])}
    assert all(s['position_cm']<.02 and s['rotation_degrees']<.1 for s in R['seams'].values())
    # Adjacent existing clips are diagnostic only, not silently changed here.
    oldkneel=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/A_Maou_KneelReach')
    withdraw=u.load_asset('/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingACast02/Animations/A_Maou_Ending_WithdrawNod')
    R['adjacent_diagnostics']={'e1_kneel_reach':seam(sample(oldkneel,u.AnimationLibrary.get_num_keys(oldkneel)-1),ref),'a_reach29_withdraw':seam(sample(baseline,29),sample(withdraw,0)),'b_reach_idle_touch':seam(ref,poses[0][0])}
    assert all(sha(Path(p))==h for p,h in before.items())
    for c,row in zip(clips,R['clips']):
        assert not path(row['asset']).exists() and u.EditorAssetLibrary.save_loaded_asset(c,False)
        row['sha256']=sha(path(row['asset']));R['packages_saved']+=1
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
finally:
    if old is not None:u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX '+str(old))
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_b_cast.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_B_CAST',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
