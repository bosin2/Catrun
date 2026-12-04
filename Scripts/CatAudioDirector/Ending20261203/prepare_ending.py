"""Prepare only already-selected local ending SFX; no provider or game writes."""
import argparse
import datetime
import hashlib
import json
import subprocess
import wave
from pathlib import Path

ROOT = Path('D:/Catrun')
SOURCE = ROOT / 'SourceArt/Audio/Cinematic20261202'
# Display frames, 30 fps. Gains are conservative draft mix values, not listening approval.
CUES = [
    ('E1_Door', 'e1', 'door_creak_open', 0, 60, .55, .02, .4),
    ('E1_Wind', 'e1', 'wind_gate', 0, 120, .32, .3, .8),
    ('E1_Run', 'e1', 'footsteps_run_stone', 165, 255, .60, .08, .15),
    ('E1_Dress', 'e1', 'dress_rustle', 165, 255, .40, .08, .25),
    ('E1_Breath', 'e1', 'panting_female', 255, 345, .65, .08, .25),
    ('A_LeaveWind', 'a', 'wind_gate', 120, 225, .28, .4, .15),
    ('B_LiftDress', 'b', 'dress_rustle', 30, 120, .35, .08, .3),
    ('B_Purr', 'b', 'cat_purr', 120, 210, .70, .25, .25),
    ('A_DayWind', 'day_movie', 'wind_gate', 0, 75, .22, .15, .4),
]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def command(args):
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-4000:])
    return p.stdout, p.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', default='Ending20261203_Prep01')
    args = parser.parse_args()
    assert args.run.replace('_', '').isalnum()
    out = ROOT / 'Saved/CatAudioDirector' / args.run
    out.mkdir(exist_ok=False)
    (out / 'final').mkdir()
    selection = read(SOURCE / 'selection_final.json')
    manifest = read(SOURCE / 'manifest.json')
    candidates = {c['file']: c for item in manifest['items'] for c in item['candidates']}
    plan = {'schema': 'ending_selected_local_audio_v1', 'ok': False,
            'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'fps': 30, 'run': str(out), 'no_provider': True, 'no_bgm': True,
            'gameplay_sound_events_changed': False, 'listening_review': 'not_performed',
            'selection_sha256': sha(SOURCE / 'selection_final.json'),
            'source_manifest_sha256': sha(SOURCE / 'manifest.json'),
            'cues': [], 'sequences': {},
            'deferred': [{'id': 'Bell', 'frames': {'e1': [63, 111], 'a': [0, 30]},
                          'reason': selection['deferred']['bell_small'],
                          'existing_game_asset_candidate': '/Game/Audio/Player/BlackCat/S_CatBell_Test',
                          'enabled': False, 'note': 'No new bell candidate selected; canonical asset use needs current binding verification.'}],
            'limits': ['Gate creak uses first 2 seconds with fade; runtime alignment to native gate reveal needs checking.',
                       'Footstep timing follows current cuts, not individually measured sole-contact frames.',
                       'No continuous E2 bed or BGM is authored.',
                       'Day wind is prepared separately; movie mux/consumer hookup is not performed.']}
    brief = {'assets': []}
    for ident, sequence, key, start, end, gain, fade_in, fade_out in CUES:
        rel = selection['pick'][key]
        src = SOURCE / rel
        provenance = candidates[rel]
        digest = sha(src)
        assert digest == provenance['sha256'], (key, 'source hash mismatch')
        duration = (end-start)/30
        target = out / 'final' / (ident + '.wav')
        dc_filter = 'highpass=f=20,' if key == 'cat_purr' else ''
        filt = f'atrim=duration={duration},asetpts=PTS-STARTPTS,{dc_filter}volume={gain},afade=t=in:d={fade_in},afade=t=out:st={duration-fade_out}:d={fade_out}'
        command(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-n', '-i', str(src),
                 '-af', filt, '-ar', '48000', '-c:a', 'pcm_s16le', str(target)])
        with wave.open(str(target)) as w:
            assert w.getframerate() == 48000 and w.getsampwidth() == 2
            assert abs(w.getnframes()/48000-duration) < 1/48000
            channels = w.getnchannels()
        _, stats = command(['ffmpeg', '-hide_banner', '-nostdin', '-i', str(target),
                            '-af', 'astats=metadata=0:reset=0', '-f', 'null', '-'])
        (out / (ident + '_astats.txt')).write_text(stats, encoding='utf-8')
        assert sha(src) == digest
        plan['cues'].append({'id': ident, 'sequence': sequence, 'source_id': key,
                             'source_path': str(src), 'source_sha256': digest,
                             'provenance': provenance, 'start_frame': start, 'end_frame': end,
                             'duration_seconds': duration, 'gain': gain, 'filter': filt,
                             'wav': str(target), 'wav_sha256': sha(target), 'channels': channels})
        brief['assets'].append({'id': ident, 'kind': 'sfx', 'prompt': key + ' existing selected source, presentation only',
                                'duration_seconds': duration, 'loop': False, 'source_path': str(target)})
    for kind in ['e1', 'a', 'b']:
        receipt = ROOT / f'Saved/CineSets20261202/ending_runtime_sequences01/{kind}/production_sequence.json'
        seq = read(receipt)
        asset_file = ROOT / 'Content' / (seq['asset'][6:] + '.uasset')
        assert seq['ok'] and sha(asset_file) == seq['asset_sha256']
        plan['sequences'][kind] = {'asset': seq['asset'], 'sha256': seq['asset_sha256'],
                                   'frames': seq['frames'], 'cuts': seq['cuts'], 'receipt': str(receipt)}
    plan['ok'] = True
    (out / 'cue_plan.json').write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding='utf-8')
    (out / 'brief.json').write_text(json.dumps(brief, indent=2), encoding='utf-8')
    print(json.dumps({'ok': True, 'cue_count': len(plan['cues']), 'plan': str(out / 'cue_plan.json')}))


if __name__ == '__main__':
    main()
