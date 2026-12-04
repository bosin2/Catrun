"""Author an isolated E1 preview from the actual mesh basis and embedded root.

Canonical approach is a review fixture, not a runtime relocation contract.
Independent StepTurn art QA and adaptive runtime scene placement remain explicit.
"""
import hashlib,json,math,os,sys
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
sys.path.insert(0,str(ROOT/'Scripts/CineSets/BlackCatEndingImport20261202'))
import author
from pose_checks import record,mul,inv
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pin(p):return {'path':str(p),'sha256':sha(p)}
def assetfile(a):return ROOT/'Content'/(a[6:]+'.uasset')
def dump(name,data):
    p=RUN/name;p.write_text(json.dumps(data,indent=2),encoding='utf-8');return p

commonpath=ROOT/'Saved/CineSets20261202'/os.environ.get('CATRUN_ENDING_CAST_REVIEW','ending_common_reload01')/os.environ.get('CATRUN_ENDING_CAST_FILENAME','ending_common_cast.json')
common=json.loads(commonpath.read_text());assert common['ok'] and common['mode']=='read'
steppath=ROOT/'Saved/CineSets20261202/stepturn_v3_reload01/stepturn_candidate.json'
stepdata=json.loads(steppath.read_text());assert stepdata['ok'] and stepdata['protected_unchanged']
assert sha(assetfile(stepdata['asset']))==stepdata['asset_sha256']
guard=author.template('e1');guard['runner_label']=RUN.name
for key,action in [('EndingKneelReach','KneelReach'),('ReachIdleE1','ReachIdleE1')]:
    row=next(r for r in common['clips'] if r['action']==action)
    guard['clip_inputs'][key]={'asset':row['asset'],'sha256':row['sha256'],'review':pin(commonpath)}
guard['clip_inputs']['StepTurn']={'asset':stepdata['asset'],'sha256':stepdata['asset_sha256'],'review':pin(steppath)}
mesh=u.load_asset(author.CAT_MESH);maoumesh=u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
def sample(clip,skmesh,frame):
    opts=u.AnimPoseEvaluationOptions()
    for k,v in {'evaluation_type':u.AnimDataEvalType.SOURCE,'extract_root_motion':False,'should_retarget':False,'optional_skeletal_mesh':skmesh}.items():opts.set_editor_property(k,v)
    p=u.AnimPoseExtensions.get_anim_pose_at_frame(clip,frame,opts);assert u.AnimPoseExtensions.is_valid(p)
    return {str(n):u.AnimPoseExtensions.get_bone_pose(p,n,u.AnimPoseSpaces.WORLD) for n in u.AnimPoseExtensions.get_bone_names(p)}
step=u.load_asset(stepdata['asset']);held=u.load_asset(author.known_clip('cat','HeldGaze'))
sp=sample(step,mesh,43);hp=sample(held,mesh,0)
meshrel=u.Transform(u.Vector(0,0,-24),u.Rotator(roll=0,pitch=0,yaw=-90),u.Vector(2,2,2))
entry=u.Transform(u.Vector(-250,-4150,26.2),u.Rotator(roll=0,pitch=0,yaw=-90),u.Vector(1,1,1))
walkend=u.Transform(u.Vector(-250,-4250,26.2),entry.rotation.rotator(),u.Vector(1,1,1))
delta=meshrel.inverse()*hp['root'].inverse()*sp['root']*meshrel
endpoint=delta*walkend;finalmesh=meshrel*endpoint
head=u.MathLibrary.transform_location(finalmesh,hp['head'].translation)
source=Path('D:/CatrunCandidates/BlackCatEnding/Run_20261203_Author04/QA')
srcpose=json.loads((source/'source_animation_matrices.json').read_text())['AN_BlackCat_Ending_HeldGazeTail'][0]['head']
rest=json.loads((source/'source_bones.json').read_text())['head']['matrix']
deform=mul(srcpose,inv(rest));source_ray=[-deform[i][1] for i in range(3)]
ray=u.MathLibrary.transform_direction(finalmesh,u.Vector(source_ray[0],-source_ray[1],source_ray[2]));ray=ray/ray.length()
idle=u.load_asset(guard['clip_inputs']['ReachIdleE1']['asset']);mp=sample(idle,maoumesh,165)
eye=(mp['J_Adj_L_FaceEye'].translation+mp['J_Adj_R_FaceEye'].translation)*.5
assert ray.z>.05
distance=(eye.z-head.z)/ray.z;assert 250<distance<1000
target=head+ray*distance
# The imported face points +Y, not the actor's +X axis.
yaw=math.degrees(math.atan2(-ray.y,-ray.x))-90
for _ in range(10):
    rot=u.Rotator(roll=0,pitch=0,yaw=yaw)
    offset=u.MathLibrary.transform_direction(u.Transform(u.Vector(),rot,u.Vector(1,1,1)),eye)
    maou=u.Vector(target.x-offset.x,target.y-offset.y,0)
    yaw=math.degrees(math.atan2(head.y-maou.y,head.x-maou.x))-90
