"""NO-SAVE -game d3d12 check of the SURFACE PROBE TWIN only (2026-12-02, Claude). It validates the shared HLSL math via
the canvas/base-pass path (DrawMaterialToRenderTarget). It is NOT a UI-path pass: the real MD_UI/Slate path is
Catrun.QA.WatercolorWipe.SlateUIPathContract (Source/Catrun/UI/Tests/WatercolorWipeSlateTests.cpp). Root only:
  run.ps1 -Mode film -Script film_watercolor_wipe.py -Label wipe_film01 -Map /Game/Maps/Cinematic/Cine_Field
Reads Saved/CineSets20261202/watercolor_wipe_latest.json (written by author_watercolor_wipe.py).

Numeric (probe twin, same HLSL as the UI material), 64x36 RGBA32F render target, every pixel read back raw:
  - endpoints: Progress 0 / NaN / -0.5 -> Cover == 1 exactly, Progress 1 / 1.5 -> Cover == 0 exactly, Edge == 0 at both,
    for Seed {0, 7.3} x Softness {0, 1e-6, .15, .6, NaN, -1}
  - monotonic: Cover non-increasing over Progress 0,.05,...,1 for every pixel (same Seed/Softness)
  - determinism: identical Seed twice -> identical array; Seed 0 vs 7.3 at Progress .5 -> pattern differs
  - range: every value finite and within [0,1]
Visual: PreviewMode 1 (picture over a dark stand-in 'live menu'), 960x540 PNG at Progress 0,.2,.35,.5,.65,.8,1.
Also creates a runtime MID of the real UI material and sets every parameter (usability), draws nothing with it.
Writes <run>/wipe_film_report.json (+ shots/). Prints CINESET_WIPE_FILM_DONE pass=<bool>.
"""
import json
import math
import os
import time
import traceback
from pathlib import Path

import unreal as u

RUN = Path(os.environ['CINESET_RUN']); SHOTS = RUN / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
PROJECT = Path(u.Paths.project_dir()).resolve()
PTR = json.loads((PROJECT / 'Saved/CineSets20261202/watercolor_wipe_latest.json').read_text(encoding='utf8'))
GS = u.GameplayStatics; RL = u.RenderingLibrary; KML = u.KismetMaterialLibrary
NAN = float('nan')
S = {'phase': 'boot', 'start': time.monotonic(), 'last': None}
report = {'pointer': PTR, 'checks': {}, 'failures': []}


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


def fail(msg):
    report['failures'].append(msg)


def draw(w, rt, mid, params):
    for k, v in params.items():
        mid.set_scalar_parameter_value(k, v)
    RL.clear_render_target2d(w, rt, u.LinearColor(.5, .5, .5, 1))
    RL.draw_material_to_render_target(w, rt, mid)
    px = RL.read_render_target_raw(w, rt, False)
    return [(c.r, c.g, c.b) for c in px]


