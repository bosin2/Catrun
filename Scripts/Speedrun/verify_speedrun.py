"""Offscreen PIE walkthrough of speedrun mode: menu entry, panel, single-stage result, full run + menu result.
Env: CATRUN_SR_OUT (output dir). Uses development console commands only; saves land in the run's own user dir."""
import unreal as u, json, time, os, traceback
from pathlib import Path
OUT = Path(os.environ['CATRUN_SR_OUT']); OUT.mkdir(parents=True, exist_ok=True)
GAME = bool(os.environ.get('CATRUN_SR_GAME')); GS = u.GameplayStatics
ED = None if GAME else u.get_editor_subsystem(u.UnrealEditorSubsystem); LE = None if GAME else u.get_editor_subsystem(u.LevelEditorSubsystem)
MAPS = ('MainMenu', 'Stage1', 'Stage2', 'Stage3', 'Tutorial')
def game_world():
    if not GAME: return ED.get_game_world()
    for m in MAPS:
        w = u.find_object(None, '/Game/Maps/%s.%s' % (m, m))
        if w and GS.get_player_controller(w, 0): return w
    return None
REFS = {}
S = {'step': 0, 't0': time.monotonic(), 'at': time.monotonic(), 'log': [], 'error': None, 'shots': []}

def persist(): (OUT / 'report.json').write_text(json.dumps({k: v for k, v in S.items() if k != 'handle'}, indent=1), encoding='utf8')
def note(m): S['log'].append('%.1f %s' % (time.monotonic() - S['t0'], m)); persist()
def cmd(w, c): u.SystemLibrary.execute_console_command(w, c, GS.get_player_controller(w, 0)); note('cmd ' + c)
def shot(w, name):
    S['shots'].append(name); cmd(w, 'Shot showui -nosuffix filename="%s"' % (OUT / (name + '.png')).as_posix())
def mapname(w): return GS.get_current_level_name(w) if w else ''
def teleport_to_exit(w):
    cat = GS.get_player_character(w, 0); exits = GS.get_all_actors_of_class(w, u.CatrunStageExit)
    note('stage exits %d' % len(exits))
    if exits: cat.set_actor_location(exits[0].get_actor_location(), False, True)
def elevator_begin(w):
    cat = GS.get_player_character(w, 0)
    for e in GS.get_all_actors_of_class(w, u.CatrunElevatorTransition):
        try: arrival = e.get_editor_property('arrival_side')
        except Exception as ex: arrival = None; note('arrival_side unreadable %s' % ex)
        note('elevator %s arrival=%s' % (e.get_name(), arrival))
        if arrival: continue
        try:
            cabin = e.get_editor_property('cabin_volume'); entry = e.get_editor_property('entry_volume')
            if cabin and entry:
                c = cabin.get_actor_location(); n = entry.get_actor_location()
                note('cabin %s entry %s cat %s' % (c, n, cat.get_actor_location()))
                cat.set_actor_location(u.Vector((c.x + n.x) / 2, (c.y + n.y) / 2, cat.get_actor_location().z), False, True)
                note('cat moved between cabin and entry %s' % cat.get_actor_location())
        except Exception as ex: note('entry volume unreadable %s' % ex)
        REFS['elevator'] = e
        return
def elevator_try(w):
    e = REFS.get('elevator'); cat = GS.get_player_character(w, 0)
    if not e: return
    ok = e.try_begin(cat)
    if not ok:
        for name in ('cabin_volume', 'entry_volume'):
            v = e.get_editor_property(name)
            cat.set_actor_location(u.Vector(v.get_actor_location().x, v.get_actor_location().y, cat.get_actor_location().z), False, True)
            ok = e.try_begin(cat)
            note('retry at %s: %s' % (name, ok))
            if ok: break
    note('try_begin %s' % ok)
def move(w):
    cat = GS.get_player_character(w, 0)
    if cat: cat.add_movement_input(u.Vector(1, 0, 0), 1.0, False)

