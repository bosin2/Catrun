"""Read-only: at the dither-stripe screen points, list every component hit and its materials (blend mode, dither nodes)."""
import json, os, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN']).resolve()
SL = u.SystemLibrary; GS = u.GameplayStatics
PTS = [(680, 720), (750, 830), (560, 640), (830, 880), (600, 700)]
DY = -260.0
S = {'phase': 'boot', 't0': time.monotonic()}
R = {'ok': False, 'points': {}}


def world():
    return next((g.get_world() for g in u.ObjectIterator(u.GameInstance)
                 if not g.get_name().startswith('Default__') and g.get_world()), None)


def mat_info(m):
    if not m: return None
    base = m.get_base_material()
    exprs = []
    try:
        exprs = sorted({type(e).__name__ for e in u.ObjectIterator(u.MaterialExpression) if e.get_outer() == base})
    except Exception:
        pass
    return {'mat': m.get_path_name(), 'base': base.get_path_name(), 'blend': str(m.get_blend_mode()),
            'exprs': [e for e in exprs if 'Dither' in e or 'Custom' in e or 'SceneTexture' in e or 'Noise' in e or 'ScreenPosition' in e or 'Pixel' in e]}


def tick(dt):
    try:
        w = world(); now = time.monotonic()
        if not w: return
        pc = GS.get_player_controller(w, 0); cat = GS.get_player_character(w, 0)
        if not pc or not cat: return
        if S['phase'] == 'boot':
            S['phase'] = 'warm'; S['at'] = now; return
        if S['phase'] == 'warm' and now - S['at'] > 10:
            SL.execute_console_command(w, 'r.SetRes 1920x1080w', pc)
            h = cat.get_actor_location(); cat.set_actor_location(u.Vector(h.x, h.y + DY, h.z), False, True)
            S['phase'] = 'wait'; S['at'] = now; return
        if S['phase'] == 'wait' and now - S['at'] > 4:
            vp = u.WidgetLayoutLibrary.get_viewport_size(w); R['viewport'] = [vp.x, vp.y]
            sx, sy = vp.x / 1920.0, vp.y / 1080.0
            for (x, y) in PTS:
                dp = GS.deproject_screen_to_world(pc, u.Vector2D(x * sx, y * sy)); wpos, wdir = dp[-2], dp[-1]
                end = wpos + wdir * 20000.0
                hits = []; ign = []
                for _ in range(8):
                    hr = SL.line_trace_single(w, wpos, end, u.TraceTypeQuery.TRACE_TYPE_QUERY1, True, ign, u.DrawDebugTrace.NONE, True)
                    hr = hr[1] if isinstance(hr, tuple) else hr
                    t = hr.to_tuple() if hr else ()
                    a = next((v for v in t if isinstance(v, u.Actor)), None)
                    if not a: break
                    hits.append(hr); ign.append(a)
                rows = []
                for hr in hits:
                    t = hr.to_tuple()
                    comp = next((v for v in t if isinstance(v, u.PrimitiveComponent)), None)
                    act = next((v for v in t if isinstance(v, u.Actor)), None)
                    if not comp: continue
                    mats = [mat_info(comp.get_material(i)) for i in range(comp.get_num_materials())]
                    rows.append({'actor': act.get_actor_label() if act else None, 'comp': comp.get_path_name(),
                                 'mesh': comp.static_mesh.get_path_name() if isinstance(comp, u.StaticMeshComponent) and comp.static_mesh else None,
                                 'custom_depth': comp.get_editor_property('render_custom_depth'), 'mats': mats})
                R['points']['%d,%d' % (x, y)] = rows
            R['ok'] = True
            S['phase'] = 'done'
            (RUN / 'hit.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
            u.unregister_slate_post_tick_callback(S['h']); SL.execute_console_command(w, 'quit')
        if now - S['t0'] > 200:
            raise RuntimeError('timeout')
    except Exception:
        R['error'] = traceback.format_exc()
        (RUN / 'hit.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
        u.unregister_slate_post_tick_callback(S['h']); SL.execute_console_command(world(), 'quit')


S['h'] = u.register_slate_post_tick_callback(tick)
