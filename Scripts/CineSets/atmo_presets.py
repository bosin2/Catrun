"""Cine_Field atmosphere presets (fog + night back-rim only). Pure data + an apply() usable at runtime (-game preview,
no save) and in the editor (tune_field_atmosphere.py, saved). 2026-12-02, Claude.

Critique of fieldbg_film01 that these answer:
  day   - fog .16 starting at 4.5 m turns the 20 m woodland, 30 m+ ridges and the sky into one milky sheet: no layer
          separation. -> start the haze behind the acting area (9-14 m), thin it so each layer is a step lighter,
          tint it slightly blue (aerial perspective), keep enough density that the sky (no sky actor) stays white.
  night - fog colour ~.004-.013 is darker than the trees, so distance makes layers DARKER and they merge with the
          sky. -> a faint moonlit blue haze (inscattering ~.012-.02) so each farther layer is lifted a little and
          crowns read as dark silhouettes; stronger back rim (already aimed from the woods toward the cameras).
Lantern, moon key, rain, post-process, cameras, characters: untouched.
"""
import unreal as u

BASE = {   # saved values before this patch (field_lighting.py after the 2nd field pass)
    'day_base':   {'fog': ('Day_WhiteHeightFog', dict(density=.16, falloff=.2, start=450., inscat=(2.6, 2.65, 2.7)))},
    'night_base': {'fog': ('Night_BlackHeightFog', dict(density=.22, falloff=.18, start=280., inscat=(.004, .006, .013), dirinscat=(.01, .013, .025))),
                   'rim': ('Night_BackRim', .55)},
}
PRESETS = dict(BASE)
PRESETS.update({
    'D1': {'fog': ('Day_WhiteHeightFog', dict(density=.08, falloff=.2, start=1100., inscat=(2.3, 2.45, 2.7)))},
    'D2': {'fog': ('Day_WhiteHeightFog', dict(density=.06, falloff=.12, start=1400., inscat=(2.2, 2.4, 2.75)))},
    'D3': {'fog': ('Day_WhiteHeightFog', dict(density=.10, falloff=.2, start=900., inscat=(2.4, 2.5, 2.7)))},
    'N1': {'fog': ('Night_BlackHeightFog', dict(density=.12, falloff=.18, start=600., inscat=(.012, .018, .036), dirinscat=(.02, .026, .05))),
           'rim': ('Night_BackRim', 1.0)},
    'N2': {'fog': ('Night_BlackHeightFog', dict(density=.09, falloff=.15, start=800., inscat=(.02, .028, .055), dirinscat=(.03, .035, .06))),
           'rim': ('Night_BackRim', 1.3)},
    # N3 (added after atmo_preview01): N1 was nearly identical to night_base; the woods need a visibly lighter blue
    # moonlit haze BEHIND them to read as silhouettes. Lantern pool / moon key / exposure untouched.
    'N3': {'fog': ('Night_BlackHeightFog', dict(density=.08, falloff=.15, start=900., inscat=(.04, .055, .11), dirinscat=(.05, .06, .10))),
           'rim': ('Night_BackRim', 1.6)},
})
DAY_KEYS = ('day_base', 'D1', 'D2', 'D3')
NIGHT_KEYS = ('night_base', 'N1', 'N2', 'N3')


def _set(c, setter, prop, value):
    """Runtime-safe: prefer the BlueprintCallable setter (pushes render state), fall back to the property."""
    fn = getattr(c, setter, None)
    if fn:
        fn(value)
    else:
        c.set_editor_property(prop, value)


def apply(actors_by_label, key):
    """actors_by_label: {label: actor}. Returns the list of (label, field) actually written."""
    p = PRESETS[key]; done = []
    if 'fog' in p:
        lab, f = p['fog']; c = actors_by_label[lab].component
        _set(c, 'set_fog_density', 'fog_density', f['density']); done.append((lab, 'density'))
        _set(c, 'set_fog_height_falloff', 'fog_height_falloff', f['falloff']); done.append((lab, 'falloff'))
        _set(c, 'set_start_distance', 'start_distance', f['start']); done.append((lab, 'start'))
        _set(c, 'set_fog_inscattering_color', 'fog_inscattering_luminance', u.LinearColor(*f['inscat'], 1.)); done.append((lab, 'inscat'))
        if 'dirinscat' in f:
            _set(c, 'set_directional_inscattering_color', 'directional_inscattering_luminance', u.LinearColor(*f['dirinscat'], 1.))
            done.append((lab, 'dirinscat'))
    if 'rim' in p:
        lab, inten = p['rim']
        actors_by_label[lab].light_component.set_intensity(inten); done.append((lab, 'intensity'))
    return done
