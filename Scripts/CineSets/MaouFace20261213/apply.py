"""2026-12-13 user: "cinematic veil too see-through" + "make the Maou's face move in the ending".
  1. Run_claude_end19/M_Ending_VeilSheer Opacity 0.9 -> VEIL (default 0.97).
  2. Face curves (Fcl_* morphs) rewritten with blinks, breathing mouth, lip tremble and expression changes on every Maou clip
     the live endings play. Clips owned by the ending runs are edited in place; the four shared clips from
     Characters/Maou (Idle/Run/SuddenStop/CatchBreath) are duplicated into DEST and only LS_Ending_MaouArrive is re-pointed.
Every package touched is copied to <run>/Before first. Bones are not touched (pose compared before/after).
"""
import hashlib, json, math, os, shutil, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
VEIL = float(os.environ.get('MAOUFACE_VEIL', '0.97'))
E19 = '/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/Run_claude_end19'
DEST = '/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/MaouFace20261213'
WAIT = '/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/Run_claude_breath02/AN_Maou_Ending_WaitBreath'
SHARED = '/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/'
AL = u.AnimationLibrary
EAL = u.EditorAssetLibrary
R = {'ok': False, 'veil': VEIL, 'clips': {}, 'swapped': [], 'backup': []}


def disk(pkg):
    return ROOT / 'Content' / (pkg.split('.')[0][6:] + '.uasset')


def backup(pkg):
    src = disk(pkg)
    dst = RUN / 'Before' / src.relative_to(ROOT / 'Content')
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    R['backup'].append(str(dst))


# ---------------------------------------------------------------- face keys
def blink(c, t, d=1.0):
    """one blink at t (seconds): 0 -> d -> 0 in ~0.2 s"""
    k = c.setdefault('Fcl_EYE_Close', [])
    k += [(t - 0.07, 0.0), (t, d), (t + 0.04, d), (t + 0.17, 0.0)]


def wobble(c, name, t0, t1, base, amp, period, phase=0.0):
    """slow sine around base (lip tremble / breathing), sampled every period/4"""
    k = c.setdefault(name, [])
    n = max(2, int((t1 - t0) / (period / 4.0)) + 1)
    for i in range(n):
        t = t0 + (t1 - t0) * i / (n - 1)
        k.append((t, max(0.0, base + amp * math.sin(2 * math.pi * (t - t0) / period + phase))))


def ramp(c, name, *pts):
    c.setdefault(name, []).extend(pts)


def face_idle():          # 3.0 s loop, waiting worried
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .45), (1.5, .55), (3.0, .45))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .2), (3.0, .2))
    wobble(c, 'Fcl_MTH_Sorrow', 0, 3.0, .3, .08, 3.0)
    ramp(c, 'Fcl_MTH_Small', (0, 0), (1.2, .3), (2.0, .3), (3.0, 0))
    blink(c, 0.8); blink(c, 2.3)
    return c


def face_run():           # 0.6 s loop, effort + open-mouth breathing
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .6), (0.6, .6))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .35), (0.6, .35))
    wobble(c, 'Fcl_MTH_A', 0, 0.6, .35, .15, 0.6)
    ramp(c, 'Fcl_MTH_Sorrow', (0, .25), (0.6, .25))
    return c


def face_stop():          # 1.4 s, sees the cat: surprise
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .6), (0.2, 0), (1.4, 0))
    ramp(c, 'Fcl_BRW_Surprised', (0, 0), (0.2, .8), (1.0, .8), (1.4, .5))
    ramp(c, 'Fcl_EYE_Surprised', (0, 0), (0.15, .55), (1.0, .55), (1.4, .35))
    ramp(c, 'Fcl_MTH_A', (0, .35), (0.15, 0), (1.4, 0))
    ramp(c, 'Fcl_MTH_O', (0, 0), (0.2, .55), (0.9, .5), (1.4, .25))
    return c


def face_breath():        # 2.4 s, catching breath, relief
    c = {}
    ramp(c, 'Fcl_BRW_Surprised', (0, .5), (0.6, 0), (2.4, 0))
    ramp(c, 'Fcl_EYE_Surprised', (0, .35), (0.5, 0), (2.4, 0))
    ramp(c, 'Fcl_MTH_O', (0, .25), (0.4, 0), (2.4, 0))
    ramp(c, 'Fcl_BRW_Sorrow', (0, 0), (0.6, .5), (2.4, .5))
    ramp(c, 'Fcl_EYE_Close', (0, 0), (0.6, .3), (1.6, .3), (1.68, 1), (1.72, 1), (1.85, .3), (2.4, .2))   # tired half-lids + blink
    wobble(c, 'Fcl_MTH_A', 0.3, 2.4, .3, .2, 0.6)        # panting
    return c


def face_kneel():         # 2.6 s, kneels and reaches: sorrow builds, lip trembles
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .5), (1.0, .65), (2.6, .7))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .1), (1.2, .4), (2.6, .4))
    ramp(c, 'Fcl_EYE_Close', (0, .2), (0.4, 0))
    ramp(c, 'Fcl_MTH_A', (0, .2), (0.7, 0), (2.6, 0))
    ramp(c, 'Fcl_MTH_Sorrow', (0, 0), (0.9, .45))
    wobble(c, 'Fcl_MTH_Sorrow', 1.0, 2.6, .5, .07, 0.5)
    blink(c, 1.3)
    return c


