"""Fresh Stage3 map copy with an explicit test-only native bootstrap. Serial only."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
TEST='/Game/Maps/Tests/Stage3_EndingTest_20261204'
R={'ok':False,'source_map_saved':False,'test_map':TEST}
try:
    locked=serial_lock();need(not dirty(),'Pre-existing dirty packages')
    need(not EA.does_asset_exist(TEST),'Test map already exists; never overwrite implicitly')
    source=ROOT/'Content/Maps/Stage3.umap';expected=os.environ['CATRUN_STAGE3_EXPECTED_SHA256']
    need(sha(source)==expected,'Stage3 baseline changed');before=snapshot();R['source_backup']=backup(source,'TestMapSource')
    native_class=u.load_class(None,'/Script/Catrun.CatrunEndingTestBootstrap')
    need(native_class,'Fresh native bootstrap class unavailable; coordinated build must finish first')
    need(not u.get_default_object(native_class).get_editor_property('enable_test_setup'),'Bootstrap must be default-off')
    R['bootstrap_class']=native_class.get_path_name()
    # Use the mounted package name: this editor can mount the C: junction while
    # ROOT resolves to D:, which TryConvertToMountedPath rejects as a filename.
    # NewMapFromTemplate returns the current world even when LoadMap fails.
    # Validate the new world and its copied actors before modifying anything.
    previous_world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    R['previous_world']=previous_world.get_path_name() if previous_world else None
    R['template_package']='/Game/Maps/Stage3'
    world=u.EditorLoadingAndSavingUtils.new_map_from_template(R['template_package'],False)
    need(world,'Cannot create map from current Stage3 template')
    R['template_world']=world.get_path_name()
    need(R['template_world']!=R['previous_world'],'Template load did not replace the previous editor world')
    need(not R['template_world'].startswith('/Game/'),'Template must be an unsaved copy, not a production map')
    ed=u.get_editor_subsystem(u.EditorActorSubsystem);current=actors();labels={a.get_actor_label():a for a in current}
    R['copied_actor_count']=len(current)
    required=('S3_Objectives','CINE_Ending_Director_20261203','S3_WallTransparencyController_20261204')
    need(all(sum(a.get_actor_label()==label for a in current)==1 for label in required),
        'Template load missing or duplicating required Stage3 actors: '+str({label:sum(a.get_actor_label()==label for a in current) for label in required}))
    need(all(a.get_world()==world for a in current),'Actor subsystem is not reading the new template world')
    wall_controller=labels['S3_WallTransparencyController_20261204']
    need(wall_controller.get_editor_property('enabled'),'Latest wall controller must be enabled before copying')
    need(len(wall_controller.get_editor_property('material_pairs'))==13,'Latest wall material pairs missing')
    R['wall_controller']=wall_controller.get_path_name()
    obj=labels['S3_Objectives'];left=obj.get_editor_property('final_leaf_left');right=obj.get_editor_property('final_leaf_right')
    need(left.get_world()==world and right.get_world()==world,'Gate references were not remapped to test world')
    center=(left.get_actor_location()+right.get_actor_location())*.5
    need(abs(center.x+250)<1 and abs(center.y+4550)<1,'Expected final gate geometry changed')
    location=u.Vector(-250,-2820,26.2);rotation=u.Rotator(yaw=-90)
    starts=[a for a in current if isinstance(a,u.PlayerStart)]
    need(starts,'No copied player start')
    for start in starts:
        start.modify();start.set_actor_location(location,False,True);start.set_actor_rotation(rotation,True)
    bootstrap=ed.spawn_actor_from_class(native_class,location,rotation)
    need(bootstrap,'Native test bootstrap unavailable; build first')
    bootstrap.set_actor_label('TEST_Ending_Prerequisites_20261204');bootstrap.set_editor_property('enable_test_setup',True)
    bootstrap.tags=[u.Name('CatrunEndingTestOnly')]
    director=labels['CINE_Ending_Director_20261203'];bridge=director.sequences
    need(director.get_editor_property('enable_sanctuary'),'Latest Stage3 sanctuary must be integrated before copying')
    need(not director.contains_sanctuary_point(location),'Start must be outside the gate-room sanctuary')
    need(director.contains_sanctuary_point(u.Vector(-250,-3000,26.2)),'Entrance route must enter sanctuary')
    need(bridge.get_editor_property('objectives')==obj,'Director objective reference not remapped')
    for prop in ('arrival','leave_outcome','stay_outcome'):
        need(bridge.get_editor_property(prop).get_world()==world,'Sequence actor reference escaped copy')
    R['sequences']={prop:bridge.get_editor_property(prop).get_sequence().get_path_name() for prop in ('arrival','leave_outcome','stay_outcome')}
    R['epilogue_class']=director.get_editor_property('epilogue_class').get_path_name()
    locked();need(preserved(before),'Source changed before copy save')
    need(u.EditorLoadingAndSavingUtils.save_map(world,TEST),'Save new test map failed')
    path=ROOT/'Content/Maps/Tests/Stage3_EndingTest_20261204.umap'
    R.update(source_map_sha256=expected,test_map_sha256=sha(path),start=list(location.to_tuple()),yaw=-90,bootstrap=bootstrap.get_name(),
        seeded_prerequisites='Runtime only by exact-map opt-in native bootstrap; real final gate remains closed until approach',
        start_scope='Outside gate-room entrance at Y-2820; walk through sanctuary boundary Y-2900 toward native final gate',
        protected_unchanged=preserved(before),savegame_policy='Exact-test-map session persistence suppression, native readiness guard required')
    need(R['protected_unchanged'] and sha(source)==expected,'Production map/content/save changed')
    created={str(p) for p in (ROOT/'Content').rglob('*') if p.is_file() and str(p) not in before}
    allowed={str(path),str(path.with_name(path.stem+'_BuiltData.uasset'))}
    need(created and created<=allowed,'Unexpected new package outside fresh test-map output')
    R['created_files']=sorted(created)
    need(not dirty(),'Unexpected dirty packages');R['ok']=True
except Exception:R['error']=traceback.format_exc()
write('ending_test_map.json',R);need(R['ok'],R.get('error','Ending test map author failed'))
