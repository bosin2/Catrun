"""Use installed local-pipeline QA outputs, restoring prepared mix levels in UE."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path('D:/Catrun')
sys.path.insert(0, str(ROOT / 'Scripts/CatAudioDirector'))
from cat_audio import loudness, Runner
from unreal_bridge import validate_plan

p = argparse.ArgumentParser()
p.add_argument('--prepared', required=True)
p.add_argument('--pipeline', required=True)
a = p.parse_args()
prepared, pipeline = Path(a.prepared).resolve(), Path(a.pipeline).resolve()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
plan, manifest, qa = read(prepared / 'cue_plan.json'), read(pipeline / 'manifest.json'), read(pipeline / 'qa_report.json')
assert manifest['status'] == 'ready_for_import' and qa['passed'] and qa['complete_asset_set']
validated = validate_plan(read(pipeline / 'import_plan.json'))
items = {x['id']: x for x in manifest['assets']}
for cue in plan['cues']:
    item = items[cue['id']]
    assert item['qa']['passed']
    measured = loudness(cue['wav'], -20, Runner())
    cue['prepared_mix_wav'] = cue['wav']
    cue['prepared_mix_sha256'] = cue['wav_sha256']
    cue['mix_target_lufs'] = float(measured['input_i'])
    cue['normalized_lufs'] = item['qa']['integrated_lufs']
    cue['section_volume'] = min(1., 10**((cue['mix_target_lufs']-cue['normalized_lufs'])/20))
    cue.update(wav=item['path'], wav_sha256=item['sha256'], channels=item['channels'])
plan.update(pipeline_run=str(pipeline), pipeline_qa=str(pipeline / 'qa_report.json'),
            pipeline_qa_sha256=sha(pipeline / 'qa_report.json'), pipeline_import_plan=str(pipeline / 'import_plan.json'),
            pipeline_manifest_sha256=sha(pipeline / 'manifest.json'),
            maou_timing_evidence={'layout': str(ROOT / 'Scripts/CineSets/ProductionSequences20261203/layout.py'),
                                  'idle': [0,165], 'run': [165,213], 'stop': [213,255],
                                  'transform_evidence': str(ROOT / 'Saved/CineSets20261202/ending_runtime_sequences01/e1/guard.json')},
            execution_fallback={'role':'general worker reads cat_audio_edit.toml and cat_audio_unreal.toml',
                'bridge_inspect':'localhost8000 refused; no live MCP/editor state claimed',
                'import_route':'root-authorized isolated commandlet with installed bridge plan validation and SoundFactory logic',
                'runtime_audio_proven':False})
(prepared / 'cue_plan_ue.json').write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding='utf-8')
print(json.dumps({'ok':True,'plan':str(prepared/'cue_plan_ue.json'),'mix_gains':{c['id']:round(c['section_volume'],4) for c in plan['cues']}}))
