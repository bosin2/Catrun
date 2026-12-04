"""Serial map-only portal camera revision connector; never edits sequences/BPs.

CATRUN_PORTAL_SEQUENCE_PLAN points to JSON with stage1/stage2 entries containing
sequence (fresh /Game object path), sequence_sha256 and map_sha256. Either or both
entries may be selected. Use serial run.ps1 cmd, never the fresh-package parallel runner.
The receipt retains partial-save status if the second map cannot be saved.
"""
import sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'World'))
from common import *

SPECS = {
 'stage1': ('/Game/Maps/Stage1', '/Game/Cinematics/Stage1/Portal/LS_Stage1_PortalExit',
            'CatrunAuthoredStage1Sequence', 'BP_Stage1PortalExit_C'),
 'stage2': ('/Game/Maps/Stage2', '/Game/Cinematics/Stage2/Arrival/LS_Stage2_PortalArrival',
            'CatrunAuthoredStage2ArrivalSequence', 'BP_Stage2PortalArrival_C'),
}
R = {'ok': False, 'maps': {}, 'packages_saved': [], 'blueprints_modified': False}

def sequence_contract(seq):
    def rate(x): return [x.numerator, x.denominator]
    # str(UScriptStruct) includes the Python wrapper address, not the GUID.
    # Export fields so identical duplicated binding identities compare stably.
    def guid(binding): return binding.get_id().export_text()
    bindings = []
    clips = []
    for binding in seq.get_bindings():
        parent = binding.get_parent()
        bindings.append({'id': guid(binding), 'name': binding.get_name(),
                         'parent_id': guid(parent) if parent.is_valid() else None,
                         'tags': sorted(str(x) for x in binding.get_binding_tags())})
        for track in binding.find_tracks_by_type(u.MovieSceneSkeletalAnimationTrack):
            for section in track.get_sections():
                clips.append({'binding': guid(binding),
                              'start': section.get_start_frame(), 'end': section.get_end_frame(),
                              'params': section.get_editor_property('params').export_text()})
    return {'start': seq.get_playback_start(), 'end': seq.get_playback_end(),
            'fps': rate(seq.get_display_rate()), 'ticks': rate(seq.get_tick_resolution()),
            'bindings': sorted(bindings, key=lambda x: x['id']),
            'animation_clips': sorted(clips, key=lambda x: (x['binding'], x['start']))}

def inspect(key, le):
    map_path, original_path, tag, director_class = SPECS[key]
    need(le.load_level(map_path), 'Cannot load '+map_path)
    need(not dirty(), 'Map load unexpectedly dirtied packages')
    sequence_actors = [a for a in actors() if isinstance(a, u.LevelSequenceActor)
                       and tag in [str(t) for t in a.tags]]
    directors = [a for a in actors() if a.get_class().get_name() == director_class]
    need(len(sequence_actors) == 1 and len(directors) == 1, 'Unexpected saved portal ownership: '+key)
    actor, director = sequence_actors[0], directors[0]
    need(director.get_editor_property('CinematicActor') == actor, 'BP no longer uses saved sequence actor')
    original = actor.get_editor_property('level_sequence_asset')
    need(original and original.get_path_name().split('.')[0] == original_path, 'Original reference changed')
    playback = actor.get_editor_property('playback_settings').export_text()
    candidate = u.load_asset(plan[key]['sequence'])
    need(isinstance(candidate, u.LevelSequence), 'Candidate is not LevelSequence')
    need(candidate.get_path_name().split('.')[0] != original_path, 'Fresh candidate required')
    need(sha(disk(candidate)) == plan[key]['sequence_sha256'].lower(), 'Candidate hash changed')
    contract = sequence_contract(original)
    need(sequence_contract(candidate) == contract, 'Candidate changed bindings, playback span, or animation clip timing')
    return actor, director, original, candidate, playback, contract

try:
    locked = serial_lock()
    need(not dirty(), 'Preexisting dirty packages')
    plan_path = Path(os.environ['CATRUN_PORTAL_SEQUENCE_PLAN'])
    plan = read(plan_path)
    need(bool(plan) and set(plan).issubset(SPECS), 'Plan must select stage1 and/or stage2 explicitly')
    SPECS = {key: value for key, value in SPECS.items() if key in plan}
    map_files = {k: ROOT/'Content'/(v[0][6:]+'.umap') for k,v in SPECS.items()}
    for key, path in map_files.items():
        need(sha(path) == plan[key]['map_sha256'].lower(), 'Map hash changed: '+key)
    protected = snapshot(exclude=map_files.values())
    le = u.get_editor_subsystem(u.LevelEditorSubsystem)
    # Validate BOTH maps and candidates before changing either saved map.
    for key in SPECS:
        actor, director, old, new, playback, contract = inspect(key, le)
        R['maps'][key] = {'map': SPECS[key][0], 'sequence_actor': actor.get_path_name(),
                         'director': director.get_path_name(), 'old': old.get_path_name(),
                         'new': new.get_path_name(), 'contract': contract,
                         'map_sha256_before': sha(map_files[key]), 'saved': False}
    for key, path in map_files.items():
        R['maps'][key]['backup'] = backup(path)
    write('portal_sequences_connected.json', R)
    for key, path in map_files.items():
        locked()
        need(sha(path) == plan[key]['map_sha256'].lower() and preserved(protected), 'Concurrent change before save')
        actor, director, old, new, playback, contract = inspect(key, le)
        before = signature()
        actor.modify()
        actor.set_editor_property('level_sequence_asset', new)
        need(actor.get_sequence() == new and director.get_editor_property('CinematicActor') == actor,
             'Sequence assignment readback failed')
        need(actor.get_editor_property('playback_settings').export_text() == playback,
             'Playback settings changed')
        need(signature() == before, 'Unrelated actor transform/collision/tag changed')
        need(set(dirty()) <= {SPECS[key][0]}, 'Unexpected dirty package')
        locked()
        need(sha(path) == plan[key]['map_sha256'].lower() and preserved(protected), 'Concurrent writer before save')
        need(le.save_current_level(), 'Map save failed')
        R['maps'][key].update(saved=True, map_sha256_after=sha(path))
        R['packages_saved'].append(SPECS[key][0])
        write('portal_sequences_connected.json', R)
        need(not dirty() and preserved(protected), 'Save preservation failed')
    R.update(ok=True, plan=str(plan_path), protected_unchanged=preserved(protected))
except Exception:
    R.update(ok=False, error=traceback.format_exc())
write('portal_sequences_connected.json', R)
need(R['ok'], R.get('error', 'Portal connection failed'))
