"""Continuous latest Claude ending with actual Slate letterbox, run-fill state checks and sampled epilogue UI.

UE: run_parallel -Mode film (NO EnableAudio), Stage3, CATRUN_REVIEW_ENDING=a|b.
Offline: python this.py --assemble <run directory>
Actual saved director/pawn/cameras; simulated gate notification from the existing
bounded fixture. No creative asset changes, interpolation, or repeated-frame fill.
Preview audio is separately timed selected cues, never labeled live runtime audio.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import traceback


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def assemble(run):
    run = Path(run).resolve()
    report = json.loads((run / 'ending_preview.json').read_text(encoding='utf-8'))
    capture_audit = None
    if not report['ok']:
        capture_audit = json.loads((run/'ending_preview_capture_audit.json').read_text(encoding='utf-8'))
        assert capture_audit['capture_ok'] and capture_audit['source_assets_unchanged']
        assert capture_audit['original_report_sha256'] == sha(run/'ending_preview.json')
    rows = report['frames']
    assert [r['index'] for r in rows] == list(range(len(rows)))
    for row in rows:
        assert sha(row['path']) == row['sha256'], row['path']
    plan = json.loads(Path(report['audio_plan']).read_text(encoding='utf-8'))
    assert sha(report['audio_plan']) == report['audio_plan_sha256']
    # Derive sequence zero from measured native frame and video frame, including
    # the real CharacterMovement choice duration between E1 and the outcome.
    offsets = {}
    for kind in ('e1', report['ending']):
        phase_rows = [r for r in rows if r['sequence'] == kind]
        estimates = {r['index'] - r['sequence_frame'] for r in phase_rows if r['sequence_frame'] > 0}
        assert len(estimates) == 1, (kind, sorted(estimates))
        offsets[kind] = estimates.pop()
    cues = [c for c in plan['cues'] if c['sequence'] in offsets]
    command = ['ffmpeg', '-hide_banner', '-loglevel', 'warning', '-nostats', '-nostdin', '-n', '-framerate', '30',
               '-i', str(run / 'frames' / 'f%05d.png')]
    filters = []
    timing = []
    for i, cue in enumerate(cues, 1):
        assert sha(cue['wav']) == cue['wav_sha256']
        command += ['-i', cue['wav']]
        start = offsets[cue['sequence']] + cue['start_frame']
        trim = max(0, -start) / 30
        delay = max(0, start) * 1600  # exact 48kHz samples per 30fps frame
        filters.append('[%d:a]atrim=start=%.9f,asetpts=PTS-STARTPTS,volume=%.12f,'
                       'adelay=%dS:all=1[a%d]' % (i, trim, cue['section_volume'], delay, i))
        timing.append({'cue': cue['id'], 'video_start_frame': start,
                       'source_trim_seconds': trim, 'wav_sha256': cue['wav_sha256'],
                       'volume': cue['section_volume']})
    filters.append(''.join('[a%d]' % i for i in range(1, len(cues)+1)) +
                   'amix=inputs=%d:duration=longest:normalize=0,apad=whole_len=%d,atrim=end_sample=%d,asetpts=N/SR/TB[mix]' %
                   (len(cues), len(rows)*1600, len(rows)*1600))
    output = run / ('ending_' + report['ending'] + '_preview_mix.mp4')
    attempt = 1
    while output.exists():
        attempt += 1
        output = run / ('ending_' + report['ending'] + '_preview_mix%02d.mp4'%attempt)
    command += ['-filter_complex', ';'.join(filters), '-map', '0:v', '-map', '[mix]',
                '-c:v', 'libx264', '-threads', '4', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                '-fps_mode', 'passthrough', '-t', '%.9f'%(len(rows)/30), '-c:a', 'aac', '-b:a', '192k',
                '-metadata', 'comment=Preview cue mix; not recorded live audio. Native continuous frames.',
                '-movflags', '+faststart', str(output)]
    subprocess.run(command, check=True)
    receipt = {'movie': str(output), 'sha256': sha(output), 'frames': len(rows),
               'fps': 30, 'duration_seconds': len(rows)/30, 'sequence_zero_video_frames': offsets,
               'audio_kind': 'separately_timed_selected_cue_preview_mix_not_live_audio',
               'cue_timing': timing, 'epilogue_audio_scope':'No live movie audio is present; selected cues only, silence after their tail', 'frame_interpolation': False, 'missing_frame_fill': False,
               'original_run_protected_unchanged': report['protected_unchanged'],
               'capture_only_audit': str(run/'ending_preview_capture_audit.json') if capture_audit else None,
               'command': command}
    (run / 'preview_movie.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt, indent=2))


def capture_runtime():
    import unreal as u
    root = Path(u.Paths.project_dir()).resolve()
    run = Path(os.environ['CINESET_RUN']).resolve()
    assert run.name.startswith('ending_final'), 'Fresh ending_final run required'
    connection_path=Path(os.environ['CATRUN_STAGE3_REVISION_RECEIPT'])
    connection=json.loads(connection_path.read_text(encoding='utf-8-sig'))
    assert connection['ok'] and connection['map_saved']
    assert sha(root/'Content/Maps/Stage3.umap')==connection['map_sha256_after']
    creative_path=Path(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT'])
    creative=json.loads(creative_path.read_text(encoding='utf-8-sig'));assert creative['ok']
    owner = json.loads((run/'owner.json').read_text(encoding='utf-8-sig'))
    assert owner['clock_mode'] == 'fixed30_film_or_cmd' and not owner['audio_enabled']
    os.environ['CATRUN_USE_PLACED_DIRECTOR'] = '1'
    os.environ['CATRUN_REAL_EPILOGUE'] = '0'
    source = root/'Scripts/CineSets/FlowIntegration20261203/film_native_ending_flow.py'
    expected = '1eb21eeb90b43b5e1c03cc652587185fc42289cf5f8b95b3c3a49d91ce86fa1d'
    assert sha(source) == expected, 'Existing fixture changed: review adapter before reuse'
    code = source.read_text(encoding='utf-8-sig')
    assert code.count("<200,'Native flow timeout'") == 1
    code = code.replace("<200,'Native flow timeout'", "<1800,'Native flow timeout'")
    ns = {'__name__': '__ending_preview_fixture__', '__file__': str(source)}
    exec(compile(code, str(source), 'exec'), ns)
    u.unregister_slate_post_tick_callback(ns['S']['handle'])
    original_tick, original_finish = ns['tick'], ns['finish']
    state, base_report = ns['S'], ns['R']
    frames_dir = run/'frames'
    frames_dir.mkdir(exist_ok=False)
    audio_receipt = root/'Saved/CineSets20261202/ending_audio01/ending_audio_sequences.json'
    audio = json.loads(audio_receipt.read_text(encoding='utf-8'))
    assert audio['ok']
    plan = root/'Saved/CatAudioDirector/Ending20261203_Prep03/cue_plan_ue.json'
    report = {'ok': False, 'kind': 'continuous_native_gameviewport_preview', 'ending': ns['ENDING'],
              'fixture_source': str(source), 'fixture_sha256': expected,
              'audio_author_receipt': str(audio_receipt), 'audio_plan': str(plan),
              'audio_plan_sha256': sha(plan), 'audio': 'NoSound; offline selected-cue preview mix only',
              'fps': 30, 'size': [1280,720], 'frames': [], 'source_assets': {},
              'capture_api': 'PlayerController console Shot showui: actual isolated game viewport and Slate overlay, includes native letterbox and epilogue widgets',
              'connection_receipt':str(connection_path),'connection_sha256':sha(connection_path),
              'creative_receipt':str(creative_path),'creative_sha256':sha(creative_path),
              'letterbox_fraction_per_edge':.102,'presentation_observations':[],
              'epilogue_scope':'First observed second only, under fixed simulation clock; no full epilogue/movie/menu completion claim',
              'puzzle_completion_simulated': True, 'full_manual_puzzle_playthrough': False,
              'native_continuous_playback': True, 'sequence_scrubbing': False,
              'frame_interpolation': False, 'missing_frame_fill': False, 'packages_saved': 0}
    for kind,row in creative['sequences'].items():
        asset=connection['sequences'][kind]['new']
        assert asset==row['sequence'],(kind,asset,row['sequence'])
        package=asset.split('.')[0];file=root/'Content'/(package[6:]+'.uasset');digest=sha(file)
        report['source_assets'][kind]={'asset':package,'sha256':digest,'end':row['end']}
        ns['before'][str(file)]=digest
        seq=u.load_asset(asset);assert seq
        actual_audio=[]
        for track in seq.get_tracks():
            if not isinstance(track,u.MovieSceneAudioTrack):continue
            for section in track.get_sections():
                channels=section.get_channels_by_type(u.MovieSceneScriptingFloatChannel)
                actual_audio.append({'id':str(track.get_display_name()),'start':section.get_start_frame(),
                    'end':section.get_end_frame(),'sound':section.get_sound().get_path_name(),
                    'volume':channels[0].get_default()})
        expected_audio=audio['sequences'][kind]['sections']
        assert len(actual_audio)==len(expected_audio),(kind,actual_audio)
        for expected_cue in expected_audio:
            actual=next(x for x in actual_audio if x['id']==expected_cue['id'])
            assert all(actual[k]==expected_cue[k] for k in ('start','end','sound'))
            assert abs(actual['volume']-expected_cue['volume'])<1e-5
        report['source_assets'][kind]['audio_sections']=actual_audio
    ns['before'][str(connection_path)]=sha(connection_path)
    ns['before'][str(creative_path)]=sha(creative_path)
    extra = {'last_game': None, 'pending_finish': None, 'finishing': False, 'verified': 0}
    ns['capture'] = lambda *args: None  # eliminate original sparse-shot requests

    def finish_requested(error=None):
        if error is None and not extra.get('epilogue_sample_complete'):return
        extra['finishing'] = True
        extra['pending_finish'] = error
        extra.setdefault('finish_wall', time.monotonic())
    ns['finish'] = finish_requested

    def check_files(final=False):
        while extra['verified'] < len(report['frames']):
            row = report['frames'][extra['verified']]
            path = Path(row['path'])
            if not path.is_file(): break
            raw = path.read_bytes()
            if not raw.endswith(b'IEND\xaeB`\x82'): break
            assert raw[:8] == b'\x89PNG\r\n\x1a\n'
            assert struct.unpack('>II', raw[16:24]) == (1280,720)
            row['sha256'] = hashlib.sha256(raw).hexdigest()
            extra['verified'] += 1
        if final: assert extra['verified'] == len(report['frames']), 'Missing screenshot, no fill permitted'

    def finish_now():
        error = extra['pending_finish']
        try:
            check_files(final=True)
            coverage = {}
            for kind in ('e1',ns['ENDING']):
                end=report['source_assets'][kind]['end']
                rows = [r for r in report['frames'] if r['sequence']==kind]
                values = [r['sequence_frame'] for r in rows]
                assert values and values[0] <= 1 and values[-1] >= end-2, (kind, values[:1], values[-1:])
                initial_zero_count = len(values) - len(list(__import__('itertools').dropwhile(lambda v: v==0, values)))
                advancing = values[max(0, initial_zero_count-1):]
                assert all(b-a == 1 for a,b in zip(advancing,advancing[1:])), 'Skipped or duplicated advancing sequence frame: '+kind
                assert initial_zero_count <= 4, 'Unexpected long initial native hold'
                coverage[kind] = {'first':values[0], 'last':values[-1], 'count':len(values),
                                  'initial_native_zero_frames_preserved':initial_zero_count}
            report['coverage'] = coverage
            assert extra.get('epilogue_sample_complete'),'Actual epilogue UI sample missing'
            assert any(x['phase'].endswith('EPILOGUE: 4>') or 'EPILOGUE' in x['phase'] for x in report['presentation_observations'])
        except Exception:
            error = (error or '')+'\n'+traceback.format_exc()
        report.update(error=error, ok=not error,
                      protected_unchanged=all(sha(p)==h for p,h in ns['before'].items()))
        report['ok'] = report['ok'] and report['protected_unchanged']
        (run/'ending_preview.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        original_finish(error)

    def tick(dt):
        try:
            check_files()
            if extra['finishing']:
                if extra['verified']==len(report['frames']) or time.monotonic()-extra['finish_wall']>10:
                    finish_now()
                return
            if not extra.get('run_fill_actors'):
                probe_world=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
                if probe_world and probe_world.get_name()=='Stage3':
                    actors={a.get_actor_label():a for a in u.GameplayStatics.get_all_actors_of_class(probe_world,u.PointLight)}
                    labels=['CINE_Ending_RunFill_'+str(i) for i in range(3)]
                    assert all(n in actors for n in labels),'Missing saved run fill lights'
                    extra['run_fill_actors']=[actors[n] for n in labels]
                    hidden=[a.get_editor_property('hidden') for a in extra['run_fill_actors']]
                    assert all(hidden),'Run fill must begin hidden before E1'
                    report['run_fill_checks']={'before_e1_hidden':hidden,'observations':[]}
            original_tick(dt)
            if extra['finishing']: return
            cat = state.get('cat')
            if not cat: return
            world, pc = cat.get_world(), state['pc']
            if not extra.get('viewport_setup'):
                u.SystemLibrary.execute_console_command(world,'r.SetRes 1280x720w',pc)
                u.SystemLibrary.execute_console_command(world,'r.HighResScreenshotDelay 0',pc)
                u.SystemLibrary.execute_console_command(world,'DisableAllScreenMessages',pc)
                extra['viewport_setup'] = True
            if state['phase'] != 'play': return
            if not extra.get('identity_checked'):
                for kind, actor in state['sequenceactors'].items():
                    actual = actor.get_sequence().get_path_name().split('.')[0]
                    assert actual == report['source_assets'][kind]['asset'], (kind,actual)
                report['actual_player'] = cat.get_path_name()
                report['actual_saved_director'] = state['director'].get_path_name()
                extra['identity_checked'] = True
            phase = state['director'].flow.get_phase()
            flow=state['director'].flow
            assert flow.has_ending_letterbox(),'Ending letterbox owner missing'
            assert flow.is_ending_camera_shake_suppressed(),'Ending shake suppression missing'
            if phase == u.CatrunCinematicPhase.EPILOGUE:
                game=u.GameplayStatics.get_time_seconds(world)
                observed={'source':'actual_native_flow_phase_poll','phase':str(phase),'ending':ns['ENDING'],'game':game}
                report['epilogue_phase_observed']=observed;state['epilogue']=observed
                base_report['epilogue_observation_source']='actual_native_flow_phase_poll'
                widgets=[w for w in u.WidgetLibrary.get_all_widgets_of_class(world,u.CatrunEpilogueWidget,False)
                         if w.is_in_viewport() and w.is_visible()]
                assert len(widgets)==1,'Actual saved epilogue widget missing'
                widget=widgets[0]
                extra.setdefault('epilogue_game_start',game)
                report.setdefault('epilogue_ui_samples',[]).append({'game':game,'widget':widget.get_path_name(),
                    'phase':widget.get_presentation_phase(),'picture':widget.get_picture_index(),
                    'elapsed':widget.get_presentation_elapsed(),'media_seconds':widget.get_media_seconds()})
                if game-extra['epilogue_game_start']>=1.:
                    extra['epilogue_sample_complete']=True;finish_requested();return
            if phase not in (u.CatrunCinematicPhase.ARRIVAL,u.CatrunCinematicPhase.CHOICE,u.CatrunCinematicPhase.OUTCOME,u.CatrunCinematicPhase.EPILOGUE):return
            game = u.GameplayStatics.get_time_seconds(world)
            if extra['last_game'] == game: return
            extra['last_game'] = game
            if not report['presentation_observations'] or report['presentation_observations'][-1]['phase']!=str(phase):
                report['presentation_observations'].append({'phase':str(phase),'game':game,'letterbox':True,'shake_suppressed':True})
            kind = 'e1' if phase==u.CatrunCinematicPhase.ARRIVAL else (ns['ENDING'] if phase==u.CatrunCinematicPhase.OUTCOME else None)
            qualified = state['players'][kind].get_current_time().time if kind else None
            precise_frame = qualified.frame_number.value + qualified.sub_frame if qualified else None
            frame = round(precise_frame) if precise_frame is not None else None
            hidden=[a.get_editor_property('hidden') for a in extra['run_fill_actors']]
            expected_hidden=(phase!=u.CatrunCinematicPhase.ARRIVAL or frame>=256)
            # The bridge can publish ARRIVAL before its initial evaluation; retain
            # frame-zero pixels and observations, assert the advancing frames.
            if frame!=0 or phase!=u.CatrunCinematicPhase.ARRIVAL:
                assert all(v==expected_hidden for v in hidden),('Run fill visibility',str(phase),frame,hidden)
            observation={'phase':str(phase),'frame':frame,'hidden':hidden,'expected_hidden':expected_hidden,'initial_evaluation_pending':phase==u.CatrunCinematicPhase.ARRIVAL and frame==0}
            history=report['run_fill_checks']['observations']
            if not history or history[-1]['hidden']!=hidden or history[-1]['phase']!=str(phase):history.append(observation)
            index = len(report['frames'])
            path = frames_dir/('f%05d.png'%index)
            report['frames'].append({'index':index,'path':str(path),'game':game,'phase':str(phase),
                                     'sequence':kind,'sequence_frame':frame,'sequence_precise_frame':precise_frame,
                                     'view':pc.get_view_target().get_actor_label(),
                                     'player_cm':list(cat.get_actor_location().to_tuple())})
            u.SystemLibrary.execute_console_command(world,'Shot showui -nosuffix filename="'+str(path).replace('\\','/')+'"',pc)
            if index%60==0:
                (run/'ending_preview_progress.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        except Exception:
            finish_requested(traceback.format_exc())
    state['handle'] = u.register_slate_post_tick_callback(tick)


if '--assemble' in sys.argv:
    assemble(sys.argv[sys.argv.index('--assemble')+1])
else:
    capture_runtime()

