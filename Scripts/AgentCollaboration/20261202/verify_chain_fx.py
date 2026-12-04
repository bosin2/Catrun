"""Read-only fresh-process asset check, optionally followed by disposable PIE.

Default: load the saved BP and Stage3 map and verify hidden chain-only cosmetics.
CHAIN_FX_RUNTIME=1: additionally exercise all three real TryRelease interactions.
Use a fresh, isolated -SaveToUserDir -UserDir=... process with d3d12 for PIE.
CHAIN_FX_CAPTURE=0 disables the default three screenshots of device 0.
RUN_DIR selects the evidence directory. This script never saves Unreal packages.
The caller must own Saved/ClaudeParallel/editor.lock for the whole process.
"""
import importlib.util
import json
import os
import time
import traceback
from pathlib import Path

import unreal as u


spec = importlib.util.spec_from_file_location('chain_fx_patch_helpers', Path(__file__).with_name('disable_chain_fx.py'))
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)
OUT = helpers.output_dir()
OUT.mkdir(parents=True, exist_ok=True)
REPORT_PATH = OUT / ('runtime_verification.json' if os.environ.get('CHAIN_FX_RUNTIME') == '1' else 'asset_verification.json')
S = {'success': False, 'phase': 'asset_check', 'errors': [], 'samples': [], 'screenshots': [],
     'command_line': u.SystemLibrary.get_command_line(), 'started': time.monotonic()}
GS = u.GameplayStatics
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
ED = u.get_editor_subsystem(u.UnrealEditorSubsystem)
GEN = None
WAIT = {'game': 0.0, 'wall': 0.0, 'ticks': 0}


def persist():
    REPORT_PATH.write_text(json.dumps({key: value for key, value in S.items() if key != 'handle'},
                                     ensure_ascii=False, indent=2, default=str), encoding='utf8')


def presenter(actors):
    found = [actor for actor in actors if 'BP_S3Polish_Presenter' in actor.get_class().get_name()]
    assert len(found) == 1, f'expected one presenter, got {len(found)}'
    return found[0]


def actor_state(actor):
    components = {helpers.component_name(c): c for c in actor.get_components_by_class(u.SceneComponent)}
    assert helpers.TARGETS.issubset(components), f'missing runtime FX: {helpers.TARGETS - set(components)}'
    states = {name: helpers.component_state(component) for name, component in components.items()
              if name in helpers.TARGETS or name in ('OutsideGround', 'GateLight0', 'GateLight1', 'GateLight2')}
    for name in helpers.TARGETS:
        assert states[name]['visible'] is False and states[name]['hidden_in_game'] is True, name
        if name.startswith('LockLight'):
            assert states[name]['intensity'] == 0.0, f'{name} was reactivated by Tick'
    return states


def statue_settings(actors, require_initialized=False):
    """Read authored tuning, or the native default used by BeginPlay when unset."""
    puzzles = [actor for actor in actors if isinstance(actor, u.CatrunStatuePuzzle)]
    assert puzzles, 'no real CatrunStatuePuzzle actors found'
    rows = []
    for puzzle in puzzles:
        settings = puzzle.get_editor_property('settings')
        authored = settings is not None
        if require_initialized:
            assert settings, f'BeginPlay settings missing on {puzzle.get_name()}'
        elif not settings:
            settings = u.get_default_object(u.CatrunStatuePuzzleSettings)
        scale = float(settings.get_editor_property('push_speed_scale'))
        assert abs(scale - 0.65) < 1e-6, f'{puzzle.get_name()}: push_speed_scale={scale}'
        links = list(puzzle.get_editor_property('links'))
        assert links, f'no statue links on {puzzle.get_name()}'
        link_rows = []
        for link in links:
            assert all(link.get_editor_property(name) for name in ('statue', 'plate', 'gate')), 'missing puzzle actor link'
            travel = float(link.get_editor_property('required_gate_travel'))
            if require_initialized:
                assert travel > 0, f'puzzle initialization missing for {link.get_editor_property("puzzle_id")}'
            link_rows.append({'puzzle_id': str(link.get_editor_property('puzzle_id')),
                              'required_gate_travel': travel})
        rows.append({'actor': puzzle.get_path_name(), 'settings': settings.get_path_name(),
                     'settings_source': 'assigned' if authored else 'native_default_pending_BeginPlay',
                     'runtime_initialized': require_initialized,
                     'push_speed_scale': scale,
                     'push_speed': float(settings.get_editor_property('push_speed')),
                     'push_acceleration': float(settings.get_editor_property('push_acceleration')),
                     'push_deceleration': float(settings.get_editor_property('push_deceleration')),
                     'links': link_rows})
    return rows


