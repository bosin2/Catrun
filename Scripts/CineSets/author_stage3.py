"""Stage3 gate hall: opening C06 / ending placeholder cameras + Maou/cat markers (2026-12-02).
NullRHI commandlet. The launcher (stage3 mode) must have backed up Content/Maps/Stage3.umap first (checked below).

Adds only NEW actors in folder 'Cinematics/OpeningEnding', tagged CineSets20261202:
  - CineCameraActor  CAM_*  (no gameplay effect)
  - StaticMeshActor  CINE_MQ_* (Maou kneel marker)  hidden in game, no collision, no shadows
  - SkeletalMeshActor CINE_MQ_Cat (play cat mesh, untouched asset) hidden in game, no collision
Does not move/modify any existing actor. Re-runnable: removes only its own tagged actors first.

World layout (cm): final gate centre (-250, -4550), hall floor X -1000..500, Y -4600..-2750, gate wall faces +Y.
Marker spots are PROPOSALS for staging (cat 4.5 m inside the gate, Maou kneels 5 m further in), not decided numbers.
"""
import json
import os
import traceback
from pathlib import Path

import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
ROOT = Path(u.Paths.project_dir()).resolve()
TAG = 'CineSets20261202'
FOLDER = 'Cinematics/OpeningEnding'
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
report = {'actors': []}

GATE = (-250., -4550.)
CAT = (-250., -4000., 0.)
MAOU = (-250., -3500., 0.)


def finish(a, label):
    a.set_actor_label(label); a.set_folder_path(FOLDER)
    a.tags = list(a.tags) + [u.Name(TAG)]
    report['actors'].append({'label': label, 'class': a.get_class().get_name(), 'loc': [round(x, 1) for x in a.get_actor_location().to_tuple()],
                             'rot': [round(x, 1) for x in (a.get_actor_rotation().pitch, a.get_actor_rotation().yaw)]})


def cam(label, src, dst, focal, note):
    r = u.MathLibrary.find_look_at_rotation(u.Vector(*src), u.Vector(*dst))
    c = ACT.spawn_actor_from_class(u.CineCameraActor, u.Vector(*src), r)
    cc = c.get_cine_camera_component()
    cc.set_editor_property('current_focal_length', focal)
    fs = cc.get_editor_property('focus_settings')
    fs.set_editor_property('focus_method', u.CameraFocusMethod.MANUAL)
    fs.set_editor_property('manual_focus_distance', (u.Vector(*src) - u.Vector(*dst)).length())
    cc.set_editor_property('focus_settings', fs)
    cc.set_editor_property('current_aperture', 4.0)
    finish(c, label)
    report['actors'][-1]['note'] = note; report['actors'][-1]['focal'] = focal
    return c


def marker_static(mesh_path, label, loc, yaw):
    a = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(*loc), u.Rotator(roll=0, pitch=0, yaw=yaw))
    c = a.static_mesh_component
    c.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    c.set_static_mesh(u.load_asset(mesh_path))
    c.set_collision_profile_name('NoCollision')
    c.set_editor_property('cast_shadow', False)
    c.set_editor_property('can_character_step_up_on', u.CanBeCharacterBase.ECB_NO)
    a.set_actor_hidden_in_game(True)
    a.set_actor_enable_collision(False)
    finish(a, label)
    return a


