"""Read-only Stage3 floor and capsule checks for adaptive kneel exemplars.

These are saved-map collision probes at explicit candidate points, not live
player entry observations, navmesh route acceptance, sequence approval, or art
approval. Saves no packages and never moves a level actor.
"""
import hashlib
import json
import os
from pathlib import Path
import traceback
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve()
RUN=Path(os.environ['CINESET_RUN']).resolve()
INPUT=ROOT/'Saved/AgentCollaboration/20261202/cccc/adaptive_maou_candidate02.json'
OUT=RUN/'adaptive_maou_path.json'
ED=u.get_editor_subsystem(u.UnrealEditorSubsystem)
LE=u.get_editor_subsystem(u.LevelEditorSubsystem)
GS=u.GameplayStatics
SL=u.SystemLibrary
R={'schema':'adaptive_maou_saved_map_collision_probe_v1','packages_saved':0,
   'live_entry_evidence':False,'navmesh_tested':False,'checks':[],'ok':False}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def xyz(v): return list(v.to_tuple())
def hit_summary(h):
    if not h: return None
    d=h.to_dict()
    a=d.get('hit_actor')
    return {'actor':a.get_actor_label() if a else None,
      'point':xyz(d['impact_point']) if d.get('impact_point') else None,
      'normal':xyz(d['impact_normal']) if d.get('impact_normal') else None,
      'distance':d.get('distance')}

assert not OUT.exists(), 'Choose a fresh label; preserve prior evidence.'
before={}
try:
    assert INPUT.is_file()
    candidate=json.loads(INPUT.read_text(encoding='utf-8'))
    assert candidate['schema']=='adaptive_maou_scene_candidate_geometry_v1'
    assert candidate['entry_cases_are_hypothetical'] is True
    protected=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))
    protected += [Path(p) for p in json.loads((ROOT/'Saved/CineSets20261202/ending_face_height02/ending_face_height.json').read_text())['protected_before']]
    before={str(p):sha(p) for p in sorted(set(protected)) if p.is_file()}
    assert LE.load_level('/Game/Maps/Stage3')
    world=ED.get_editor_world()
    actors={a.get_actor_label():a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    cat=actors['S3_Player']; capsule=cat.get_component_by_class(u.CapsuleComponent)
    assert capsule and capsule.get_scaled_capsule_radius()>0
    radius=float(capsule.get_scaled_capsule_radius()); half=float(capsule.get_scaled_capsule_half_height())
    ignored=[cat]
    R.update({'map':'/Game/Maps/Stage3','capsule_radius_cm':radius,'capsule_half_height_cm':half,
      'candidate_input_sha256':sha(INPUT),'source_case_kind':candidate['status']})
    for row in candidate['rows']:
        label=f"lateral_{int(row['lateral_cm']):+d}"
        entry=row['entry_capsule_cm']; end=row['forward_endpoint_after_100cm_cm']
        start_floor=SL.line_trace_single_by_profile(world,u.Vector(entry[0],entry[1],entry[2]+200),
          u.Vector(entry[0],entry[1],entry[2]-200),'Pawn',False,ignored,u.DrawDebugTrace.NONE,True)
        end_floor=SL.line_trace_single_by_profile(world,u.Vector(end[0],end[1],end[2]+200),
          u.Vector(end[0],end[1],end[2]-200),'Pawn',False,ignored,u.DrawDebugTrace.NONE,True)
        start_d=start_floor.to_dict() if start_floor else None
        end_d=end_floor.to_dict() if end_floor else None
        start_z=float(start_d['impact_point'].z) if start_d else None
        end_z=float(end_d['impact_point'].z) if end_d else None
        # The saved BP_Cat capsule center is 2.2 cm above floor + half-height.
        # Preserve that clearance; tracing at exact tangency reports a floor hit at t=0.
        foot_clearance=2.2
        start_center=[entry[0],entry[1],(start_z+half+foot_clearance) if start_z is not None else entry[2]]
        end_center=[end[0],end[1],(end_z+half+foot_clearance) if end_z is not None else end[2]]
        sweep=SL.capsule_trace_single_by_profile(world,u.Vector(*start_center),u.Vector(*end_center),
          radius,half,'Pawn',False,ignored,u.DrawDebugTrace.NONE,True)
        maou=row['adaptive_maou_actor_world_cm']
        maou_floor=SL.line_trace_single_by_profile(world,u.Vector(maou[0],maou[1],maou[2]+300),
          u.Vector(maou[0],maou[1],maou[2]-300),'Pawn',False,ignored,u.DrawDebugTrace.NONE,True)
        support=[]
        for i in range(11):
            a=i/10
            x=entry[0]+(end[0]-entry[0])*a; y=entry[1]+(end[1]-entry[1])*a
            g=SL.line_trace_single_by_profile(world,u.Vector(x,y,entry[2]+200),u.Vector(x,y,entry[2]-200),
              'Pawn',False,ignored,u.DrawDebugTrace.NONE,True)
            gd=g.to_dict() if g else None
            ga=gd.get('hit_actor') if gd else None
            support.append({'alpha':a,'hit':bool(g),'ground_z_cm':float(gd['impact_point'].z) if gd else None,
              'actor':ga.get_actor_label() if ga else None})
        R['checks'].append({'case':label,'entry_xy_cm':entry[:2],'endpoint_xy_cm':end[:2],
          'entry_ground_hit':hit_summary(start_floor),'endpoint_ground_hit':hit_summary(end_floor),
          'entry_capsule_center_cm':start_center,'endpoint_capsule_center_cm':end_center,
          'capsule_floor_clearance_cm':foot_clearance,
          'walk_capsule_sweep':hit_summary(sweep),'continuous_floor_samples':support,
          'maou_candidate_xy_cm':maou[:2],'maou_ground_hit':hit_summary(maou_floor),
          'saved_map_geometry_clear':bool(start_floor and end_floor and not sweep and maou_floor and all(x['hit'] for x in support))})
    R['all_geometry_clear']=all(x['saved_map_geometry_clear'] for x in R['checks'])
    R['ok']=True
except Exception:
    R['error']=traceback.format_exc()
finally:
    R['protected_before']=before
    R['protected_unchanged']=all(Path(p).is_file() and sha(Path(p))==h for p,h in before.items())
    R['ok']=bool(R['ok'] and R['protected_unchanged'])
    R['limits']=['Candidate input cases remain hypothetical trigger-boundary exemplars, not measured player entries.',
      'Capsule profile sweep and floor traces are saved-world collision queries, not a CharacterMovement or navmesh traversal.',
      'Maou test checks only floor support at the actor point; no skeletal actor, mesh clearance, run-stop-reach path, camera, or gaze was instantiated.',
      'StepTurn remains NOT_READY and is not imported/adopted; this report cannot authorize production arming.']
    OUT.write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_ADAPTIVE_MAOU_PATH',R['ok'])
if not R['ok']: raise RuntimeError(R.get('error','Saved map candidate collision/support check failed'))
