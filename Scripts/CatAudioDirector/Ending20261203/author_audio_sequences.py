"""PREPARED ONLY: import validated local cues and duplicate three ending sequences.

Run in a fresh isolated commandlet after root coordinates the Unreal slot.
CATRUN_ENDING_AUDIO_PLAN must be the absolute cue_plan.json path.
Writes only /Game/Audio/CatAudioDirector/<run> and fresh EndingAudio20261203
packages. Never loads/saves a map, changes a director or emits gameplay events.
"""
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
AUDIO = '/Game/Audio/CatAudioDirector/' + RUN.name
DEST = '/Game/Cinematics/OpeningEnding/EndingAudio20261203/Run_' + RUN.name


def sha(p):
    with Path(p).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def need(v, reason):
    if not v:
        raise RuntimeError(reason)


def package_file(asset):
    return ROOT / 'Content' / (asset.split('.')[0][6:] + '.uasset')


report = {'ok': False, 'kind': 'fresh_ending_sequences_with_local_audio',
          'runtime_tested': False, 'listening_review': False, 'maps_saved': False,
          'director_changed': False, 'audio_root': AUDIO, 'sequence_root': DEST,
          'sounds': {}, 'sequences': {}}
try:
    need(RUN.parent == ROOT / 'Saved/CineSets20261202', 'Unexpected run directory')
    need(not (RUN / 'ending_audio_sequences.json').exists(), 'Result already exists')
    source = Path(os.environ['CATRUN_ENDING_AUDIO_PLAN'])
    need(source.is_absolute(), 'Use an absolute plan path')
    plan = json.loads(source.read_text(encoding='utf-8-sig'))
    need(plan['ok'] and plan['no_provider'] and plan['no_bgm'], 'Invalid local plan')
    pipeline_qa = Path(plan['pipeline_qa'])
    need(sha(pipeline_qa) == plan['pipeline_qa_sha256'], 'Pipeline QA changed')
    need(json.loads(pipeline_qa.read_text(encoding='utf-8-sig'))['passed'], 'Pipeline QA must pass')
    sys.path.insert(0, str(ROOT / 'Scripts/CatAudioDirector'))
    from unreal_bridge import validate_plan
    validated = validate_plan(json.loads(Path(plan['pipeline_import_plan']).read_text(encoding='utf-8-sig')))
    need({c['id'] for c in plan['cues']} == {c['id'] for c in validated['assets']}, 'Validated asset set differs')
    need(all(next(c for c in plan['cues'] if c['id'] == v['id'])['wav_sha256'] == v['sha256']
             for v in validated['assets']), 'Validated asset hash differs')
    need(not u.EditorAssetLibrary.does_directory_exist(AUDIO), 'Audio destination already exists')
    need(not u.EditorAssetLibrary.does_directory_exist(DEST), 'Sequence destination already exists')
    sys.path.insert(0, str(ROOT / 'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    # Observe prior files without attributing concurrent workers' disk changes
    # to this process. Source sequence/WAV hashes remain strict dependencies.
    protected_paths = [p for p in (ROOT / 'Content').rglob('*') if p.is_file()]
    protected_paths += [p for p in (ROOT / 'Config').rglob('*') if p.is_file()]
    protected_paths += [p for p in (ROOT / 'Saved/SaveGames').rglob('*') if p.is_file()]
    protected = {str(p): sha(p) for p in protected_paths}
    for cue in plan['cues']:
        need(sha(cue['source_path']) == cue['source_sha256'], 'Source changed: ' + cue['id'])
        need(sha(cue['wav']) == cue['wav_sha256'], 'Prepared cue changed: ' + cue['id'])
    for data in plan['sequences'].values():
        need(sha(package_file(data['asset'])) == data['sha256'], 'Source sequence changed')
    # SoundFactory WAV import is used by the installed project's audio bridge.
    waves = {}
    for cue in plan['cues']:
        task = u.AssetImportTask()
        for name, value in {'filename': cue['wav'], 'destination_path': AUDIO,
                            'destination_name': 'SW_' + cue['id'], 'automated': True,
                            'replace_existing': False, 'save': False, 'factory': u.SoundFactory()}.items():
            task.set_editor_property(name, value)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        wave = u.load_asset(AUDIO + '/SW_' + cue['id'])
        need(isinstance(wave, u.SoundWave), 'SoundWave import failed: ' + cue['id'])
        wave.set_editor_property('looping', False)
        need(abs(wave.get_editor_property('duration') - cue['duration_seconds']) < .02,
             'Imported cue duration mismatch: ' + cue['id'])
        need(int(wave.get_editor_property('sample_rate')) == 48000 and
             int(wave.get_editor_property('num_channels')) == cue['channels'], 'Imported WAV format mismatch')
        waves[cue['id']] = wave
    pending = list(waves.values())
    for kind, data in plan['sequences'].items():
        name = data['asset'].rsplit('/', 1)[-1] + '_Audio'
        seq = u.EditorAssetLibrary.duplicate_asset(data['asset'], DEST + '/' + name)
        need(isinstance(seq, u.LevelSequence), 'Sequence duplicate failed: ' + kind)
        need(seq.get_playback_end() == data['frames'] and seq.get_playback_start() == 0,
             'Sequence timing changed')
        need(not any(isinstance(t, u.MovieSceneAudioTrack) for t in seq.get_tracks()),
             'Source already has audio; refusing accidental doubling')
        sections = []
        for cue in (c for c in plan['cues'] if c['sequence'] == kind):
            track = seq.add_track(u.MovieSceneAudioTrack)
            track.set_display_name(cue['id'])
            section = track.add_section()
            section.set_range(cue['start_frame'], cue['end_frame'])
            section.set_sound(waves[cue['id']])
            section.set_start_offset(u.FrameNumber(0))
            section.set_looping(False)
            section.set_repeating(False)
            section.set_play_until_finished(False)
            section.set_suppress_subtitles(True)
            # Source confirms channel zero is Volume. The local pipeline
            # normalizes sources; restore the measured prepared mix level.
            channels = section.get_channels_by_type(u.MovieSceneScriptingFloatChannel)
            need(len(channels) >= 2, 'Missing audio volume/pitch channels')
            channels[0].set_default(cue['section_volume'])
            channels[1].set_default(1.)
            need(section.get_sound() == waves[cue['id']], 'Sound readback mismatch')
            sections.append({'id': cue['id'], 'start': cue['start_frame'],
                             'end': cue['end_frame'], 'volume': cue['section_volume'],
                             'sound': waves[cue['id']].get_path_name()})
        report['sequences'][kind] = {'asset': seq.get_path_name(), 'sections': sections}
        pending.append(seq)
    need(all(sha(package_file(d['asset'])) == d['sha256'] for d in plan['sequences'].values()),
         'Input sequence changed concurrently before save')
    allowed = {obj.get_path_name().split('.')[0] for obj in pending}
    need(author.dirty_names(u).issubset(allowed), 'Unexpected dirty package; refusing saves')
    for obj in pending:
        need(u.EditorAssetLibrary.save_loaded_asset(obj, False), 'Failed saving new asset')
    for ident, wave in waves.items():
        report['sounds'][ident] = {'asset': wave.get_path_name(), 'sha256': sha(package_file(wave.get_path_name()))}
    for item in report['sequences'].values():
        item['sha256'] = sha(package_file(item['asset']))
    report.update(plan=str(source), plan_sha256=sha(source), deferred=plan['deferred'],
                  day_wind='Imported SW_A_DayWind only; no movie mux or consumer rewiring performed.',
                  execution_fallback=plan['execution_fallback'],
                  preexisting_file_changes_observed=[p for p, h in protected.items()
                                                     if not Path(p).is_file() or sha(p) != h],
                  unrelated_change_attribution='Concurrent changes are observations, not attributed to this process.')
    report['protected_unchanged'] = not report['preexisting_file_changes_observed']
    need(all(sha(package_file(d['asset'])) == d['sha256'] for d in plan['sequences'].values()),
         'Input sequence changed concurrently during save')
    report['source_sequences_unchanged'] = True
    author.check_clean(u)
    report['ok'] = True
except Exception:
    report['error'] = traceback.format_exc()
(RUN / 'ending_audio_sequences.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print('CINESET_ENDING_AUDIO_SEQUENCES', report['ok'])
if not report['ok']:
    raise RuntimeError(report.get('error', 'Audio preparation failed'))
