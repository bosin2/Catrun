"""Bounded actual Stage3 HUD/debug-text capture; disposable world, no saves.

Launcher's DisableAllScreenMessages is explicitly overridden. A uniquely named
debug sentinel proves the screen path visually, then expires before door shots.
This fixture does not press a key, solve a puzzle, or change a user binding.
"""
import hashlib
import json
import os
import time
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
assert not (RUN / 'f1_runtime.json').exists()
assert '-savetouserdir' in u.SystemLibrary.get_command_line().lower()
GS, SL = u.GameplayStatics, u.SystemLibrary


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


PROTECTED = {str(p): sha(p) for folder in ('Content', 'Config')
             for p in (ROOT / folder).rglob('*') if p.is_file()}
S = {'phase': 'boot', 'started': time.monotonic(), 'index': 0}
R = {'ok': False, 'packages_saved': 0, 'checks': [], 'shots': [], 'samples': [],
     'limits': ['Temporary player staging and frozen enemies; no full traversal.',
                'Text inventory includes children of hidden parents; screenshots decide visibility.',
                'Screen debug text is not a UMG object. Inspect actual sentinel and door pixels.',
                'Current saved build/default F only; historical user editor state not reconstructed.'],
     'commands': [], 'protected_files': len(PROTECTED)}


def persist():
    (RUN / 'f1_runtime_progress.json').write_text(json.dumps(R, ensure_ascii=False, indent=2), encoding='utf8')


def check(name, passed, detail=None):
    R['checks'].append({'name': name, 'passed': bool(passed), 'detail': detail})
    assert passed, (name, detail)


def command(text):
    SL.execute_console_command(S['world'], text, S['pc'])
    R['commands'].append(text)


def shot(name):
    path = RUN / (name + '.png')
    command('Shot showui -nosuffix filename="' + str(path).replace('\\', '/') + '"')
    R['shots'].append(str(path))


def texts():
    result = []
    for item in u.ObjectIterator(u.TextBlock):
        if item.get_world() == S['world'] and str(item.get_text()).strip():
            result.append({'kind': 'UMG', 'path': item.get_path_name(),
                           'text': str(item.get_text()), 'self_visible': item.is_visible()})
    for actor in S['actors']:
        for item in actor.get_components_by_class(u.TextRenderComponent):
            result.append({'kind': 'TextRender', 'path': item.get_path_name(),
                           'text': str(item.get_editor_property('text')), 'self_visible': item.is_visible()})
    return result


def stage(target):
    cat = S['cat']
    movement = cat.get_component_by_class(u.CharacterMovementComponent)
    movement.stop_movement_immediately()
    cat.consume_movement_input_vector()
    cat.set_actor_location(u.Vector(*target['position']), False, True)
    cat.set_actor_rotation(u.Rotator(yaw=target['yaw']), True)
    S.update(stage_at=GS.get_time_seconds(S['world']), phase='settle')
    R['current_target'] = target
    persist()


def finish(error=None):
    if S.get('done'):
        return
    S['done'] = True
    changed = [p for p, h in PROTECTED.items() if not Path(p).is_file() or sha(p) != h]
    R.update(error=error, protected_unchanged=not changed, changed_protected_paths=changed,
             wall_seconds=time.monotonic() - S['started'])
    R['ok'] = not error and not changed and all(c['passed'] for c in R['checks'])
    R['visual_f1_verdict'] = 'PENDING_OFFLINE_IMAGE_REVIEW'
    (RUN / 'f1_runtime.json').write_text(json.dumps(R, ensure_ascii=False, indent=2), encoding='utf8')
    u.unregister_slate_post_tick_callback(S['handle'])
    SL.quit_editor()


