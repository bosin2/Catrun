"""Real -game/Slate/decoder diagnostic over saved MainMenu; no package saves or production media claims.
Uses the runner's isolated UserDir. Exercises natural end, seen skip/replay, cancellation and failed decode.
"""
import hashlib
import json
import os
from pathlib import Path
import time
import traceback
import unreal as u

PROJECT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
POINTER = json.loads((PROJECT / 'Saved/AgentCollaboration/20261202/cccc/opening_fixture_pointer.json').read_text())
ASSETS = json.loads(Path(POINTER['author_report']).read_text())
assert ASSETS['ok'] and ASSETS['kind'] == 'diagnostic_only_not_production_art'
STATE = {'phase': 'boot', 'started': time.monotonic(), 'samples': [], 'checks': {}, 'shots': [], 'refs': [],
         'fade_ticks': [], 'simulation_seconds': 0.0}
REPORT = {'kind': 'real_decoder_and_menu_diagnostic_not_final_cinematic', 'assets': ASSETS['destination']}


def protected():
    paths = list((PROJECT / 'Content').rglob('*.umap')) + list((PROJECT / 'Config').glob('*.ini'))
    paths += list((PROJECT / 'Saved/SaveGames').rglob('*'))
    paths += [PROJECT / 'Content/UI/WBP_MainMenu.uasset', PROJECT / 'Content/Cinematics/LS_Tutorial.uasset']
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}


BEFORE = protected()


def world():
    for instance in u.ObjectIterator(u.GameInstance):
        if not instance.get_name().startswith('Default__'):
            candidate = instance.get_world()
            if candidate and candidate.get_name().endswith('MainMenu'):
                return candidate


def check(name, value):
    STATE['checks'][name] = bool(value)
    if not value:
        raise AssertionError(name)


def start(replay):
    result = STATE['widget'].start_opening(STATE['menu'], replay)
    accepted = result[0] if isinstance(result, tuple) else result
    STATE.setdefault('start_results', []).append(str(result))
    return accepted


def menu_restored():
    menu = STATE['menu']
    return menu.get_is_enabled() and abs(menu.get_render_opacity() - STATE['opacity']) < .001


def finish(error=None):
    if STATE.get('finished'):
        return
    STATE['finished'] = True
    if STATE.get('widget'):
        STATE['widget'].cancel_opening()
        STATE['widget'].remove_from_parent()
    if STATE.get('mutated_source'):
        STATE['mutated_source'].set_file_path(STATE['original_source_path'])
    AFTER = protected()
    REPORT.update(error=error, samples=STATE['samples'], fade_ticks=STATE['fade_ticks'],
                  checks=STATE['checks'], shots=STATE['shots'],
                  starts=STATE.get('start_results'), protected_before=BEFORE, protected_after=AFTER,
                  protected_unchanged=BEFORE == AFTER,
                  ok=error is None and bool(STATE['checks']) and all(STATE['checks'].values()) and BEFORE == AFTER)
    (RUN / 'opening_runtime.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')
    u.unregister_slate_post_tick_callback(STATE['handle'])
    print('OPENING_RUNTIME_DIAGNOSTIC', REPORT['ok'], error)
    u.SystemLibrary.quit_editor()


def shot(name):
    if name in STATE['shots']:
        return
    STATE['shots'].append(name)
    target = STATE['widget'].capture_diagnostic_slate(u.IntPoint(960, 540))
    check(name + '_slate_target', bool(target))
    STATE['refs'].append(target)
    # The active Slate renderer recommends FloatRGBA here; ExportRenderTarget
    # exports EXR bytes independently of the requested extension.
    u.RenderingLibrary.export_render_target(STATE['world'], target, str(RUN), name + '.exr')
    capture = RUN / (name + '.exr')
    check(name + '_exr_written', capture.is_file() and capture.read_bytes()[:4] == b'\x76\x2f\x31\x01')


def create_widget():
    # Create is BlueprintInternalUseOnly, so invoke its reflected UFUNCTION.
    factory = u.load_object(None, '/Script/UMG.Default__WidgetBlueprintLibrary')
    widget = factory.call_method('Create', args=(STATE['world'], STATE['class'], STATE['pc']))
    check('diagnostic_widget_created', bool(widget))
    STATE['widget'] = widget
    widget.add_to_viewport(100)
    return widget


