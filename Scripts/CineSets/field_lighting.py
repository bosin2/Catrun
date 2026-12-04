"""Cine_Field night/day lighting rigs (2026-12-02).

Two actor folders: Lighting/Night and Lighting/Day. set_mode(world, 'night'|'day') turns one rig on and the other off by
setting component visibility + actor hidden-in-game (+ PostProcessVolume.enabled). Works in the editor (then save) and at
runtime (-game / MRQ preview). In a Level Sequence, key the same thing with each actor's Visibility track or call set_mode
from a Python/BP event; the saved map has Night active.

Values are first-pass look-dev numbers, tuned from screenshots; not a final grade.
"""
import unreal as u

NIGHT, DAY = 'Lighting/Night', 'Lighting/Day'
TAG = 'CineField20261202'


def _pp(volume, pairs):
    s = volume.get_editor_property('settings')
    for k, v in pairs:
        s.set_editor_property(k, v)
        try:
            s.set_editor_property('override_' + k, True)
        except Exception:
            pass
    volume.set_editor_property('settings', s)
    volume.set_editor_property('unbound', True)


def build(world, finish, rain_mesh):
    A = u.get_editor_subsystem(u.EditorActorSubsystem)

    def spawn(cls, label, folder, loc=(0, 0, 0), rot=(0, 0, 0)):
        a = A.spawn_actor_from_class(cls, u.Vector(*loc), u.Rotator(*rot))
        finish(a, label, folder)
        return a

    # ---------------- NIGHT: deep navy / blue-grey, black height fog, rain, lantern (placed by caller), lightning
    moon = spawn(u.DirectionalLight, 'Night_MoonKey', NIGHT, (0, 0, 800), (-38, 145, 0))   # rotator(pitch,yaw,roll) order in u.Rotator is (roll, pitch, yaw)!
    moon.set_actor_rotation(u.Rotator(roll=0, pitch=-38, yaw=145), False)
    mc = moon.light_component
    mc.set_editor_property('intensity', 0.9)
    mc.set_editor_property('light_color', u.Color(r=120, g=150, b=215, a=255))
    mc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)

    rim = spawn(u.DirectionalLight, 'Night_BackRim', NIGHT, (0, 0, 820))
    rim.set_actor_rotation(u.Rotator(roll=0, pitch=-18, yaw=-20), False)
    rc = rim.light_component
    rc.set_editor_property('intensity', 0.55); rc.set_editor_property('light_color', u.Color(r=110, g=135, b=190, a=255))
    rc.set_editor_property('cast_shadows', False); rc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    try:
        rc.set_editor_property('forward_shading_priority', 0)
    except Exception:
        pass

    bolt = spawn(u.DirectionalLight, 'Night_Lightning', NIGHT, (0, 0, 860))
    bolt.set_actor_rotation(u.Rotator(roll=0, pitch=-55, yaw=-150), False)
    bc = bolt.light_component
    bc.set_editor_property('intensity', 0.0)          # key 0 -> ~25 -> 0 at 4.2 s in the sequence
    bc.set_editor_property('light_color', u.Color(r=200, g=215, b=255, a=255))
    bc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    bolt.tags = list(bolt.tags) + [u.Name('LightningKeyIntensity25')]

    nsky = spawn(u.SkyLight, 'Night_SkyLight', NIGHT, (0, 0, 600))
    sc = nsky.light_component
    sc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    sc.set_editor_property('real_time_capture', True)
    sc.set_editor_property('intensity', 1.0)
    sc.set_editor_property('lower_hemisphere_is_black', True)

    nfog = spawn(u.ExponentialHeightFog, 'Night_BlackHeightFog', NIGHT, (0, 0, -60))
    fc = nfog.component
    for k, v in (('fog_density', .22), ('fog_height_falloff', .18), ('start_distance', 280.),
                 ('fog_inscattering_luminance', u.LinearColor(.004, .006, .013, 1)),
                 ('directional_inscattering_luminance', u.LinearColor(.01, .013, .025, 1)),
                 ('fog_max_opacity', 1.0)):
        try:
            fc.set_editor_property(k, v)
        except Exception as ex:
            print('CINESET_FOG_WARN', k, ex)

    npp = spawn(u.PostProcessVolume, 'Night_PostProcess', NIGHT)
    _pp(npp, [('auto_exposure_method', u.AutoExposureMethod.AEM_MANUAL), ('auto_exposure_apply_physical_camera_exposure', False),
              ('auto_exposure_bias', 1.5), ('white_temp', 7600.), ('color_saturation', u.Vector4(.75, .82, 1., 1.)),
              ('bloom_intensity', .5), ('vignette_intensity', .55), ('film_grain_intensity', .12)])

    rain = u.get_editor_subsystem(u.EditorActorSubsystem).spawn_actor_from_class(u.StaticMeshActor, u.Vector(0, 0, 0), u.Rotator(0, 0, 0))
    r = rain.static_mesh_component
    r.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    r.set_static_mesh(rain_mesh); r.set_collision_profile_name('NoCollision'); r.set_editor_property('cast_shadow', False)
    finish(rain, 'Night_RainStreaks', NIGHT)

    # ---------------- DAY: bright, white fog eating the edges, slightly over-exposed
    sun = spawn(u.DirectionalLight, 'Day_Sun', DAY, (0, 0, 800))
    sun.set_actor_rotation(u.Rotator(roll=0, pitch=-38, yaw=150), False)
    dc = sun.light_component
    dc.set_editor_property('intensity', 8.0); dc.set_editor_property('light_color', u.Color(r=255, g=244, b=225, a=255))
    dc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)

    dsky = spawn(u.SkyLight, 'Day_SkyLight', DAY, (0, 0, 620))
    dsc = dsky.light_component
    dsc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    dsc.set_editor_property('real_time_capture', True); dsc.set_editor_property('intensity', 1.6)

    dfog = spawn(u.ExponentialHeightFog, 'Day_WhiteHeightFog', DAY, (0, 0, -60))
    dfc = dfog.component
    for k, v in (('fog_density', .16), ('fog_height_falloff', .2), ('start_distance', 450.),
                 ('fog_inscattering_luminance', u.LinearColor(2.6, 2.65, 2.7, 1)),
                 ('directional_inscattering_luminance', u.LinearColor(1.2, 1.15, 1.0, 1)), ('fog_max_opacity', 1.0)):
        try:
            dfc.set_editor_property(k, v)
        except Exception as ex:
            print('CINESET_FOG_WARN', k, ex)

    dpp = spawn(u.PostProcessVolume, 'Day_PostProcess', DAY)
    _pp(dpp, [('auto_exposure_method', u.AutoExposureMethod.AEM_MANUAL), ('auto_exposure_apply_physical_camera_exposure', False),
              ('auto_exposure_bias', .6), ('bloom_intensity', 1.4), ('bloom_threshold', .6), ('white_temp', 6200.),
              ('vignette_intensity', .1), ('color_saturation', u.Vector4(1., 1., 1., 1.))])


