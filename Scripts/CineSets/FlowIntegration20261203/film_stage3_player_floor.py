"""Bounded ordinary-player-camera floor inspection from saved Stage3 entry.
Native AddMovementInput walks toward the interior (-Y); no teleport, camera override,
enemy disable, map save or synthetic completion. This is not a full route test.
"""
import hashlib
import json
import os
from pathlib import Path
import time
import traceback
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
AB=os.environ.get('CATRUN_FLOOR_VISIBILITY_AB')=='1'
SAVED_OFF=os.environ.get('CATRUN_FLOOR_SAVED_OFF')=='1'
assert not (AB and SAVED_OFF)
S={'start':time.monotonic(),'samples':[],'shots':[],'last_game':None}
REPORT={'kind':'stage3_entry_player_camera_floor_inspection','teleports':0,'camera_overrides':0,'packages_saved':False}
paths=list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))
paths += [p for p in (ROOT/'Saved/SaveGames').rglob('*') if p.is_file()]
paths += list((ROOT/'Content/Environment/Stage3/Polish_20261126').rglob('*.uasset'))
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def vector(v): return list(v.to_tuple())


def gameplay_view(pc, cat):
    view=pc.get_view_target()
    return bool(view and (view==cat or view.actor_has_tag('CatrunGameplayCamera')
        or view.get_class().get_name()=='BP_QuarterViewCamera_C'))


def finish(error=None):
    if S.get('done'): return
    S['done']=True
    if AB and S.get('outside'):
        S['outside'].set_visibility(S['original_visibility'],False)
        REPORT['outside_visibility_restored']=S['outside'].is_visible()==S['original_visibility']
        REPORT['outside_collision_unchanged']=str(S['outside'].get_collision_enabled())==S['original_collision']
    REPORT.update(error=error,samples=S['samples'],shots=S['shots'],protected_before=before,
        protected_unchanged=all(Path(p).is_file() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in before.items()))
    REPORT['ok']=error is None and REPORT['protected_unchanged'] and len(S['shots'])==(1 if SAVED_OFF else 4)
    (RUN/'player_floor_report.json').write_text(json.dumps(REPORT,indent=2),encoding='utf8')
    u.unregister_slate_post_tick_callback(S['handle'])
    print('CINESET_PLAYER_FLOOR',REPORT['ok'])
    u.SystemLibrary.quit_editor()


def tick(delta):
    try:
        if time.monotonic()-S['start']>100: raise RuntimeError('Bounded floor inspection timeout')
        world=next((i.get_world() for i in u.ObjectIterator(u.GameInstance)
                    if not i.get_name().startswith('Default__') and i.get_world()),None)
        if not world:return
        assert world.get_name()=='Stage3'
        pc=u.GameplayStatics.get_player_controller(world,0)
        cat=u.GameplayStatics.get_player_character(world,0)
        if not pc or not cat:return
        game=u.GameplayStatics.get_time_seconds(world)
        if S['last_game']==game:return
        S['last_game']=game
        if 'ready' not in S:
            if game<3:return
            REPORT['waiting_view']={'game':game,'view':str(pc.get_view_target()),'move_ignored':pc.is_move_input_ignored()}
            if not gameplay_view(pc,cat) or pc.is_move_input_ignored():return
            assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets film '+RUN.name+' pid=')
            S.update(ready=game,index=0,phase='settle',phase_start=game,start_location=vector(cat.get_actor_location()))
            REPORT['start_location']=S['start_location']
            REPORT['floor_components']=[]
            for a in u.GameplayStatics.get_all_actors_of_class(world,u.Actor):
                for c in a.get_components_by_class(u.StaticMeshComponent):
                    if 'outsideground' in c.get_name().lower() or 'floor' in a.get_actor_label().lower():
                        REPORT['floor_components'].append({'actor':a.get_actor_label(),'component':c.get_name(),
                            'world_location':vector(c.get_world_location()),'world_scale':vector(c.get_world_scale()),
                            'visible':c.is_visible(),'hidden_in_game':c.get_editor_property('hidden_in_game'),
                            'mesh':str(c.get_editor_property('static_mesh'))})
                    if (AB or SAVED_OFF) and a.get_actor_label()=='S3_Polish_Presenter' and c.get_name()=='OutsideGround':
                        assert c.get_collision_enabled()==u.CollisionEnabled.NO_COLLISION
                        S.update(outside=c,original_visibility=c.is_visible(),original_collision=str(c.get_collision_enabled()))
            if SAVED_OFF:
                assert S.get('outside') and not S['original_visibility'],'Saved visibility did not survive construction/load'
                REPORT['saved_outside_ground_hidden']=True
            if AB:
                assert S.get('outside') and S['original_visibility']
                REPORT['comparison']='visibility-only on/off at two ordinary gameplay camera positions; no collision mutation'
        assert gameplay_view(pc,cat),'Player view changed during inspection'
        move=cat.get_component_by_class(u.CharacterMovementComponent)
        sample={'game':game,'location':vector(cat.get_actor_location()),'movement_mode':str(move.movement_mode),
            'camera_location':vector(pc.player_camera_manager.get_camera_location()),
            'camera_rotation':vector(pc.player_camera_manager.get_camera_rotation()),
            'move_ignored':pc.is_move_input_ignored(),'view_target':pc.get_view_target().get_path_name()}
        if AB:
            assert str(S['outside'].get_collision_enabled())==S['original_collision']
            sample['outside_visible']=S['outside'].is_visible()
        if not S['samples'] or game-S['samples'][-1]['game']>=.25:S['samples'].append(sample)
        elapsed=game-S['phase_start']
        if S['phase']=='walk':
            cat.add_movement_input(u.Vector(0,-1,0),1.,False)
            if elapsed>=(4.5 if AB else 1.5):
                S.update(phase='settle',phase_start=game)
            return
        if S['phase']=='settle' and elapsed>=.75:
            path=RUN/('player_floor_%02d.png'%S['index'])
            assert not path.exists()
            u.SystemLibrary.execute_console_command(world,'HighResShot 1 filename="'+str(path).replace('\\','/')+'"',pc)
            S['shots'].append(dict(path=str(path),sample=sample))
            S.update(phase='capture',phase_start=game)
        elif S['phase']=='capture' and elapsed>=.4:
            path=Path(S['shots'][-1]['path']); raw=path.read_bytes() if path.is_file() else b''
            if not(raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82')):return
            S['shots'][-1]['sha256']=hashlib.sha256(raw).hexdigest()
            S['index']+=1
            if S['index']==(1 if SAVED_OFF else 4):finish();return
            if AB:
                S['outside'].set_visibility(S['index']%2==0,False)
                S.update(phase='walk' if S['index']==2 else 'settle',phase_start=game)
            else:
                S.update(phase='walk',phase_start=game)
    except Exception:finish(traceback.format_exc())


S['handle']=u.register_slate_post_tick_callback(tick)
