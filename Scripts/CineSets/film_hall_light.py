"""Disposable -game D3D12 H4 preview, isolated from shared film_cams.py.

CINESET_HALL_LIGHT_RUN_TAG must select one authored candidate. Uses the proven
CanRelease/TryRelease fixture from verify_chain_fx.py, then seats S3_P2 through
native puzzle ticking and approaches the final gate. Never writes release flags,
gate-open flags or gate transforms. No package/config saves. Three screenshots.
"""
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hall_light_layout as layout

RUN = Path(os.environ['CINESET_RUN'])
SHOTS = RUN / 'shots'
SHOTS.mkdir(parents=True, exist_ok=True)
SELECTED_TAG = os.environ.get('CINESET_HALL_LIGHT_RUN_TAG', '')
COMMAND_LINE = u.SystemLibrary.get_command_line()
MAP_FILE = Path(u.Paths.project_dir()).resolve() / 'Content/Maps/Stage3.umap'
MAP_SHA = hashlib.sha256(MAP_FILE.read_bytes()).hexdigest()
GS = u.GameplayStatics
S = {'success': False, 'phase': 'boot', 'errors': [], 'samples': [], 'shots': [],
     'run_tag': SELECTED_TAG, 'map_sha256_before': MAP_SHA,
     'fixture': 'Disposable game world: freeze hostile movement in place; real three releases; S3_P2 statue positioned at its native seat; normal puzzle seating and final-gate reveal; no gate flags/transforms written.'}
R = {'started': time.monotonic(), 'last_game': None, 'markers': []}
WAIT = {'game': 0., 'wall': 0., 'ticks': 0}
GEN = None
# Native reflected names remain available in -game even when an editor-only
# snake_case alias was not generated (ActorComponent.h / PrimitiveComponent.h).
RENDER_PROPERTIES = {
    'can_ever_affect_navigation': 'bCanEverAffectNavigation',
    'cast_shadow': 'CastShadow', 'cast_hidden_shadow': 'bCastHiddenShadow',
    'affect_dynamic_indirect_lighting': 'bAffectDynamicIndirectLighting',
    'affect_indirect_lighting_while_hidden': 'bAffectIndirectLightingWhileHidden',
    'affect_distance_field_lighting': 'bAffectDistanceFieldLighting',
    'visible_in_ray_tracing': 'bVisibleInRayTracing',
    'visible_in_reflection_captures': 'bVisibleInReflectionCaptures',
    'visible_in_real_time_sky_captures': 'bVisibleInRealTimeSkyCaptures',
}


def world():
    found = None
    for instance in u.ObjectIterator(u.GameInstance):
        if not instance.get_name().startswith('Default__'):
            try:
                found = instance.get_world() or found
            except Exception:
                pass
    return found


def label(actor):
    return actor.get_actor_label()


def persist():
    (RUN / 'hall_light_film_report.json').write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding='utf8')


def wait(game=0., wall=0., ticks=2):
    return game, wall, ticks


def place(cat, location, yaw):
    cat.get_component_by_class(u.CharacterMovementComponent).stop_movement_immediately()
    cat.set_actor_location(u.Vector(*location), False, True)
    cat.set_actor_rotation(u.Rotator(yaw=yaw), True)


def card_state():
    actor, component = R['card'], R['card'].static_mesh_component
    return {'label': label(actor), 'actor_hidden': actor.get_editor_property('hidden'),
            'component_hidden': component.get_editor_property('hidden_in_game'), 'visible': component.is_visible(),
            'recently_rendered': component.was_recently_rendered(.25),
            'transform': actor.get_actor_transform().export_text(),
            'normal': list(actor.get_actor_up_vector().to_tuple()),
            # -game does not retain every editor Python property alias. Use the
            # exact UPROPERTY name (Material.h:561) for the runtime reflection.
            'two_sided': component.get_material(0).get_base_material().get_editor_property('TwoSided'),
            'collision': str(component.get_collision_enabled()),
            'actor_tick': actor.is_actor_tick_enabled(), 'component_tick': component.is_component_tick_enabled(),
            'render_properties': {prop: component.get_editor_property(native) for prop, native in RENDER_PROPERTIES.items()}}


def show_card(show):
    R['card'].set_actor_hidden_in_game(not show)
    R['card'].static_mesh_component.set_hidden_in_game(not show, True)


