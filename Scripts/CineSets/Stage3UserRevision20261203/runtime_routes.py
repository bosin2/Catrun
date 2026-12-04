"""Read-only game fixture: extended H3 return route and native Release2 input.

Run via run_parallel.ps1 -Mode film -Map /Game/Maps/Stage3 after the root writer
has saved the relocation. One checked initial staging; every subsequent leg uses
CharacterMovement input. The ring uses a real PlayerController key edge, never
TryRelease or bReleased assignment. NPCs are frozen only in this test process.
No map, package, settings or profile is saved. This is not a full puzzle run.
"""
import hashlib
import json
import math
import os
import time
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
assert not (RUN / 'runtime_routes.json').exists()
assert '-SaveToUserDir' in u.SystemLibrary.get_command_line()
GS, SL = u.GameplayStatics, u.SystemLibrary


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


PROTECTED = {str(p): sha(p) for p in list((ROOT / 'Content').rglob('*.umap'))
             + list((ROOT / 'Config').glob('*.ini'))}
R = {'ok': False, 'scope': __doc__, 'packages_saved': 0, 'initial_stagings': [],
     'movement_input': 'ACharacter.AddMovementInput -> native CharacterMovement',
     'interaction_input': 'Catrun.Basket.TestKey -> APlayerController.InputKey',
     'checks': [], 'samples': [], 'completed_legs': [], 'shots': [], 'npc_fixture': [],
     'map_sha256': PROTECTED[str(ROOT / 'Content/Maps/Stage3.umap')]}
S = {'phase': 'boot', 'wall_start': time.monotonic(), 'key_down': False}
# Cross the old housing footprint, rather than stopping at -1740 as the old
# H3RoundTrip did. Then approach the new ring from its required local +Y side.
POINTS = [(1100., -1860.), (1100., -1450.), (1100., -1860.),
          (1100., -1557.), (890., -1557.)]


def xyz(value):
    return [float(value.x), float(value.y), float(value.z)]


def persist():
    (RUN / 'runtime_routes_progress.json').write_text(json.dumps(R, indent=2), encoding='utf8')


def check(name, passed, detail=None):
    R['checks'].append({'name': name, 'passed': bool(passed), 'detail': detail})
    assert passed, (name, detail)


def key(down):
    SL.execute_console_command(S['world'], 'Catrun.Basket.TestKey ' + S['key'] + (' down' if down else ' up'))
    S['key_down'] = down


def shot(name):
    path = RUN / (name + '.png')
    SL.execute_console_command(S['world'], 'HighResShot 1280x720 filename="' + str(path).replace('\\', '/') + '"', S['pc'])
    R['shots'].append({'path': str(path), 'scope': 'game scene only, no Slate/UI'})


def finish(error=None):
    if S.get('done'):
        return
    S['done'] = True
    if S.get('key_down'):
        key(False)
    changed = [p for p, h in PROTECTED.items() if not Path(p).exists() or sha(Path(p)) != h]
    R.update(error=error, protected_unchanged=not changed, changed_protected_paths=changed,
             wall_seconds=time.monotonic() - S['wall_start'])
    R['ok'] = not error and not changed and R.get('native_release_completed', False)
    (RUN / 'runtime_routes.json').write_text(json.dumps(R, indent=2), encoding='utf8')
    print('STAGE3_EXTENDED_RETURN_AND_RELEASE', R['ok'], error)
    u.unregister_slate_post_tick_callback(S['handle'])
    SL.quit_editor()


def hit_data(hit):
    if not hit:
        return None
    data = hit.to_dict()
    actor = data.get('hit_actor')
    return {'actor': actor.get_actor_label() if actor else None,
            'initial_overlap': data.get('initial_overlap'), 'point': xyz(data['impact_point'])}


def sweep(start, end):
    return SL.capsule_trace_single_by_profile(S['world'], u.Vector(*start), u.Vector(*end),
        S['radius'], S['half'], S['profile'], False, [S['cat']], u.DrawDebugTrace.NONE, False)