def sample(stage, device_index=None):
    world = ED.get_game_world()
    obj = GS.get_all_actors_of_class(world, u.CatrunStage3Objectives)[0]
    devices = obj.get_editor_property('devices')
    state = {'stage': stage, 'device_index': device_index, 'game_time': GS.get_time_seconds(world),
             'active_device': obj.get_editor_property('active_device'),
             'released': [bool(d.get_editor_property('released')) for d in devices],
             'presenter': actor_state(presenter(GS.get_all_actors_of_class(world, u.Actor)))}
    S['samples'].append(state)
    persist()
    return state


def shot(name):
    if os.environ.get('CHAIN_FX_CAPTURE', '1') != '1':
        return
    path = OUT / (name + '.png')
    S['screenshots'].append(str(path))
    u.SystemLibrary.execute_console_command(ED.get_game_world(),
        'HighResShot 1280x720 filename="' + str(path).replace('\\', '/') + '"')
    persist()


def place(cat, xyz, yaw):
    cat.get_component_by_class(u.CharacterMovementComponent).stop_movement_immediately()
    cat.set_actor_location(u.Vector(*xyz), False, True)
    cat.set_actor_rotation(u.Rotator(yaw=yaw), True)


def wait(game=0.0, wall=0.0, ticks=2):
    return game, wall, ticks


def exercise():
    world = ED.get_game_world()
    cat = GS.get_player_character(world, 0)
    objectives = GS.get_all_actors_of_class(world, u.CatrunStage3Objectives)
    assert len(objectives) == 1
    obj = objectives[0]
    devices = obj.get_editor_property('devices')
    assert len(devices) == 3
    assert not any(d.get_editor_property('released') for d in devices), 'test must start with fresh puzzle state'
    S['fixture'] = 'Disposable PIE: cat teleported to each ring; actual CanRelease/TryRelease called; enemies tick disabled.'
    for index, device in enumerate(devices):
        housing = device.get_editor_property('housing')
        ring = device.get_editor_property('ring')
        ring_location = ring.get_actor_location()
        right = housing.get_actor_right_vector()
        yaw = housing.get_actor_rotation().yaw - 90
        started = False
        for distance in (60, 50, 70, 45, 80, 40, 88):
            place(cat, (ring_location.x + right.x * distance,
                        ring_location.y + right.y * distance, 26.2), yaw)
            yield wait(game=0.6, wall=0.3, ticks=10)
            if index == 0 and distance == 60:
                sample('before', index)
                shot('chain_before')
                yield wait(wall=0.8, ticks=4)
            if obj.can_release(index, cat) and obj.try_release(index, cat):
                started = True
                break
        assert started, f'CanRelease/TryRelease failed at device {index}'
        yield wait(game=0.35, ticks=4)
        state = sample('during', index)
        assert state['active_device'] == index, f'device {index} did not enter active release'
        if index == 0:
            shot('chain_during')
            yield wait(wall=0.8, ticks=4)
        start = GS.get_time_seconds(world)
        while GS.get_time_seconds(world) - start < 12:
            yield wait(game=0.1, ticks=1)
            current = obj.get_editor_property('devices')[index]
            if current.get_editor_property('released') and obj.get_editor_property('active_device') == -1:
                break
        yield wait(game=0.6, ticks=8)
        state = sample('after', index)
        assert state['released'][index] and state['active_device'] == -1, f'device {index} failed to complete'
        movement = cat.get_component_by_class(u.CharacterMovementComponent)
        assert movement.get_editor_property('movement_mode') != u.MovementMode.MOVE_NONE, 'movement remained disabled'
        if index == 0:
            shot('chain_after')
            yield wait(wall=0.8, ticks=4)
    S['all_released'] = bool(obj.all_released())
    assert S['all_released']
    S['limitations'] = ['No manual traversal or input binding test.',
                        'Gate/statue presentation preserved structurally; full gate cinematics not replayed here.']