def step(delta):
    try:
        STATE['simulation_seconds'] += delta
        now = time.monotonic()
        if now - STATE['started'] > 95:
            raise RuntimeError('Bounded media diagnostic timed out: ' + STATE['phase'])
        if STATE['phase'] == 'boot':
            active_world = world()
            if not active_world:
                return
            pc = u.GameplayStatics.get_player_controller(active_world, 0)
            menus = [w for w in u.WidgetLibrary.get_all_widgets_of_class(active_world, u.UserWidget, False)
                     if w.get_class().get_name() == 'WBP_MainMenu_C' and w.is_in_viewport()]
            if not pc or len(menus) != 1:
                return
            STATE.update(world=active_world, menu=menus[0], opacity=menus[0].get_render_opacity())
            session = u.CatrunLevelFlowLibrary.get_flow_session(active_world)
            check('isolated_profile_starts_unseen', not session.can_skip_opening())
            STATE['session'] = session
            STATE.update(pc=pc, **{'class': u.load_class(None, ASSETS['widget_class'])})
            widget = create_widget()
            check('automatic_unseen_start_accepted', start(False))
            check('menu_is_disabled_and_hidden_during_open', not menus[0].get_is_enabled() and menus[0].get_render_opacity() == 0)
            check('cannot_skip_first_open', not widget.skip_opening())
            STATE['phase'] = 'natural'
            return
        widget = STATE['widget']
        phase = str(widget.get_phase())
        if widget.get_phase() in (u.CatrunOpeningPhase.REVEALING, u.CatrunOpeningPhase.MENU_FADE):
            STATE['fade_ticks'].append({'wall_seconds': now - STATE['started'],
                'simulation_seconds': STATE['simulation_seconds'], 'tick_delta': delta,
                'case': STATE['phase'], 'widget_phase': phase,
                'menu_opacity': STATE['menu'].get_render_opacity(),
                'menu_enabled': STATE['menu'].get_is_enabled()})
        if not STATE['samples'] or STATE['samples'][-1]['widget_phase'] != phase or STATE['samples'][-1]['case'] != STATE['phase']:
            STATE['samples'].append({'seconds': now - STATE['started'], 'case': STATE['phase'], 'widget_phase': phase,
                                     'menu_enabled': STATE['menu'].get_is_enabled(), 'opacity': STATE['menu'].get_render_opacity()})
        idle = widget.get_phase() == u.CatrunOpeningPhase.IDLE
        playing = widget.get_phase() == u.CatrunOpeningPhase.PLAYING
        if STATE['phase'] == 'natural':
            if playing:
                check('unseen_while_media_plays', not STATE['session'].can_skip_opening())
                STATE.setdefault('playing_since', now)
                if now - STATE['playing_since'] > 1:
                    shot('DIAGNOSTIC_media_playing')
            if widget.get_phase() == u.CatrunOpeningPhase.REVEALING:
                STATE.setdefault('revealing_since', now)
                if now - STATE['revealing_since'] > .1:
                    shot('DIAGNOSTIC_menu_reveal')
            if idle:
                check('natural_end_restores_menu', menu_restored())
                check('natural_end_requests_seen', widget.was_seen_save_accepted() and STATE['session'].can_skip_opening())
                check('real_playing_phase_observed', 'playing_since' in STATE)
                check('automatic_seen_does_not_replay', not start(False) and menu_restored())
                check('explicit_replay_accepted', start(True))
                STATE['phase'] = 'skip'
        elif STATE['phase'] == 'skip':
            if playing and not STATE.get('skip_requested'):
                check('seen_replay_is_skippable', widget.can_skip_opening() and widget.skip_opening())
                STATE['skip_requested'] = True
            if idle:
                check('skip_runs_same_reveal_then_menu', STATE.get('skip_requested') and menu_restored())
                check('cancel_case_started', start(True))
                widget.cancel_opening()
                check('cancel_restores_menu_immediately', widget.get_phase() == u.CatrunOpeningPhase.IDLE and menu_restored())
                source = widget.get_editor_property('OpeningSource')
                check('fixture_uses_file_source', isinstance(source, u.FileMediaSource))
                STATE.update(mutated_source=source, original_source_path=source.get_editor_property('file_path'))
                # Mutate only the isolated diagnostic media source in memory via
                # its runtime API, then restore it in finish. No package saves.
                source.set_file_path('')
                check('missing_file_preserves_menu', not start(True) and menu_restored())
                bad_file = RUN / 'DIAGNOSTIC_corrupt.mp4'
                bad_file.write_bytes(b'DIAGNOSTIC invalid movie; never production media')
                source.set_file_path(str(bad_file))
                STATE['bad_accepted'] = start(True)
                STATE['phase'] = 'bad_media'
        elif STATE['phase'] == 'bad_media' and idle:
            check('bad_decoder_input_restores_menu', menu_restored())
            check('bad_decoder_input_does_not_claim_completion', not widget.was_seen_save_accepted())
            finish()
    except Exception:
        finish(traceback.format_exc())


STATE['handle'] = u.register_slate_post_tick_callback(step)
print('OPENING_RUNTIME_DIAGNOSTIC_ARMED')