def setup(world, cat):
    actors = {a.get_actor_label(): a for a in GS.get_all_actors_of_class(world, u.Actor)}
    obj = actors['S3_Objectives']
    device = obj.get_editor_property('Devices')[1]
    house = device.get_editor_property('Housing')
    ring = device.get_editor_property('Ring')
    check('Saved relocated Release2 housing', (house.get_actor_location() - u.Vector(900, -1660, 0)).length() < .1, xyz(house.get_actor_location()))
    check('Saved relocated Release2 ring', (ring.get_actor_location() - u.Vector(890, -1617, 27.5)).length() < .1, xyz(ring.get_actor_location()))
    check('Release2 starts locked', not device.get_editor_property('bReleased'))
    cap = cat.get_component_by_class(u.CapsuleComponent)
    move = cat.get_component_by_class(u.CharacterMovementComponent)
    pc = GS.get_player_controller(world, 0)
    check('Actual possessed player', cat.get_controller() == pc and bool(move))
    check('Player control available', not pc.is_move_input_ignored() and not pc.is_look_input_ignored())
    for cls in (u.CatrunArmor, u.CatrunCandle):
        for actor in GS.get_all_actors_of_class(world, cls):
            R['npc_fixture'].append({'actor': actor.get_actor_label(), 'action': 'transient tick/collision disabled'})
            actor.set_actor_tick_enabled(False)
            actor.set_actor_enable_collision(False)
            movement = actor.get_component_by_class(u.CharacterMovementComponent)
            if movement:
                movement.stop_movement_immediately()
                movement.set_component_tick_enabled(False)
    # Resolve custom profile only after response equivalence to registered Pawn.
    profile = str(cap.get_collision_profile_name())
    if profile in ('Custom', '', 'None', 'NoCollision'):
        template = u.get_default_object(u.Character).get_editor_property('CapsuleComponent')
        channels = {c.get_collision_object_type() for a in actors.values()
                    for c in a.get_components_by_class(u.PrimitiveComponent)}
        actual = {str(c): str(cap.get_collision_response_to_channel(c)) for c in channels}
        expected = {str(c): str(template.get_collision_response_to_channel(c)) for c in channels}
        check('Custom capsule matches registered Pawn query responses', actual == expected and cap.get_collision_object_type() == template.get_collision_object_type(), {'actual': actual, 'template': expected})
        profile = str(template.get_collision_profile_name())
    effective_key = u.CatrunInputBindings.get_effective_key(u.CatrunInputSlot.INTERACT)
    S.update(world=world, cat=cat, pc=pc, obj=obj, move=move, profile=profile,
             radius=cap.get_scaled_capsule_radius(), half=cap.get_scaled_capsule_half_height(),
             key=str(effective_key.get_editor_property('KeyName')),
             actions=cat.get_component_by_class(u.CatrunBasketInteractionComponent))
    floor = actors['S3_SoundGrid'].get_floor_z()
    S['z'] = floor + S['half'] + 2.2
    R['capsule'] = {'radius_cm': S['radius'], 'half_height_cm': S['half'], 'query_profile': profile}
    R['interaction_key'] = S['key']
    R['routes'] = POINTS
    for start, end in zip(POINTS, POINTS[1:]):
        hit = sweep((*start, S['z']), (*end, S['z']))
        check('Extended route capsule clear', not hit, {'from': start, 'to': end, 'hit': hit_data(hit)})
    start = (*POINTS[0], S['z'])
    hit = sweep(start, start)
    check('Single initial staging capsule clear', not hit, hit_data(hit))
    R['initial_stagings'].append({'before': xyz(cat.get_actor_location()), 'after': start})
    move.stop_movement_immediately()
    cat.consume_movement_input_vector()
    cat.set_actor_location(u.Vector(*start), False, True)
    S.update(phase='walk', waypoint=1, leg_start=GS.get_time_seconds(world))
    shot('h3_start')
    persist()


def tick(_dt):
    try:
        assert time.monotonic() - S['wall_start'] < 180, 'Fixture wall timeout'
        world = next((i.get_world() for i in u.ObjectIterator(u.GameInstance)
                      if not i.get_name().startswith('Default__') and i.get_world()), None)
        if not world:
            return
        cat = GS.get_player_character(world, 0)
        if not cat or GS.get_time_seconds(world) < 2:
            return
        if S['phase'] == 'boot':
            setup(world, cat)
            return
        game = GS.get_time_seconds(world)
        pos = cat.get_actor_location()
        R['samples'].append({'game_seconds': game, 'phase': S['phase'], 'position': xyz(pos),
                             'velocity': xyz(cat.get_velocity()), 'last_input': xyz(cat.get_last_movement_input_vector())})
        if S['phase'] == 'walk':
            target = POINTS[S['waypoint']]
            delta = u.Vector(target[0] - pos.x, target[1] - pos.y, 0)
            if delta.length() < 3:
                S['move'].stop_movement_immediately()
                cat.consume_movement_input_vector()
                R['completed_legs'].append({'waypoint': S['waypoint'], 'target': target, 'actual': xyz(pos), 'seconds': game - S['leg_start']})
                shot('waypoint_%02d' % S['waypoint'])
                S['waypoint'] += 1
                S['leg_start'] = game
                if S['waypoint'] == len(POINTS):
                    check('Extended H3 return and ring approach completed by input', len(R['completed_legs']) == 4)
                    S.update(phase='settle', since=game)
                persist()
                return
            assert game - S['leg_start'] < 22, 'Native walk blocked: target %s actual %s' % (target, xyz(pos))
            cat.add_movement_input(delta.normal(), min(1., delta.length() / 60.), False)
        elif S['phase'] == 'settle' and game - S['since'] > .5:
            check('Native CanRelease accepts actual walked approach', S['obj'].can_release(1, cat), xyz(pos))
            key(True)
            S.update(phase='key', since=game)
        elif S['phase'] == 'key' and game - S['since'] > .15:
            key(False)
            check('Real interaction key starts native alignment', S['obj'].get_editor_property('ActiveDevice') == 1 and S['actions'].get_editor_property('Busy'))
            S.update(phase='release', since=game)
        elif S['phase'] == 'release':
            device = S['obj'].get_editor_property('Devices')[1]
            if device.get_editor_property('bReleased') and S['obj'].get_editor_property('ActiveDevice') == -1:
                check('Native pull releases only target device', [bool(d.get_editor_property('bReleased')) for d in S['obj'].get_editor_property('Devices')] == [False, True, False])
                check('Control returned after completed pull', not S['pc'].is_move_input_ignored() and not S['actions'].get_editor_property('Busy'))
                R['native_release_completed'] = True
                shot('release2_completed')
                S.update(phase='drain', since=game)
                persist()
            else:
                assert game - S['since'] < 8, 'Native release animation/cleanup timeout'
        elif S['phase'] == 'drain' and game - S['since'] > .5:
            finish()
    except Exception:
        finish(traceback.format_exc())


S['handle'] = u.register_slate_post_tick_callback(tick)
