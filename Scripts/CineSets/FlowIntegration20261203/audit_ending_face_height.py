"""Read corrected Maou clip face joints at saved staging; no package/scene writes.
Joint positions are anatomical witnesses, not optical fixation or face art approval.
"""
import hashlib
import json
import os
from pathlib import Path
import traceback
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
VERIFY = ROOT/'Saved/AgentCollaboration/20261202/maou_import/maou_animationscale_verify01/maou_animation_candidate_report.json'
R = {'kind':'corrected_UE_clip_face_joint_readback_at_proposed_saved_marker', 'packages_saved':0,
     'runtime_scene_acceptance':False, 'samples':[]}


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def vec(v): return list(v.to_tuple())


v = json.loads(VERIFY.read_text(encoding='utf-8'))
paths = list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))
paths += [Path(p) for p in v['candidate_files_after']]
paths += [Path(p) for p in v['dependency_files_before']]
before = {str(p):sha(p) for p in paths}
try:
    assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets cmd '+RUN.name+' pid=')
    assert v['source_unchanged'] and v['candidate_files_before'] == v['candidate_files_after']
    for pinned in (v['candidate_files_after'],v['dependency_files_before']):
        assert all(sha(Path(p)).lower()==h.lower() for p,h in pinned.items()), 'Verified package changed'
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
    actors = {a.get_actor_label():a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    marker = actors['CINE_MQ_Maou_KneelSpot'].get_actor_transform()
    R['proposed_marker'] = marker.export_text()
    cat = actors['S3_Player']; R['saved_capsule'] = cat.get_actor_transform().export_text()
    cat_mesh = next(c for c in cat.get_components_by_class(u.SkeletalMeshComponent)
                    if c.get_name() == 'CharacterMesh0')
    R['saved_mesh_relative'] = cat_mesh.get_relative_transform().export_text()
    mesh = u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
    assert isinstance(mesh,u.SkeletalMesh)
    for name in ('A_Maou_KneelReach','A_Maou_ReachIdle'):
        verified = next(c for c in v['clips'] if c['name']==name)
        clip = u.load_asset(verified['path']); assert isinstance(clip,u.AnimSequence)
        seconds = [verified['seconds']] if name.endswith('KneelReach') else [0.,verified['seconds']*.5,verified['seconds']]
        for second in seconds:
            options = u.AnimPoseEvaluationOptions()
            for key,value in {'evaluation_type':u.AnimDataEvalType.RAW,'should_retarget':False,
                              'extract_root_motion':False,'optional_skeletal_mesh':mesh}.items():
                options.set_editor_property(key,value)
            pose = u.AnimPoseExtensions.get_anim_pose_at_time(clip,second,options)
            assert u.AnimPoseExtensions.is_valid(pose)
            row = {'clip':clip.get_path_name(),'seconds':second,'bones':{}}
            for bone in ('J_Bip_C_Head','J_Adj_L_FaceEye','J_Adj_R_FaceEye'):
                t = u.AnimPoseExtensions.get_bone_pose(pose,u.Name(bone),u.AnimPoseSpaces.WORLD)
                row['bones'][bone] = {'component_cm':vec(t.translation),
                    'proposed_world_cm':vec(u.MathLibrary.transform_location(marker,t.translation))}
            R['samples'].append(row)
    R['ok'] = True
except Exception:
    R['ok'] = False; R['error'] = traceback.format_exc()
finally:
    R['protected_before'] = before
    R['protected_unchanged'] = all(Path(p).is_file() and sha(Path(p))==h for p,h in before.items())
    R['ok'] = R['ok'] and R['protected_unchanged']
    R['limits'] = ['No production Maou actor was moved or adopted.',
        'Saved marker projection only; actual world pose, face surface and runtime gaze remain release gates.',
        'RAW asset pose readback is not platform-decoder or live skeletal update proof.']
    (RUN/'ending_face_height.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_ENDING_FACE_HEIGHT',R['ok'])
if not R['ok']: raise RuntimeError(R.get('error','Preservation failure'))
