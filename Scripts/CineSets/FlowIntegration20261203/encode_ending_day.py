"""Encode the verified 75 rendered field frames; preserve any existing movie."""
import hashlib
import json
from pathlib import Path
import subprocess
import argparse

ROOT = Path(__file__).resolve().parents[3]
parser=argparse.ArgumentParser();parser.add_argument('--run',default='ending_day02');parser.add_argument('--movie',default='field_day01.mp4');args=parser.parse_args()
assert args.run.replace('_','').isalnum() and args.movie.startswith('field_day') and args.movie.endswith('.mp4') and Path(args.movie).name==args.movie
RUN = ROOT / 'Saved/CineSets20261202' / args.run
MOVIE = ROOT / 'Content/Movies/CatrunEnding20261203' / args.movie
report = json.loads((RUN / 'field_day.json').read_text())
assert report['ok'] and report['protected_unchanged'] and len(report['rows']) == 75
assert not MOVIE.exists(), 'Refusing to replace a movie'
for i, row in enumerate(report['rows']):
    frame = RUN / ('f%04d.png' % i)
    assert row['frame'] == i and hashlib.sha256(frame.read_bytes()).hexdigest() == row['sha256']
MOVIE.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-n', '-framerate', '30',
                '-start_number', '0', '-i', str(RUN / 'f%04d.png'), '-frames:v', '75',
                '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart', str(MOVIE)], check=True)
probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames',
                '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate,nb_read_frames,duration',
                '-of', 'json', str(MOVIE)], text=True))['streams'][0]
assert int(probe['nb_read_frames']) == 75 and probe['r_frame_rate'] == '30/1'
assert (probe['width'], probe['height']) == (1920,1080)
assert abs(float(probe['duration']) - 2.5) < .001
result = dict(ok=True, path=str(MOVIE), sha256=hashlib.sha256(MOVIE.read_bytes()).hexdigest(),
              bytes=MOVIE.stat().st_size, probe=probe, source_receipt=str(RUN / 'field_day.json'))
(RUN / 'encoded_movie.json').write_text(json.dumps(result, indent=2))
print(json.dumps(result, indent=2))
