"""One serial lease: thumbnails, Stage3, portals and MainMenu; stop on failure.

Each bounded child retains its own backups and receipt. Test-map copy is a
separate operation against the resulting Stage3 hash.
"""
import json, os, runpy, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
SCRIPTS = ROOT / 'Scripts/CineSets'
steps = [
    ('thumbnails', 'UserRevision20261204/Menu/chapter_thumbnails.py', 'import.json'),
    ('stage3', 'UserRevision20261204/connect_stage3.py', 'layout_applied.json'),
    ('portals', 'UserRevision20261204/connect_portal_sequences.py', 'portal_sequences_connected.json'),
    ('opening', 'ClaudeOpening20261203/connect_consumer.py', 'opening_director_update.json'),
]
report = {'ok': False, 'steps': []}
try:
    assert os.environ['CATRUN_THUMBNAIL_MODE'] == 'import'
    for name, script, receipt in steps:
        runpy.run_path(str(SCRIPTS / script), run_name='__main__')
        result = json.loads((RUN / receipt).read_text(encoding='utf-8-sig'))
        assert result['ok'], name + ' failed'
        report['steps'].append({'step': name, 'receipt': str(RUN / receipt)})
        (RUN / 'integration.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    report['ok'] = True
except Exception:
    report['error'] = traceback.format_exc()
finally:
    (RUN / 'integration.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
if not report['ok']:
    raise RuntimeError(report['error'])
