"""2026-12-04 user revision: new opening delivery = adopted_frames05 delivery with
 - all 1163 lead frames replaced by one full film run of the revised LS_Opening_Field (same timeline, so audio anchors hold)
 - OP_06 replaced by the simplified panel (menu-matched composition kept)
Everything else (audio cues, anchors, other illustrations, wipes) is copied unchanged.
usage: make_delivery.py <film_run_dir> <op06_mp4_json> <out_delivery.json>
"""
import hashlib, json, sys
from pathlib import Path

film, op06, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')), Path(sys.argv[3])
BASE = Path(r'D:\Catrun\Saved\CatAudioDirector\ClaudeOpening20261203\adopted_frames05\delivery.json')
d = json.loads(BASE.read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
fj = json.loads((film / 'film.json').read_text(encoding='utf-8'))
assert fj['ok'] and fj['frames_spec'] == 'all', 'full film run required'
n = d['lead']['count']
frames = []
for i in range(n):
    p = film / ('f%04d.png' % i)
    assert p.is_file(), p
    frames.append({'index': i, 'path': str(p), 'sha256': sha(p)})
d['lead'] = {'directory': str(film), 'pattern': 'f%04d.png', 'first_index': 0, 'count': n, 'frames': frames}
ill = [x for x in d['illustrations'] if x['id'] == 'OP_06_Sleep'][0]
ill.update(path=op06['path'], sha256=op06['sha256'], source=op06['source'], source_sha256=op06['source_sha256'])
d['delivery_reference'] = 'Claude 2026-12-04 user revision: darker night, wider/high hug, peer art fixes (cfg17); OP06 simplified'
d['source_film_receipt'] = [str(film / 'film.json')]
d.pop('replacement', None); d.pop('replacement_history', None)
d['technical_decisions'] = d['technical_decisions'] + ['2026-12-04: single full film of revised sequence; timeline unchanged so anchors/cues unchanged. OP06 replaced by simplified panel (same composition).']
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(d, indent=1), encoding='utf-8')
print('ok', out, n)
