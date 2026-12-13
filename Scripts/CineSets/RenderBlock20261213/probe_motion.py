"""Read-only: move the cat back and forth beside the faded front walls and film consecutive frames per variant."""
import json, os, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN']).resolve()
SL = u.SystemLibrary
GS = u.GameplayStatics
DX = float(os.environ.get('RB_DX', '0')); DY = float(os.environ.get('RB_DY', '-260'))
VARIANTS = json.loads(os.environ.get('RB_VARIANTS', '[["def", []]]'))
FRAMES = 14
S = {'phase': 'boot', 't0': time.monotonic(), 'i': 0}
R = {'ok': False, 'shots': {}}


def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                 if not g.get_name().startswith('Default__') and g.get_world()), None)


def finish(w):
    (RUN / 'motion.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
    u.unregister_slate_post_tick_callback(S['h'])
    SL.execute_console_command(w, 'quit')


def tick(dt):
    try:
        w = world(); now = time.monotonic()
        if now - S['t0'] > 400:
            R['error'] = 'timeout'; finish(w); return
        if not w: return
        pc = GS.get_player_controller(w, 0); cat = GS.get_player_character(w, 0)
        if not pc or not cat: return
        if S['phase'] == 'boot':
            S['phase'] = 'warm'; S['at'] = now; return
        if S['phase'] == 'warm':
            if now - S['at'] < 10: return
            SL.execute_console_command(w, 'r.SetRes 1920x1080w', pc)
            S['home'] = cat.get_actor_location(); R['home'] = [S['home'].x, S['home'].y, S['home'].z]
            S['phase'] = 'apply'
        if S['phase'] == 'apply':
            if S['i'] >= len(VARIANTS):
                R['ok'] = True; finish(w); return
            name, cmds = VARIANTS[S['i']]
            restart = 'RESTART' in cmds
            for c in cmds:
                if c != 'RESTART': SL.execute_console_command(w, c, pc)
            if restart:
                SL.execute_console_command(w, 'RestartLevel', pc)
                S['phase'] = 'rewarm'; S['at'] = now; return
            cat.set_actor_location(S['home'], False, True)
            S['phase'] = 'settle'; S['at'] = now; S['f'] = 0; R['shots'][name] = []; return
        if S['phase'] == 'rewarm':
            if now - S['at'] < 9: return
            cat.set_actor_location(S['home'], False, True)
            S['phase'] = 'settle'; S['at'] = now; S['f'] = 0; R['shots'][VARIANTS[S['i']][0]] = []; return
        if S['phase'] == 'settle' and now - S['at'] > 3:
            S['phase'] = 'move'; S['at'] = now
        if S['phase'] == 'move':
            name = VARIANTS[S['i']][0]
            k = S['f'] / (FRAMES - 1)
            h = S['home']
            cat.set_actor_location(u.Vector(h.x + DX * k, h.y + DY * k, h.z), False, True)
            if now - S['at'] > 0.12:
                p = RUN / ('%s_%02d.png' % (name, S['f']))
                SL.execute_console_command(w, 'Shot showui -nosuffix filename="%s"' % str(p).replace('\\', '/'), pc)
                R['shots'][name].append(str(p)); S['f'] += 1; S['at'] = now
                if S['f'] >= FRAMES:
                    S['i'] += 1; S['phase'] = 'apply'
    except Exception:
        R['error'] = traceback.format_exc(); finish(world())


S['h'] = u.register_slate_post_tick_callback(tick)
