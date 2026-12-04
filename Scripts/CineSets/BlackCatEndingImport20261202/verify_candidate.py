"""Fresh UE process only: no import/controller/save paths; writes one JSON report.
Required BLACKCAT_ENDING_IMPORT_REPORT and BLACKCAT_ENDING_IMPORT_REPORT_SHA256.
"""
import json
import os
from pathlib import Path
import sys
import traceback
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import unreal as u
from contract import CLIPS, asset_file, load_seal, protected_files, read, require, sha, verify_fingerprints
from ue_common import all_poses, context, folder_files, load_reference, registry, unchanged_reference


def main():
    output = context() / 'blackcat_verify_report.json'
    require(not output.exists(), 'Never overwrite a run report')
    report = {'schema': 1, 'kind': 'blackcat_ending_fresh_readback', 'status': 'failed',
              'process_id': os.getpid(), 'packages_written': 0, 'appearance_approved': False}
    sources = protected = files = None
    try:
        imported_path = Path(os.environ['BLACKCAT_ENDING_IMPORT_REPORT']).resolve(strict=True)
        require(sha(imported_path) == os.environ['BLACKCAT_ENDING_IMPORT_REPORT_SHA256'].lower(), 'Import report SHA mismatch')
        imported = read(imported_path)
        require(imported['status'] == 'saved_requires_fresh_readback' and imported['process_id'] != os.getpid(), 'Successful separate import process required')
        require(imported['source_files_unchanged'] is True and imported['protected_files_unchanged'] is True, 'Import preservation failed')
        seal, docs = load_seal(imported['seal'], imported['seal_sha256'])
        sources = seal['source_fingerprints']
        protected = protected_files()
        verify_fingerprints(imported['protected_files_before'])
        files = imported['saved_files']
        verify_fingerprints(files)
        destination = seal['destination']
        expected_paths = [destination + '/' + n for n in CLIPS]
        require(imported['saved_packages'] == expected_paths
                and set(files) == {str(asset_file(p)) for p in expected_paths}
                and imported['interchange_fbx_restored'] is True,
                'Import must save exactly two expected packages and restore the FBX cvar')
        require(destination == imported['destination'] and folder_files(destination) == files, 'Saved candidate inventory/hash changed')
        require(registry(destination.rsplit('/', 1)[0]) == sorted(destination + '/' + n for n in CLIPS), 'Candidate has additional/missing registry assets')
        mesh, skeleton, idle, ref = load_reference(docs)
        require(ref == imported['reference'], 'Fresh reference/Idle differs from author process')
        report['reference'] = ref
        clips = {name: u.load_asset(destination + '/' + name) for name in CLIPS}
        require(all(isinstance(c, u.AnimSequence) for c in clips.values()), 'Saved clips missing/wrong class')
        report['poses'] = all_poses(clips, mesh, skeleton, docs, ref)
        require(report['poses']['passed'], 'Fresh all-frame source/compressed/seam QA failed')
        unchanged_reference(mesh, skeleton, idle, docs, ref)
        report.update(destination=destination, saved_files=files, import_report=str(imported_path),
                      status='passed_requires_runtime_visual_review')
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        for label, items in [('source_files_unchanged', sources), ('protected_files_unchanged', protected), ('candidate_files_unchanged', files)]:
            if items is not None:
                try:
                    verify_fingerprints(items); report[label] = True
                except Exception:
                    report[label] = False; report[label + '_error'] = traceback.format_exc(); report['status'] = 'failed'
        with output.open('x', encoding='utf8') as stream:
            json.dump(report, stream, indent=1, allow_nan=False)
        print('CINESET_BLACKCAT_VERIFY ' + json.dumps({'status': report['status'], 'report': str(output)}))
    if report['status'] != 'passed_requires_runtime_visual_review':
        raise RuntimeError('BlackCat fresh verification failed; inspect ' + str(output))


if __name__ == '__main__':
    main()
