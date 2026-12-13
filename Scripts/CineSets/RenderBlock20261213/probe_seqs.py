"""Debug: every LevelSequencePlayer / MovieSceneSequencePlayer over time after a Stage2 portal arrival."""
import json, os, time, traceback
from pathlib import Path
import unreal as u
RUN = Path(os.environ['CINESET_RUN']); S = {'phase': 'boot', 't': time.monotonic()}; R = {'samples': []}
def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance) if not g.get_name().startswith('Default__') and g.get_world()), None)
def tick(dt):
    try:
        w = world(); now = time.monotonic()
        if not w: return
        if S['phase'] == 'boot':
            S['phase'] = 'run'; S['t'] = now; S['next'] = now + 2
            u.SystemLibrary.execute_console_command(w, 'open ' + os.environ.get('SEQ_URL', '/Game/Maps/Stage2?FromStage1Portal')); return
        if now >= S['next']:
            S['next'] = now + 2
            rows = []
            for p in u.ObjectIterator(u.MovieSceneSequencePlayer):
                try:
                    seq = p.get_sequence()
                    rows.append([type(p).__name__, seq.get_path_name() if seq else None, p.is_playing(), round(p.get_current_time().time.frame_number.value), p.get_outer().get_name()])
                except Exception as e:
                    rows.append([type(p).__name__, str(e)[:80]])
            R['samples'].append([round(now - S['t'], 1), w.get_name(), rows])
        if now - S['t'] > 30:
            (RUN / 'seqs.json').write_text(json.dumps(R, indent=1), encoding='utf-8')
            u.unregister_slate_post_tick_callback(S['h']); u.SystemLibrary.execute_console_command(w, 'quit')
    except Exception:
        R['error'] = traceback.format_exc()
S['h'] = u.register_slate_post_tick_callback(tick)
