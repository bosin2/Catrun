"""Import two new authored Maou A clips into an isolated folder, with mouth curves.
All-frame finite/unit checks and seam checks are technical preview gates only.
"""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
BASE=Path('D:/CatrunCandidates/Opening/Run_20261203_EndingA_Watch02')
DEST='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingACast02/Animations'
MESH='/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3'
SPECS=[('A_Maou_Ending_WithdrawNod',97,'9c541b3e24a4643c32612b56c91192632ffad0d3b36ffe59b1b18ee27cb431be'),
       ('A_Maou_Ending_WatchLeave',106,'b55bb8924d2fc74345e9805f02a36c066ed7fa31d25109cf5080cb6292fadf24')]
R={'ok':False,'packages_saved':0,'appearance_approved':False,'clips':[]}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(p):return ROOT/'Content'/(p.removeprefix('/Game/').split('.')[0]+'.uasset')
def setp(o,d):
    for k,v in d.items():o.set_editor_property(k,v)
def pose(clip,mesh,f):
    opts=u.AnimPoseEvaluationOptions();setp(opts,{'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh})
    p=u.AnimPoseExtensions.get_anim_pose_at_frame(clip,f,opts);assert u.AnimPoseExtensions.is_valid(p)
    return {str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)}
files=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Characters/Maou').rglob('*.uasset'))
before={str(p):sha(p) for p in files};old=None;world=None
try:
    assert not path(DEST).with_suffix('').exists()
    mesh=u.load_asset(MESH);skeleton=mesh.get_editor_property('skeleton')
    morphs=[str(n) for n in mesh.get_all_morph_target_names()]
    targets={key:next(n for n in morphs if n==key or n.endswith('_'+key)) for key in ('Fcl_MTH_Fun','Fcl_MTH_Sorrow','Fcl_MTH_Small')}
    R['morph_targets']=targets
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    old=u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX')
    u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    clips=[];samples=[]
    for name,keys,digest in SPECS:
        fbx=BASE/'FBX'/(name+'.fbx');assert sha(fbx)==digest
        ui=u.FbxImportUI();setp(ui,{'automated_import_should_detect_type':False,'mesh_type_to_import':u.FBXImportType.FBXIT_ANIMATION,
            'import_as_skeletal':True,'import_mesh':False,'import_animations':True,'import_materials':False,'import_textures':False,
            'create_physics_asset':False,'skeleton':skeleton,'override_full_name':True})
        setp(ui.get_editor_property('skeletal_mesh_import_data'),{'update_skeleton_reference_pose':False,'use_t0_as_ref_pose':False})
        setp(ui.get_editor_property('anim_sequence_import_data'),{'import_uniform_scale':100.,'convert_scene':True,'convert_scene_unit':True,
            'force_front_x_axis':False,'animation_length':u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,
            'use_default_sample_rate':False,'custom_sample_rate':30,'import_bone_tracks':True,'remove_redundant_keys':False,'import_custom_attribute':False})
        task=u.AssetImportTask();asset=DEST+'/'+name
        setp(task,{'filename':str(fbx),'destination_path':DEST,'destination_name':name,'automated':True,'replace_existing':False,'save':False,'options':ui,'factory':u.FbxFactory()})
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task]);clip=u.load_asset(asset)
        assert list(task.imported_object_paths)==[asset+'.'+name] and isinstance(clip,u.AnimSequence)
        setp(clip,{'enable_root_motion':False,'force_root_lock':False})
        assert clip.get_editor_property('skeleton')==skeleton and u.AnimationLibrary.get_num_keys(clip)==keys
        assert abs(clip.get_play_length()-(keys-1)/30)<.001
        frames=[pose(clip,mesh,f) for f in range(keys)]
        R['latest_import_probe']={'asset':asset,'bone_count':len(frames[0]),'root_first':frames[0].get('Root'),'root_last':frames[-1].get('Root'),
            'head_first':frames[0]['J_Bip_C_Head'],'head_last':frames[-1]['J_Bip_C_Head']}
        baseline=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/A_Maou_ReachIdle')
        reference=pose(baseline,mesh,0)
        R['latest_import_probe']['reference_root']=reference['Root']
        R['latest_import_probe']['reference_head']=reference['J_Bip_C_Head']
        assert all(len(p)==203 and max(abs(s-100) for s in p['Root']['s'])<.001
                   and math.dist(p['Root']['t'],reference['Root']['t'])<.001
                   and qangle(p['Root']['q'],reference['Root']['q'])<.01 for p in frames)
        headz=[p['J_Bip_C_Head']['t'][2] for p in frames];assert min(headz)>60 and max(headz)<160
        times=[0.,55/90*3.2,75/90*3.2,3.2] if keys==97 else [0.,3.5]
        values={'Fcl_MTH_Sorrow':[.35,.35,0.,0.],'Fcl_MTH_Small':[.4,.4,0.,0.],'Fcl_MTH_Fun':[0.,0.,.6,.6]} if keys==97 else {'Fcl_MTH_Sorrow':[0.,0.],'Fcl_MTH_Small':[0.,0.],'Fcl_MTH_Fun':[.6,.6]}
        for key,vals in values.items():
            u.AnimationLibrary.add_curve(clip,targets[key],u.RawCurveTrackTypes.RCT_FLOAT,False)
            u.AnimationLibrary.add_float_curve_keys(clip,targets[key],times,vals)
        R['clips'].append({'asset':asset,'source_fbx':str(fbx),'source_sha256':digest,'keys':keys,'head_z_cm':[min(headz),max(headz)],'mouth_keys':{'times':times,'values':values}})
        clips.append(clip);samples.append(frames)
    seam={n:{'position_cm':math.dist(samples[0][-1][n]['t'],samples[1][0][n]['t']),
             'rotation_degrees':qangle(samples[0][-1][n]['q'],samples[1][0][n]['q'])} for n in samples[0][-1]}
    R['seam']=seam;assert max(r['position_cm'] for r in seam.values())<.02 and max(r['rotation_degrees'] for r in seam.values())<.1
    assert all(sha(Path(p))==h for p,h in before.items())
    for clip,row in zip(clips,R['clips']):
        assert not path(row['asset']).exists() and u.EditorAssetLibrary.save_loaded_asset(clip,False)
        row['sha256']=sha(path(row['asset']));R['packages_saved']+=1
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
finally:
    if old is not None:u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX '+str(old))
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_a_cast.json').write_text(json.dumps(R,indent=1),encoding='utf-8')
print('CINESET_ENDING_A_CAST',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
