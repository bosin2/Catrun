"""Codex isolated import via shared runner. Requires BLACKCAT_ENDING_SEAL and *_SEAL_SHA256.
No package save until both clips and all source/source-compressed gates pass.
"""
import json
import os
from pathlib import Path
import sys
import traceback
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import unreal as u
from contract import CLIPS, asset_file, load_seal, protected_files, require, sha, verify_fingerprints
from ue_common import all_poses, context, folder_files, import_one, load_reference, normalize_if_proven, registry, unchanged_reference


def main():
    output = context() / 'blackcat_import_report.json'
    require(not output.exists(), 'Never overwrite a run report')
    report = {'schema': 1, 'kind': 'blackcat_ending_two_clip_import', 'status': 'failed',
              'process_id': os.getpid(), 'saved_packages': [], 'appearance_approved': False}
    protected = sources = None
    old_cvar = world = None
    try:
        seal_path = os.environ['BLACKCAT_ENDING_SEAL']
        seal_sha = os.environ['BLACKCAT_ENDING_SEAL_SHA256']
        seal, docs = load_seal(seal_path, seal_sha)
        sources = seal['source_fingerprints']
        report.update(seal=str(Path(seal_path).resolve()), seal_sha256=seal_sha.lower(), destination=seal['destination'])
        destination = seal['destination']
        run_asset_path = destination.rsplit('/', 1)[0]
        require(not asset_file(run_asset_path).with_suffix('').exists() and not registry(run_asset_path), 'Destination run already exists')
        protected = protected_files()
        report['protected_files_before'] = protected
        mesh, skeleton, idle, ref = load_reference(docs)
        report['reference'] = ref
        world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        old_cvar = u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX')
        report['interchange_fbx_before'] = old_cvar
        u.SystemLibrary.execute_console_command(world, 'Interchange.FeatureFlags.Import.FBX 0')
        require(u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX') == 0, 'Legacy FBX cvar did not apply')
        clips = {}
        report['normalization'] = {}
        for name in CLIPS:
            clips[name] = import_one(docs['folder'], destination, name, skeleton)
            report['normalization'][name] = {}
            normalize_if_proven(clips[name], mesh, skeleton, docs, ref, report['normalization'][name])
        unchanged_reference(mesh, skeleton, idle, docs, ref)
        report['poses'] = all_poses(clips, mesh, skeleton, docs, ref)
        require(report['poses']['passed'], 'One or more full-frame source/compressed/seam checks failed')
        expected = sorted(destination + '/' + n for n in CLIPS)
        require(registry(run_asset_path) == expected, 'Unexpected additional assets in isolated run')
        require(not folder_files(destination), 'Importer saved before explicit all-gates save boundary')
        verify_fingerprints(sources)
        verify_fingerprints(protected)
        for name in CLIPS:
            path = destination + '/' + name
            require(not asset_file(path).exists(), 'Refusing on-disk replacement at save boundary')
            require(u.EditorAssetLibrary.save_loaded_asset(clips[name], only_if_is_dirty=False), 'Failed saving new clip')
            report['saved_packages'].append(path)
        expected_files = {str(asset_file(path)) for path in expected}
        files = folder_files(destination)
        require(set(files) == expected_files, 'Expected exactly two new .uasset files')
        report['saved_files'] = files
        report['status'] = 'saved_requires_fresh_readback'
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        if old_cvar is not None:
            try:
                u.SystemLibrary.execute_console_command(world, 'Interchange.FeatureFlags.Import.FBX ' + str(old_cvar))
                report['interchange_fbx_restored'] = u.SystemLibrary.get_console_variable_int_value('Interchange.FeatureFlags.Import.FBX') == old_cvar
                require(report['interchange_fbx_restored'], 'Cvar restoration failed')
            except Exception:
                report['cvar_restore_error'] = traceback.format_exc(); report['status'] = 'failed'
        for label, items in [('source_files_unchanged', sources), ('protected_files_unchanged', protected)]:
            if items is not None:
                try:
                    verify_fingerprints(items); report[label] = True
                except Exception:
                    report[label] = False; report[label + '_error'] = traceback.format_exc(); report['status'] = 'failed'
        with output.open('x', encoding='utf8') as stream:
            json.dump(report, stream, indent=1, allow_nan=False)
        print('CINESET_BLACKCAT_IMPORT ' + json.dumps({'status': report['status'], 'saved': len(report['saved_packages']), 'report': str(output)}))
    if report['status'] != 'saved_requires_fresh_readback':
        raise RuntimeError('BlackCat import failed; inspect ' + str(output))


if __name__ == '__main__':
    main()
