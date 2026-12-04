"""Render 75 field-day frames from the existing opening field; never save its map."""
import hashlib,json,os,sys,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0,str(ROOT/'Scripts/CineSets'));import field_lighting
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p):sha(p) for p in list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))}
S={'phase':'boot','start':time.monotonic(),'last':None,'frame':0,'rows':[]}
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    r={'ok':error is None and len(S['rows'])==75,'error':error,'rows':S['rows'],'camera':S.get('camera'),'map_saved':False,'source_animation':'/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_day_import01/Animations/AN_BlackCat_Ending_FieldStand','fps':30,'frames':75,'protected_unchanged':all(sha(Path(p))==h for p,h in before.items()),'capture_method':'frame-sampled real game rendering, not performance evidence'}
    r['ok']=r['ok'] and r['protected_unchanged'];(RUN/'field_day.json').write_text(json.dumps(r,indent=2));print('CINESET_FIELD_DAY',r['ok'],error)
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
    try:
        assert time.monotonic()-S['start']<500
        w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0)
        if not pc:return
        g=u.GameplayStatics.get_time_seconds(w)
        if S['last']==g:return
        S['last']=g
        if S['phase']=='boot':
            if g<4:return
            assert w.get_name()=='Cine_Field'
            actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(w,u.Actor)}
            field_lighting.set_mode(w,'day')
            cat=actors['SCALE_Cat_PlayMesh'];sk=cat.get_component_by_class(u.SkeletalMeshComponent)
            cat.set_actor_hidden_in_game(False);sk.set_visibility(True,True);sk.set_hidden_in_game(False,True)
            sk.set_editor_property('visibility_based_anim_tick_option',u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            sk.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE);sk.set_animation(u.load_asset('/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_day_import01/Animations/AN_BlackCat_Ending_FieldStand'));sk.set_play_rate(0)
            for a in actors.values():
                if a!=cat and (a.get_component_by_class(u.SkeletalMeshComponent) or 'Rain' in a.get_actor_label() or 'Lantern' in a.get_actor_label()):a.set_actor_hidden_in_game(True)
            pawn=u.GameplayStatics.get_player_pawn(w,0)
            if pawn and pawn!=cat:pawn.set_actor_hidden_in_game(True)
            for widget in u.ObjectIterator(u.UserWidget):
                if widget.get_world()==w:widget.set_visibility(u.SlateVisibility.COLLAPSED)
            cam=actors['CAM_EA_FieldDay_CatByRock']
            # Match the proven raised opening sight line, retaining grass and the rock.
            pos=u.Vector(-90,-160,100);aim=u.Vector(12,8,22)
            cam.set_actor_location(pos,False,True);cam.set_actor_rotation(u.MathLibrary.find_look_at_rotation(pos,aim),False)
            cc=cam.get_cine_camera_component();cc.set_editor_property('current_focal_length',35.)
            cc.set_editor_property('current_aperture',11.)
            focus=cc.get_editor_property('focus_settings');focus.set_editor_property('focus_method',u.CameraFocusMethod.MANUAL)
            focus.set_editor_property('manual_focus_distance',(pos-aim).length());cc.set_editor_property('focus_settings',focus)
            S['camera']={'position':list(pos.to_tuple()),'aim':list(aim.to_tuple()),'lens_mm':35,'aperture':11,'focus_cm':(pos-aim).length(),'runtime_only':True,'grass_changed':False}
            pc.set_view_target_with_blend(cam,0)
            S.update(cat=cat,sk=sk,phase='warm',since=g)
            return
        if S['phase']=='warm':
            if g-S['since']<2:return
            S['phase']='set'
        if S['phase']=='set':
            S['sk'].set_position(S['frame']/30,False)
            S['phase']='capture';return
        if S['phase']=='capture':
            p=RUN/('f%04d.png'%S['frame']);u.SystemLibrary.execute_console_command(w,'HighResShot 1920x1080 filename="'+str(p).replace('\\','/')+'"',pc)
            S.update(path=p,phase='read');return
        if S['phase']=='read':
            p=S['path']
            if not p.is_file():return
            raw=p.read_bytes()
            if not raw.endswith(b'IEND\xaeB`\x82'):return
            S['rows'].append({'frame':S['frame'],'path':str(p),'sha256':hashlib.sha256(raw).hexdigest()});S['frame']+=1
            if S['frame']==75:finish()
            else:S['phase']='set'
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