def outside_state():
    c = R['outside']
    return {'transform': c.get_world_transform().export_text(), 'visible': c.is_visible(),
            'hidden': c.get_editor_property('hidden_in_game'),
            'mesh': c.static_mesh.get_path_name(),
            'materials': [c.get_material(i).get_path_name() if c.get_material(i) else None for i in range(c.get_num_materials())]}


def gate_state():
    obj = R['objectives']
    puzzle = obj.get_editor_property('puzzle')
    leaves = []
    offsets = []
    for index, actor in enumerate(R['leaves']):
        loc = actor.get_actor_location()
        original = R['leaf_start'][index]
        offsets.append((original.x - loc.x) if index == 0 else (loc.x - original.x))
        leaves.append({'label': label(actor), 'transform': actor.get_actor_transform().export_text(),
                       'off_axis_delta': [loc.y - original.y, loc.z - original.z]})
    return {'game_time': GS.get_time_seconds(world()), 'active_device': obj.get_editor_property('active_device'),
            'released': [bool(d.get_editor_property('released')) for d in obj.get_editor_property('devices')],
            'all_released': bool(obj.all_released()), 'final_gate_open': obj.get_editor_property('final_gate_open'),
            'final_reveal_pending': obj.get_editor_property('final_reveal_pending'),
            'final_reveal_phase': str(obj.get_editor_property('final_reveal').get_editor_property('phase')),
            'leaf_outward_cm': offsets, 'leaves': leaves, 'view_target': label(R['pc'].get_view_target()),
            'cat_transform': R['cat'].get_actor_transform().export_text(),
            'puzzle_reveal_phase': str(puzzle.get_editor_property('reveal').get_editor_property('phase')),
            'locked_puzzle_seated': puzzle.is_puzzle_seated(obj.get_editor_property('locked_puzzle_id')),
            'puzzle_links': [{'id': str(link.get_editor_property('puzzle_id')),
                              'pressed': link.get_editor_property('pressed'),
                              'completed': link.get_editor_property('completed'),
                              'external_gate_unlocked': link.get_editor_property('external_gate_unlocked'),
                              'gate_offset': link.get_editor_property('gate_offset'),
                              'required_gate_travel': link.get_editor_property('required_gate_travel')}
                             for link in puzzle.get_editor_property('links')]}


def sample(stage):
    item = {'stage': stage, 'gate': gate_state(), 'card': card_state()}
    S['samples'].append(item)
    persist()
    return item


def phase_inactive(reveal):
    return reveal.get_editor_property('phase') == u.CatrunPuzzleRevealPhase.INACTIVE


def evaluate_reveal_history(history, baseline_session, expected_id, previous_view, current_phase, current_view):
    """Reject fallback/cancelled sessions even when the final view looks restored."""
    observed = [row for row in history if row['session_id'] > baseline_session]
    sessions = {row['session_id'] for row in observed}
    phases = [row['phase'] for row in observed]
    expected_phases = ['ToGate', 'Opening', 'Returning', 'Inactive']
    single_session = bool(observed) and sessions == {baseline_session + 1}
    expected_puzzle = bool(observed) and all(row['puzzle_id'] == expected_id for row in observed)
    phase_execution = single_session and expected_puzzle and phases == expected_phases
    acquired = any(row['phase'] != 'Inactive' and row['view_is_reveal_camera']
                   and row['view_target_path'] != previous_view for row in observed)
    return {'new_session_observed': bool(observed), 'single_expected_session': single_session,
            'expected_puzzle_id': expected_puzzle, 'ordered_phases': phases == expected_phases,
            'phase_execution': phase_execution, 'view_acquired': acquired,
            'view_restored': acquired and current_phase == 'Inactive' and current_view == previous_view}


