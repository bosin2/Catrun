"""Actual game viewport temporal wall capture; transient staging only."""
import hashlib,json,os,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
protected={str(p):sha(p) for folder in ('Content/Maps','Config','Saved/SaveGames','Content/Environment/Stage3/GothicRevision_20261125/CameraReadability') for p in (ROOT/folder).rglob('*') if p.is_file()}
S={'start':time.monotonic(),'phase':'boot','frames':0};R={'ok':False,'map_saved':False,'method':'Actual Shot viewport, fixed camera, 64 game frames settled for each alpha, unlit wall only, temporal AA enabled'}
def finish(error=None):
    R['error']=error;R['protected_unchanged']=all(Path(p).is_file() and sha(Path(p))==h for p,h in protected.items())
    R['ok']=not error and R['protected_unchanged']
    (RUN/'wall_temporal.json').write_text(json.dumps(R,indent=2))
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
    try:
        assert time.monotonic()-S['start']<150,'timeout'
        if S['phase']=='boot':
            world=next((x.get_world() for x in u.ObjectIterator(u.GameInstance) if not x.get_name().startswith('Default__') and x.get_world()),None)
            if not world or u.GameplayStatics.get_time_seconds(world)<3:return
            pc=u.GameplayStatics.get_player_controller(world,0)
            if not pc:return
            actors=list(u.GameplayStatics.get_all_actors_of_class(world,u.Actor))
            wall=next(a for a in actors if a.get_actor_label()=='S3_Wall_0003');c=wall.get_component_by_class(u.StaticMeshComponent)
            assert c.is_visible() and not c.get_editor_property('hidden_in_game') and not wall.get_editor_property('hidden')
            center,extent=wall.get_actor_bounds(False,False);loc=center+u.Vector(300,300,300);rot=u.MathLibrary.find_look_at_rotation(loc,center)
            cam=next(a for a in actors if a.get_actor_label()=='E23_Shot_StepOff')
            cam.set_actor_location(loc,False,True);cam.set_actor_rotation(rot,True)
            cc=cam.get_component_by_class(u.CameraComponent);cc.set_editor_property('projection_mode',u.CameraProjectionMode.ORTHOGRAPHIC);cc.set_editor_property('ortho_width',800.)
            for a in actors:
                a.set_actor_tick_enabled(False)
                for comp in a.get_components_by_class(u.ActorComponent):comp.set_component_tick_enabled(False)
                if a!=wall:a.set_actor_hidden_in_game(True)
            pc.set_actor_tick_enabled(True);pc.set_view_target_with_blend(cam,0.)
            for w in u.ObjectIterator(u.UserWidget):
                if not w.get_name().startswith('Default__') and w.is_in_viewport():w.remove_from_parent()
            for cmd in ('viewmode unlit','showflag.Fog 0','showflag.Atmosphere 0','r.AntiAliasingMethod 2','r.TemporalAA.Upsampling 0','r.ScreenPercentage 100'):
                u.SystemLibrary.execute_console_command(world,cmd,pc)
            collection=u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion');probe=center-u.Vector(150,150,150)
            R.update(actor=wall.get_actor_label(),camera=list(loc.to_tuple()),probe=list(probe.to_tuple()))
            S.update(world=world,pc=pc,cam=cam,collection=collection,probe=probe,phase='opaque',frames=0)
            return
        p=S['probe'];alpha=0. if S['phase']=='opaque' else 1.
        u.MaterialLibrary.set_vector_parameter_value(S['world'],S['collection'],'CatPosition',u.LinearColor(p.x,p.y,p.z,alpha))
        S['frames']+=1
        if S['frames']==64:
            u.SystemLibrary.execute_console_command(S['world'],'Shot -nosuffix filename="'+str(RUN/('wall_'+S['phase']+'.png')).replace('\\','/')+'"',S['pc'])
        if S['frames']<70:return
        assert (RUN/('wall_'+S['phase']+'.png')).exists()
        if S['phase']=='opaque':S.update(phase='faded',frames=0)
        else:finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