def face_reachidle():     # 5.5 s, face close-up: longing, pressed lips, a hopeful softening at the end
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .7), (3.6, .7), (5.5, .55))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .4), (3.6, .4), (5.5, .3))
    wobble(c, 'Fcl_MTH_Sorrow', 0, 3.6, .5, .08, 0.55)
    ramp(c, 'Fcl_MTH_Sorrow', (4.4, .3), (5.5, .3))
    ramp(c, 'Fcl_MTH_Small', (0, 0), (0.8, 0), (1.3, .4), (2.4, .4), (2.9, 0), (5.5, 0))
    ramp(c, 'Fcl_MTH_Fun', (0, 0), (3.6, 0), (4.6, .25), (5.5, .25))
    blink(c, 0.6); blink(c, 3.1); blink(c, 4.9)
    return c


def face_wait():          # 3.6 s loop while the player chooses
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .6), (1.8, .7), (3.6, .6))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .35), (3.6, .35))
    wobble(c, 'Fcl_MTH_Sorrow', 0, 3.6, .4, .08, 1.2)
    ramp(c, 'Fcl_MTH_Small', (0, 0), (1.4, .25), (2.2, .25), (3.6, 0))
    blink(c, 1.0); blink(c, 2.9)
    return c


def face_leave():         # 1.0 s, the cat leaves: holding back tears
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .65), (1.0, .85))
    ramp(c, 'Fcl_EYE_Sorrow', (0, .35), (1.0, .55))
    wobble(c, 'Fcl_MTH_Sorrow', 0, 1.0, .5, .1, 0.33)
    ramp(c, 'Fcl_MTH_Small', (0, .1), (1.0, .35))
    ramp(c, 'Fcl_EYE_Close', (0, 0), (0.45, 0), (0.6, .45), (1.0, .45))   # eyes drop
    return c


def face_touch():         # 1.0 s, the cat touches her hand: surprise -> first smile
    c = {}
    ramp(c, 'Fcl_BRW_Sorrow', (0, .6), (0.25, 0), (1.0, 0))
    ramp(c, 'Fcl_MTH_Sorrow', (0, .4), (0.2, 0), (1.0, 0))
    ramp(c, 'Fcl_BRW_Surprised', (0, 0), (0.2, .75), (0.7, .7), (1.0, .55))
    ramp(c, 'Fcl_EYE_Surprised', (0, 0), (0.2, .45), (1.0, .35))
    ramp(c, 'Fcl_MTH_O', (0, 0), (0.25, .45), (0.7, .35), (1.0, .2))
    ramp(c, 'Fcl_MTH_Fun', (0, 0), (0.6, 0), (1.0, .25))
    return c


def face_lift():          # 3.0 s, lifts the cat: smile breaks into a little laugh
    c = {}
    ramp(c, 'Fcl_BRW_Surprised', (0, .55), (0.5, 0), (3.0, 0))
    ramp(c, 'Fcl_EYE_Surprised', (0, .35), (0.45, 0), (3.0, 0))
    ramp(c, 'Fcl_MTH_O', (0, .2), (0.4, 0), (3.0, 0))
    ramp(c, 'Fcl_BRW_Joy', (0, 0), (0.7, .75), (3.0, .75))
    ramp(c, 'Fcl_EYE_Joy', (0, 0), (0.7, 1.0), (3.0, 1.0))
    ramp(c, 'Fcl_MTH_Fun', (0, .25), (0.7, .5), (3.0, .45))
    ramp(c, 'Fcl_MTH_Joy', (0, 0), (0.7, .8), (3.0, .8))
    ramp(c, 'Fcl_MTH_A', (0, 0), (0.7, .35), (0.95, .12), (1.2, .38), (1.45, .1), (1.7, .3), (2.2, 0), (3.0, 0))
    return c


def face_nuzzle():        # 3.0 s, cheek rub: content smile that breathes
    c = {}
    ramp(c, 'Fcl_BRW_Joy', (0, .75), (3.0, .75))
    ramp(c, 'Fcl_EYE_Joy', (0, 1.0), (3.0, 1.0))
    ramp(c, 'Fcl_MTH_Fun', (0, .45), (3.0, .45))
    wobble(c, 'Fcl_MTH_Joy', 0, 3.0, .82, .08, 1.5)
    ramp(c, 'Fcl_MTH_A', (0, 0), (0.9, 0), (1.2, .18), (1.5, 0), (2.3, 0), (2.55, .15), (2.8, 0), (3.0, 0))
    return c