def _actors(world, folder):
    out = []
    for a in u.GameplayStatics.get_all_actors_of_class(world, u.Actor):
        try:
            if str(a.get_folder_path()) == folder:
                out.append(a)
        except Exception:
            pass
    return out


def _by_label_prefix(world, prefix):
    """Runtime (-game) worlds have no folders: fall back to label/name prefixes."""
    out = []
    for a in u.GameplayStatics.get_all_actors_of_class(world, u.Actor):
        try:
            name = a.get_actor_label()
        except Exception:
            name = a.get_name()
        if name.startswith(prefix):
            out.append(a)
    return out


def _switch(actors, on):
    for a in actors:
        try:
            a.set_actor_hidden_in_game(not on)
        except Exception:
            pass
        for c in a.get_components_by_class(u.SceneComponent):
            c.set_visibility(on, False)
        if isinstance(a, u.PostProcessVolume):
            a.set_editor_property('enabled', on)
        try:
            a.set_is_temporarily_hidden_in_editor(not on)
        except Exception:
            pass


def set_mode(world, mode):
    assert mode in ('night', 'day')
    night = _actors(world, NIGHT) or _by_label_prefix(world, 'Night_') + _by_label_prefix(world, 'Lantern_')
    day = _actors(world, DAY) or _by_label_prefix(world, 'Day_')
    _switch(night, mode == 'night'); _switch(day, mode == 'day')
    # Only the explicitly tagged ground candidate changes material with time of day.
    # The shared parent, actors, lights and all untagged materials are untouched.
    for a in u.GameplayStatics.get_all_actors_of_class(world, u.StaticMeshActor):
        c = a.static_mesh_component
        prefix = 'CineFieldGround' + mode.title() + '='
        paths = [str(t)[len(prefix):] for t in c.get_editor_property('component_tags') if str(t).startswith(prefix)]
        if paths:
            assert len(paths) == 1 and paths[0].startswith('/Game/Cinematics/Sets/CineField/')
            material = u.load_asset(paths[0])
            assert material is not None
            c.set_material(0, material)
            assert c.get_material(0) == material
    return len(night), len(day)
