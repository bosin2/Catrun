"""NO-SAVE -game d3d12 preview of atmosphere presets on Cine_Field (2026-12-02, Claude).
  run.ps1 -Mode film -Script film_atmo_variants.py -Label atmo_preview01 -Map /Game/Maps/Cinematic/Cine_Field
Shoots CAM_Set_Overview, CAM_EA_FieldDay_CatByRock, CAM_O_C05_SideMedium for every day preset (day_base, D1-D3) and
night preset (night_base, N1, N2): 21 PNGs in <run>/shots/<preset>__<camera>.png. Values only change in the running
game world; nothing is saved. Pick one day + one night preset, then run tune_field_atmosphere.py to save them.
"""
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import field_lighting as fl  # noqa: E402
import atmo_presets as ap    # noqa: E402

RUN = Path(os.environ['CINESET_RUN']); SHOTS = RUN / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
GS = u.GameplayStatics
SETTLE = 60
CAMS = ('CAM_Set_Overview', 'CAM_EA_FieldDay_CatByRock', 'CAM_O_C05_SideMedium')
SELECTED = tuple(k.strip() for k in os.environ.get('CINE_ATMO_PRESETS', ','.join(ap.DAY_KEYS + ap.NIGHT_KEYS)).split(',') if k.strip())
assert SELECTED and len(set(SELECTED)) == len(SELECTED) and all(k in ap.PRESETS for k in SELECTED)
VERIFY_SAVED = os.environ.get('CINE_ATMO_VERIFY_SAVED') == '1'
PROJECT = Path(u.Paths.project_dir()).resolve()
MAP_FILE = PROJECT / 'Content/Maps/Cinematic/Cine_Field.umap'
MAP_SHA = hashlib.sha256(MAP_FILE.read_bytes()).hexdigest()
S = {'phase': 'boot', 'start': time.monotonic(), 'rows': [], 'last_game': None}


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


def label(a):
    try:
        return a.get_actor_label()
    except Exception:
        return a.get_name()


def save(error=None):
    after = hashlib.sha256(MAP_FILE.read_bytes()).hexdigest()
    if after != MAP_SHA:
        error = (error or '') + '\nSaved map changed during no-save preview'
    (RUN / 'atmo_report.json').write_text(json.dumps({'error': error, 'rows': S['rows'],
        'map_sha256_before': MAP_SHA, 'map_sha256_after': after, 'map_unchanged': after == MAP_SHA,
        'selected_presets': SELECTED, 'verified_saved_values_without_applying': VERIFY_SAVED}, indent=1, default=str), encoding='utf8')


def readback(key):
    p = ap.PRESETS[key]
    result = {}
    if 'fog' in p:
        lab, expected = p['fog']
        c = S['actors'][lab].component
        for name, prop in (('density', 'fog_density'), ('falloff', 'fog_height_falloff'), ('start', 'start_distance')):
            value = float(c.get_editor_property(prop))
            assert abs(value - expected[name]) < 1e-4, (key, name, value)
            result[name] = value
        for name, prop in (('inscat', 'fog_inscattering_luminance'), ('dirinscat', 'directional_inscattering_luminance')):
            if name in expected:
                color = c.get_editor_property(prop)
                value = (color.r, color.g, color.b)
                assert all(abs(a-b) < 1e-5 for a,b in zip(value, expected[name])), (key, name, value)
                result[name] = value
    if 'rim' in p:
        lab, expected = p['rim']
        result['rim'] = float(S['actors'][lab].light_component.get_editor_property('intensity'))
        assert abs(result['rim'] - expected) < 1e-5
    ground = S['actors'].get('Field_Ground')
    if ground:
        c = ground.static_mesh_component
        tags = list(map(str, c.get_editor_property('component_tags')))
        if any(t.startswith('CineFieldGroundNight=') for t in tags):
            mode = 'night' if key in ap.NIGHT_KEYS else 'day'
            prefix = 'CineFieldGround' + mode.title() + '='
            path, = [t[len(prefix):] for t in tags if t.startswith(prefix)]
            m = c.get_material(0)
            assert m.get_path_name().split('.')[0] == path
            result['ground_material'] = m.get_path_name()
            if isinstance(m, u.MaterialInstanceConstant):
                result['ground_tint'] = list(u.MaterialEditingLibrary.get_material_instance_vector_parameter_value(m, 'Tint').to_tuple())
            else:
                result['ground_tint'] = list(u.MaterialEditingLibrary.get_material_default_vector_parameter_value(m, 'Tint').to_tuple())
    return result