maou_t=u.Transform(maou,u.Rotator(roll=0,pitch=0,yaw=yaw),u.Vector(1,1,1))
actual_eye=u.MathLibrary.transform_location(maou_t,eye)
assert (actual_eye-target).length()<.001
assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
actors={a.get_actor_label():a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
quarter=actors['CAM_E2_QuarterView_Fixed'].get_actor_transform()
def row(f,t):
    r=t.rotation.rotator();return [f,*t.translation.to_tuple(),r.roll,r.pitch,r.yaw]
def camera(src,dst):return u.Transform(u.Vector(*src),u.MathLibrary.find_look_at_rotation(u.Vector(*src),u.Vector(*dst)),u.Vector(1,1,1))
mx,my,mz=maou.to_tuple()
specs={
 'CAM_E1_01_CatOTS_Low':((-205,-4020,38),(-230,-4150,26),35),
 'CAM_E1_02_SlowDolly_Start':((-130,-4150,45),(-250,-4150,25),28),
 'CAM_E1_03_CatFaceCU':((-275,-4390,33),(-250,-4250,25),45),
 'CAM_E1_04_HallWide':((-60,-4700,150),(-250,-3900,45),28),
 'CAM_E1_05_MaouMedium':((mx-230,my-290,145),(mx,my-35,110),35),
 'CAM_E1_06_KneelSide':((mx-310,my-125,110),(mx,my,110),28),
 'CAM_E1_07_MaouFaceCU':((mx-65,my-150,83),(mx,my,98),45),
 'CAM_E1_08_CatReverseCU':((head.x+10,head.y+145,head.z+15),head.to_tuple(),45)}
guard['paths']={};guard['camera_settings']={}
for label,(src,dst,lens) in specs.items():
    t=camera(src,dst);guard['paths'][label]=[row(0,t),row(599,t)]
    guard['camera_settings'][label]={'lens_mm':lens,'aperture':8,'focus_cm':(u.Vector(*src)-u.Vector(*dst)).length()}
dolly0=camera(*specs['CAM_E1_02_SlowDolly_Start'][:2]);dolly1=camera((-130,-4250,45),(-250,-4250,25))
guard['paths']['CAM_E1_02_SlowDolly_Start']=[row(0,dolly0),row(60,dolly0),row(119,dolly1),row(599,dolly1)]
close0=camera(*specs['CAM_E1_07_MaouFaceCU'][:2]);close1=camera((mx-55,my-130,85),(mx,my,98))
guard['paths']['CAM_E1_07_MaouFaceCU']=[row(0,close0),row(435,close0),row(494,close1),row(599,close1)]
kneel0=camera(*specs['CAM_E1_06_KneelSide'][:2]);kneel1=camera((mx-310,my-125,95),(mx,my,70))
guard['paths']['CAM_E1_06_KneelSide']=[row(0,kneel0),row(345,kneel0),row(400,kneel1),row(599,kneel1)]
reverse=camera(*specs['CAM_E1_08_CatReverseCU'][:2])
quarter=camera((250,-3250,1000),(-250,-4100,30))
guard['camera_settings']['CAM_E2_QuarterView_Fixed']={'lens_mm':24,'aperture':8,'focus_cm':1400}
guard['paths']['CAM_E2_QuarterView_Fixed']=[row(0,reverse),row(540,reverse),
    row(552,camera((-50,-3900,250),(-250,-4010,35))),
    row(570,camera((100,-3450,650),(-250,-4010,40))),row(599,quarter)]
guard['quarter_reference']=guard['paths']['CAM_E2_QuarterView_Fixed'][-1]
def maourow(f,yoff):
    t=u.Transform(u.Vector(mx,my+yoff,0),maou_t.rotation.rotator(),u.Vector(1,1,1));return row(f,t)
guard['paths']['maou']=[maourow(0,900),maourow(165,900),maourow(213,100),maourow(255,0),maourow(599,0)]
guard.update(maou_actor='CINE_MQ_Maou_Actor',maou_mesh={'asset':maoumesh.get_path_name().split('.')[0],'sha256':sha(assetfile(maoumesh.get_path_name().split('.')[0]))})
guard['visible_actors']=['CINE_HallLight_20261202_214230_8578587f72bb','CINE_Ending_GateFill_20261203','CINE_Ending_ExitFloor_20261203','CINE_Ending_ExitBacklight_20261203']
guard['visible_actors'] += [f'CINE_HallFill_E1_04_R{r}_C{c}' for r in range(2) for c in range(8)]
impl=ROOT/'Source/Catrun/LevelFlow/CatrunEndingEntryMotion.cpp'
guard['prewalk_contract']=pin(dump('prewalk_contract.json',{'owner':'native','swept_from_live_entry':True,'sequencer_pawn_transform':False,'forward_frames':[60,120],'implementation':pin(impl),'walk_cm':100}))
sourcepins=stepdata['source_pins'];blend=next(Path(p) for p in sourcepins if p.endswith('.blend'));fbx=next(Path(p) for p in sourcepins if p.endswith('.fbx'))
review=Path('D:/CatrunCandidates/Opening/Inspect_20261203_FullMotion01/AUTHOR_FULL_MOTION_REVIEW_20261203.md')
guard['stepturn_contract']=pin(dump('stepturn_contract.json',{'asset':stepdata['asset'],'sha256':stepdata['asset_sha256'],'source_action':'AN_BlackCat_Ending_StepTurnToMaou','source_reviewed':True,'source_review_scope':'Author rendered-frame sheets only. Independent Opus and runtime full motion pending.','ue_fresh_readback':True,'source_keys':44,'consume_frame':208,'rate_fps':30,'source_blend':pin(blend),'source_fbx':pin(fbx),'source_review':pin(review),'ue_readback':pin(steppath),'consumer_implementation':pin(impl)}))
staging=dump('ending_e1_staging.json',{'ok':True,'kind':'canonical_review_fixture_not_actual_entry_placement','appearance_approved':False,'entry':record(entry),'mesh_relative':record(meshrel),'endpoint':record(endpoint),'actor_delta':record(delta),'head_world':list(head.to_tuple()),'gaze_ray_world':list(ray.to_tuple()),'maou':record(maou_t),'eye_world':list(actual_eye.to_tuple()),'eye_ray_error_cm':(actual_eye-target).length(),'camera_settings':guard['camera_settings'],'paths':guard['paths'],'limits':['Actual-entry scene adaptation and full E1->E2 runtime not yet established.','Independent StepTurn art QA pending.','A/B branch staging must inherit this Maou position before production wiring.']})
guard['staging_evidence']=pin(staging)
gp=dump('guard.json',guard);assert not author.check_inputs(guard),author.check_inputs(guard)
os.environ.update(CATRUN_SEQUENCE_MODE='author',CATRUN_SEQUENCE_GUARD=str(gp),CATRUN_SEQUENCE_GUARD_SHA256=sha(gp));author.main()
