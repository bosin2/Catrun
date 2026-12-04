"""One serial Stage3 save: existing E1/A/B sequence references and epilogue02->03.

Requires absolute CATRUN_ENDING_AUDIO_RECEIPT and
CATRUN_EPILOGUE_CONSUMER_RECEIPT. No spawning or other package saves.
"""
import hashlib
import json
import os
import shutil
import sys
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
MAP = '/Game/Maps/Stage3'
MAP_FILE = ROOT/'Content/Maps/Stage3.umap'
BASE = '/Game/Cinematics/OpeningEnding/'
OLD_CLASS = BASE+'Epilogue20261203/Run_ending_epilogue02/WBP_Epilogue.WBP_Epilogue_C'
NEW_CLASS = BASE+'Epilogue20261203/Run_ending_epilogue03/WBP_Epilogue.WBP_Epilogue_C'
NEW_SEQUENCE_ROOT = BASE+'EndingAudio20261203/Run_ending_audio01/'
MOVIE = ROOT/'Content/Movies/CatrunEnding20261203/field_day03.mp4'
FRAMES = {'e1': 600, 'a': 225, 'b': 210}
BRIDGE_KEYS = ('objectives', 'flow', 'choice', 'arrival', 'leave_outcome', 'stay_outcome',
               'first_camera', 'quarter_view', 'presentation_cameras', 'leave_box', 'stay_box',
               'step_turn_clip', 'held_gaze_clip', 'entry_walk_cm', 'use_entry_relative_arrival',
               'arrival_reference_entry', 'arrival_reference_first_camera',
               'arrival_reference_leave_box', 'arrival_reference_stay_box',
               'adapt_outcome_player', 'stay_reference_entry')

def need(value, reason):
    if not value:
        raise RuntimeError(reason)

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def package_file(asset):
    package = asset.split('.')[0]
    need(package.startswith('/Game/') and '..' not in package, 'Invalid game package')
    return ROOT/'Content'/(package[6:]+'.uasset')

def value_snapshot(value):
    if isinstance(value, u.Object):
        return value.get_path_name()
    if isinstance(value, u.Transform):
        return value.export_text()
    if isinstance(value, (str, bool, int, float)) or value is None:
        return value
    return [value_snapshot(v) for v in value]

def snapshot(actor):
    components = {}
    for component in actor.get_components_by_class(u.ActorComponent):
        row = {'class': component.get_class().get_path_name(),
               'tags': list(map(str, component.get_editor_property('component_tags')))}
        if isinstance(component, u.SceneComponent):
            row['transform'] = component.get_world_transform().export_text()
        components[component.get_path_name()] = row
    return {'class': actor.get_class().get_path_name(), 'label': actor.get_actor_label(),
            'transform': actor.get_actor_transform().export_text(),
            'tags': list(map(str, actor.tags)), 'hidden': actor.get_editor_property('hidden'),
            'components': components}

report = {'ok': False, 'kind': 'connect_existing_ending_audio_and_day_movie',
          'map': MAP, 'map_saved': False, 'runtime_tested': False, 'listening_review': False}