def observe_reveals():
    """Sample on every advancing game frame, including generator wait frames."""
    names = {u.CatrunPuzzleRevealPhase.INACTIVE: 'Inactive', u.CatrunPuzzleRevealPhase.TO_GATE: 'ToGate',
             u.CatrunPuzzleRevealPhase.OPENING: 'Opening', u.CatrunPuzzleRevealPhase.RETURNING: 'Returning'}
    changed = False
    for key, watcher in R.get('reveal_watchers', {}).items():
        if watcher.get('verified'):
            continue  # Later cinematic camera switches must not rewrite the completed proof.
        reveal = watcher['component']
        evidence = S['reveals'][key]
        view = R['pc'].get_view_target()
        camera = reveal.get_reveal_camera()
        row = {'game_time': GS.get_time_seconds(world()),
               'session_id': int(reveal.get_editor_property('session_id')),
               'puzzle_id': str(reveal.get_editor_property('puzzle_id')),
               'phase': names[reveal.get_editor_property('phase')],
               'view_target_path': view.get_path_name() if view else None,
               'view_is_reveal_camera': camera is not None and view == camera}
        signature = (row['session_id'], row['puzzle_id'], row['phase'])
        if signature != watcher.get('last_signature'):
            evidence['history'].append(row)
            watcher['last_signature'] = signature
            changed = True
        evidence['checks'] = evaluate_reveal_history(evidence['history'], evidence['baseline_session'],
            evidence['expected_puzzle_id'], evidence['previous_view_path'], row['phase'], row['view_target_path'])
        evidence['status'] = 'observed_complete' if evidence['checks']['phase_execution'] and evidence['checks']['view_restored'] else 'not_verified'
        S.setdefault('checks', {})[key + '_phase_execution'] = evidence['checks']['phase_execution']
        S['checks'][key + '_view_restored'] = evidence['checks']['view_restored']
    if changed:
        persist()


def arm_reveal_check(key, reveal, expected_id):
    assert reveal, f'{key}: reveal component missing'
    view = R['pc'].get_view_target()
    evidence = {'component': reveal.get_path_name(), 'enabled': bool(reveal.get_editor_property('enabled')),
                'expected_puzzle_id': str(expected_id), 'baseline_session': int(reveal.get_editor_property('session_id')),
                'previous_view_path': view.get_path_name() if view else None, 'history': [], 'status': 'not_verified'}
    S.setdefault('reveals', {})[key] = evidence
    R.setdefault('reveal_watchers', {})[key] = {'component': reveal}
    observe_reveals()
    assert evidence['enabled'], f'{key}: normal reveal is disabled; phase execution unverified'
    assert phase_inactive(reveal), f'{key}: reveal already active before fixture; cannot isolate its session'
    assert view, f'{key}: previous view unavailable'


def require_reveal_execution(key):
    observe_reveals()
    evidence = S['reveals'][key]
    assert evidence['checks']['phase_execution'], f'{key}: expected one new session with ToGate -> Opening -> Returning -> Inactive; see phase history'
    assert evidence['checks']['view_restored'], f'{key}: actual reveal-camera acquisition and prior-view return were not both observed'
    evidence['status'] = 'verified'
    evidence['verified_game_time'] = GS.get_time_seconds(world())
    R['reveal_watchers'][key]['verified'] = True
    persist()


def prepare(w):
    assert SELECTED_TAG.startswith('CineHallLightRun_'), 'select the exact run_tag from hall_light_report.json'
    assert '-d3d12' in COMMAND_LINE.lower() and '-savetouserdir' in COMMAND_LINE.lower() and '-userdir=' in COMMAND_LINE.lower(), 'isolated D3D12 game process required'
    assert w.get_name() == 'Stage3', w.get_name()
    actors = list(GS.get_all_actors_of_class(w, u.Actor))
    candidates = [a for a in actors if layout.OWNER_TAG in [str(tag) for tag in a.tags]]
    selected = [a for a in candidates if SELECTED_TAG in [str(tag) for tag in a.tags]]
    assert len(selected) == 1, f'expected one exact candidate, got {len(selected)}'
    R['card'] = selected[0]
    assert isinstance(R['card'], u.StaticMeshActor)
    for actor in candidates:
        assert actor.get_editor_property('hidden') and actor.static_mesh_component.get_editor_property('hidden_in_game'), 'candidate not hidden in normal game'
    R['other_candidates'] = {a.get_path_name(): a for a in candidates if a != R['card']}
    objectives = GS.get_all_actors_of_class(w, u.CatrunStage3Objectives)
    assert len(objectives) == 1
    R['objectives'] = objectives[0]
    R['cat'] = GS.get_player_character(w, 0)
    R['pc'] = GS.get_player_controller(w, 0)
    R['cat_original'] = (list(R['cat'].get_actor_location().to_tuple()), R['cat'].get_actor_rotation().yaw)
    R['leaves'] = [R['objectives'].get_editor_property(name) for name in ('final_leaf_left', 'final_leaf_right')]
    assert all(R['leaves'])
    R['leaf_start'] = [a.get_actor_location() for a in R['leaves']]
    presenters = [a for a in actors if label(a) == layout.PRESENTER_LABEL]
    assert len(presenters) == 1
    ground = [c for c in presenters[0].get_components_by_class(u.StaticMeshComponent) if c.get_name() == layout.OUTSIDE_COMPONENT]
    assert len(ground) == 1
    R['outside'] = ground[0]
    S['outside_ground_before'] = outside_state()
    S['normal_hidden'] = card_state()
    assert S['normal_hidden']['actor_hidden'] and S['normal_hidden']['component_hidden']
    assert not S['normal_hidden']['actor_tick'] and not S['normal_hidden']['component_tick']
    assert not any(S['normal_hidden']['render_properties'].values())
    assert S['normal_hidden']['two_sided'] and abs(S['normal_hidden']['normal'][1]) > .999
    assert R['card'].static_mesh_component.get_collision_enabled() == u.CollisionEnabled.NO_COLLISION
    R['hostiles'] = list(GS.get_all_actors_of_class(w, u.CatrunArmor)) + list(GS.get_all_actors_of_class(w, u.CatrunCandle))
    for actor in R['hostiles']:
        actor.set_actor_tick_enabled(False)
        for movement in actor.get_components_by_class(u.PawnMovementComponent):
            movement.stop_movement_immediately()
            movement.set_component_tick_enabled(False)
    S['hostile_transforms_before'] = {label(a): a.get_actor_transform().export_text() for a in R['hostiles']}
    R['cameras'] = []
    for name in layout.PREVIEW_SHOTS:
        found = [a for a in actors if isinstance(a, u.CineCameraActor) and label(a) == name]
        assert len(found) == 1, f'camera missing/duplicate: {name}'
        R['cameras'].append(found[0])
    # H1's closed-gate backing must remain hidden for all H4 shots.
    for actor in actors:
        if 'CineHallFill20261202' in [str(tag) for tag in actor.tags]:
            assert actor.get_editor_property('hidden'), 'hall fill unexpectedly visible'
    sample('normal_game_hidden')