def main():
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    assert world.get_path_name() == '/Game/Maps/Stage3.Stage3', world.get_path_name()
    backups = sorted((ROOT / 'Saved/Backups').glob('CineSets_*/Stage3.umap'))
    assert backups, 'no Stage3 backup'
    report['backup'] = str(backups[-1])
    before = {a.get_path_name(): a.get_actor_transform().export_text() for a in ACT.get_all_level_actors()
              if TAG not in [str(t) for t in a.tags]}
    for a in ACT.get_all_level_actors():
        if TAG in [str(t) for t in a.tags]:
            ACT.destroy_actor(a)

    probe = json.loads((RUN.parent / 'probe01' / 'probe.json').read_text(encoding='utf8'))
    cat_mesh = probe['cat']['mesh'].split('.')[0]

    gx, gy = GATE
    # ---- opening C06 (= ending reference angle): deep in the hall looking at the gate, fixed
    cam('CAM_O_C06_GateFromHall', (-130, -2980, 230), (-250, -4550, 330), 28, 'Opening 9-10s + ending reference angle')
    # ---- E1 (maou arrives)
    cam('CAM_E1_01_CatOTS_Low', (-205, -3875, 24), (-265, -4550, 150), 24, '0-2s low OTS behind cat, gate light')
    cam('CAM_E1_02_SlowDolly_Start', (-190, -3820, 34), (-255, -4550, 120), 24, '2-4s dolly start (moves toward gate)')
    cam('CAM_E1_03_CatFaceCU', (-232, -3925, 17), (-250, -4000, 17), 50, '4-5.5s cat looks back; gate behind')
    cam('CAM_E1_04_HallWide', (-60, -4420, 190), (-300, -3050, 90), 24, '5.5-8.5s reverse wide: Maou runs in from deep hall')
    cam('CAM_E1_05_MaouMedium', (-110, -3690, 105), (-250, -3505, 80), 35, '8.5-11.5s catching breath')
    cam('CAM_E1_06_KneelSide', (150, -3640, 62), (-250, -3640, 48), 35, '11.5-14.5s kneel + reach, same side angle as opening C05')
    cam('CAM_E1_07_MaouFaceCU', (-243, -3650, 116), (-250, -3495, 116), 65, '14.5-16.5s face CU, slow push-in')
    cam('CAM_E1_08_CatReverseCU', (-262, -3880, 26), (-250, -4000, 18), 65, '16.5-18s cat CU reverse (looking at Maou)')
    # ---- ending quarter view (E2): gate+light one side, kneeling Maou other side, cat in the middle
    # Keep Stage3's approved viewing side (yaw -135, pitch -55). The old 11.8 m
    # camera looked through the east 9 m pillar row. Raising this one cinematic
    # camera clears that row without hiding/moving any gameplay architecture.
    cam('CAM_E2_QuarterView_Fixed', (600, -3150, 2017), (-250, -4000, 300), 24,
        'E2 fixed quarter view, yaw -135/pitch -55; gate/cat/Maou framing, above foreground pillars')
    # ---- E3-A / E3-B
    cam('CAM_E3A_01_PawThreshold', (-205, -4470, 9), (-250, -4560, 6), 50, 'A 0-1s paw crosses threshold')
    cam('CAM_E3A_02_MaouFaceCU', (-245, -3620, 116), (-250, -3495, 114), 85, 'A 1-4s sad -> small smile')
    cam('CAM_E3A_03_OverMaouToLight', (-225, -3290, 108), (-250, -4550, 60), 50, 'A 4-6.5s kneeling back, cat walks into light')
    cam('CAM_E3B_01_HugMedium', (-170, -3240, 125), (-250, -3520, 100), 35, 'B 1-4s hug, gate light open behind')
    cam('CAM_E3B_02_CheekRubCU', (-205, -3380, 122), (-250, -3505, 115), 65, 'B 4-7s cheek rub')
    # ---- staging markers (hidden in game)
    marker_static('/Game/Cinematics/Sets/CineField/Meshes/SM_Cine_Mannequin_Kneel', 'CINE_MQ_Maou_KneelSpot', MAOU, -90)
    marker_static('/Game/Cinematics/Sets/CineField/Meshes/SM_Cine_Mannequin_Stand', 'CINE_MQ_Maou_RunStart_Standing', (-250, -2950, 0), -90)
    cat = ACT.spawn_actor_from_class(u.SkeletalMeshActor, u.Vector(*CAT), u.Rotator(roll=0, pitch=0, yaw=-90))
    marker_transform = cat.get_actor_transform()
    marker_yaw = cat.get_actor_rotation().yaw
    sk = cat.skeletal_mesh_component
    sk.set_skeletal_mesh_asset(u.load_asset(cat_mesh))
    rel = probe['cat']['mesh_rel_loc']; cap = probe['cat'].get('capsule_half') or 0
    # SkeletalMeshActor's mesh IS its root, unlike BP_Cat's child mesh. Writing
    # the BP-relative offset directly here moved the whole marker to world zero.
    marker_location = u.MathLibrary.transform_location(marker_transform, u.Vector(rel[0], rel[1], rel[2] + cap))
    cat.set_actor_location(marker_location, False, True)
    rr = probe['cat'].get('mesh_rel_yaw')
    if rr is not None:
        cat.set_actor_rotation(u.Rotator(roll=0, pitch=0, yaw=marker_yaw + rr), True)
    scale = probe['cat']['mesh_rel_scale']
    assert len(scale) == 3 and all(value > 0 for value in scale), scale
    sk.set_editor_property('relative_scale3d', u.Vector(*scale))
    idle = u.load_asset('/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle')
    assert idle, 'play-cat idle animation missing'
    sk.set_editor_property('animation_mode', u.AnimationMode.ANIMATION_SINGLE_NODE)
    sk.override_animation_data(idle, True, True, 0., 1.)
    sk.set_editor_property('visibility_based_anim_tick_option', u.VisibilityBasedAnimTickOption.ONLY_TICK_POSE_WHEN_RENDERED)
    sk.set_visibility(True, True)
    sk.set_hidden_in_game(False, True)
    sk.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    sk.set_editor_property('cast_shadow', False)
    cat.set_actor_hidden_in_game(True); cat.set_actor_enable_collision(False)
    assert (cat.get_actor_location() - marker_location).length() < 0.01, 'cat marker moved from its staging spot'
    finish(cat, 'CINE_MQ_Cat_Spot')
    report['cat_marker'] = {'mesh': cat_mesh, 'mesh_scale': list(scale), 'idle': idle.get_path_name(),
                            'actor_hidden_in_game': True, 'collision': 'NoCollision',
                            'world_location': list(cat.get_actor_location().to_tuple()),
                            'world_yaw': cat.get_actor_rotation().yaw,
                            'staging_location': list(CAT)}

    after = {a.get_path_name(): a.get_actor_transform().export_text() for a in ACT.get_all_level_actors()
             if TAG not in [str(t) for t in a.tags]}
    assert before == after, 'existing actors changed'
    report['existing_unchanged'] = len(before)
    assert LE.save_current_level()
    report['ok'] = True


try:
    assert LE.load_level('/Game/Maps/Stage3')
    main()
    print('CINESET_STAGE3_OK')
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_STAGE3_FAIL', report['error'])
(RUN / 'stage3_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
