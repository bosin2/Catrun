"""-game d3d12 screenshots from every CineCameraActor whose label starts with CAM_ (2026-12-02 cine sets).
Env CINESET_RUN = output folder. Optional CINESET_CAMERAS = comma-separated exact camera labels.
Saves no package.
Cine_Field: each camera in night and day (+ one lightning frame). Stage3: placeholder mannequins are un-hidden at runtime
(they are hidden-in-game in the saved map), gameplay keeps running but the view is held on each camera.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import field_lighting as fl  # noqa: E402
import hall_fill_layout as hall_fill  # noqa: E402

RUN = Path(os.environ['CINESET_RUN']); SHOTS = RUN / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
GS = u.GameplayStatics
SETTLE = 50   # frames per camera before the shot (Lumen / TAA / exposure)
S = {'phase': 'boot', 'n': 0, 'start': time.monotonic(), 'rows': [], 'markers': [], 'queue': None, 'last_game': None}


def game_world():
    best = None
    for gi in u.ObjectIterator(u.GameInstance):
        if gi.get_name().startswith('Default__'):
            continue
        try:
            best = gi.get_world() or best
        except Exception:
            pass
    return best


def label(a):
    try:
        return a.get_actor_label()
    except Exception:
        return a.get_name()


def save(error=None):
    (RUN / 'film_report.json').write_text(json.dumps({'error': error, 'rows': S['rows'], 'markers': S['markers'],
        'hall_fill_actor_count': len(S.get('hall_fill_actors', [])),
        'hall_fill_visible_at_finish': S.get('hall_fill_visible', [])}, ensure_ascii=False, indent=1), encoding='utf8')


def set_hall_fill_for_shot(camera_label=None):
    """Disposable filming visibility only. No sequence or gameplay-world binding."""
    selected_tag = hall_fill.SHOT_TAGS.get(camera_label)
    visible = []
    for actor in S.get('hall_fill_actors', []):
        tags = {str(tag) for tag in actor.tags}
        show = selected_tag is not None and selected_tag in tags
        actor.set_actor_hidden_in_game(not show)
        for component in actor.get_components_by_class(u.PrimitiveComponent):
            component.set_hidden_in_game(not show, True)
        if show:
            visible.append(label(actor))
    S['hall_fill_visible'] = sorted(visible)


def cat_diagnostics():
    """Read-only runtime evidence; a missing Python accessor must not abort filming."""
    a, sk = S['cat_marker'], S['cat_component']
    result = {'name': label(a)}

    def read(name, getter):
        try:
            result[name] = getter()
        except Exception as exc:
            result[name] = {'unavailable': str(exc)}

    def component_bounds():
        origin, extent, radius = u.SystemLibrary.get_component_bounds(sk)
        return {'origin': list(origin.to_tuple()), 'extent': list(extent.to_tuple()), 'radius': radius}

    def bones():
        count = sk.get_num_bones()
        names = [str(sk.get_bone_name(i)) for i in range(count)]
        root = sk.get_bone_name(0) if count else None
        return {'count': count, 'names': names, 'root': str(root),
                'root_world_transform': sk.get_bone_transform(root, u.RelativeTransformSpace.RTS_WORLD).export_text() if root else None,
                'root_component_transform': sk.get_bone_transform(root, u.RelativeTransformSpace.RTS_COMPONENT).export_text() if root else None}

    read('actor_world_transform', lambda: a.get_actor_transform().export_text())
    read('actor_location', lambda: list(a.get_actor_location().to_tuple()))
    read('actor_hidden', lambda: a.get_editor_property('hidden'))
    read('actor_editor_only', lambda: a.get_editor_property('is_editor_only_actor'))
    read('component_is_actor_root', lambda: a.get_editor_property('root_component') == sk)
    read('component_world_transform', lambda: sk.get_world_transform().export_text())
    read('component_bounds', component_bounds)
    read('component_active', sk.is_active)
    read('component_tick_enabled', sk.is_component_tick_enabled)
    read('component_visible', sk.is_visible)
    # IsRegistered() is a non-reflected C++ accessor in UE 5.8, not a Python API.
    result['component_registered'] = {'unavailable': 'IsRegistered is not reflected in UE 5.8 Python'}
    for prop in ('hidden_in_game', 'is_editor_only', 'mobility', 'render_in_main_pass',
                 'only_owner_see', 'owner_no_see', 'bounds_scale', 'animation_mode',
                 'visibility_based_anim_tick_option'):
        read(prop, lambda prop=prop: str(sk.get_editor_property(prop)))
    read('mesh_asset', lambda: sk.get_editor_property('skeletal_mesh_asset').get_path_name())
    read('mesh_materials', lambda: [sk.get_material(i).get_path_name() if sk.get_material(i) else None
                                  for i in range(sk.get_num_materials())])
    read('bones_evaluated_pose', bones)
    read('animation_position', sk.get_position)
    read('animation_playing', sk.is_playing)
    read('animation_instance', lambda: sk.get_anim_instance().get_class().get_path_name() if sk.get_anim_instance() else None)
    read('recently_rendered', lambda: sk.was_recently_rendered(0.25))
    return result


def build_queue(w):
    S['hall_fill_actors'] = [actor for actor in GS.get_all_actors_of_class(w, u.StaticMeshActor)
                             if hall_fill.OWNER_TAG in [str(tag) for tag in actor.tags]]
    if S['hall_fill_actors']:
        S['hall_fill_cat_mpc'] = u.load_asset('/Game/Characters/BlackCat/Materials/MPC_CatOcclusion')
    set_hall_fill_for_shot()
    cams = sorted([a for a in GS.get_all_actors_of_class(w, u.CineCameraActor) if label(a).startswith('CAM_')], key=label)
    requested = {name.strip() for name in os.environ.get('CINESET_CAMERAS', '').split(',') if name.strip()}
    if requested:
        found = {label(c) for c in cams}
        assert requested.issubset(found), f'missing requested cameras: {sorted(requested - found)}'
        cams = [c for c in cams if label(c) in requested]
    q = []
    field = 'Cine_Field' in w.get_name()
    if field:
        field_cats = [a for a in GS.get_all_actors_of_class(w, u.SkeletalMeshActor) if label(a) == 'SCALE_Cat_PlayMesh']
        if len(field_cats) == 1:
            S['cat_marker'] = field_cats[0]
            S['cat_component'] = field_cats[0].get_component_by_class(u.SkeletalMeshComponent)
            S['markers'].append(cat_diagnostics())
        for mode in ('night', 'day'):
            for c in cams:
                q.append({'cam': c, 'mode': mode, 'name': f'{mode}_{label(c)}'})
        c03 = [c for c in cams if 'C03' in label(c)]
        if c03:
            q.append({'cam': c03[0], 'mode': 'night', 'lightning': True, 'name': 'night_lightning_' + label(c03[0])})
    else:
        for a in GS.get_all_actors_of_class(w, u.Actor):
            if ('CineSets20261202' in [str(tag) for tag in a.tags]
                    and label(a).startswith(('CINE_MQ_', 'CINE_Mannequin'))):
                a.set_actor_hidden_in_game(False)
                for component in a.get_components_by_class(u.PrimitiveComponent):
                    component.set_visibility(True, True)
                    component.set_hidden_in_game(False, True)
                if label(a) == 'CINE_MQ_Cat_Spot':
                    sk = a.get_component_by_class(u.SkeletalMeshComponent)
                    assert sk, 'cat marker has no skeletal component'
                    idle = u.load_asset('/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle')
                    assert idle, 'play-cat idle animation missing'
                    # Only this disposable filming world forces off-screen pose evaluation.
                    sk.set_editor_property('visibility_based_anim_tick_option',
                                           u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
                    sk.set_component_tick_enabled(True)
                    sk.play_animation(idle, True)
                    S['cat_marker'] = a
                    S['cat_component'] = sk
                    S['markers'].append({'name': label(a), 'actor_hidden': a.get_editor_property('hidden'),
                                         'component_visible': sk.is_visible(),
                                         'component_hidden_in_game': sk.get_editor_property('hidden_in_game'),
                                         'mesh_scale': list(sk.get_editor_property('relative_scale3d').to_tuple()),
                                         'idle': idle.get_path_name()})
                    S['markers'][-1]['diagnostics'] = cat_diagnostics()
        for c in cams:
            q.append({'cam': c, 'name': label(c)})
    return q


def tick(dt):
    try:
        if S['phase'] == 'shutdown':
            if time.monotonic() - S['t'] > 3:
                u.unregister_slate_post_tick_callback(S['h'])
                u.SystemLibrary.quit_game(game_world(), None, u.QuitPreference.QUIT, False)
            return
        assert time.monotonic() - S['start'] < 1800, 'timeout'
        w = game_world()
        if not w:
            return
        pc = GS.get_player_controller(w, 0)
        if not pc:
            return
        game = GS.get_time_seconds(w)
        if game == S['last_game']:
            return
        S['last_game'] = game
        if S['phase'] == 'boot':
            if game < 4:
                return
            u.SystemLibrary.execute_console_command(w, 'r.ScreenPercentage 100', pc)
            S['queue'] = build_queue(w); S['i'] = 0; S['f'] = 0; S['phase'] = 'shoot'
            print('CINESET_FILM_QUEUE', len(S['queue']), w.get_name())
            if not S['queue']:
                raise RuntimeError('no CAM_ cameras')
            return
        if S['phase'] == 'shoot':
            job = S['queue'][S['i']]
            if S['f'] == 0:
                set_hall_fill_for_shot(label(job['cam']))
                if 'mode' in job:
                    fl.set_mode(w, job['mode'])
                    bolt = [a for a in GS.get_all_actors_of_class(w, u.DirectionalLight) if label(a) == 'Night_Lightning']
                    for b in bolt:
                        b.light_component.set_intensity(25. if job.get('lightning') else 0.)
                pc.set_view_target_with_blend(job['cam'], 0.)
            S['f'] += 1
            if S['f'] == SETTLE:
                f = str(SHOTS / (job['name'] + '.png')).replace('\\', '/')
                u.SystemLibrary.execute_console_command(w, f'HighResShot 1 filename="{f}"', pc)
                cam = job['cam']
                S['rows'].append({'name': job['name'], 'file': f, 'loc': [round(x, 1) for x in cam.get_actor_location().to_tuple()],
                                  'rot': [round(x, 1) for x in (cam.get_actor_rotation().pitch, cam.get_actor_rotation().yaw)],
                                  'focal': round(cam.get_cine_camera_component().get_editor_property('current_focal_length'), 1),
                                  'view': label(pc.get_view_target()),
                                  'hall_fill_visible': list(S.get('hall_fill_visible', []))})
                if S.get('hall_fill_cat_mpc'):
                    cat_position = u.MaterialLibrary.get_vector_parameter_value(w, S['hall_fill_cat_mpc'], 'CatPosition')
                    S['rows'][-1]['hall_fill_cutaway_cat_position'] = [cat_position.r, cat_position.g, cat_position.b, cat_position.a]
                if 'cat_component' in S:
                    S['rows'][-1]['cat_recently_rendered'] = S['cat_component'].was_recently_rendered(0.25)
                    S['rows'][-1]['cat_diagnostics'] = cat_diagnostics()
            if S['f'] >= SETTLE + 8:
                S['i'] += 1; S['f'] = 0
                if S['i'] >= len(S['queue']):
                    set_hall_fill_for_shot()
                    S['phase'] = 'shutdown'; S['t'] = time.monotonic(); save(); print('CINESET_FILM_DONE', len(S['rows']))
    except Exception:
        error = traceback.format_exc()
        try:
            set_hall_fill_for_shot()
        except Exception:
            error += '\nHall-fill cleanup: ' + traceback.format_exc()
        S['phase'] = 'shutdown'; S['t'] = time.monotonic()
        save(error); print('CINESET_FILM_FAIL', error)


S['h'] = u.register_slate_post_tick_callback(tick)
