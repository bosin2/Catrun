"""Actual saved wall opacity coverage in a transient editor SceneCapture."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
W,H=768,432
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
report={'ok':False,'map_saved':False,'method':'Saved wall only, raw linear BaseColor coverage, alpha0/alpha1'}
before={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames')
        for p in (ROOT/folder).rglob('*') if p.is_file()}
capture_actor=None;collection=None;world=None;original=None
try:
    editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
    assert not editor.get_game_world(),'Editor-only transient capture'
    world=editor.get_editor_world();assert world.get_path_name()=='/Game/Maps/Stage3.Stage3'
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    # 0001 is tagged E23_Superseded and intentionally hidden by the elevator
    # integration. 0003 is a surviving north wall adjacent to the entry route.
    wall=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='S3_Wall_0003')
    component=wall.get_component_by_class(u.StaticMeshComponent)
    report['selected_wall']={'label':wall.get_actor_label(),'tags':[str(t) for t in wall.tags],
        'actor_hidden':wall.get_editor_property('hidden'),'visible':component.get_editor_property('visible'),
        'hidden_in_game':component.get_editor_property('hidden_in_game'),
        'materials':[component.get_material(i).get_path_name() for i in range(component.get_num_materials())]}
    assert 'E23_Superseded' not in report['selected_wall']['tags']
    assert not report['selected_wall']['actor_hidden'] and report['selected_wall']['visible'] and not report['selected_wall']['hidden_in_game'],report['selected_wall']
    center,extent=wall.get_actor_bounds(False,False)
    camera=center+u.Vector(300,300,300);probe=center-u.Vector(150,150,150)
    capture_actor=actors.spawn_actor_from_class(u.SceneCapture2D,camera,
        u.MathLibrary.find_look_at_rotation(camera,center),transient=True)
    capture=capture_actor.get_component_by_class(u.SceneCaptureComponent2D)
    for key,value in {'capture_every_frame':False,'capture_on_movement':False,
                      'projection_type':u.CameraProjectionMode.ORTHOGRAPHIC,'ortho_width':800.,
                      'auto_calculate_ortho_planes':False,'update_ortho_planes':False,
                      'override_custom_near_clipping_plane':True,'custom_near_clipping_plane':-4000.,
                      'max_view_distance_override':10000.,
                      'capture_source':u.SceneCaptureSource.SCS_BASE_COLOR,
                      'primitive_render_mode':u.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST}.items():
        capture.set_editor_property(key,value)
    capture.show_only_component(component)
    target=u.RenderingLibrary.create_render_target2d(world,W,H,u.TextureRenderTargetFormat.RTF_RGBA16F,u.LinearColor(0,0,0,0),False)
    capture.set_editor_property('texture_target',target)
    collection=u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion')
    original=u.MaterialLibrary.get_vector_parameter_value(world,collection,'CatPosition')
    u.SystemLibrary.execute_console_command(world,'Editor.AsyncAssetCompilationFinishAll')
    report['frames']={}
    for alpha,name in ((0.,'opaque'),(1.,'faded')):
        u.MaterialLibrary.set_vector_parameter_value(world,collection,'CatPosition',u.LinearColor(probe.x,probe.y,probe.z,alpha))
        for _ in range(3):
            capture.capture_scene()
            pixels=u.RenderingLibrary.read_render_target_raw_pixel_area(world,target,0,0,W,H,False)
        count=sum(max(p.r,p.g,p.b)>1.e-6 for p in pixels)
        report['frames'][name]={'nonblack_pixels':count,'total':len(pixels)}
        u.RenderingLibrary.export_render_target(world,target,str(RUN),'wall_'+name+'.hdr')
    base=report['frames']['opaque']['nonblack_pixels'];faded=report['frames']['faded']['nonblack_pixels']
    assert base>1000,('No valid GPU baseline',base)
    report['coverage_ratio']=faded/base
    assert .065<=report['coverage_ratio']<=.14,('Expected ~10% spatial coverage',report['coverage_ratio'])
    report['ok']=True
except Exception:report['error']=traceback.format_exc();u.log_error(report['error'])
finally:
    if original is not None:u.MaterialLibrary.set_vector_parameter_value(world,collection,'CatPosition',original)
    if capture_actor:u.get_editor_subsystem(u.EditorActorSubsystem).destroy_actor(capture_actor)
    report['protected_unchanged']=all(sha(p)==h for p,h in before.items())
    report['ok']=report['ok'] and report['protected_unchanged']
    (RUN/'wall_gpu.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print('CATRUN_WALL_GPU',report['ok'])
