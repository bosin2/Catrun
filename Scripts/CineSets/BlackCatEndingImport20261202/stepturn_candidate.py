"""Pinned V3 preview import and cold readback. Source equivalence is not art approval.

Keeps the accepted two-clip importer and its contract unchanged. Saves only one
new animation after all 44 x 78 component/deformation checks pass.
"""
import json, math, os, sys, traceback
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import unreal as u
from contract import ROOT, MESH, SKELETON, IDLE, WITNESSES, asset_file, require, sha, protected_files, verify_fingerprints
from ue_common import context, set_properties, registry, load_reference, unchanged_reference
from pose_checks import evaluated, mat, mul, inv, pos, mapped_position, rangle, worst_add, C, CI, record

NAME='AN_BlackCat_Ending_StepTurnToMaou'
BASE=Path('D:/CatrunCandidates/BlackCatEnding')
BLEND=BASE/'Run_20261203_StepTurnV3_01/SK_BlackCat_EndingE1.blend'
FBX=BASE/('Run_20261203_StepTurnV3_01_AuthorExport01/FBX/'+NAME+'.fbx')
MATRICES=BASE/'Run_20261203_StepTurnV3_01_AuthorMatrices01'
PINS={str(BLEND):'cbe883631a12ed1c9d8fb65b963798c36b78f57ecba549bdfbefecffc9640b24',
      str(FBX):'351a6e71fec469579422518f5aa44e305eabbac8a342d40293ef31cbe250c219',
      str(MATRICES/'source_bones.json'):'fdb6140e4c495e74a956fca6402e5ebc9b1c828cff29edcced2d06d5467f21d4',
      str(MATRICES/'source_animation_matrices.json'):'5ef876002376afcc0aa97db6797e892bb597a035bfa17ef74363edd7de49e2d9'}
DEST='/Game/Cinematics/BlackCatEnding/Run_20261203_StepTurnV3UE01/Animations'
ASSET=DEST+'/'+NAME

def audit(clip,mesh,skeleton,docs,ref,mode,factor=1):
    source=docs['source_animation_matrices'][NAME]; bones=docs['source_bones']
    require(len(source)==44 and len(bones)==78,'V3 exact source inventory')
    require(clip.get_editor_property('skeleton')==skeleton,'Existing skeleton required')
    model=clip.get_editor_property('data_model_interface'); rate=model.get_frame_rate()
    require((rate.numerator,rate.denominator,model.get_number_of_frames(),model.get_number_of_keys())==(30,1,43,44),'44 keys at 30Hz required')
    require(abs(clip.get_play_length()-43/30)<.0001,'Duration')
    tracks=[str(n) for n in u.AnimationLibrary.get_animation_track_names(clip)]
    require(len(tracks)==78 and {n.casefold() for n in tracks}=={n.casefold() for n in bones},'Full78 tracks')
    require(not clip.get_editor_property('enable_root_motion') and not clip.get_editor_property('force_root_lock'),'Embedded root required')
    require(clip.get_editor_property('additive_anim_type')==u.AdditiveAnimationType.AAT_NONE and clip.get_editor_property('rate_scale')==1,'Nonadditive rate1')
    si={n:inv(bones[n]['matrix']) for n in bones}; ri={n:inv(mat(ref['bones'][n]['component'])) for n in bones}
    metrics={};frames=[]
    for f,expected in enumerate(source):
        rows=evaluated(u,clip,mesh,bones,f,mode)
        if factor!=1:
            require(factor==100,'Only measured exact100 hypothesis')
            for row in rows.values():
                for k in ('t','s'):row['component'][k]=[v*100 for v in row['component'][k]]
            for k in ('t','s'):rows['root']['local'][k]=[v*100 for v in rows['root']['local'][k]]
        for n,row in rows.items():
            actual=mul(mat(row['component']),ri[n])
            expected_delta=mul(mul(mul(C,expected[n]),si[n]),CI)
            worst_add(metrics,'joint_cm',math.dist(row['component']['t'],mapped_position(expected[n])),f,n)
            worst_add(metrics,'deformation_linear',max(abs(actual[i][j]-expected_delta[i][j]) for i in range(3) for j in range(3)),f,n)
            worst_add(metrics,'deformation_cm',math.dist(pos(actual),pos(expected_delta)),f,n)
            worst_add(metrics,'deformation_degrees',rangle(actual,expected_delta),f,n)
        frames.append({'frame':f,'bones':rows})
    limits={'joint_cm':.01,'deformation_linear':.001,'deformation_cm':.01,'deformation_degrees':.05}
    return {'passed':all(metrics[n]['value']<=v for n,v in limits.items()),'metrics':metrics,'limits':limits,'frames':frames,'hypothetical_factor':factor}

