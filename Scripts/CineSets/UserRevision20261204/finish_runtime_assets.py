"""One serial lease: wall controller, portal references, then latest test-map copy.
Every operation writes its own receipt before the next starts; no implicit retry.
"""
import json, os, runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = Path(os.environ['CINESET_RUN'])
prior_path = Path(os.environ['CATRUN_STAGE3_REVISION_RECEIPT'])
prior = json.loads(prior_path.read_text(encoding='utf-8-sig'))
assert prior['ok'] and prior['map_saved']
os.environ['CATRUN_STAGE3_EXPECTED_SHA256'] = prior['map_sha256_after']
runpy.run_path(str(HERE/'World/apply_wall_controller.py'), run_name='__main__')
walls = json.loads((RUN/'wall_controller_applied.json').read_text(encoding='utf-8-sig'))
assert walls['ok'] and walls['map_saved']
latest = dict(prior)
latest.update(prior_layout_receipt=str(prior_path),
              map_sha256_before=walls['map_sha256_before'],
              map_sha256_after=walls['map_sha256_after'],
              wall_controller_receipt=str(RUN/'wall_controller_applied.json'))
(RUN/'layout_applied.json').write_text(json.dumps(latest,ensure_ascii=False,indent=2),encoding='utf8')
os.environ['CATRUN_STAGE3_EXPECTED_SHA256'] = walls['map_sha256_after']
if os.environ.get('CATRUN_PORTAL_SEQUENCE_PLAN'):
    runpy.run_path(str(HERE/'connect_portal_sequences.py'), run_name='__main__')
runpy.run_path(str(HERE/'World/author_ending_test_map.py'), run_name='__main__')
