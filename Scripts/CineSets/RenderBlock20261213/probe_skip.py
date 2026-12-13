"""Runtime check of the space-bar cinematic skip on Stage2's arrival sequence.
Pass 1: watch the sequence to the end -> it must become 'seen'. Then reopen Stage2 (fresh arrival).
Pass 2: one second in, TrySkip (what the space bar calls) -> must return True and the sequence must end quickly,
leaving the cat in control at the same place as after a normal finish."""
import json, os, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
S = {'phase': 'boot', 't': time.monotonic(), 'log': []}
R = {}


def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                 if not g.get_name().startswith('Default__') and g.get_world()), None)


def sub(w):
    return next((x for x in u.ObjectIterator(u.CatrunCinematicSkipSubsystem) if x.get_outer() == w), None)


def note(k, v):
    R[k] = v


def tick(dt):
    try:
        w = world(); now = time.monotonic()
        if not w or not sub(w): return
        s = sub(w); playing = list(s.get_playing_sequences())
        cat = u.GameplayStatics.get_player_character(w, 0)
        if S['phase'] == 'boot':
            S['phase'] = 'p1'; S['t'] = now
            u.SystemLibrary.execute_console_command(w, 'open /Game/Maps/Stage2?FromStage1Portal'); return
        if S['phase'] == 'p1':
            if playing and 'first' not in S:
                S['first'] = playing[0]; note('p1_first', playing[0]); S['path'] = playing[0].split('|')[0]
                note('p1_seen_before', s.is_sequence_seen(S['path']))
                note('p1_skip_while_unseen', s.try_skip())
            if 'first' in S and not playing:
                note('p1_end_after_s', round(now - S['t'], 2))
                note('p1_seen_after', s.is_sequence_seen(S['path']))
                l = cat.get_actor_location() if cat else None
                note('p1_cat', [round(l.x), round(l.y)] if l else None)
                S['phase'] = 'reopen'; S['t'] = now
                u.SystemLibrary.execute_console_command(w, 'open /Game/Maps/Stage2?FromStage1Portal')
            elif now - S['t'] > 60:
                note('p1_timeout', playing); finish(w)
            return
        if S['phase'] == 'reopen':
            if playing:
                S['phase'] = 'p2'; S['t'] = now; note('p2_first', playing[0])
            elif now - S['t'] > 40:
                note('p2_no_sequence', True); finish(w)
            return
        if S['phase'] == 'p2':
            if 'skipped' not in S and now - S['t'] > 1.0:
                S['skipped'] = now; note('p2_skip', s.try_skip()); note('p2_state_after_skip', playing)
            if 'skipped' in S and not playing:
                note('p2_end_after_skip_s', round(now - S['skipped'], 2))
                S['phase'] = 'settle'; S['t'] = now
            elif 'skipped' in S and now - S['skipped'] > 10:
                note('p2_still_playing', playing); finish(w)
            return
        if S['phase'] == 'settle' and now - S['t'] > 2:
            l = cat.get_actor_location() if cat else None
            note('p2_cat', [round(l.x), round(l.y)] if l else None)
            pc = u.GameplayStatics.get_player_controller(w, 0)
            note('p2_view_target', pc.get_view_target().get_name() if pc and pc.get_view_target() else None)
            u.SystemLibrary.execute_console_command(w, 'Shot showui -nosuffix filename="%s"' % str(RUN / 'after_skip.png').replace('\\', '/'), pc)
            S['phase'] = 'shot'; S['t'] = now; return
        if S['phase'] == 'shot' and now - S['t'] > 1.5:
            R['ok'] = True; finish(w)
    except Exception:
        R['error'] = traceback.format_exc(); finish(world())


def finish(w):
    (RUN / 'skip.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
    u.unregister_slate_post_tick_callback(S['h'])
    u.SystemLibrary.execute_console_command(w, 'quit')


S['h'] = u.register_slate_post_tick_callback(tick)