try:
    need(RUN.parent == ROOT/'Saved/CineSets20261202', 'Unexpected run directory')
    need(not (RUN/'ending_audio_connection.json').exists(), 'Connection receipt already exists')
    lock = ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner = lock.read_text()
    def locked():
        need(owner.startswith('cine-sets cmd '+RUN.name+' pid=') and lock.read_text() == owner,
             'This run must own the serial map-write lock')
    locked()
    audio_path = Path(os.environ['CATRUN_ENDING_AUDIO_RECEIPT'])
    epi_path = Path(os.environ['CATRUN_EPILOGUE_CONSUMER_RECEIPT'])
    need(all(p.is_absolute() and p.is_file() for p in (audio_path, epi_path)), 'Absolute existing receipts required')
    audio, epi = read(audio_path), read(epi_path)
    need(audio.get('ok') is True and audio.get('protected_unchanged') is True, 'Audio receipt failed preservation')
    need(epi.get('ok') is True and epi.get('protected_unchanged') is True, 'Epilogue receipt failed preservation')
    need(epi['widget_class'] == NEW_CLASS, 'Expected epilogue03 class')
    need(Path(epi.get('movie_path', epi['movie'])).resolve() == MOVIE.resolve(), 'Expected field_day03')
    need(sha(MOVIE) == epi['movie_sha256'], 'Day movie hash mismatch')
    need(epi.get('asset_hashes'), 'Epilogue package hashes required')
    for asset, digest in epi['asset_hashes'].items():
        need(sha(package_file(asset)) == digest, 'Epilogue asset changed: '+asset)
    need(NEW_CLASS.rsplit('.', 1)[0]+'.WBP_Epilogue' in epi['asset_hashes'], 'Missing widget package hash')
    need(epi['source'] in epi['asset_hashes'], 'Missing media-source package hash')
    plan_path = Path(audio['plan'])
    need(plan_path.is_absolute() and sha(plan_path) == audio['plan_sha256'], 'Audio plan hash mismatch')
    plan = read(plan_path)
    need(plan['ok'] and plan['no_provider'] and plan['no_bgm'], 'Unexpected audio plan')
    need(set(audio['sequences']) == set(FRAMES), 'Exactly three audio sequences required')
    for item in audio['sounds'].values():
        need(sha(package_file(item['asset'])) == item['sha256'], 'SoundWave package hash mismatch')
    sys.path.insert(0, str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    sequences, originals = {}, {}
    for kind, duration in FRAMES.items():
        old_receipt = read(ROOT/'Saved/CineSets20261202/ending_runtime_sequences01'/kind/'production_sequence.json')
        need(old_receipt['ok'] and old_receipt['frames'] == duration, 'Original timing mismatch')
        need(sha(package_file(old_receipt['asset'])) == old_receipt['asset_sha256'], 'Original sequence hash mismatch')
        originals[kind] = old_receipt['asset'].split('.')[0]
        item = audio['sequences'][kind]
        need(item['asset'].startswith(NEW_SEQUENCE_ROOT), 'Expected fresh ending_audio01 sequence')
        need(sha(package_file(item['asset'])) == item['sha256'], 'New sequence hash mismatch')
        need(plan['sequences'][kind]['asset'].split('.')[0] == originals[kind], 'Plan uses unexpected sequence source')
        sequence = u.load_asset(item['asset'])
        need(isinstance(sequence, u.LevelSequence) and not sequence.get_spawnables(), 'Expected possessable LevelSequence')
        need(sequence.get_playback_start() == 0 and sequence.get_playback_end() == duration, 'New sequence timing changed')
        rate = sequence.get_display_rate()
        need(rate.numerator == 30 and rate.denominator == 1, 'Expected 30fps')
        sequences[kind] = sequence
    epilogue = u.load_class(None, NEW_CLASS)
    need(epilogue, 'Missing epilogue03 class')
    defaults = u.get_default_object(epilogue)
    need(defaults.get_editor_property('LeaveDayMovie').get_path_name() == epi['source'], 'Widget media binding mismatch')
    author.check_clean(u)
    before_hash = sha(MAP_FILE)
    paths = [p for p in (ROOT/'Content').rglob('*') if p.is_file() and p.resolve() != MAP_FILE.resolve()]
    paths += [p for folder in ('Config', 'Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file()]
    paths += [audio_path, epi_path, plan_path]
    protected = {str(p): sha(p) for p in paths}
    le = u.get_editor_subsystem(u.LevelEditorSubsystem)
    need(le.load_level(MAP), 'Cannot load Stage3')
    author.check_clean(u)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    existing = list(actors.get_all_level_actors())
    directors = [a for a in existing if isinstance(a, u.CatrunEndingDirector)]
    need(len(directors) == 1, 'Expected exactly one saved ending director')
    director = directors[0]
    need(director.get_actor_label() == 'CINE_Ending_Director_20261203' and 'CatrunEndingDirector' in map(str, director.tags), 'Director identity mismatch')
    need(director.get_editor_property('epilogue_class').get_path_name() == OLD_CLASS, 'Expected epilogue02; refusing repeat replacement')
    fixed_keys = ('arm_on_begin_play', 'flow', 'choice', 'sequences', 'leave_volume', 'stay_volume')
    fixed = {k: value_snapshot(director.get_editor_property(k)) for k in fixed_keys}
    bridge = director.sequences
    bridge_before = {k: value_snapshot(bridge.get_editor_property(k)) for k in BRIDGE_KEYS}
    placed = {}
    for kind, (label, tag) in author.ACTORS.items():
        matches = [a for a in existing if a.get_actor_label() == label or tag in map(str, a.tags)]
        need(len(matches) == 1 and isinstance(matches[0], u.LevelSequenceActor), 'Missing/ambiguous sequence actor: '+label)
        actor = matches[0]
        need(actor.get_actor_label() == label and tag in map(str, actor.tags), 'Sequence identity mismatch')
        need(actor.get_sequence().get_path_name().split('.')[0] == originals[kind], 'Existing sequence reference changed: '+kind)
        bridge_key = {'e1':'arrival', 'a':'leave_outcome', 'b':'stay_outcome'}[kind]
        need(bridge.get_editor_property(bridge_key) == actor, 'Director bridge actor mismatch')
        placed[kind] = actor
    before = {a.get_path_name(): snapshot(a) for a in existing}
    backupdir = ROOT/'Saved/Backups'/('EndingAudioConnection_'+RUN.name)
    backupdir.mkdir(parents=True, exist_ok=False)
    backup = backupdir/'Stage3.umap'
    shutil.copy2(MAP_FILE, backup)
    need(sha(backup) == before_hash and sha(MAP_FILE) == before_hash, 'Stage3 backup hash mismatch')
    report.update(backup=str(backup), backup_sha256=before_hash, map_sha256_before=before_hash,
                  audio_receipt=str(audio_path), audio_receipt_sha256=sha(audio_path),
                  epilogue_receipt=str(epi_path), epilogue_receipt_sha256=sha(epi_path),
                  previous_widget_class=OLD_CLASS, widget_class=NEW_CLASS,
                  movie=str(MOVIE), movie_sha256=sha(MOVIE), bridge_before=bridge_before,
                  sequences={k: {'actor': placed[k].get_path_name(), 'old': originals[k], 'new': audio['sequences'][k]} for k in FRAMES})
    (RUN/'ending_audio_protected_before.json').write_text(json.dumps(protected, indent=2), encoding='utf-8')
    (RUN/'ending_audio_actor_snapshot.json').write_text(json.dumps(before, indent=2), encoding='utf-8')
    locked()
    for kind, actor in placed.items():
        actor.modify()
        actor.set_editor_property('level_sequence_asset', sequences[kind])
    director.modify()
    director.set_editor_property('epilogue_class', epilogue)
    def validate():
        need(all(a.get_sequence() == sequences[k] for k, a in placed.items()), 'Sequence assignment failed')
        need(director.get_editor_property('epilogue_class') == epilogue, 'Epilogue assignment failed')
        need({k:value_snapshot(director.get_editor_property(k)) for k in fixed_keys} == fixed, 'Director startup/components changed')
        need({k:value_snapshot(bridge.get_editor_property(k)) for k in BRIDGE_KEYS} == bridge_before, 'Director bridge values changed')
        need({a.get_path_name():snapshot(a) for a in actors.get_all_level_actors()} == before, 'Actor/component identity, transform or tags changed')
        need(all(Path(p).is_file() and sha(p) == h for p,h in protected.items()), 'Protected file changed')
    validate()
    need(author.dirty_names(u) == {MAP}, 'Only Stage3 may be dirty')
    need(sha(MAP_FILE) == before_hash, 'Concurrent Stage3 disk change')
    locked()
    need(le.save_current_level(), 'Stage3 save failed')
    report['map_saved'] = True
    validate()
    author.check_clean(u)
    report.update(ok=True, protected_unchanged=True, map_sha256_after=sha(MAP_FILE),
                  existing_actor_count=len(existing), protected_file_count=len(protected))
except Exception:
    report['error'] = traceback.format_exc()
(RUN/'ending_audio_connection.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print('CINESET_ENDING_AUDIO_CONNECTION', report['ok'])
if not report['ok']:
    raise RuntimeError(report.get('error', 'Preservation failed'))
