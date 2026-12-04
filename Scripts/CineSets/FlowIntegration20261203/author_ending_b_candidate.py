"""Cold-read B clips and author one contact candidate using exact mesh-relative carrier math."""
import hashlib,json,math,os,sys
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/FlowIntegration20261203'))
sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
import author
from pose_checks import record,qangle
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a[6:]+'.uasset')
def load_receipt(label,name):
    p=ROOT/'Saved/CineSets20261202'/label/name;r=json.loads(p.read_text());assert r['ok'];return p,r
mp,mr=load_receipt(os.environ.get('CATRUN_ENDING_CAST_REVIEW','ending_common_reload01'),os.environ.get('CATRUN_ENDING_CAST_FILENAME','ending_common_cast.json'));cp,cr=load_receipt('ending_b_cat01','ending_b_cat.json')
mr['clips']=[next(r for r in mr['clips'] if r['action']==key) for key in ('ReachTouch','LiftHugCat','HugNuzzleCat')]
guard=author.template('b');guard['runner_label']=RUN.name
review={'kind':'cold_readback_and_exact_carrier_preview','actual_gameplay_branch':False,'appearance_approved':False,'clips':[],'seams':{}}
maoumesh=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
catmesh=u.load_asset('/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final')
for group,receipt,mesh,keys in [('maou',mr,maoumesh,['ReachTouch','LiftHugCat','HugNuzzleCat']),('cat',cr,catmesh,['TouchHand','Lifted','Purr'])]:
    frames=[]
    opts=u.AnimPoseEvaluationOptions()
    for k,v in {'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':mesh}.items():opts.set_editor_property(k,v)
    for key,row in zip(keys,receipt['clips']):
        assert sha(path(row['asset']))==row['sha256'];c=u.load_asset(row['asset'])
        assert c.get_editor_property('skeleton')==mesh.get_editor_property('skeleton') and u.AnimationLibrary.get_num_keys(c)==row['keys']
        poses=[]
        for f in range(row['keys']):
            p=u.AnimPoseExtensions.get_anim_pose_at_frame(c,f,opts);assert u.AnimPoseExtensions.is_valid(p)
            poses.append({str(n):record(u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD)) for n in u.AnimPoseExtensions.get_bone_names(p)})
        if group=='maou':
            times,values=u.AnimationLibrary.get_float_keys(c,'Fcl_MTH_Fun');assert len(values)==len(row['mouth_keys']['values']['Fcl_MTH_Fun']) and max(abs(a-b) for a,b in zip(values,row['mouth_keys']['values']['Fcl_MTH_Fun']))<1e-5
        guard['clip_inputs'][key]={'asset':row['asset'],'sha256':row['sha256']}
        review['clips'].append({'action':key,'asset':row['asset'],'sha256':row['sha256'],'frames':len(poses),'bones':len(poses[0])});frames.append(poses)
    for label,a,b in [('first_second',frames[0][-1],frames[1][0]),('second_third',frames[1][-1],frames[2][0]),('loop',frames[2][-1],frames[2][0])]:
        d=max(math.dist(a[n]['t'],b[n]['t']) for n in a);ang=max(qangle(a[n]['q'],b[n]['q']) for n in a)
        assert d<.02 and ang<.1;review['seams'][group+'_'+label]={'position_cm':d,'rotation_degrees':ang}
# Desired source cat-armature frame -> actual Character capsule through its measured mesh basis.
from ending_stage_basis import basis,row,mapped_camera
maou,e1pin=basis();review['e1_basis']=e1pin
mesh_rel=u.Transform(u.Vector(0,0,-24),u.Rotator(roll=0,pitch=0,yaw=-90),u.Vector(2,2,2))
tracks=[]
for folder in ('Run_20261203_EndingB_Lift03','Run_20261203_EndingB_Loop02'):
    p=Path('D:/CatrunCandidates/Opening')/folder/'cat_carrier_track.json';r=json.loads(p.read_text());assert r['fps']==30 and len(r['track'])==91 and r['cat_scale']==2
    review.setdefault('carrier_pins',[]).append({'path':str(p),'sha256':sha(p)});tracks.append(r['track'])
def capsule(row):
    x,y,z=row['location_m'];w,qx,qy,qz=row['rotation_quaternion_wxyz']
    desired=u.Transform(u.Vector(x*100,-y*100,z*100),u.Quat(-qx,qy,-qz,w).rotator(),u.Vector(2,2,2))*maou
    return mesh_rel.inverse()*desired
first=capsule(tracks[0][0]);rot0=first.rotation.rotator();previous=[rot0.roll,rot0.pitch,rot0.yaw]
rows=[]
for f in range(210):
    target=first if f<30 else capsule(tracks[0][f-30] if f<120 else tracks[1][f-120])
    r=target.rotation.rotator();angles=[r.roll,r.pitch,r.yaw]
    for i in range(3):angles[i]=previous[i]+((angles[i]-previous[i]+180)%360-180)
    previous=angles
    d=target.translation-first.translation
    assert max(abs(v-1) for v in target.scale3d.to_tuple())<.0001
    rows.append([f,d.x,d.y,d.z,angles[0]-rot0.roll,angles[1]-rot0.pitch,angles[2]-rot0.yaw])
guard['paths']={'maou':[row(0,maou),row(209,maou)],'player_delta':rows}
# Start wide enough for feet and bend; approach gradually as the cat reaches the chest.
medium=mapped_camera((-390,-3820,95),(-250,-3540,55),maou)
near=mapped_camera((-372,-3776,94),(-250,-3540,65),maou)
close=mapped_camera((-345,-3640,105),(-250,-3505,100),maou)
guard['camera_paths']={'CAM_E3B_01_HugMedium':[row(0,medium),row(60,medium),row(119,near),row(209,near)],
 'CAM_E3B_02_CheekRubCU':[row(0,close),row(209,close)]}
guard['camera_settings']={'CAM_E3B_01_HugMedium':{'lens_mm':28,'aperture':8,'focus_cm':300},
 'CAM_E3B_02_CheekRubCU':{'lens_mm':45,'aperture':8,'focus_cm':160}}
review.update(ok=True,fixture_entry=record(first),mesh_relative=record(mesh_rel),limits=['Source-to-UE full deformation comparison still pending for B cat clips.','Actual E2 approach alignment is not supplied by this fixture.','Rendered hand contact and cameras remain pending.'])
rp=RUN/'ending_b_readback_staging.json';rp.write_text(json.dumps(review,indent=2),encoding='utf-8')
pin={'path':str(rp),'sha256':sha(rp)}
for row in guard['clip_inputs'].values():row['review']=pin
guard.update(maou_actor='CINE_MQ_Maou_Actor',maou_mesh={'asset':maoumesh.get_path_name().split('.')[0],'sha256':sha(path(maoumesh.get_path_name().split('.')[0]))},staging_evidence=pin)
guard['visible_actors']=['CINE_HallLight_20261202_214230_8578587f72bb','CINE_Ending_GateFill_20261203','CINE_Ending_ExitFloor_20261203','CINE_Ending_ExitBacklight_20261203']
gp=RUN/'guard.json';gp.write_text(json.dumps(guard,indent=2),encoding='utf-8')
assert not author.check_inputs(guard),author.check_inputs(guard)
os.environ.update(CATRUN_SEQUENCE_MODE='author',CATRUN_SEQUENCE_GUARD=str(gp),CATRUN_SEQUENCE_GUARD_SHA256=sha(gp));author.main()
