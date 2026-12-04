"""Bounded saved-Stage3 GPU/F-input fixture; no content or map saves.

Only this disposable world is staged. Enemies are held for the basket case.
Wall captures isolate one existing wall and vary only world CatPosition.a.
Legend structure is checked; actual Slate Tab routing is a separate RHI test.
"""
import hashlib, json, math, os, time, traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
protected={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames')
           for p in (ROOT/folder).rglob('*') if p.is_file()}
S={'phase':'boot','start':time.monotonic(),'actors_hidden':[]}
R={'ok':False,'map_saved':False,'checks':[],'shots':[],
   'limits':['Disposable player staging and enemies held; not full combat playthrough.',
             'Legend structure only here; actual Slate Tab input requires routed-input RHI test.',
             'GPU wall coverage measured from paired unlit screenshots after process exit.']}
def check(name,ok,detail=None):
    R['checks'].append({'name':name,'ok':bool(ok),'detail':detail});persist()
    assert ok,(name,detail)
def persist():(RUN/'runtime_polish_progress.json').write_text(json.dumps(R,ensure_ascii=False,indent=2),encoding='utf8')
def shot(name,ui=False):
    p=RUN/(name+'.png')
    command=('Shot showui -nosuffix' if ui else 'HighResShot 1920x1080')+' filename="'+str(p).replace('\\','/')+'"'
    u.SystemLibrary.execute_console_command(S['world'],command,S['pc']);R['shots'].append(str(p))
def key(name,down):u.SystemLibrary.execute_console_command(S['world'],'Catrun.Basket.TestKey '+name+(' down' if down else ' up'),S['pc'])
def finish(error=None):
    if S.get('done'):return
    S['done']=True
    try:
        if S.get('world'):key('F',False)
        for actor,value in S['actors_hidden']:
            if u.SystemLibrary.is_valid(actor):actor.set_actor_hidden_in_game(value)
        if S.get('collection'):
            u.MaterialLibrary.set_vector_parameter_value(S['world'],S['collection'],'CatPosition',S['original_mpc'])
    except Exception:error=(error or '')+'\nCleanup '+traceback.format_exc()
    R.update(error=error,protected_unchanged=all(Path(p).is_file() and sha(p)==h for p,h in protected.items()))
    R['ok']=not error and R['protected_unchanged'] and all(c['ok'] for c in R['checks'])
    (RUN/'runtime_polish.json').write_text(json.dumps(R,ensure_ascii=False,indent=2),encoding='utf8')
    u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
