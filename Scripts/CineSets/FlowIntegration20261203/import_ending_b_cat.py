"""Isolated B cat clips: known Idle pose establishes FBX units; verify all frames and seams.
This technical preview does not replace source deformation or rendered contact review.
"""
import hashlib,json,math,os,sys,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
from pose_checks import record,qangle
BASE=Path('D:/CatrunCandidates/Opening');DEST='/Game/Cinematics/BlackCatEnding/Run_20261203_EndingBCat01/Animations'
SPECS=[('Run_20261203_CatEnding04','AN_BlackCat_Ending_TouchHand',30,'41f381800518532ebf18e2194fe5102fb0699add497fb8b6ba555e72f74a0a66'),
       ('Run_20261203_EndingB_Lift03','AN_BlackCat_Ending_Lifted',91,'926157075e41a971df48e76f3c359131320dba06b111603a917c323f04e9b4cf'),
       ('Run_20261203_EndingB_Loop02','AN_BlackCat_Ending_Purr',91,'2382903dce3e2abc88be2bb0032cd0ee09d7e9728178a4490dbb74a6650b303f')]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
def setp(o,d):
    for k,v in d.items():o.set_editor_property(k,v)
R={'ok':False,'packages_saved':0,'appearance_approved':False,'source_deformation_equivalence':False,'clips':[]};old=None;world=None
before={str(p):sha(p) for p in list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Content/Characters/BlackCat/Final').rglob('*.uasset'))}
try:
    assert not path(DEST).with_suffix('').exists()
    mesh=u.load_asset('/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final');sk=mesh.get_editor_property('skeleton')
    opts=u.AnimPoseEvaluationOptions();setp(opts,{'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh})
    def sample(c,f):
        p=u.AnimPoseExtensions.get_anim_pose_at_frame(c,f,opts);assert u.AnimPoseExtensions.is_valid(p)
        return {str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)}
    def seam(a,b):
        assert set(a)==set(b)
        rows={n:dict(position_cm=math.dist(a[n]['t'],b[n]['t']),rotation_degrees=qangle(a[n]['q'],b[n]['q'])) for n in a}
        return dict(position_cm=max(x['position_cm'] for x in rows.values()),rotation_degrees=max(x['rotation_degrees'] for x in rows.values()),worst_position_bone=max(rows,key=lambda n:rows[n]['position_cm']))
    idle=u.load_asset('/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle');ref=sample(idle,0)
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world();old=u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX');u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    clips=[];poses=[]
    for i,(folder,name,keys,digest) in enumerate(SPECS):
        fbx=BASE/folder/'FBX'/(name+'.fbx');assert sha(fbx)==digest
        ui=u.FbxImportUI();setp(ui,{'automated_import_should_detect_type':False,'mesh_type_to_import':u.FBXImportType.FBXIT_ANIMATION,'import_as_skeletal':True,'import_mesh':False,'import_animations':True,'import_materials':False,'import_textures':False,'create_physics_asset':False,'skeleton':sk,'override_full_name':True})
        setp(ui.get_editor_property('skeletal_mesh_import_data'),{'update_skeleton_reference_pose':False,'use_t0_as_ref_pose':False})
        setp(ui.get_editor_property('anim_sequence_import_data'),{'import_uniform_scale':100.,'convert_scene':True,'convert_scene_unit':True,'force_front_x_axis':False,'animation_length':u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,'use_default_sample_rate':False,'custom_sample_rate':30,'import_bone_tracks':True,'remove_redundant_keys':False,'import_custom_attribute':False})
        t=u.AssetImportTask();asset=DEST+'/'+name;setp(t,{'filename':str(fbx),'destination_path':DEST,'destination_name':name,'automated':True,'replace_existing':False,'save':False,'options':ui,'factory':u.FbxFactory()})
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t]);c=u.load_asset(asset)
        assert list(t.imported_object_paths)==[asset+'.'+name] and isinstance(c,u.AnimSequence)
        setp(c,{'enable_root_motion':False,'force_root_lock':False})
        assert c.get_editor_property('skeleton')==sk and u.AnimationLibrary.get_num_keys(c)==keys
        assert len(u.AnimationLibrary.get_animation_track_names(c))==78
        first=sample(c,0);anchor=ref if i<2 else poses[1][-1]
        raw=seam(first,anchor);factor=1
        if max(abs(v-1) for v in first['root']['s'])<1e-5:
            hypothesis={n:{k:([x*100 for x in v] if k in ('t','s') else v) for k,v in b.items()} for n,b in first.items()}
            metric=seam(hypothesis,anchor);R['unit_hypothesis']={'asset':asset,'raw':raw,'scaled':metric}
            assert metric['position_cm']<.02 and metric['rotation_degrees']<.1,metric
            roots=[u.AnimationLibrary.extract_root_track_transform(c,f/30) for f in range(keys)]
            assert all(max(abs(v-1) for v in record(t)['s'])<1e-5 for t in roots)
            controller=c.get_editor_property('controller');controller.open_bracket('Known Idle/held endpoint establishes unit-root conversion')
            try:assert controller.set_bone_track_keys('root',[t.translation*100 for t in roots],[t.rotation for t in roots],[u.Vector(*ref['root']['s']) for t in roots])
            finally:controller.close_bracket()
            factor=100
        frames=[sample(c,f) for f in range(keys)]
        assert all(len(p)==78 and max(abs(v-100) for v in p['root']['s'])<.001 and max(abs(v) for n in p.values() for v in n['t'])<100 for p in frames)
        R['clips'].append(dict(asset=asset,source_fbx=str(fbx),source_sha256=digest,keys=keys,root_conversion=factor,anchor_check=seam(frames[0],anchor)))
        clips.append(c);poses.append(frames)
    R['seams']={'touch_lift':seam(poses[0][-1],poses[1][0]),'lift_purr':seam(poses[1][-1],poses[2][0]),'purr_loop':seam(poses[2][-1],poses[2][0])}
    assert all(s['position_cm']<.02 and s['rotation_degrees']<.1 for s in R['seams'].values()),R['seams']
    assert all(sha(Path(p))==h for p,h in before.items())
    for c,row in zip(clips,R['clips']):
        assert not path(row['asset']).exists() and u.EditorAssetLibrary.save_loaded_asset(c,False)
        row['sha256']=sha(path(row['asset']));R['packages_saved']+=1
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
finally:
    if old is not None:u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX '+str(old))
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_b_cat.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_B_CAT',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
