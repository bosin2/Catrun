"""Read-only: list the live ending sequences, the Maou clips they play, their face curves, the morph names and the veil material."""
import json, os, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN']).resolve()
R = {'ok': False}
try:
    le = u.get_editor_subsystem(u.LevelEditorSubsystem)
    assert le.load_level('/Game/Maps/Stage3')
    acts = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    d = next(a for a in acts if a.get_name().startswith('CatrunEndingDirector'))
    comp = next(c for c in d.get_components_by_class(u.ActorComponent) if c.get_name() == 'EndingSequences')
    props = {}
    for p in ('e1_sequence', 'leave_sequence', 'stay_sequence', 'wait_animation'):
        pass
    # dump every object-valued property we can read
    txt = str(comp)
    R['component'] = comp.get_path_name()
    seqs = {}
    for a in u.AssetRegistryHelpers.get_asset_registry().get_assets_by_path('/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/Run_claude_end19', True):
        if str(a.asset_class_path.asset_name) == 'LevelSequence':
            seqs[str(a.asset_name)] = str(a.package_name)
    R['sequences'] = {}
    clips = {}
    for name, pkg in seqs.items():
        s = u.load_asset(pkg)
        rows = []
        for b in s.get_bindings():
            for t in b.get_tracks():
                if isinstance(t, u.MovieSceneSkeletalAnimationTrack):
                    for sec in t.get_sections():
                        an = sec.get_editor_property('params').get_editor_property('animation')
                        rows.append({'binding': str(b.get_display_name()), 'anim': an.get_path_name() if an else None,
                                     'start': sec.get_start_frame(), 'end': sec.get_end_frame()})
                        if an:
                            clips[an.get_path_name()] = an
        R['sequences'][name] = rows
    wait = u.load_asset('/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/Run_claude_breath02/AN_Maou_Ending_WaitBreath')
    clips[wait.get_path_name()] = wait
    AL = u.AnimationLibrary
    R['clips'] = {}
    for p, c in clips.items():
        names = [str(n) for n in AL.get_animation_curve_names(c, u.RawCurveTrackTypes.RCT_FLOAT)]
        cur = {}
        for n in names:
            if n.startswith('Fcl_'):
                ts, vs = AL.get_float_keys(c, n)
                cur[n] = [[round(t, 3), round(v, 3)] for t, v in zip(ts, vs)]
        R['clips'][p] = {'length': c.get_editor_property('sequence_length') if hasattr(c, 'sequence_length') else AL.get_sequence_length(c),
                         'skeleton': c.get_editor_property('skeleton').get_path_name(), 'curves': cur}
    mesh = u.load_asset('/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3')
    R['morphs'] = [str(n) for n in mesh.get_all_morph_target_names()] if hasattr(mesh, 'get_all_morph_target_names') else 'n/a'
    veil = u.load_asset('/Game/Cinematics/OpeningEnding/ClaudeEnding20261203/Run_claude_end19/M_Ending_VeilSheer')
    R['veil_opacity'] = u.MaterialEditingLibrary.get_material_default_scalar_parameter_value(veil, 'Opacity')
    R['ok'] = True
except Exception:
    R['error'] = traceback.format_exc()
(RUN / 'probe.json').write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
print('MAOUFACE_PROBE', R['ok'])
