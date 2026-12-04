"""Stage1 portal look capture (editor world, SceneCapture2D, saves no package). 2026-12-02 portal FX work.

Run by run_editor_fx.ps1 -Mode fxcapture (UnrealEditor -RenderOffscreen -d3d12 /Game/Maps/Stage1 -ExecCmds "py <this>").
Spawns a transient SceneCapture2D, captures a few fixed views at increasing wait times (shader warm-up), writes PNGs to
Saved/PortalCinematic/FX/<label>/ and prints PORTALCINE_CAPTURE_DONE. The map is never saved (process is killed).
"""
import json
import os
import time
import traceback
from pathlib import Path

import unreal as u

LABEL = os.environ.get('CATRUN_FX_LABEL', 'fx')
OUT = Path(u.Paths.project_dir()) / 'Saved/PortalCinematic/FX' / LABEL
OUT.mkdir(parents=True, exist_ok=True)
ED = u.get_editor_subsystem(u.UnrealEditorSubsystem)
MATLIB = getattr(u, 'KismetMaterialLibrary', None) or getattr(u, 'MaterialLibrary')
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
# portal actor (101, -773.1, -0.8) yaw 180 -> its front (local -Y) faces world +Y
VIEWS = {
    'front': ((100., -400., 95.), (2., -90., 0.), 72.),
    'diag': ((25., -520., 165.), (-11., -74.3, 0.), 72.),
    'close': ((100., -600., 45.), (9., -90., 0.), 88.),
    'floor': ((160., -560., 210.), (-38., -103., 0.), 75.),
}
SHOTS_AT = (25., 70., 120.)
# Surface plane: v=1 at BP z=0 (portal base), v=0 at BP z=180; u=1 at BP +x. Paw 14 cm above base -> BP z 11.2 -> v 0.938
TOUCH_UV = (0.5, 0.938)
TOUCH_VIEWS = {  # ~1 m from the contact point (101, -773.1, 13.2), paw height
    'touch29face': ((188.5, -724.6, 20.), (-3.9, -151.0, 0.), 60.),   # 29 deg off the portal plane
    'touch29norm': ((149.5, -685.6, 20.), (-3.9, -119.0, 0.), 60.),   # 29 deg off the portal normal
}
STATE = {'t0': time.monotonic(), 'done': set(), 'cap': None, 'rt': None, 'log': [], 'handle': None, 'finished': False}


