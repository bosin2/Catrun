"""D3D12 numeric readback of 3 unassigned source-math swatches. No model/appearance test."""
import hashlib
import json
import math
import os
from pathlib import Path
import time
import traceback
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
ARTIFACTS = ROOT / 'Saved/AgentCollaboration/20261202/maou_import'
STATE = {'started': time.monotonic(), 'refs': []}
REPORT = {'kind': 'numeric_gpu_readback_not_material_appearance', 'ok': False, 'samples': []}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


before = {str(p): sha(p) for p in (ROOT / 'Content/Characters/Maou').rglob('*.uasset')}


def clamp(x):
    return min(1.0, max(0.0, x))


def reference(source, p):
    """Separate closed form from source maou_lib.soft_toon; colors from final saved graph.

    This intentionally does not call the graph compiler or evaluate its HLSL.
    Rounded source-operation coefficients tolerate float32 readback at2e-6.
    """
    lo, hi = source['linear_color_ramps'][0]['elements']
    ramp = clamp((p['DiffuseRampFactor'] - lo['position']) / (hi['position'] - lo['position']))
    rgb = [a + (b-a)*ramp for a,b in zip(lo['color'][:3], hi['color'][:3])]
    adds = [n for n in source['exact_node_graph'] if n['type'] == 'MIX_RGB']
    rim_color = adds[0]['inputs']['Color2']['source']['constant'][:3]
    rim = clamp((p['SourceFacing']-.60)/.12) * clamp((p['DiffuseLuminance']-.56)*10)
    rgb = [v + rim*c for v,c in zip(rgb, rim_color)]
    if len(adds) > 1:
        spec = clamp((p['GlossyLuminance']-.55)*.20)
        if source['name'] == 'M_Maou_Gold': spec = clamp((spec-.22)*12)
        if source['name'] == 'M_Maou_Cloth': spec = clamp(spec*(.8+.4*p['SilkScalar']))
        spec_color = adds[1]['inputs']['Color2']['source']['constant'][:3]
        rgb = [v + spec*c for v,c in zip(rgb, spec_color)]
    return rgb


def run(world):
    assert world.get_name() == 'Entry', 'Use disposable /Engine/Maps/Entry'
    pointer = json.loads((ARTIFACTS / 'numeric_swatches_latest.json').read_text())
    authored = json.loads(Path(pointer['report']).read_text())
    assert authored['ok']
    strategy = json.loads((ARTIFACTS / 'material_strategy01/material_strategy.json').read_text(encoding='utf8'))
    sources = {m['name']: m for m in strategy['source_families']['custom']}
    rt = u.RenderingLibrary.create_render_target2d(world, 8, 8, u.TextureRenderTargetFormat.RTF_RGBA32F,
                                                  u.LinearColor(0, 0, 0, 0), False)
    STATE['refs'].append(rt)
    # Thresholds, saturated highlights and independently varied ramp/luminance
    # detect accidental conflation of implicit color conversion with RGBToBW.
    samples = [(0,0,0,0,0), (.56,.56,.55,.6,0), (.61,.61,1,.66,.5),
               (.66,.66,2,.72,1), (1,1,10,1,1), (.66,0,0,1,0),
               (0,1,0,1,0), (.61,.61,1.65,.8,.25), (.61,.61,1.8,.8,.75)]
    for material in authored['materials']:
        asset = u.load_asset(material['asset'])
        assert asset
        mid = u.MaterialLibrary.create_dynamic_material_instance(world, asset)
        STATE['refs'].append(mid)
        for sample in samples:
            params = dict(zip(('DiffuseRampFactor','DiffuseLuminance','GlossyLuminance','SourceFacing','SilkScalar'), sample))
            for key in material['signals']:
                mid.set_scalar_parameter_value(key, params[key])
            u.RenderingLibrary.clear_render_target2d(world, rt, u.LinearColor(.9, .8, .7, .6))
            u.RenderingLibrary.draw_material_to_render_target(world, rt, mid)
            pixels = u.RenderingLibrary.read_render_target_raw(world, rt, False)
            assert len(pixels) == 64
            expected = reference(sources[material['source_material']], params)
            errors = [abs(a-b) for px in pixels for a,b in zip((px.r,px.g,px.b),expected)]
            maximum = max(errors)
            row = {'material': material['source_material'], 'inputs': params, 'expected_rgb': expected,
                   'actual_rgb': [pixels[0].r,pixels[0].g,pixels[0].b], 'max_error': maximum,
                   'ok': all(math.isfinite(e) for e in errors) and maximum <= 2e-6}
            REPORT['samples'].append(row)
    REPORT['ok'] = all(row['ok'] for row in REPORT['samples']) and len(REPORT['samples']) == 27


def tick(delta):
    if STATE.get('done'): return
    world = None
    try:
        world = next((i.get_world() for i in u.ObjectIterator(u.GameInstance)
                      if not i.get_name().startswith('Default__') and i.get_world()), None)
        if not world:
            if time.monotonic()-STATE['started'] > 60: raise RuntimeError('No game world')
            return
        u.AutomationLibrary.finish_loading_before_screenshot()
        run(world)
    except Exception:
        REPORT['error'] = traceback.format_exc()
    finally:
        if world or REPORT.get('error'):
            STATE['done'] = True
            REPORT['protected_unchanged'] = all(Path(p).is_file() and sha(p)==h for p,h in before.items())
            REPORT['ok'] = REPORT['ok'] and REPORT['protected_unchanged']
            (RUN / 'numeric_readback.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')
            print('MAOU_NUMERIC_READBACK', REPORT['ok'])
            u.unregister_slate_post_tick_callback(STATE['handle'])
            u.SystemLibrary.quit_editor()


STATE['handle'] = u.register_slate_post_tick_callback(tick)
