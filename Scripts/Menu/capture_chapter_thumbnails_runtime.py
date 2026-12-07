"""Chapter thumbnails shot in offscreen PIE with the real play lighting and gameplay camera.
No fill light, no exposure override, no show-only list: what the player sees at that spot.
Env: CATRUN_THUMB_OUT (output dir). Writes <Stage>_<spot>.png (1920x1080) + report.json. Saves no package."""
import unreal as u, json, time, os, traceback
from pathlib import Path

OUT = Path(os.environ['CATRUN_THUMB_OUT']); OUT.mkdir(parents=True, exist_ok=True)
# Second spot per stage = the subject of the previous (editor-lit) thumbnails.
MAPS = [('Tutorial', (177, 5, 106)), ('Stage1', (738, 343, 109)),
        ('Stage2', (1335, 3482, 111)), ('Stage3', (-250, -4000, 160))]
ED = u.get_editor_subsystem(u.UnrealEditorSubsystem); LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
GS = u.GameplayStatics
S = {'phase': 'load', 'map': 0, 't0': time.monotonic(), 'shots': [], 'log': [], 'error': None}

def persist():
    (OUT / 'report.json').write_text(json.dumps({k: v for k, v in S.items() if k != 'handle'}, indent=1, ensure_ascii=False), encoding='utf8')
def adv(p): S['phase'] = p; S['at'] = time.monotonic(); persist()
def cmd(w, c): u.SystemLibrary.execute_console_command(w, c, GS.get_player_controller(w, 0))
def quit_editor():
    u.unregister_slate_post_tick_callback(S['handle']); persist()
    u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'QUIT_EDITOR')

def ground(w, xy, z):
    hit = u.SystemLibrary.line_trace_single(w, u.Vector(xy[0], xy[1], z + 50), u.Vector(xy[0], xy[1], z - 600),
        u.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], u.DrawDebugTrace.NONE, True)
    if hit:
        t = hit.to_tuple()  # BreakHitResult order: bBlockingHit, bInitialOverlap, Time, Distance, Location, ...
        vectors = [x for x in t if isinstance(x, u.Vector)]
        if t[0] and vectors: return vectors[0]
    return None

def tick(dt):
    if S.get('busy'): return  # load_level pumps Slate ticks; never re-enter
    try:
        assert time.monotonic() - S['t0'] < 900, 'timeout'
        el = time.monotonic() - S.get('at', S['t0'])
        name, aim = MAPS[S['map']] if S['map'] < len(MAPS) else (None, None)
        if S['phase'] == 'load':
            if ED.get_game_world(): return
            if name is None: adv('done'); quit_editor(); return
            S['busy'] = True; adv('loading')
            try: ok = LE.load_level('/Game/Maps/' + name)
            finally: S['busy'] = False
            assert ok, 'load ' + name
            u.SystemLibrary.execute_console_command(ED.get_editor_world(), 'Editor.AsyncAssetCompilationFinishAll')
            LE.editor_request_begin_play(); adv('wait_ready'); return
        w = ED.get_game_world()
        if S['phase'] == 'wait_ready':
            if not w: return
            cat = GS.get_player_character(w, 0); pc = GS.get_player_controller(w, 0)
            if not cat or not pc or GS.get_time_seconds(w) < 4: return
            ready = not pc.is_move_input_ignored() and cat.character_movement.movement_mode != u.MovementMode.MOVE_NONE
            if not ready and el < 90: return
            S['log'].append('%s ready=%s after %.1fs' % (name, ready, el))
            cmd(w, 't.MaxFPS 0')
            start = cat.get_actor_location()
            spots = [('start', start)]
            g = ground(w, aim, aim[2])
            if g: spots.append(('aim', u.Vector(g.x, g.y, g.z + cat.capsule_component.get_scaled_capsule_half_height() + 2)))
            S['spots'] = [(n, list(v.to_tuple())) for n, v in spots]; S['i'] = 0; adv('place'); return
        if S['phase'] == 'place':
            if S['i'] >= len(S['spots']):
                LE.editor_request_end_play(); S['map'] += 1; adv('load'); return
            cat = GS.get_player_character(w, 0)
            n, p = S['spots'][S['i']]
            cat.character_movement.stop_movement_immediately()
            if S['i'] > 0: cat.set_actor_location(u.Vector(*p), False, True)
            adv('shoot'); return
        if S['phase'] == 'shoot':
            if el < 3.0: return  # camera follow + wall fade settle
            n = S['spots'][S['i']][0]; shot = '%s_%s' % (name, n)
            cmd(w, 'HighResShot 1920x1080 filename="' + (OUT / (shot + '.png')).as_posix() + '"')
            S['shots'].append(shot); S['i'] += 1; adv('after'); return
        if S['phase'] == 'after':
            if el < 1.0: return
            adv('place'); return
    except Exception:
        S['error'] = traceback.format_exc(); persist()
        if ED.get_game_world(): LE.editor_request_end_play()
        S['map'] = len(MAPS); S['phase'] = 'load'

S['handle'] = u.register_slate_post_tick_callback(tick)
persist()
