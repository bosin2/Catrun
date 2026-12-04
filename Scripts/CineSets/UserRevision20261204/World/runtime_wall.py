"""Real game viewport alpha comparison, no temporal AA and no saved mutation."""
import sys,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
receipt=read(os.environ['CATRUN_WALL_TRANSLUCENT_RECEIPT'])
need(receipt['ok'] and receipt['protected_unchanged'],'Fresh material author receipt required')
before=snapshot();S={'start':time.monotonic(),'phase':'boot','frames':0}
R={'ok':False,'method':'Actual game Shot with AA disabled; uniform translucent alpha, original actor geometry preserved','map_saved':False}
def finish(error=None):
    R.update(error=error,protected_unchanged=preserved(before))
    R['ok']=not error and R['protected_unchanged'];write('wall_runtime.json',R)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
    try:
        need(time.monotonic()-S['start']<150,'Runtime timeout')
        if S['phase']=='boot':
            world=next((x.get_world() for x in u.ObjectIterator(u.GameInstance) if not x.get_name().startswith('Default__') and x.get_world()),None)
            if not world or u.GameplayStatics.get_time_seconds(world)<3:return
            pc=u.GameplayStatics.get_player_controller(world,0)
            if not pc:return
            rows=list(u.GameplayStatics.get_all_actors_of_class(world,u.Actor))
            wall=next(a for a in rows if a.get_actor_label()=='S3_Wall_0003');c=wall.get_component_by_class(u.StaticMeshComponent)
            need(c.is_visible() and not c.get_editor_property('hidden_in_game'),'Test wall not visibly rendered')
            R['slots']=[]
            for slot in range(c.get_num_materials()):
                old=c.get_material(slot);path=old.get_path_name()
                if path in receipt['mapping']:c.set_material(slot,u.load_asset(receipt['mapping'][path]))
                new=c.get_material(slot);parent=new.get_base_material()
                need(parent.get_editor_property('blend_mode')==u.BlendMode.BLEND_TRANSLUCENT,'Wall slot not translucent')
                R['slots'].append(new.get_path_name())
            center,extent=wall.get_actor_bounds(False,False);location=center+u.Vector(300,300,300)
            cam=next(a for a in rows if a.get_actor_label()=='E23_Shot_StepOff')
            cam.set_actor_location(location,False,True);cam.set_actor_rotation(u.MathLibrary.find_look_at_rotation(location,center),True)
            camera=cam.get_component_by_class(u.CameraComponent)
            camera.set_editor_property('projection_mode',u.CameraProjectionMode.ORTHOGRAPHIC);camera.set_editor_property('ortho_width',800.)
            for a in rows:
                a.set_actor_tick_enabled(False)
                for comp in a.get_components_by_class(u.ActorComponent):comp.set_component_tick_enabled(False)
                if a!=wall:a.set_actor_hidden_in_game(True)
            pc.set_actor_tick_enabled(True);pc.set_view_target_with_blend(cam,0.)
            for widget in u.ObjectIterator(u.UserWidget):
                if not widget.get_name().startswith('Default__') and widget.is_in_viewport():widget.remove_from_parent()
            for command in ('viewmode unlit','showflag.Fog 0','showflag.Atmosphere 0','r.AntiAliasingMethod 0','r.ScreenPercentage 100'):
                u.SystemLibrary.execute_console_command(world,command,pc)
            probe=center-u.Vector(150,150,150)
            S.update(world=world,pc=pc,collection=u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion'),probe=probe,phase='opaque',frames=0,material_bound_wall=time.monotonic())
            R.update(actor=wall.get_actor_label(),probe=list(probe.to_tuple()),camera=list(location.to_tuple()),old_foot_exception_removed=True)
            return
        p=S['probe'];alpha=0. if S['phase']=='opaque' else 1.
        u.MaterialLibrary.set_vector_parameter_value(S['world'],S['collection'],'CatPosition',u.LinearColor(p.x,p.y,p.z,alpha))
        if time.monotonic()-S['material_bound_wall']<12:return
        S['frames']+=1
        if S['frames']==30:
            u.SystemLibrary.execute_console_command(S['world'],'Shot -nosuffix filename="'+str(RUN/('wall_'+S['phase']+'.png')).replace('\\','/')+'"',S['pc'])
        if S['frames']<38:return
        need((RUN/('wall_'+S['phase']+'.png')).is_file(),'Actual screenshot absent')
        if S['phase']=='opaque':S.update(phase='faded',frames=0)
        else:finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