def tick(dt):
    if S.get('done'):return
    try:
        assert time.monotonic()-S['start']<180,'Runtime polish timeout'
        w=next((x.get_world() for x in u.ObjectIterator(u.GameInstance)
                if not x.get_name().startswith('Default__') and x.get_world()),None)
        if not w:return
        pc=u.GameplayStatics.get_player_controller(w,0);cat=u.GameplayStatics.get_player_character(w,0)
        if not pc or not cat:return
        g=u.GameplayStatics.get_time_seconds(w)
        if S['phase']=='boot':
            if g<5 or pc.is_move_input_ignored():return
            assert w.get_name()=='Stage3' and '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
            actors=list(u.GameplayStatics.get_all_actors_of_class(w,u.Actor))
            by={a.get_actor_label():a for a in actors}
            S.update(world=w,pc=pc,cat=cat,actors=actors,by=by)
            lights=[c for a in actors for c in a.get_components_by_class(u.LightComponent)
                    if c.get_name() in ('GateLight0','GateLight1','GateLight2')]
            R['gate_lights']=[{'name':c.get_name(),'visible':c.is_visible(),
                              'hidden_in_game':c.get_editor_property('hidden_in_game')} for c in lights]
            check('Only the three cosmetic unlock lights stay hidden',len(lights)==3 and
                  all(not c.is_visible() and c.get_editor_property('hidden_in_game') for c in lights),R['gate_lights'])
            widgets=u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunMinimapWidget,False)
            active=[x for x in widgets if x.is_in_viewport()]
            check('Existing world owns one actual minimap',len(active)==1)
            # Private native widget fields are not Python properties in -game.
            # Inspect instantiated children without depending on editor-only APIs.
            try:
                legends=[x for x in u.ObjectIterator(u.Border) if x.get_name().startswith('MapLegend') and x.get_world()==w]
                texts=[str(x.get_text()) for x in u.ObjectIterator(u.TextBlock)
                       if x.get_world()==w and str(x.get_text()) in ('바구니','봉인 고리')]
                R['legend_tree']={'instances':len(legends),'texts':texts,
                                  'labels_present':'바구니' in texts and '봉인 고리' in texts}
            except Exception:R['legend_tree']={'inspection_error':traceback.format_exc()}
            shot('stage3_gameplay',True)
            for enemy in list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunArmor))+list(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunCandle)):
                enemy.set_actor_tick_enabled(False)
                for move in enemy.get_components_by_class(u.PawnMovementComponent):
                    move.stop_movement_immediately();move.set_component_tick_enabled(False)
            doors=[a for a in actors if 'door' in a.get_class().get_name().lower()
                   and a.get_actor_label().startswith('S3_')]
            R['door_actors']=[a.get_actor_label() for a in doors]
            if doors:
                door=min(doors,key=lambda a:(a.get_actor_location()-cat.get_actor_location()).length())
                p=door.get_actor_location();p.z=cat.get_actor_location().z
                p=p+door.get_actor_forward_vector()*85.
                cat.set_actor_location(p,False,True)
                R['door_staging']={'actor':door.get_actor_label(),'location':list(p.to_tuple())}
            S.update(phase='door_wait',stage_at=g);return
        if S['phase']=='door_wait':
            if g-S['stage_at']<.8:return
            shot('door_nearby_ui',True)
            R['nearby_visible_text']=[str(x.get_text()) for x in u.ObjectIterator(u.TextBlock)
                                     if x.get_world()==w and x.is_visible() and str(x.get_text()).strip()]
            action=cat.get_component_by_class(u.CatrunBasketInteractionComponent);check('Actual cat basket component',bool(action))
            move=cat.get_component_by_class(u.CharacterMovementComponent)
            baskets=sorted(u.GameplayStatics.get_all_actors_of_class(w,u.CatrunHideBasket),
                           key=lambda a:('Warehouse' not in a.get_actor_label(),a.get_actor_label()))
            choices=[];selected=None
            for basket in baskets:
                center=basket.get_hidden_location()
                for sign in (1.,-1.):
                    direction=basket.get_actor_forward_vector()*sign
                    location=center+direction*100.
                    move.stop_movement_immediately();cat.set_actor_location(location,False,True)
                    cat.set_actor_rotation(u.Rotator(yaw=math.degrees(math.atan2(direction.y,direction.x))),True)
                    move.set_movement_mode(u.MovementMode.MOVE_WALKING)
                    valid=action.can_enter_nearby_basket()
                    choices.append({'basket':basket.get_actor_label(),'side':sign,'eligible':valid,
                                    'location':list(location.to_tuple())})
                    if valid:selected=basket;break
                if selected:break
            R['basket_stagings']=choices;check('A side approach is eligible while cat faces away',bool(selected))
            S.update(action=action,basket=selected,stage_at=g,phase='basket_press')
            return
        if S['phase']=='basket_press':
            if g-S['stage_at']<.3:return
            check('Side entry remains eligible after grounded settle',S['action'].can_enter_nearby_basket())
            shot('basket_before_f',True);key('F',True)
            S.update(phase='basket_wait',pressed=g);return
        if S['phase']=='basket_wait':
            if g-S['pressed']>.1:key('F',False)
            phase=str(S['action'].get_editor_property('basket_phase'))
            if 'HIDDEN' not in phase:
                assert g-S['pressed']<5,('Actual F failed to enter',phase)
                return
            check('Actual player F input enters hidden state',True,{'basket':S['basket'].get_actor_label(),'phase':phase})
            check('Chosen basket is occupied by entry',S['basket'].get_editor_property('occupied'))
            shot('basket_hidden',True);S.update(phase='wall_setup',stage_at=g);return
        if S['phase']=='wall_setup':
            if g-S['stage_at']<.3:return
            wall=S['by']['S3_Wall_0001'];camera=S['by']['S3_FollowCamera']
            comp=camera.get_component_by_class(u.CameraComponent);assert comp
            center,extent=wall.get_actor_bounds(False,False)
            distance=max(extent.x,extent.y,extent.z,100.)*4.
            camera_location=center+u.Vector(distance,distance,distance)
            camera.set_actor_tick_enabled(False);cat.set_actor_tick_enabled(False)
            camera.set_actor_location(camera_location,False,True)
            camera.set_actor_rotation(u.MathLibrary.find_look_at_rotation(camera_location,center),True)
            comp.set_editor_property('projection_mode',u.CameraProjectionMode.PERSPECTIVE)
            comp.set_editor_property('field_of_view',50.)
            pc.set_view_target_with_blend(camera,0.)
            for actor in S['actors']:
                if actor not in (wall,camera):
                    S['actors_hidden'].append((actor,actor.get_editor_property('hidden')))
                    actor.set_actor_hidden_in_game(True)
            collection=u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion')
            original=u.MaterialLibrary.get_vector_parameter_value(w,collection,'CatPosition')
            probe=center-u.Vector(150,150,150)
            S.update(collection=collection,original_mpc=original,probe=probe,alpha=0.,phase='wall_opaque',stage_at=g)
            R['wall_gpu']={'actor':wall.get_actor_label(),'center':list(center.to_tuple()),
                           'extent':list(extent.to_tuple()),'probe':list(probe.to_tuple()),
                           'camera':list(camera_location.to_tuple()),'method':'same actual saved wall, paired unlit GPU screen coverage'}
            for command in ('viewmode unlit','showflag.Fog 0','showflag.Atmosphere 0','showflag.SkyLighting 0'):
                u.SystemLibrary.execute_console_command(w,command,pc)
            u.CatrunAuthoringLibrary.finish_asset_compilation();return
        if S['phase'].startswith('wall_'):
            probe=S['probe'];u.MaterialLibrary.set_vector_parameter_value(w,S['collection'],'CatPosition',u.LinearColor(probe.x,probe.y,probe.z,S['alpha']))
            if g-S['stage_at']<.6:return
            if S['phase']=='wall_opaque':
                shot('wall_opaque');S.update(phase='wall_opaque_wait',stage_at=g);return
            if S['phase']=='wall_opaque_wait':
                assert (RUN/'wall_opaque.png').is_file(),'Opaque screenshot missing'
                S.update(phase='wall_faded',alpha=1.,stage_at=g);return
            if S['phase']=='wall_faded':
                shot('wall_faded');S.update(phase='wall_faded_wait',stage_at=g);return
            assert (RUN/'wall_faded.png').is_file(),'Faded screenshot missing'
            check('Paired GPU frames written',True)
            finish()
    except Exception:finish(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