def setup(world):
    cap = ACT.spawn_actor_from_class(u.SceneCapture2D, u.Vector(0, 0, 0), u.Rotator(0, 0, 0), transient=True)
    comp = cap.get_component_by_class(u.SceneCaptureComponent2D)
    rt = u.RenderingLibrary.create_render_target2d(world, 1280, 720, u.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
    comp.set_editor_property('texture_target', rt)
    comp.set_editor_property('capture_source', u.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
    comp.set_editor_property('capture_every_frame', False)
    comp.set_editor_property('capture_on_movement', False)
    STATE.update(cap=cap, comp=comp, rt=rt)
    portal = [a for a in ACT.get_all_level_actors() if a.get_class().get_name() == 'BP_Stage1PortalPresentation_C']
    STATE['log'].append({'portal': [[a.get_actor_location().x, a.get_actor_location().y, a.get_actor_location().z] for a in portal]})
    for a in portal:
        rows = {}
        for c in a.get_components_by_class(u.SceneComponent):
            r = {'cls': c.get_class().get_name(), 'vis': c.is_visible(), 'hig': c.get_editor_property('hidden_in_game')}
            if isinstance(c, u.StaticMeshComponent):
                r['mats'] = [c.get_material(i).get_name() if c.get_material(i) else None for i in range(c.get_num_materials())]
            if isinstance(c, u.LightComponent):
                r['intensity'] = c.get_editor_property('intensity')
            rows[c.get_name()] = r
        STATE['log'].append({'components': rows})


def shoot(world, tag):
    for name, (loc, rot, fov) in VIEWS.items():
        STATE['cap'].set_actor_location_and_rotation(u.Vector(*loc), u.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]), False, False)
        STATE['comp'].set_editor_property('fov_angle', fov)
        STATE['comp'].capture_scene()
        u.RenderingLibrary.export_render_target(world, STATE['rt'], str(OUT).replace('\\', '/'), f'{name}_{tag}.png')
    STATE['log'].append({'shot': tag, 't': round(time.monotonic() - STATE['t0'], 1)})
    mpc = u.EditorAssetLibrary.load_asset('/Game/Cinematics/Stage1/Portal/PortalFX20261202/MPC_PortalFX') \
        if u.EditorAssetLibrary.does_asset_exist('/Game/Cinematics/Stage1/Portal/PortalFX20261202/MPC_PortalFX') else None
    if mpc and tag == 't%03d' % SHOTS_AT[-1]:
        loc, rot, fov = VIEWS['front']
        STATE['cap'].set_actor_location_and_rotation(u.Vector(*loc), u.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]), False, False)
        STATE['comp'].set_editor_property('fov_angle', fov)
        for e in (0.0, 0.5, 2.0, 2.5):
            MATLIB.set_scalar_parameter_value(world, mpc, 'PortalEnergy', e)
            STATE['comp'].capture_scene()
            u.RenderingLibrary.export_render_target(world, STATE['rt'], str(OUT).replace('\\', '/'), f'front_energy{e:.1f}.png')
        MATLIB.set_scalar_parameter_value(world, mpc, 'PortalEnergy', 1.0)
        STATE['log'].append({'energy_shots': [0.0, 0.5, 2.0, 2.5]})
        if TOUCH_UV is not None:
            MATLIB.set_vector_parameter_value(world, mpc, 'PortalTouchUV', u.LinearColor(TOUCH_UV[0], TOUCH_UV[1], 0.0, 0.0))
            for vname, (loc, rot, fov) in TOUCH_VIEWS.items():
                STATE['cap'].set_actor_location_and_rotation(u.Vector(*loc), u.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]), False, False)
                STATE['comp'].set_editor_property('fov_angle', fov)
                for tv in (0.0, 0.15, 0.35, 0.6):
                    MATLIB.set_scalar_parameter_value(world, mpc, 'PortalTouch', tv)
                    STATE['comp'].capture_scene()
                    u.RenderingLibrary.export_render_target(world, STATE['rt'], str(OUT).replace('\\', '/'), f'{vname}_touch{tv:.2f}.png')
            MATLIB.set_scalar_parameter_value(world, mpc, 'PortalTouch', 0.0)
            STATE['log'].append({'touch_shots': list(TOUCH_VIEWS), 'uv': TOUCH_UV})


def tick(dt):
    if STATE['finished']:
        return
    try:
        world = ED.get_editor_world()
        if not world or 'Stage1' not in world.get_name():
            if time.monotonic() - STATE['t0'] > 240:
                raise RuntimeError('Stage1 not loaded: %s' % (world.get_name() if world else None))
            return
        if STATE['cap'] is None:
            setup(world)
            STATE['t0'] = time.monotonic()
            return
        el = time.monotonic() - STATE['t0']
        for at in SHOTS_AT:
            if el >= at and at not in STATE['done']:
                STATE['done'].add(at)
                shoot(world, 't%03d' % at)
        if len(STATE['done']) == len(SHOTS_AT):
            finish(None)
    except Exception:
        finish(traceback.format_exc())


def finish(err):
    STATE['finished'] = True
    STATE['log'].append({'error': err})
    (OUT / 'capture_log.json').write_text(json.dumps(STATE['log'], indent=1), encoding='utf-8')
    if STATE['handle'] is not None:
        u.unregister_slate_post_tick_callback(STATE['handle'])
    print('PORTALCINE_CAPTURE_DONE', LABEL, str(err)[-500:], str(OUT))


STATE['handle'] = u.register_slate_post_tick_callback(tick)