def tick(dt):
    try:
        if S['phase'] == 'shutdown':
            if time.monotonic() - S['t'] > 3:
                u.unregister_slate_post_tick_callback(S['h'])
                u.SystemLibrary.quit_game(game_world(), None, u.QuitPreference.QUIT, False)
            return
        assert time.monotonic() - S['start'] < 1800, 'timeout'
        w = game_world()
        if not w:
            return
        pc = GS.get_player_controller(w, 0)
        if not pc:
            return
        g = GS.get_time_seconds(w)
        if g == S['last_game']:
            return
        S['last_game'] = g
        if S['phase'] == 'boot':
            if g < 4:
                return
            assert w.get_path_name().startswith('/Game/Maps/Cinematic/Cine_Field.'), w.get_path_name()
            assert '-d3d12' in u.SystemLibrary.get_command_line().lower()
            assert (PROJECT / 'Saved/ClaudeParallel/editor.lock/owner.txt').is_file()
            S['actors'] = {label(a): a for a in GS.get_all_actors_of_class(w, u.Actor)}
            cams = {c: S['actors'][c] for c in CAMS}
            S['queue'] = [(k, 'day' if k in ap.DAY_KEYS else 'night', c) for k in SELECTED for c in CAMS]
            S['cams'] = cams; S['i'] = 0; S['f'] = 0; S['phase'] = 'shoot'
            print('CINESET_ATMO_QUEUE', len(S['queue']))
            return
        key, mode, cam = S['queue'][S['i']]
        if S['f'] == 0:
            fl.set_mode(w, mode)
            done = [] if VERIFY_SAVED else ap.apply(S['actors'], key)
            pc.set_view_target_with_blend(S['cams'][cam], 0.)
            S['rows'].append({'preset': key, 'mode': mode, 'cam': cam, 'written': done})
        S['f'] += 1
        if S['f'] == SETTLE:
            f = str(SHOTS / f'{key}__{cam}.png').replace('\\', '/')
            assert not Path(f).exists(), 'screenshot already exists'
            assert pc.get_view_target() == S['cams'][cam], 'requested camera lost view ownership'
            S['rows'][-1]['readback'] = readback(key)
            S['rows'][-1]['view_target'] = label(pc.get_view_target())
            u.SystemLibrary.execute_console_command(w, f'HighResShot 1 filename="{f}"', pc)
            S['rows'][-1]['file'] = f
        if S['f'] >= SETTLE + 8:
            path = Path(S['rows'][-1]['file'])
            raw = path.read_bytes() if path.is_file() else b''
            complete = raw.startswith(b'\x89PNG\r\n\x1a\n') and raw.endswith(b'IEND\xaeB`\x82')
            if not complete and S['f'] < SETTLE + 40:
                return
            assert complete, f'incomplete screenshot: {path}'
            S['rows'][-1]['png_sha256'] = hashlib.sha256(raw).hexdigest()
            S['i'] += 1; S['f'] = 0
            if S['i'] >= len(S['queue']):
                S['phase'] = 'shutdown'; S['t'] = time.monotonic(); save(); print('CINESET_ATMO_DONE', len(S['rows']))
    except Exception:
        S['phase'] = 'shutdown'; S['t'] = time.monotonic()
        save(traceback.format_exc()); print('CINESET_ATMO_FAIL', traceback.format_exc())


S['h'] = u.register_slate_post_tick_callback(tick)
