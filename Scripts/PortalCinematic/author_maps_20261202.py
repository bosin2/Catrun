"""Map edits for the 2026-12-02 portal re-direction (one NullRHI commandlet; backups are taken by the launcher).

Stage1 (and SoundTest_Stage1 if it carries the same corridor set):
  - corridor extended by two 200 cm cells (-615 .. -1015): the cell-3 pieces are duplicated at -200 / -400 as _4 / _5
  - DarkEnd, the portal presentation actor and the three BlackMist planes move -400 cm (portal -373.1 -> -773.1)
  - the exit director / trigger stay where they are (trigger already starts at the corridor threshold, y = -15)
Stage2 (and SoundTest_Stage2 if affected):
  - S2_Gate_11_Bars goes back to its frame (y 3210). On 11/28 only the bars were dragged to y 3920, in front of the
    arrival portal, while S2_Gate_11_Frame stayed at 3225 - which also left puzzle C's gate empty.
Idempotent: a map that already has the _5 cells / the bars at 3210 is left alone.
"""
import json
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
OUT = ROOT / 'Saved/PortalCinematic'
LEVEL = u.get_editor_subsystem(u.LevelEditorSubsystem)
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
SHIFT = -400.
CELL = ('WallWest_3', 'WallEast_3', 'Floor_3', 'FloorBase_3', 'Ceiling_3', 'CeilingUnderside_3',
        'WestOuterShade_3', 'EastOuterShade_3')
MOVE = ('S1_MagicCorridor_DarkEnd', 'S1_MagicCorridor_BlackMist_1', 'S1_MagicCorridor_BlackMist_2', 'S1_MagicCorridor_BlackMist_3')
PORTAL_CLASS = 'BP_Stage1PortalPresentation_C'


def dirty():
    return sorted(p.get_path_name() for p in (*u.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
                                              *u.EditorLoadingAndSavingUtils.get_dirty_map_packages()))


def v3(p):
    return [round(p.x, 2), round(p.y, 2), round(p.z, 2)]


def by_label(actors):
    out = {}
    for a in actors:
        out.setdefault(a.get_actor_label(), []).append(a)
    return out


def clone(src, dy):
    """Spawn a StaticMeshActor copying mesh, materials, transform (+dy), collision, shadow flags, tags.
    (EditorActorSubsystem.duplicate_actor crashes in the NullRHI commandlet.)"""
    assert src.get_class() == u.StaticMeshActor.static_class(), src.get_class().get_name()
    sc = src.static_mesh_component
    p, r = src.get_actor_location(), src.get_actor_rotation()
    a = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(p.x, p.y + dy, p.z), r)
    assert a
    c = a.static_mesh_component
    c.set_editor_property('mobility', sc.get_editor_property('mobility'))
    c.set_static_mesh(sc.get_editor_property('static_mesh'))
    for i, m in enumerate(sc.get_materials()):
        c.set_material(i, m)
    a.set_actor_scale3d(src.get_actor_scale3d())
    c.set_collision_profile_name(sc.get_collision_profile_name())
    for prop in ('cast_shadow', 'generate_overlap_events', 'can_character_step_up_on', 'hidden_in_game', 'visible'):
        try:
            c.set_editor_property(prop, sc.get_editor_property(prop))
        except Exception:
            pass
    a.tags = list(src.tags)
    return a


def stage1(pkg):
    assert LEVEL.load_level(pkg), pkg
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    actors = ACT.get_all_level_actors()
    L = by_label(actors)
    if 'S1_MagicCorridor_DarkEnd' not in L:
        return {'skipped': 'no corridor set'}
    if 'S1_MagicCorridor_Floor_5' in L:
        portal = [a for a in actors if a.get_class().get_name() == PORTAL_CLASS]
        return {'skipped': 'already extended', 'portal': [v3(a.get_actor_location()) for a in portal]}
    rep = {'added': [], 'moved': {}}
    for suffix in CELL:
        src = L['S1_MagicCorridor_' + suffix]
        assert len(src) == 1, suffix
        src = src[0]
        for k, n in ((1, 4), (2, 5)):
            dup = clone(src, -200. * k)
            dup.set_actor_label('S1_MagicCorridor_' + suffix[:-1] + str(n))
            dup.set_folder_path(src.get_folder_path())
            rep['added'].append([dup.get_actor_label(), v3(dup.get_actor_location())])
    portal = [a for a in actors if a.get_class().get_name() == PORTAL_CLASS]
    assert len(portal) == 1, portal
    for a in [L[n][0] for n in MOVE] + portal:
        before = a.get_actor_location()
        a.set_actor_location(u.Vector(before.x, before.y + SHIFT, before.z), False, False)
        rep['moved'][a.get_actor_label()] = [v3(before), v3(a.get_actor_location())]
    assert LEVEL.save_current_level(), pkg
    return rep


def stage2(pkg):
    assert LEVEL.load_level(pkg), pkg
    L = by_label(ACT.get_all_level_actors())
    bars, frame = L.get('S2_Gate_11_Bars'), L.get('S2_Gate_11_Frame')
    if not bars or not frame:
        return {'skipped': 'no gate 11'}
    bars, frame = bars[0], frame[0]
    b, f = bars.get_actor_location(), frame.get_actor_location()
    rep = {'bars_before': v3(b), 'frame': v3(f)}
    if abs(b.y - 3210.) < .5:
        rep['skipped'] = 'bars already in frame'
        return rep
    assert abs(b.y - 3920.) < .5 and abs(f.y - 3225.) < .5 and abs(b.x - 1375.) < .5, rep
    bars.set_actor_location(u.Vector(1375., 3210., b.z), False, False)
    rep['bars_after'] = v3(bars.get_actor_location())
    assert LEVEL.save_current_level(), pkg
    return rep


rep = {'success': False}
try:
    assert not dirty(), dirty()
    for pkg in ('/Game/Maps/Stage1', '/Game/Maps/SoundTest_Stage1'):
        if u.EditorAssetLibrary.does_asset_exist(pkg):
            rep[pkg] = stage1(pkg)
    for pkg in ('/Game/Maps/Stage2', '/Game/Maps/SoundTest_Stage2'):
        if u.EditorAssetLibrary.does_asset_exist(pkg):
            rep[pkg] = stage2(pkg)
    rep['dirty_after'] = dirty()
    rep['success'] = not rep['dirty_after']
except Exception:
    rep['error'] = traceback.format_exc()
(OUT / 'author_maps_20261202.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
print('PORTALCINE_MAPS', rep['success'], str(rep.get('error'))[-1500:])
