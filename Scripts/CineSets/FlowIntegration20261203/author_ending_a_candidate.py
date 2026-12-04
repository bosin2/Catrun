"""Author A around the saved E1 Maou basis; no map or source-clip writes."""
import json,os,sys
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets/FlowIntegration20261203'))
sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
import author
from ending_stage_basis import basis,row,mapped_camera,shot,sha
maou,e1pin=basis()
commonpath=ROOT/'Saved/CineSets20261202'/os.environ.get('CATRUN_ENDING_CAST_REVIEW','ending_common_reload01')/os.environ.get('CATRUN_ENDING_CAST_FILENAME','ending_common_cast.json')
common=json.loads(commonpath.read_text());assert common['ok'] and common['mode']=='read'
g=author.template('a');g['runner_label']=RUN.name
for key in ('ReachIdleA','EndingWithdrawNod','WatchLeave'):
    clip=next(r for r in common['clips'] if r['action']==key)
    g['clip_inputs'][key]={'asset':clip['asset'],'sha256':clip['sha256'],'review':{'path':str(commonpath),'sha256':sha(commonpath)}}
mesh='/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3'
g.update(maou_actor='CINE_MQ_Maou_Actor',maou_mesh={'asset':mesh,'sha256':sha(author.package_path(mesh))})
g['paths']={'maou':[row(0,maou),row(224,maou)],'player_delta':[[0,0,0,0,0,0,0],[30,0,-50,0,0,0,0],[120,0,-50,0,0,0,0],[194,0,-430,0,0,0,0],[224,0,-500,0,0,0,0]]}
face=mapped_camera((-315,-3650,83),(-250,-3505,98),maou)
ots=mapped_camera((-160,-3240,140),(-250,-4300,50),maou)
paw=shot((-130,-4400,5),(-250,-4525,8))
g['camera_paths']={label:[row(0,t),row(224,t)] for label,t in [('CAM_E3A_01_PawThreshold',paw),('CAM_E3A_02_MaouFaceCU',face),('CAM_E3A_03_OverMaouToLight',ots)]}
g['camera_settings']={label:{'lens_mm':lens,'aperture':8,'focus_cm':focus} for label,lens,focus in [('CAM_E3A_01_PawThreshold',40,170),('CAM_E3A_02_MaouFaceCU',45,160),('CAM_E3A_03_OverMaouToLight',35,850)]}
g['visible_actors']=['CINE_HallLight_20261202_214230_8578587f72bb','CINE_Ending_GateFill_20261203','CINE_Ending_ExitFloor_20261203','CINE_Ending_ExitBacklight_20261203']
staging={'ok':True,'kind':'e1_aligned_branch_fixture','actual_gameplay_branch':False,'appearance_approved':False,'e1_basis':e1pin,'maou_path':g['paths']['maou'],'runtime_preview_entry_cm':[-250,-4500,26.2],'runtime_preview_heading_degrees':-90,'limits':['Canonical E1 Maou alignment only; actual E2 approach and outcome instance origins still require integration.']}
sp=RUN/'ending_a_staging.json';sp.write_text(json.dumps(staging,indent=2),encoding='utf-8');g['staging_evidence']={'path':str(sp),'sha256':sha(sp)}
gp=RUN/'guard.json';gp.write_text(json.dumps(g,indent=2),encoding='utf-8');assert not author.check_inputs(g),author.check_inputs(g)
os.environ.update(CATRUN_SEQUENCE_MODE='author',CATRUN_SEQUENCE_GUARD=str(gp),CATRUN_SEQUENCE_GUARD_SHA256=sha(gp));author.main()