def import_clip(skeleton):
    require(not u.EditorAssetLibrary.does_asset_exist(ASSET) and not asset_file(ASSET).exists(),'No replacement')
    ui=u.FbxImportUI()
    set_properties(ui,{'automated_import_should_detect_type':False,'mesh_type_to_import':u.FBXImportType.FBXIT_ANIMATION,
        'import_as_skeletal':True,'import_mesh':False,'import_animations':True,'import_materials':False,'import_textures':False,
        'create_physics_asset':False,'physics_asset':None,'skeleton':skeleton,'override_full_name':True})
    set_properties(ui.get_editor_property('skeletal_mesh_import_data'),{'update_skeleton_reference_pose':False,'use_t0_as_ref_pose':False})
    set_properties(ui.get_editor_property('anim_sequence_import_data'),{'import_translation':u.Vector(0,0,0),'import_rotation':u.Rotator(0,0,0),
        'import_uniform_scale':100.,'convert_scene':True,'convert_scene_unit':True,'force_front_x_axis':False,'import_meshes_in_bone_hierarchy':True,
        'animation_length':u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME,'use_default_sample_rate':False,'custom_sample_rate':30,
        'snap_to_closest_frame_boundary':False,'import_bone_tracks':True,'import_custom_attribute':False,'remove_redundant_keys':False,'preserve_local_transform':False})
    task=u.AssetImportTask()
    set_properties(task,{'filename':str(FBX),'destination_path':DEST,'destination_name':NAME,'automated':True,'replace_existing':False,
        'replace_existing_settings':False,'save':False,'async_':False,'options':ui,'factory':u.FbxFactory()})
    u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    require(list(task.imported_object_paths)==[ASSET+'.'+NAME],'Exactly one animation result')
    clip=u.load_asset(ASSET); require(isinstance(clip,u.AnimSequence),'AnimSequence required')
    set_properties(clip,{'enable_root_motion':False,'force_root_lock':False})
    return clip

R={'ok':False,'appearance_approved':False,'packages_saved':0,'asset':ASSET,'source_pins':PINS,
   'limits':['Independent Opus visual QA pending','Requested compressed editor pose may fall back to raw; not cooked codec proof','No map/production binding']}
RUN=context(); before=protected_files(); old=None; world=None
try:
    verify_fingerprints(PINS)
    verify_fingerprints({str(asset_file(p)):h for p,h in WITNESSES.items()})
    docs={n:json.loads((MATRICES/(n+'.json')).read_text()) for n in ('source_bones','source_animation_matrices')}
    mesh,skeleton,idle,ref=load_reference(docs)
    reload=os.environ.get('CATRUN_STEPTURN_MODE','import')=='readback'
    if reload:
        receipt=json.loads((ROOT/'Saved/CineSets20261202/stepturn_v3_import01/stepturn_candidate.json').read_text())
        require(receipt['ok'] and sha(asset_file(ASSET))==receipt['asset_sha256'],'Saved receipt identity')
        clip=u.load_asset(ASSET)
    else:
        require(not asset_file(DEST).with_suffix('').exists() and not registry(DEST),'Fresh destination')
        world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        old=u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX')
        u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
        clip=import_clip(skeleton)
        direct=audit(clip,mesh,skeleton,docs,ref,u.AnimDataEvalType.SOURCE)
        R['imported_source']=direct
        if not direct['passed']:
            require(all(max(abs(v-1) for v in f['bones']['root']['local']['s'])<1e-5 for f in direct['frames']),'Mismatch not known unit-root case')
            hypothesis=audit(clip,mesh,skeleton,docs,ref,u.AnimDataEvalType.SOURCE,100)
            R['root100_hypothesis']=hypothesis; require(hypothesis['passed'],'Full source root100 hypothesis failed')
            roots=[u.AnimationLibrary.extract_root_track_transform(clip,f/30) for f in range(44)]
            require(all(record(t)==row['bones']['root']['local'] for t,row in zip(roots,direct['frames'])),'Root extraction differs')
            control=clip.get_editor_property('controller');control.open_bracket('Measured V3 root unit conversion only')
            try:
                require(control.set_bone_track_keys('root',[t.translation*100 for t in roots],[t.rotation for t in roots],[u.Vector(*ref['idle_root']['s']) for t in roots]),'Root conversion failed')
            finally:control.close_bracket()
            after=audit(clip,mesh,skeleton,docs,ref,u.AnimDataEvalType.SOURCE)
            require(all(a['bones'][n]['local']==b['bones'][n]['local'] for a,b in zip(direct['frames'],after['frames']) for n in docs['source_bones'] if n!='root'),'Nonroot locals changed')
    R['source']=audit(clip,mesh,skeleton,docs,ref,u.AnimDataEvalType.SOURCE)
    R['requested_compressed']=audit(clip,mesh,skeleton,docs,ref,u.AnimDataEvalType.COMPRESSED)
    require(R['source']['passed'] and R['requested_compressed']['passed'],'Full-frame equivalence failed')
    unchanged_reference(mesh,skeleton,idle,docs,ref)
    verify_fingerprints(PINS);verify_fingerprints(before)
    if not reload:
        require(not asset_file(ASSET).exists() and registry(DEST)==[ASSET],'No premature save or extra assets')
        require(u.EditorAssetLibrary.save_loaded_asset(clip,only_if_is_dirty=False),'Save failed')
        R['packages_saved']=1
    R.update(ok=True,mode='readback' if reload else 'import',asset_sha256=sha(asset_file(ASSET)))
except Exception:R['error']=traceback.format_exc()
finally:
    if old is not None:u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX '+str(old))
    try:verify_fingerprints(PINS);verify_fingerprints(before);R['protected_unchanged']=True
    except Exception:R.update(ok=False,preservation_error=traceback.format_exc())
    (RUN/'stepturn_candidate.json').write_text(json.dumps(R,indent=1),encoding='utf-8')
    print('CINESET_STEPTURN_CANDIDATE',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error',R.get('preservation_error')))