def run_checks(w):
    probe = u.load_asset(PTR['probe_material']); ui = u.load_asset(PTR['ui_material'])
    assert probe and ui, PTR
    mid = KML.create_dynamic_material_instance(w, probe)
    rt = RL.create_render_target2d(w, 64, 36, u.TextureRenderTargetFormat.RTF_RGBA32F, u.LinearColor(0, 0, 0, 1), False)
    base = {'PreviewMode': 0., 'NoiseScale': 4., 'DirectionRadians': 0., 'DirectionWeight': .35, 'EdgeStrength': .45}
    seeds = (0., 7.3); softs = (0., 1e-6, .15, .6, NAN, -1.)
    prog = [i / 20. for i in range(21)]
    n_draws = 0; worst = {'cover0_min': 1., 'cover1_max': 0., 'edge_end_max': 0.}
    for sd in seeds:
        for sf in softs:
            key = f'seed{sd}_soft{sf}'
            prev = None
            for p in prog + [NAN, -.5, 1.5]:
                px = draw(w, rt, mid, dict(base, Seed=sd, Softness=sf, Progress=p)); n_draws += 1
                cov = [c[0] for c in px]; edge = [c[1] for c in px]
                if not all(math.isfinite(v) and -1e-6 <= v <= 1 + 1e-6 for c in px for v in c):
                    fail(f'{key} p={p}: non-finite or out of [0,1]')
                covered = (p != p) or p <= 0; revealed = (p == p) and p >= 1
                if covered:
                    worst['cover0_min'] = min(worst['cover0_min'], min(cov))
                    if min(cov) != 1.0: fail(f'{key} p={p}: cover not exactly 1 (min {min(cov)})')
                if revealed:
                    worst['cover1_max'] = max(worst['cover1_max'], max(cov))
                    if max(cov) != 0.0: fail(f'{key} p={p}: cover not exactly 0 (max {max(cov)})')
                if covered or revealed:
                    worst['edge_end_max'] = max(worst['edge_end_max'], max(edge))
                    if max(edge) != 0.0: fail(f'{key} p={p}: edge not 0 at endpoint')
                if p == p and 0 <= p <= 1:
                    if prev is not None and any(a > b + 1e-6 for a, b in zip(cov, prev)):
                        fail(f'{key} p={p}: cover increased somewhere (not monotonic)')
                    prev = cov
    a = draw(w, rt, mid, dict(base, Seed=0., Softness=.15, Progress=.5))
    b = draw(w, rt, mid, dict(base, Seed=0., Softness=.15, Progress=.5))
    c = draw(w, rt, mid, dict(base, Seed=7.3, Softness=.15, Progress=.5)); n_draws += 3
    diff_seed = sum(1 for x, y in zip(a, c) if abs(x[0] - y[0]) > 1e-3) / len(a)
    report['checks'].update({'draws': n_draws, 'pixels_per_draw': len(a), 'worst': worst,
                             'deterministic_same_seed': a == b, 'different_seed_pixel_fraction': diff_seed,
                             'mid_cover_mean_p05': sum(x[0] for x in a) / len(a)})
    if a != b: fail('same seed not deterministic')
    if diff_seed < .1: fail(f'different seed changes only {diff_seed:.3f} of pixels')
    # real UI material usable at runtime
    umid = KML.create_dynamic_material_instance(w, ui)
    for k in ('Progress', 'Softness', 'Seed', 'NoiseScale', 'DirectionRadians', 'DirectionWeight', 'EdgeStrength'):
        umid.set_scalar_parameter_value(k, .5)
        if abs(umid.get_scalar_parameter_value(k) - .5) > 1e-6: fail(f'UI MID param {k} not settable')
    umid.set_vector_parameter_value('EdgeColor', u.LinearColor(.2, .1, .05, 1))
    report['checks']['ui_material_domain'] = str(ui.get_editor_property('material_domain'))
    # preview PNGs
    vis = RL.create_render_target2d(w, 960, 540, u.TextureRenderTargetFormat.RTF_RGBA8, u.LinearColor(0, 0, 0, 1), False)
    if PTR.get('preview_texture'):
        mid.set_texture_parameter_value('Image', u.load_asset(PTR['preview_texture']))
    files = []
    for p in (0., .2, .35, .5, .65, .8, 1.):
        for k, v in dict(base, PreviewMode=1., Seed=0., Softness=.15, Progress=p).items():
            mid.set_scalar_parameter_value(k, v)
        RL.clear_render_target2d(w, vis, u.LinearColor(0, 0, 0, 1))
        RL.draw_material_to_render_target(w, vis, mid)
        name = f'wipe_p{int(p * 100):03d}.png'
        RL.export_render_target(w, vis, str(SHOTS), name)
        files.append(str(SHOTS / name))
    report['checks']['preview_pngs'] = files
    report['pass'] = not report['failures']


def save(error=None):
    report['error'] = error
    (RUN / 'wipe_film_report.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf8')


def tick(dt):
    try:
        if S['phase'] == 'shutdown':
            if time.monotonic() - S['t'] > 3:
                u.unregister_slate_post_tick_callback(S['h'])
                u.SystemLibrary.quit_game(game_world(), None, u.QuitPreference.QUIT, False)
            return
        w = game_world()
        if not w or GS.get_time_seconds(w) < 3:
            return
        run_checks(w)
        save(); print('CINESET_WIPE_FILM_DONE pass=%s failures=%d' % (report['pass'], len(report['failures'])))
    except Exception:
        report['pass'] = False
        save(traceback.format_exc()); print('CINESET_WIPE_FILM_FAIL', traceback.format_exc())
    S['phase'] = 'shutdown'; S['t'] = time.monotonic()


S['h'] = u.register_slate_post_tick_callback(tick)