PLAN = {   # clip asset (in place or copied) -> face
    E19 + '/Animations/A_Maou_KneelReach': face_kneel,
    E19 + '/Animations/A_Maou_ReachIdle_Fit2x165': face_reachidle,
    E19 + '/Animations/A_Maou_ReachIdle_First31': face_leave,
    E19 + '/Animations/A_Maou_Ending_ReachTouch': face_touch,
    E19 + '/Animations/A_Maou_LiftHugCat': face_lift,
    E19 + '/Animations/A_Maou_HugNuzzleCat': face_nuzzle,
    WAIT: face_wait,
}
COPY = {'A_Maou_Idle': face_idle, 'A_Maou_Run': face_run, 'A_Maou_SuddenStop': face_stop, 'A_Maou_CatchBreath': face_breath}


def write_face(clip, face):
    length = AL.get_sequence_length(clip)
    for n in [str(x) for x in AL.get_animation_curve_names(clip, u.RawCurveTrackTypes.RCT_FLOAT)]:
        if n.startswith('Fcl_'):
            AL.remove_curve(clip, n, False)
    out = {}
    for name, keys in face.items():
        ks = {}
        for t, v in keys:
            t = min(max(0.0, t), length)
            ks[round(t, 4)] = min(1.0, max(0.0, v))
        ts = sorted(ks)
        if ts[0] > 0:
            ks[0.0] = ks[ts[0]]
        if ts[-1] < length - 1e-4:
            ks[round(length, 4)] = ks[ts[-1]]
        ts = sorted(ks)
        AL.add_curve(clip, name, u.RawCurveTrackTypes.RCT_FLOAT, False)
        AL.add_float_curve_keys(clip, name, ts, [ks[t] for t in ts])
        out[name] = len(ts)
    return out


def bones(clip, mesh):
    opts = u.AnimPoseEvaluationOptions()
    for k, v in {'evaluation_type': u.AnimDataEvalType.SOURCE, 'extract_root_motion': False, 'should_retarget': False,
                 'optional_skeletal_mesh': mesh}.items():
        opts.set_editor_property(k, v)
    res = []
    for f in (0, AL.get_num_keys(clip) // 2, AL.get_num_keys(clip) - 1):
        p = u.AnimPoseExtensions.get_anim_pose_at_frame(clip, f, opts)
        for n in u.AnimPoseExtensions.get_bone_names(p):
            t = u.AnimPoseExtensions.get_bone_pose(p, n, u.AnimPoseSpaces.WORLD).translation
            res.append((t.x, t.y, t.z))
    return res


try:
    mesh = u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
    morphs = set(str(n) for n in mesh.get_all_morph_target_names())
    for f in list(PLAN.values()) + list(COPY.values()):
        miss = set(f()) - morphs
        assert not miss, miss

    # 1. veil
    vpath = E19 + '/M_Ending_VeilSheer'
    backup(vpath)
    veil = u.load_asset(vpath)
    op = next(e for e in u.ObjectIterator(u.MaterialExpressionScalarParameter) if e.get_outer() == veil and str(e.get_editor_property('parameter_name')) == 'Opacity')
    op.set_editor_property('default_value', VEIL)
    u.MaterialEditingLibrary.recompile_material(veil)
    assert EAL.save_loaded_asset(veil, False)
    R['veil_after'] = u.MaterialEditingLibrary.get_material_default_scalar_parameter_value(u.load_asset(vpath), 'Opacity')

    # 2a. shared clips -> copies, re-point the arrive sequence
    seq_path = E19 + '/LS_Ending_MaouArrive'
    backup(seq_path)
    seq = u.load_asset(seq_path)
    copies = {}
    for name, face in COPY.items():
        src = SHARED + name
        dst = DEST + '/' + name + '_Face'
        assert not EAL.does_asset_exist(dst), dst
        clip = EAL.duplicate_asset(src, dst)
        assert clip
        before = bones(u.load_asset(src), mesh)
        R['clips'][dst] = write_face(clip, face())
        after = bones(clip, mesh)
        assert max(math.dist(a, b) for a, b in zip(before, after)) < 1e-3
        assert EAL.save_loaded_asset(clip, False)
        copies[u.load_asset(src).get_path_name()] = clip
    for b in seq.get_bindings():
        for t in b.get_tracks():
            if isinstance(t, u.MovieSceneSkeletalAnimationTrack):
                for sec in t.get_sections():
                    prm = sec.get_editor_property('params')
                    an = prm.get_editor_property('animation')
                    if an and an.get_path_name() in copies:
                        prm.set_editor_property('animation', copies[an.get_path_name()])
                        sec.set_editor_property('params', prm)
                        R['swapped'].append([an.get_path_name(), copies[an.get_path_name()].get_path_name(), sec.get_start_frame()])
    assert len(R['swapped']) == 4, R['swapped']
    assert EAL.save_loaded_asset(seq, False)

    # 2b. run-owned clips in place
    for pkg, face in PLAN.items():
        backup(pkg)
        clip = u.load_asset(pkg)
        before = bones(clip, mesh)
        R['clips'][pkg] = write_face(clip, face())
        after = bones(clip, mesh)
        assert max(math.dist(a, b) for a, b in zip(before, after)) < 1e-3
        assert EAL.save_loaded_asset(clip, False)
    R['ok'] = True
except Exception:
    R['error'] = traceback.format_exc()
(RUN / 'apply.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
print('MAOUFACE_APPLY', R['ok'])
