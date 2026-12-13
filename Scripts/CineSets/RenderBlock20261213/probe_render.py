"""Read-only: film one gameplay view with rendering variants to find the blocky lighting. No asset saves."""
import json, os, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN']).resolve()
SL = u.SystemLibrary
CV = ['r.ScreenPercentage', 'sg.ResolutionQuality', 'r.MegaLights.EnableForProject', 'r.MegaLights.Enable', 'r.MegaLights.DownsampleMode',
      'r.DynamicGlobalIlluminationMethod', 'r.Lumen.DiffuseIndirect.Allow', 'r.AntiAliasingMethod', 'r.Shadow.Virtual.Enable',
      'r.Lumen.ScreenProbeGather.DownsampleFactor', 'r.ScreenPercentage.Default', 'r.ScreenPercentage.Default.Desktop.Mode', 'r.Lumen.ScreenProbeGather.TemporalFilter', 'r.Lumen.FinalGatherMethod', 'sg.GlobalIlluminationQuality', 'sg.ShadowQuality']
VARIANTS = [
    ('def', ['r.SetRes 2560x1440w']),
    ('def_b', []),
    ('sp100', ['r.ScreenPercentage 100']),
    ('q1', ['r.ScreenPercentage 0', 'scalability 1']),
]
S = {'phase': 'boot', 't0': time.monotonic(), 'i': 0}
R = {'ok': False, 'cvars': {}, 'shots': []}


def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                 if not g.get_name().startswith('Default__') and g.get_world()), None)


def cvars(w):
    out = {}
    for c in CV:
        try:
            out[c] = [SL.get_console_variable_int_value(c), SL.get_console_variable_float_value(c)]
        except Exception as e:
            out[c] = str(e)
    return out


def finish(w):
    (RUN / 'render_probe.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
    u.unregister_slate_post_tick_callback(S['h'])
    SL.execute_console_command(w, 'quit')


def tick(dt):
    try:
        w = world()
        now = time.monotonic()
        if now - S['t0'] > 300:
            R['error'] = 'timeout'; finish(w); return
        if not w or not u.GameplayStatics.get_player_controller(w, 0):
            return
        pc = u.GameplayStatics.get_player_controller(w, 0)
        if S['phase'] == 'boot':
            S['phase'] = 'warm'; S['at'] = now; return
        if S['phase'] == 'warm' and now - S['at'] > 10:
            R['map'] = w.get_name(); R['cvars']['base'] = cvars(w)
            S['phase'] = 'apply'
        if S['phase'] == 'apply':
            if S['i'] >= len(VARIANTS):
                R['ok'] = True; finish(w); return
            name, cmds = VARIANTS[S['i']]
            for c in cmds:
                SL.execute_console_command(w, c, pc)
            S['phase'] = 'settle'; S['at'] = now; return
        if S['phase'] == 'settle' and now - S['at'] > 6:
            name = VARIANTS[S['i']][0]
            R['cvars'][name] = cvars(w)
            p = RUN / (name + '.png')
            SL.execute_console_command(w, 'Shot showui -nosuffix filename="%s"' % str(p).replace('\\', '/'), pc)
            R['shots'].append(str(p)); S['phase'] = 'shot'; S['at'] = now; return
        if S['phase'] == 'shot' and now - S['at'] > 2:
            S['i'] += 1; S['phase'] = 'apply'
    except Exception:
        R['error'] = traceback.format_exc(); finish(world())


S['h'] = u.register_slate_post_tick_callback(tick)