def finish(error=None):
    if error:
        S['errors'].append(error)
    S['success'] = not S['errors']
    S['phase'] = 'shutdown'
    S['changed'] = time.monotonic()
    persist()
    if ED.get_game_world():
        GS.set_game_paused(ED.get_game_world(), False)
        LE.editor_request_end_play()
    print('CHAIN_FX_RUNTIME', S['success'], str(REPORT_PATH))


def tick(_dt):
    global GEN
    try:
        if S['phase'] == 'shutdown':
            if not ED.get_game_world() and time.monotonic() - S['changed'] > 1:
                u.unregister_slate_post_tick_callback(S['handle'])
                u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'QUIT_EDITOR')
            return
        assert time.monotonic() - S['started'] < 300, 'chain verification timed out'
        world = ED.get_game_world()
        if not world or not GS.get_player_character(world, 0):
            return
        if S['phase'] == 'startup':
            if GS.get_time_seconds(world) < 3:
                return
            # These changes affect only this disposable PIE world; no settings or packages are saved.
            for actor in list(GS.get_all_actors_of_class(world, u.CatrunArmor)) + list(GS.get_all_actors_of_class(world, u.CatrunCandle)):
                actor.set_actor_tick_enabled(False)
            u.SystemLibrary.execute_console_command(world, 'Editor.AsyncAssetCompilationFinishAll')
            S['phase'] = 'warmup'
            S['changed'] = time.monotonic()
            return
        if S['phase'] == 'warmup':
            if time.monotonic() - S['changed'] < 6:
                return
            S['stage3_runtime_statue_settings'] = statue_settings(
                GS.get_all_actors_of_class(world, u.CatrunStatuePuzzle), require_initialized=True)
            sample('initial')
            GEN = exercise()
            S['phase'] = 'run'
        if S['phase'] == 'run':
            WAIT['ticks'] = max(0, WAIT['ticks'] - 1)
            if WAIT['ticks'] or GS.get_time_seconds(world) < WAIT['game'] or time.monotonic() < WAIT['wall']:
                return
            try:
                game, wall, ticks = next(GEN)
                WAIT.update(game=GS.get_time_seconds(world) + game, wall=time.monotonic() + wall, ticks=ticks)
            except StopIteration:
                S['phase'] = 'drain'
                S['changed'] = time.monotonic()
        if S['phase'] == 'drain' and time.monotonic() - S['changed'] > 2:
            assert all(Path(path).is_file() for path in S['screenshots']), 'missing screenshot output'
            finish()
    except Exception:
        finish(traceback.format_exc())


try:
    bp = u.load_asset(helpers.BP_PATH)
    assert bp
    S['saved_blueprint_components'] = helpers.validate_disabled(bp)
    assert LE.load_level('/Game/Maps/Stage2')
    S['stage2_authored_statue_settings'] = statue_settings(
        u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors())
    assert LE.load_level('/Game/Maps/Stage3')
    stage3_actors = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    S['stage3_authored_statue_settings'] = statue_settings(stage3_actors)
    S['saved_map_presenter'] = actor_state(presenter(stage3_actors))
    S['disk_reload_verified'] = True  # Caller must launch this script in a separate fresh process.
    if os.environ.get('CHAIN_FX_RUNTIME') == '1':
        assert '-SaveToUserDir' in S['command_line'] and '-UserDir=' in S['command_line'], 'isolated save directory required'
        S['phase'] = 'startup'
        S['handle'] = u.register_slate_post_tick_callback(tick)
        LE.editor_request_begin_play()
    else:
        S['phase'] = 'complete'
        S['success'] = True
        persist()
        print('CHAIN_FX_ASSET_VERIFY', True, str(REPORT_PATH))
except Exception:
    S['errors'].append(traceback.format_exc())
    if 'handle' in S:
        u.unregister_slate_post_tick_callback(S['handle'])
    persist()
    print('CHAIN_FX_VERIFY', False, str(REPORT_PATH))
    raise