# (wait seconds since previous step, map that must be loaded or None, action)
def steps():
    return [
        (8, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugCloseOverlays')),
        (0.5, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugUnlockNotice')),
        (1.5, 'MainMenu', lambda w: shot(w, 'unlock_toast')),
        (1.5, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugUnlock')),
        (2, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DumpUI')),
        (1, 'MainMenu', lambda w: shot(w, 'menu_entry')),
        (2, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugOpenPanel')),
        (2, 'MainMenu', lambda w: shot(w, 'panel_empty')),
        (1, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugOpenPanel stages')),
        (2, 'MainMenu', lambda w: shot(w, 'stage_select')),
        (1, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugStart 1')),
        (6, 'Stage1', 'move:4'),
        (0.5, 'Stage1', lambda w: cmd(w, 'catrun.Speedrun.DebugCaught')),
        (5, 'Stage1', lambda w: shot(w, 'caught_notice')),
        (1, 'Stage1', 'move:2'),
        (0.5, 'Stage1', lambda w: shot(w, 'stage1_single_timer')),
        (0.5, 'Stage1', lambda w: cmd(w, 'catrun.Speedrun.DebugGoal')),
        (2, 'Stage1', lambda w: shot(w, 'stage1_single_result')),
        (1, 'Stage1', lambda w: cmd(w, 'catrun.Speedrun.DebugStart 0')),
        (6, 'Stage1', 'move:3'),
        (0.5, 'Stage1', teleport_to_exit),
        (2.5, 'Stage1', lambda w: shot(w, 'portal_skip_button')),
        (0.5, 'Stage1', lambda w: cmd(w, 'catrun.Speedrun.DebugSkip')),
        (8, 'Stage2', 'move:3'),
        (4, 'Stage2', 'move:2'),
        (0.5, 'Stage2', lambda w: shot(w, 'full_stage2_timer')),
        (0.5, 'Stage2', elevator_begin),
        (1, 'Stage2', elevator_try),
        (3, 'Stage2', lambda w: shot(w, 'elevator_skip_button')),
        (0.5, 'Stage2', lambda w: cmd(w, 'catrun.Speedrun.DebugSkip')),
        (4, 'Stage3', lambda w: shot(w, 'stage3_arrival')),
        (0.5, 'Stage3', lambda w: cmd(w, 'catrun.Speedrun.DebugSkip')),
        (4, 'Stage3', 'move:3'),
        (0.5, 'Stage3', lambda w: shot(w, 'full_stage3_timer')),
        (0.5, 'Stage3', lambda w: cmd(w, 'catrun.Speedrun.DebugComplete')),
        (1, 'Stage3', lambda w: cmd(w, 'catrun.Speedrun.DebugMenu')),
        (8, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugCloseOverlays')),
        (3, 'MainMenu', lambda w: shot(w, 'full_result_on_menu')),
        (1, 'MainMenu', lambda w: cmd(w, 'catrun.Speedrun.DebugCloseOverlays result')),
        (1, 'MainMenu', lambda w: shot(w, 'panel_records')),
        (2, None, 'end'),
    ]
PLAN = steps()
if os.environ.get('CATRUN_SR_QUICK'): PLAN = PLAN[:10] + [(1, None, 'end')]  # menu, panel and stage selection only

def finish(err=None):
    S['error'] = err; S['step'] = 'shutdown'; S['at'] = time.monotonic(); persist()
    if GAME: return
    if ED.get_game_world(): LE.editor_request_end_play()

def tick(dt):
    try:
        if S['step'] == 'shutdown':
            if GAME:
                u.unregister_slate_post_tick_callback(S['handle']); persist(); u.SystemLibrary.execute_console_command(None, 'quit'); return
            if not ED.get_game_world() and time.monotonic() - S['at'] > 1:
                u.unregister_slate_post_tick_callback(S['handle']); persist()
                u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'QUIT_EDITOR')
            return
        assert time.monotonic() - S['t0'] < 600, 'timeout'
        w = game_world()
        if not w: return
        if S.get('moving_until', 0) > time.monotonic(): move(w); return
        wait, want, action = PLAN[S['step']]
        if want and want not in mapname(w):
            S['at'] = time.monotonic()  # wait counts from arrival
            S.setdefault('waiting_since', time.monotonic())
            if time.monotonic() - S['waiting_since'] > 30 and not S.get('fallback_%d' % S['step']):
                S['fallback_%d' % S['step']] = True; note('map %s not reached; fallback complete' % want)
                cmd(w, 'catrun.Speedrun.DebugComplete')
            return
        S.pop('waiting_since', None)
        if time.monotonic() - S['at'] < wait: return
        note('step %d on %s' % (S['step'], mapname(w)))
        if action == 'end': finish(); return
        if isinstance(action, str) and action.startswith('move:'):
            S['moving_until'] = time.monotonic() + float(action[5:])
        else: action(w)
        S['step'] += 1; S['at'] = time.monotonic()
    except Exception: finish(traceback.format_exc())

if GAME:
    S['handle'] = u.register_slate_post_tick_callback(tick)
elif not LE.load_level('/Game/Maps/MainMenu'):
    S['error'] = 'load_level failed'; persist(); u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'QUIT_EDITOR')
else:
    u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'Editor.AsyncAssetCompilationFinishAll')
    S['handle'] = u.register_slate_post_tick_callback(tick); LE.editor_request_begin_play()