def tick(_dt):
    try:
        assert time.monotonic() - S['started'] < 150, 'F1 fixture timeout'
        w = next((i.get_world() for i in u.ObjectIterator(u.GameInstance)
                  if not i.get_name().startswith('Default__') and i.get_world()), None)
        if not w:
            return
        pc = GS.get_player_controller(w, 0)
        cat = GS.get_player_character(w, 0)
        g = GS.get_time_seconds(w)
        if not pc or not cat:
            return
        if S['phase'] == 'boot':
            if g < 5 or pc.is_move_input_ignored():
                return
            check('Actual Stage3 possessed player', w.get_name() == 'Stage3' and cat.get_controller() == pc)
            actors = list(GS.get_all_actors_of_class(w, u.Actor))
            by = {a.get_actor_label(): a for a in actors}
            S.update(world=w, pc=pc, cat=cat, actors=actors, by=by)
            key = u.CatrunInputBindings.get_effective_key(u.CatrunInputSlot.INTERACT)
            R['interaction_key'] = str(key.get_editor_property('KeyName'))
            check('Actual default interaction F', R['interaction_key'] == 'F', R['interaction_key'])
            R['tutorial_like_actors'] = [{'label': a.get_actor_label(), 'class': a.get_class().get_path_name()}
                                        for a in actors if 'tutorial' in (a.get_actor_label() + a.get_class().get_path_name()).lower()]
            R['tutorial_case'] = 'No separate tutorial-like Stage3 actor; D0 entry doorway captured from both sides.'
            for cls in (u.CatrunArmor, u.CatrunCandle):
                for actor in GS.get_all_actors_of_class(w, cls):
                    actor.set_actor_tick_enabled(False)
                    for move in actor.get_components_by_class(u.PawnMovementComponent):
                        move.stop_movement_immediately()
                        move.set_component_tick_enabled(False)
            for label in ('S3_D0', 'S3_D1_Bars', 'S3_D2_Bars', 'S3_FinalGate_Leaf_L'):
                check('Existing target ' + label, label in by)
            z = cat.get_actor_location().z
            S['targets'] = [
                {'name': 'entry_door_front', 'actor': 'S3_D0', 'position': [150, -660, z], 'yaw': 90},
                {'name': 'entry_door_back', 'actor': 'S3_D0', 'position': [150, -490, z], 'yaw': -90},
                {'name': 'seal_d1', 'actor': 'S3_D1_Bars', 'position': [100, -1710, z], 'yaw': -90},
                {'name': 'seal_d2', 'actor': 'S3_D2_Bars', 'position': [-250, -2210, z], 'yaw': -90},
                {'name': 'final_seal_gate', 'actor': 'S3_FinalGate_Leaf_L', 'position': [-250, -4410, z], 'yaw': -90}]
            command('EnableAllScreenMessages')
            # Installed KismetSystemLibrary.h PrintString signature; marker contains no F1.
            SL.print_string(w, 'CATRUN DEBUG DISPLAY ENABLED - PROBE', True, True,
                            u.LinearColor(0, 1, 0, 1), 2.0, 'CatrunProbeScreenEnabled')
            R['sentinel'] = {'text': 'CATRUN DEBUG DISPLAY ENABLED - PROBE', 'duration_game_seconds': 2.0,
                             'scope': 'Fixture-only visual proof, not production HUD'}
            S.update(phase='sentinel', stage_at=g)
            return
        if S['phase'] == 'sentinel':
            if g - S['stage_at'] < .3:
                return
            shot('debug_enabled_sentinel')
            S.update(phase='sentinel_expire', stage_at=g)
            return
        if S['phase'] == 'sentinel_expire':
            if g - S['stage_at'] < 3:
                return
            check('Sentinel screenshot written', (RUN / 'debug_enabled_sentinel.png').is_file())
            stage(S['targets'][0])
            return
        if S['phase'] == 'settle':
            if g - S['stage_at'] < 1.2:
                return
            target = S['targets'][S['index']]
            inventory = texts()
            R['samples'].append({'target': target, 'actual_position': list(cat.get_actor_location().to_tuple()),
                                 'game_seconds': g, 'text_inventory': inventory,
                                 'f1_text_hits': [t for t in inventory if 'F1' in t['text'].upper()]})
            shot(target['name'])
            S.update(phase='shot_wait', stage_at=g)
            persist()
            return
        if S['phase'] == 'shot_wait':
            if g - S['stage_at'] < .3:
                return
            target = S['targets'][S['index']]
            check('Actual viewport capture ' + target['name'], (RUN / (target['name'] + '.png')).is_file())
            S['index'] += 1
            if S['index'] < len(S['targets']):
                stage(S['targets'][S['index']])
            else:
                check('All five door stages captured', len(R['samples']) == 5)
                finish()
    except Exception:
        finish(traceback.format_exc())


S['handle'] = u.register_slate_post_tick_callback(tick)