def show_markers():
    for actor in GS.get_all_actors_of_class(world(), u.Actor):
        if 'CineSets20261202' not in [str(tag) for tag in actor.tags] or not label(actor).startswith('CINE_MQ_'):
            continue
        components = actor.get_components_by_class(u.PrimitiveComponent)
        R['markers'].append((actor, actor.get_editor_property('hidden'),
                             [(c, c.get_editor_property('hidden_in_game'), c.is_visible()) for c in components]))
        actor.set_actor_hidden_in_game(False)
        for component in components:
            component.set_hidden_in_game(False, True)
            component.set_visibility(True, True)
        if label(actor) == 'CINE_MQ_Cat_Spot':
            sk = actor.get_component_by_class(u.SkeletalMeshComponent)
            idle = u.load_asset('/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle')
            assert sk and idle
            sk.set_editor_property('visibility_based_anim_tick_option', u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            sk.set_component_tick_enabled(True)
            sk.play_animation(idle, True)


def exercise():
    w, cat, obj = world(), R['cat'], R['objectives']
    devices = obj.get_editor_property('devices')
    assert len(devices) == 3 and not any(d.get_editor_property('released') for d in devices), 'fresh puzzle state required'
    assert not obj.get_editor_property('final_gate_open'), 'gate already open before fixture'
    for index, device in enumerate(devices):
        housing, ring = device.get_editor_property('housing'), device.get_editor_property('ring')
        ring_location, right = ring.get_actor_location(), housing.get_actor_right_vector()
        started = False
        for distance in (60, 50, 70, 45, 80, 40, 88):
            place(cat, (ring_location.x + right.x * distance, ring_location.y + right.y * distance, 26.2), housing.get_actor_rotation().yaw - 90)
            yield wait(game=.6, wall=.3, ticks=10)
            if obj.can_release(index, cat) and obj.try_release(index, cat):
                started = True
                break
        assert started, f'CanRelease/TryRelease failed: device {index}'
        sample(f'release_{index}_started')
        start = GS.get_time_seconds(w)
        while GS.get_time_seconds(w) - start < 12:
            yield wait(game=.1)
            if obj.get_editor_property('devices')[index].get_editor_property('released') and obj.get_editor_property('active_device') == -1:
                break
        assert obj.get_editor_property('devices')[index].get_editor_property('released') and obj.get_editor_property('active_device') == -1, f'release incomplete: {index}'
        sample(f'release_{index}_completed')
    assert obj.all_released()
    place(cat, *R['cat_original'])
    puzzle = obj.get_editor_property('puzzle')
    locked_id = obj.get_editor_property('locked_puzzle_id')
    links = [link for link in puzzle.get_editor_property('links') if link.get_editor_property('puzzle_id') == locked_id]
    assert len(links) == 1
    link = links[0]
    statue, plate = link.get_editor_property('statue'), link.get_editor_property('plate')
    statue_location = statue.get_actor_location()
    # Native InitializePuzzle uses GetComponentsBoundingBox(true), which includes
    # non-colliding components: Python's inverse bOnlyColliding argument is False.
    statue_origin, _ = statue.get_actor_bounds(False, False)
    plate_origin, _ = plate.get_actor_bounds(False, False)
    offset = statue_origin - statue_location
    seat = u.Vector(plate_origin.x - offset.x, plate_origin.y - offset.y, statue_location.z)
    S['seat_fixture'] = {'puzzle_id': str(locked_id), 'statue': label(statue),
                         'before': statue.get_actor_transform().export_text(), 'native_seat_target': list(seat.to_tuple())}
    arm_reveal_check('statue_reveal', puzzle.get_editor_property('reveal'), locked_id)
    statue.set_actor_location(seat, False, True)
    start = GS.get_time_seconds(w)
    while GS.get_time_seconds(w) - start < 30:
        yield wait(game=.1)
        current = next(l for l in puzzle.get_editor_property('links') if l.get_editor_property('puzzle_id') == locked_id)
        if puzzle.is_puzzle_seated(locked_id) and current.get_editor_property('completed') and phase_inactive(puzzle.get_editor_property('reveal')):
            break
    assert puzzle.is_puzzle_seated(locked_id) and current.get_editor_property('completed') and phase_inactive(puzzle.get_editor_property('reveal')), 'native statue seating/gate reveal did not complete'
    require_reveal_execution('statue_reveal')
    S['seat_fixture']['after'] = statue.get_actor_transform().export_text()
    sample('native_statue_seated_and_reveal_returned')
    previous_view = R['pc'].get_view_target()
    center = (R['leaf_start'][0] + R['leaf_start'][1]) * .5
    arm_reveal_check('final_gate_reveal', obj.get_editor_property('final_reveal'), 'S3_FinalGate')
    place(cat, (center.x, center.y + 300., 26.2), -90.)
    start = GS.get_time_seconds(w)
    last_phase = None
    while GS.get_time_seconds(w) - start < 30:
        yield wait(game=.1)
        state = gate_state()
        key = (state['final_gate_open'], state['final_reveal_pending'], state['final_reveal_phase'])
        if key != last_phase:
            sample('native_final_gate_transition')
            last_phase = key
        if (state['final_gate_open'] and all(abs(value - 310.) < .1 for value in state['leaf_outward_cm'])
                and phase_inactive(obj.get_editor_property('final_reveal')) and R['pc'].get_view_target() == previous_view):
            break
    state = gate_state()
    assert state['final_gate_open'] and all(abs(value - 310.) < .1 for value in state['leaf_outward_cm']), 'native final gate did not reach 310 cm stops'
    assert all(abs(value) < .1 for leaf in state['leaves'] for value in leaf['off_axis_delta']), 'gate moved off its native X axis'
    assert phase_inactive(obj.get_editor_property('final_reveal')) and R['pc'].get_view_target() == previous_view, 'final reveal has not returned ownership'
    require_reveal_execution('final_gate_reveal')
    sample('native_final_gate_complete')
    # Move only the disposable player back out of frame; the authored cat marker
    # keeps its provisional staging location and provides the one visible cat.
    place(cat, *R['cat_original'])
    show_markers()
    show_card(True)
    # First use of a newly authored material can otherwise capture the engine's
    # checker fallback. This reflected automation API flushes async loading,
    # shader compilation and texture streaming (AutomationBlueprintFunctionLibrary.cpp:702).
    u.AutomationLibrary.finish_loading_before_screenshot()
    S['assets_finished_before_capture'] = True
    yield wait(game=.3, wall=.3, ticks=8)
    for camera in R['cameras']:
        R['pc'].set_view_target_with_blend(camera, 0.)
        yield wait(game=1.7, wall=.6, ticks=50)
        path = SHOTS / (label(camera) + '.png')
        u.SystemLibrary.execute_console_command(w, 'HighResShot 1 filename="' + str(path).replace('\\', '/') + '"', R['pc'])
        S['shots'].append({'camera': label(camera), 'file': str(path), 'view_target': label(R['pc'].get_view_target()),
                           'gate': gate_state(), 'card': card_state()})
        persist()
        assert S['shots'][-1]['view_target'] == label(camera), 'another camera still owns the view'
        assert not S['shots'][-1]['card']['actor_hidden'] and not S['shots'][-1]['card']['component_hidden'], 'selected card is still hidden'
        assert S['shots'][-1]['card']['recently_rendered'], 'selected card did not render in this camera'
        yield wait(wall=.5, ticks=8)
        assert path.is_file(), f'screenshot missing: {path}'
        raw = path.read_bytes()
        assert raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82'), f'incomplete screenshot: {path}'
        S['shots'][-1]['png_sha256'] = hashlib.sha256(raw).hexdigest()
    show_card(False)
    yield wait(game=.3, ticks=8)
    S['after_hidden'] = card_state()
    assert S['after_hidden']['actor_hidden'] and S['after_hidden']['component_hidden']
    assert all(actor.get_editor_property('hidden') and actor.static_mesh_component.get_editor_property('hidden_in_game') for actor in R['other_candidates'].values())
    S['outside_ground_after'] = outside_state()
    assert S['outside_ground_after'] == S['outside_ground_before'], 'OutsideGround changed'
    S['hostile_transforms_after'] = {label(a): a.get_actor_transform().export_text() for a in R['hostiles']}
    assert S['hostile_transforms_after'] == S['hostile_transforms_before'], 'hostile actor moved during the disposable fixture'
    S['map_sha256_after'] = hashlib.sha256(MAP_FILE.read_bytes()).hexdigest()
    assert S['map_sha256_after'] == MAP_SHA, 'saved Stage3 changed during preview'
    assert len(S['shots']) == len(layout.PREVIEW_SHOTS), 'not all requested shots completed'
    S['limitations'] = ['Card position/size/intensity are candidates, not art approval.',
                         'Existing tone mapping, bloom and exposure may respond to the visible emissive card; no settings changed.',
                         'Non-screen-space GI/reflection contributions disabled; visible SceneColor can still participate in screen-space effects.',
                         'No ending sequence, whiteout timing, H5 placement, manual traversal or input test.']


def finish(error=None):
    if error:
        S['errors'].append(error)
    try:
        observe_reveals()
        if 'card' in R:
            show_card(False)
            S['after_hidden'] = card_state()
        for actor, hidden, components in R['markers']:
            actor.set_actor_hidden_in_game(hidden)
            for component, component_hidden, visible in components:
                component.set_hidden_in_game(component_hidden, True)
                component.set_visibility(visible, True)
        if 'objectives' in R:
            S['last_gate_state'] = gate_state()
    except Exception:
        S['errors'].append('cleanup/state capture: ' + traceback.format_exc())
    S['success'] = not S['errors']
    S['phase'] = 'shutdown'
    R['shutdown_at'] = time.monotonic()
    persist()
    print('CINESET_HALL_LIGHT_FILM', S['success'], len(S['shots']))


def tick(_dt):
    global GEN
    try:
        if S['phase'] == 'shutdown':
            if time.monotonic() - R['shutdown_at'] > 3:
                u.unregister_slate_post_tick_callback(R['handle'])
                u.SystemLibrary.quit_game(world(), None, u.QuitPreference.QUIT, False)
            return
        assert time.monotonic() - R['started'] < 300, 'H4 preview timed out'
        w = world()
        if not w or not GS.get_player_character(w, 0):
            return
        pc = GS.get_player_controller(w, 0)
        if not pc or not pc.get_view_target():
            return
        game = GS.get_time_seconds(w)
        if game == R['last_game']:
            return
        R['last_game'] = game
        observe_reveals()
        if S['phase'] == 'boot':
            prepare(w)
            S['phase'] = 'warmup'
            R['ready_at'] = time.monotonic()
            return
        if S['phase'] == 'warmup':
            if game < 3 or time.monotonic() - R['ready_at'] < 3:
                return
            GEN = exercise()
            S['phase'] = 'run'
        if S['phase'] == 'run':
            WAIT['ticks'] = max(0, WAIT['ticks'] - 1)
            if WAIT['ticks'] or game < WAIT['game'] or time.monotonic() < WAIT['wall']:
                return
            try:
                game_wait, wall_wait, ticks = next(GEN)
                WAIT.update(game=game + game_wait, wall=time.monotonic() + wall_wait, ticks=ticks)
            except StopIteration:
                finish()
    except Exception:
        finish(traceback.format_exc())


R['handle'] = u.register_slate_post_tick_callback(tick)
