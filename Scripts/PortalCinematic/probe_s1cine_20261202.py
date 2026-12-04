"""Read-only probe for the 2026-12-02 Stage1 portal re-direction (saves nothing)."""
import json
import traceback
from pathlib import Path

import unreal as u

OUT = Path(u.Paths.project_dir()) / 'Saved/PortalCinematic/probe_s1cine_20261202.json'
TICKS = u.MovieSceneTimeUnit.TICK_RESOLUTION
rep = {}


def keys(ch, n=60):
    try:
        ks = [(k.get_time(TICKS).frame_number.value / 800., str(k.get_value())) for k in ch.get_keys()]
    except Exception as ex:
        return str(ex)[:100]
    d = None
    try:
        d = str(ch.get_default()) if ch.has_default() else None
    except Exception:
        pass
    return {'name': str(ch.get_name()), 'default': d, 'n': len(ks), 'keys': ks[:n]}


try:
    lvl = u.get_editor_subsystem(u.LevelEditorSubsystem)
    assert lvl.load_level('/Game/Maps/Stage1')
    actors = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    for a in actors:
        cn = a.get_class().get_name()
        if cn in ('BP_Stage1PortalPresentation_C', 'BP_Stage1PortalExit_C') or 'Door' in a.get_actor_label() or 'Leaf' in a.get_actor_label() \
                or 'MagicCorridor' in a.get_actor_label():
            p, r = a.get_actor_location(), a.get_actor_rotation()
            row = {'class': cn, 'loc': [p.x, p.y, p.z], 'rot': [r.roll, r.pitch, r.yaw], 'scale': str(a.get_actor_scale3d())}
            if cn.startswith('BP_Stage1Portal'):
                comps = []
                for c in a.get_components_by_class(u.SceneComponent):
                    cl = c.get_world_location()
                    e = {'name': c.get_name(), 'class': c.get_class().get_name(), 'loc': [cl.x, cl.y, cl.z]}
                    if isinstance(c, u.PrimitiveComponent) and hasattr(c, 'get_materials'):
                        mats = []
                        for m in c.get_materials():
                            if not m:
                                continue
                            mm = {'path': m.get_path_name()}
                            try:
                                mm['scalars'] = [str(x) for x in u.MaterialEditingLibrary.get_scalar_parameter_names(m)]
                            except Exception as ex:
                                mm['scalars'] = str(ex)[:80]
                            mats.append(mm)
                        e['mats'] = mats
                    if isinstance(c, u.LightComponent):
                        e['intensity'] = c.get_editor_property('intensity')
                        e['mobility'] = str(c.get_editor_property('mobility'))
                        try:
                            e['radius'] = c.get_editor_property('attenuation_radius')
                        except Exception:
                            pass
                    if isinstance(c, u.BoxComponent):
                        x = c.get_scaled_box_extent()
                        e['extent'] = [x.x, x.y, x.z]
                    comps.append(e)
                row['comps'] = comps
                for prop in ('CinematicTimeout', 'MinimumInteriorDepth'):
                    try:
                        row[prop] = a.get_editor_property(prop)
                    except Exception:
                        pass
            rep.setdefault('actors', {})[a.get_actor_label()] = row
    seq = u.load_asset('/Game/Cinematics/Stage1/Portal/LS_Stage1_PortalExit')
    rep['end'] = seq.get_playback_end()
    b_rows = {}
    for b in seq.get_bindings():
        row = {'tags': [str(t) for t in b.get_binding_tags()], 'tracks': []}
        try:
            row['parent'] = b.get_parent().get_name()
        except Exception:
            pass
        for t in b.get_tracks():
            tr = {'class': t.get_class().get_name(), 'sections': []}
            try:
                tr['prop'] = str(t.get_property_name())
            except Exception:
                pass
            for s in t.get_sections():
                sr = {'range': [s.get_start_frame(), s.get_end_frame()],
                      'ease_in': u.MovieSceneSectionEasingExtensions.get_ease_in_duration(s) if hasattr(u, 'MovieSceneSectionEasingExtensions') else None}
                if b.get_name() in ('BP_Cat_Player',) or 'Door' in b.get_name() or 'Leaf' in b.get_name() or tr['class'] != 'MovieScene3DTransformTrack':
                    sr['channels'] = [keys(c, 30) for c in s.get_all_channels()]
                tr['sections'].append(sr)
            row['tracks'].append(tr)
        b_rows[b.get_name()] = row
    rep['bindings'] = b_rows
    p = u.MovieSceneSkeletalAnimationParams()
    rep['anim_params'] = [n for n in dir(p) if not n.startswith('_')]
    for path in ('/Game/Characters/BlackCat/Refine_20261125/AN_BlackCat_CautiousWalk', '/Game/Characters/BlackCat/Refine_20261125/AN_BlackCat_Idle',
                 '/Game/Cinematics/Stage1/Portal/PortalCine20261202/AN_PortalCine_EarTwitch',
                 '/Game/Cinematics/Stage1/Portal/PortalCine20261202/AN_PortalCine_DoorStartle',
                 '/Game/Cinematics/Stage1/Portal/PortalCine20261202/AN_PortalCine_PawFlinch'):
        if u.EditorAssetLibrary.does_asset_exist(path):
            a = u.load_asset(path)
            rep.setdefault('clips', {})[path] = {'len': a.get_editor_property('sequence_length'), 'skeleton': a.get_editor_property('skeleton').get_path_name()}
        else:
            rep.setdefault('clips', {})[path] = None
    mesh = u.load_asset('/Game/Characters/BlackCat/Refine_20261125/SK_BlackCat_Refine')
    rep['mesh_skeleton'] = mesh.get_editor_property('skeleton').get_path_name()
    rep['ok'] = True
except Exception:
    rep['error'] = traceback.format_exc()
OUT.write_text(json.dumps(rep, indent=1, default=str), encoding='utf-8')
print('PORTALCINE_PROBE_DONE', rep.get('ok'), str(rep.get('error'))[-800:])
