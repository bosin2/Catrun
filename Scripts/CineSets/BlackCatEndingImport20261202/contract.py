"""Pure Python delivery gates; does not import bpy/unreal or start applications."""
import hashlib
import json
import math
from pathlib import Path
import re
import natural78

ROOT = Path('C:/Users/whghk/Catrun')
SOURCE = Path('C:/Users/whghk/Desktop/CastleKit/BlackCat/Final/SK_BlackCat_Final.blend')
SOURCE_SHA = '07a220d70764ff0cda34e77da3344797847b77547de8df7aa88a5eb6df8c3327'
BASE = ROOT / 'SourceArt/Cinematics/BlackCatEnding'
# Root-authorized NEW candidate outputs; originals are not moved to this drive.
CANDIDATE_BASE = Path('D:/CatrunCandidates/BlackCatEnding')
PREFIX = 'AN_BlackCat_Ending_'
MASTER = PREFIX + 'LookBackGaze'
CLIPS = (PREFIX + 'EarPerkLookBack', PREFIX + 'HeldGazeTail')
COUNTS = {MASTER: 91, CLIPS[0]: 46, CLIPS[1]: 46}
BLINK_GATE = 'scale_matches_idle_with_exact_original_blink_exception'
BLINK_BONES = frozenset(f'Lid_{part}_{side}_{i:02d}'
    for part in ('Upper', 'Lower') for side in ('L', 'R') for i in range(8))
BLINK_WEIGHTS = {'16': 0., '17': .5, '18': 1., '19': .84375, '20': .5, '21': .15625, '22': 0.}
PAWS = ('paw_F_L', 'paw_F_R', 'paw_H_L', 'paw_H_R')
ORIGINAL_ACTIONS = {'AN_BlackCat_' + n for n in ('BasketEnter', 'BellShake', 'CautiousWalk', 'Idle',
    'JumpDown', 'Landing', 'Run', 'Sleep', 'StandUp', 'WakeUp', 'Walk')}
MESH = '/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final'
SKELETON = '/Game/Characters/BlackCat/Final/Skeletons/SKEL_BlackCat_Final'
IDLE = '/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle'
WITNESSES = {
    MESH: '9b5b3cf9a6e633b3ae040443c8cc956326035a616445d38e76b1d49d7dd98a4e',
    SKELETON: 'd3e475cdc1e408c114c932fa7e6866735e14fae587cc0c6355744a28e59d9b01',
    IDLE: '7b71be1345dc2794280ebd0080ef8a6aec65be935560ba33ae286df73f23b898',
}
QA_FILES = ('preservation_author', 'preservation_reload', 'numeric_qa', 'reimport',
            'source_bones', 'source_animation_matrices', 'frame_samples', 'seams')
NUMERIC_KEYS = {BLINK_GATE, 'finite', 'root_fixed', 'paws_planted_world', 'no_paw_drift',
                'mesh_not_sinking', 'ears_never_flatten', 'reads_as_looking_back', 'no_excess_neck_twist',
                'turn_end_equals_hold_start', 'continuous_equals_splits', 'hold_loop_position',
                'hold_loop_velocity', 'turn_to_hold_velocity'}
RELOAD_KEYS = {'source_sha_expected', 'original_data_equal', 'counts', 'source_has_exactly_the_11',
               'work_actions', 'ue_files_unchanged'}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def asset_file(asset):
    require(isinstance(asset, str) and re.fullmatch(r'/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+', asset),
            'Only canonical project package paths supported')
    return ROOT / 'Content' / (asset[6:] + '.uasset')


def matrix(value):
    require(isinstance(value, list) and len(value) == 4 and all(isinstance(row, list) and len(row) == 4 for row in value), 'Invalid 4x4 matrix')
    require(all(type(x) in (int, float) and math.isfinite(x) for row in value for x in row), 'Nonfinite/nonnumeric source matrix')
    require(max(abs(x - y) for x, y in zip(value[3], [0, 0, 0, 1])) < 1e-8, 'Non-affine source matrix')
    return value


def vector(value, length, label):
    require(isinstance(value, list) and len(value) == length
            and all(type(x) in (int, float) and math.isfinite(x) for x in value), 'Invalid finite vector: ' + label)
    return value


def validate_blink_contract(numeric, reload):
    c = numeric['source_blink_scale_contract']
    require(c['source_signature'] == reload['source']['signature']
            and c['work_blend_sha256'] == reload['work_blend_sha256'], 'Blink evidence is for another source/work file')
    require(c['reference_actions'] == {'idle': ['AN_BlackCat_Idle', 1], 'sleep': ['AN_BlackCat_Sleep', 1]}
            and c['allowed_actions'] == [MASTER, CLIPS[0]] and c['blink_frame_weights'] == BLINK_WEIGHTS
            and c['component_tolerance'] == 1e-4, 'Exact original blink scope/schedule/tolerance changed')
    envelope = c['original_eyelid_scale_envelope']
    require(set(envelope) == BLINK_BONES, 'Blink exception must name exactly the original32 Lid bones')
    for name, row in envelope.items():
        for key in ('idle', 'sleep', 'min', 'max'):
            require(min(vector(row[key], 3, name + ':' + key)) > 0, 'Nonpositive original blink scale')
        require(row['min'] == [min(x, y) for x, y in zip(row['idle'], row['sleep'])]
                and row['max'] == [max(x, y) for x, y in zip(row['idle'], row['sleep'])], 'Blink envelope inconsistent')
    require(set(numeric['report']) == set(COUNTS), 'Numeric action metrics missing')
    for name, count in COUNTS.items():
        row = numeric['report'][name]
        error = row['scale_expected_error']['value']
        require(row['frames'] == count and row['finite'] is True and row['scales_positive_finite'] is True
                and type(error) in (int, float) and math.isfinite(error) and 0 <= error <= 1e-4,
                'Original blink scale measurement failed: ' + name)


def load_delivery(folder):
    folder = Path(folder).resolve(strict=True)
    require(folder.parent in (BASE.resolve(), CANDIDATE_BASE.resolve())
            and re.fullmatch(r'Run_[A-Za-z0-9_]+', folder.name),
            'Source must be one immediate BlackCatEnding Run folder in an explicitly authorized candidate root')
    docs = {name: read(folder / 'QA' / (name + '.json')) for name in QA_FILES}
    manifest = read(folder / 'manifest.json')
    require(manifest['fps'] == 30 and manifest['native_to_game_scale'] == 2, '30fps/native scale2 contract changed')
    specs = {row['action']: row for row in manifest['clips']}
    require(len(manifest['clips']) == 3 and set(specs) == set(COUNTS), 'Expected master and exactly two split actions')
    for name, count in COUNTS.items():
        require(specs[name]['frames'] == [1, count] and specs[name]['seconds'] == (count - 1) / 30, 'Frame/seconds contract changed: ' + name)
    work = folder / 'SK_BlackCat_EndingE1.blend'
    require(Path(manifest['work_blend']).resolve() == work, 'Manifest work blend escaped delivery')
    author, reload = docs['preservation_author'], docs['preservation_reload']
    require(sha(SOURCE) == SOURCE_SHA == author['source_sha256_before'] == author['source_sha256_after'] == reload['source_sha256'], 'Original source SHA mismatch')
    require(author['signature_before'] == author['signature_after'] == reload['source']['signature'] == reload['work']['signature'], 'Original static/action signature changed')
    require(author['geometry_or_rig_changed'] is False and author['bones'] == 78, 'Author identity guard failed')
    require(set(author['new_actions']) == set(COUNTS) and len(author['new_actions']) == 3
            and set(author['original_actions']) == ORIGINAL_ACTIONS and len(author['original_actions']) == 11, 'Author action inventory mismatch')
    require(set(reload['source']['actions']) == ORIGINAL_ACTIONS and len(reload['source']['actions']) == 11
            and set(reload['work']['actions']) == ORIGINAL_ACTIONS | set(COUNTS) and len(reload['work']['actions']) == 14,
            'Reload action names are not exact original11 + new3')
    require(sha(work) == author['work_blend_sha256'] == reload['work_blend_sha256'], 'Work blend differs from author/reload evidence')
    require(RELOAD_KEYS <= set(reload['checks']) and all(v is True for v in reload['checks'].values()), 'Reload preservation not complete/pass')
    for snapshot in (reload['source'], reload['work']):
        require(all(snapshot[key] == value for key, value in
                    {'bones': 78, 'vertices': 7485, 'triangles': 14910, 'material_slots': 7}.items()),
                'Reload measured identity counts differ')
    for role, asset in (('ue_mesh', MESH), ('ue_skeleton', SKELETON)):
        expected = WITNESSES[asset]
        require(sha(asset_file(asset)) == expected == author['ue_hashes_before'][role] == author['ue_hashes_after'][role] == reload['ue_hashes'][role], 'Protected UE witness mismatch: ' + role)
    require(sha(asset_file(IDLE)) == WITNESSES[IDLE], 'Protected Idle witness mismatch')
    numeric = docs['numeric_qa']
    natural = manifest.get('contract')
    numeric_keys = (NUMERIC_KEYS - {'reads_as_looking_back'} | {'natural78_contract'}) if natural else NUMERIC_KEYS
    require(numeric_keys <= set(numeric['checks']) and all(v is True for v in numeric['checks'].values()) and numeric['failed'] == [], 'Numeric source QA incomplete/failed')
    validate_blink_contract(numeric, reload)
    require(numeric['manifest'] == manifest and numeric['seams'] == docs['seams'], 'QA is for a different manifest/seam payload')
    require(set(numeric['exported']) == set(COUNTS), 'All three source FBX exports must pass; only two will be imported')
    for name, count in COUNTS.items():
        item = numeric['exported'][name]
        fbx = folder / 'FBX' / (name + '.fbx')
        require(Path(item['file']).resolve() == fbx and item['frames'] == [1, count], 'FBX path/frame mismatch')
        require(fbx.stat().st_size == item['bytes'] > 1000 and sha(fbx) == item['sha256'], 'FBX bytes/hash mismatch')
    rt = docs['reimport']
    require(rt['failed'] == [] and len(rt['results']) == 3, 'All three FBX roundtrips required')
    require({r['file'] for r in rt['results']} == {n + '.fbx' for n in COUNTS}, 'Roundtrip file inventory differs')
    for row in rt['results']:
        count = COUNTS[row['file'][:-4]]
        require(row['pass'] is True and row['hierarchy_equal'] is True and row['bones'] == 78 and row['actions'] == 1,
                'Roundtrip hierarchy/action gate failed')
        require(row['frame_range'] == row['expected_range'] == [1, count] and row['fps'] == 30 and row['nonfinite'] == 0,
                'Roundtrip frames/fps/finite gate failed')
        require(type(row['fps_base']) in (int, float) and math.isfinite(row['fps_base']) and abs(row['fps_base'] - 1) <= 1e-6
                and row['compared_frames'] == count and row['compared_bone_samples'] == count * 78,
                'Roundtrip must measure every frame/bone at true30fps')
        for key, ceiling in [('max_joint_position_error_game_cm', .001), ('max_rest_joint_error_game_cm', .001), ('max_skinning_matrix_component_error', 1e-4)]:
            require(math.isfinite(row[key]) and 0 <= row[key] < ceiling, 'Roundtrip error exceeds source threshold: ' + key)
        require(all(math.isfinite(x) and abs(x - 1) < 1e-6 for x in row['armature_scale']) and len(row['armature_scale']) == 3, 'Roundtrip armature scale mismatch')
    bones = docs['source_bones']
    require(len(bones) == 78 and len({n.casefold() for n in bones}) == 78 and [n for n, r in bones.items() if r['parent'] is None] == ['root'], 'Source hierarchy is not Final78/root')
    require(BLINK_BONES | set(PAWS) | {'head'} <= set(bones), 'Required source bones absent')
    for name, item in bones.items():
        matrix(item['matrix'])
        require(item['parent'] is None or item['parent'] in bones, 'Missing parent: ' + name)
        chain, parent = {name}, item['parent']
        while parent:
            require(parent not in chain, 'Cyclic source hierarchy')
            chain.add(parent); parent = bones[parent]['parent']
    for key in ('source_animation_matrices', 'frame_samples'):
        require(set(docs[key]) == set(COUNTS), key + ': missing source action')
    for name, count in COUNTS.items():
        frames = docs['source_animation_matrices'][name]
        samples = docs['frame_samples'][name]
        require(len(frames) == len(samples) == count, 'Source sample count mismatch')
        for index, (frame, sample) in enumerate(zip(frames, samples), 1):
            require(set(frame) == set(bones) and sample['frame'] == index and abs(sample['seconds'] - (index - 1) / 30) < 1e-9, 'Source frame/bone schema mismatch')
            for value in frame.values():
                matrix(value)
            require(sample['original_blink_weight'] == (BLINK_WEIGHTS.get(str(index), 0.) if name in (MASTER, CLIPS[0]) else 0.),
                    'Sample blink scope/weight changed')
            vector(sample['root_game_cm'], 3, 'root')
            vector([sample['head_heading_deg']], 1, 'heading')
            require(set(sample['paws_world_game_cm']) == set(PAWS), 'Paw sample inventory differs')
            for paw in PAWS:
                vector(sample['paws_world_game_cm'][paw], 3, paw)
    paths = [SOURCE, work, folder / 'manifest.json']
    if natural:
        natural78.binding(natural)
        contract_path = ROOT / 'Saved/AgentCollaboration/20261202/cccc/BLACKCAT_NATURAL78_CONTRACT_v1.md'
        require(Path(natural['path']).resolve() == contract_path.resolve() and sha(contract_path) == natural78.SHA,
                'Natural78 recorded contract bytes differ')
        decision = Path(natural['opus_decision']['path']).resolve(strict=True)
        require(sha(decision) == natural78.OPUS_SHA, 'Natural78 static decision bytes differ')
        author_ref = manifest['measured_qa']
        author_measured = (folder / author_ref['report']).resolve(strict=True)
        require(author_measured.parent == (folder/'QA').resolve()
                and sha(author_measured) == author_ref['report_sha256'], 'Author measurement bytes changed')
        ref = numeric['contract_measure']
        require(ref['schema'] == natural78.SCHEMA and ref['work_blend_sha256'] == sha(work),
                'Fresh independent contract measurement provenance differs')
        measured = (folder / ref['report']).resolve(strict=True)
        require(measured.parent == (folder/'QA').resolve() and measured.suffix == '.json'
                and measured != (folder/author_ref['report']).resolve()
                and sha(measured) == ref['report_sha256'] != author_ref['report_sha256'],
                'Independent contract report must be fresh, distinct and hash-bound')
        report = read(measured)
        measured_rows = natural78.independent(report, natural, sha(work), MASTER, CLIPS)
        # Compare the fresh mesh measurement's heading to the exported pose samples.
        for row, sample in zip(measured_rows, docs['frame_samples'][MASTER]):
            require(abs(row['head_heading_deg']-sample['head_heading_deg']) <= 1e-4,
                    'Contract report heading differs from exported master')
        natural78.heading([r['head_heading_deg'] for r in docs['frame_samples'][CLIPS[0]]],
                          [r['head_heading_deg'] for r in docs['frame_samples'][CLIPS[1]]])
        docs['natural78_measurement'] = report
        paths += [contract_path, decision, author_measured, measured]
    paths += [folder / 'QA' / (name + '.json') for name in QA_FILES]
    paths += [folder / 'FBX' / (name + '.fbx') for name in COUNTS]
    docs.update(manifest=manifest, folder=folder, fingerprints={str(p): sha(p) for p in paths})
    return docs


def verify_fingerprints(items):
    require(isinstance(items, dict) and bool(items), 'Empty fingerprint inventory cannot prove preservation')
    changes = [p for p, expected in items.items() if not Path(p).is_file() or sha(p) != expected]
    require(not changes, 'Protected files changed: ' + repr(changes))


def protected_files():
    # Exact SHA coverage: all original Final cat packages, all project maps, and
    # existing cinematic animation packages. No package outside the new two is saved.
    paths = set((ROOT / 'Content/Characters/BlackCat/Final').rglob('*.uasset'))
    paths.update((ROOT / 'Content').rglob('*.umap'))
    paths.update(p for p in (ROOT / 'Content/Cinematics').rglob('*.uasset') if p.name.startswith(('AN_', 'A_')))
    return {str(p): sha(p) for p in sorted(paths)}


def load_seal(path, expected_sha):
    path = Path(path).resolve(strict=True)
    require(re.fullmatch(r'[a-fA-F0-9]{64}', expected_sha) and sha(path) == expected_sha.lower(), 'Review seal SHA mismatch')
    seal = read(path)
    require(seal['schema'] == 2 and re.fullmatch(r'Run_[A-Za-z0-9_]+', seal['run']), 'Invalid seal/run schema')
    require(seal['destination'] == '/Game/Cinematics/BlackCatEnding/' + seal['run'] + '/Animations', 'Destination escaped isolated run')
    verify_fingerprints(seal['source_fingerprints'])
    verify_fingerprints(seal['importer_fingerprints'])
    require(seal['importer_fingerprints'] == {str(p): sha(p) for p in sorted(Path(__file__).resolve().parent.glob('*.py'))},
            'Importer seal must cover every current Python module')
    docs = load_delivery(seal['source_folder'])
    require(docs['fingerprints'] == seal['source_fingerprints'], 'Source file inventory changed after review')
    verify_acceptance(seal['review_acceptance'], docs)
    return seal, docs


def verify_acceptance(acceptance, docs):
    """Codex records this only after reading Claude's actual visual and process evidence.

    A schema check is not an automated art judgment. Evidence hashes bind the
    independent decision to this delivery and survive the fresh UE readback.
    """
    require(acceptance['reviewer'] == 'codex_review' and acceptance['visual_reviewer'] == 'claude_blender'
            and acceptance['status'] == 'accepted_for_isolated_import', 'Independent review acceptance missing')
    if docs.get('manifest', {}).get('contract'):
        require(acceptance.get('contract_sha256') == natural78.SHA,
                'Visual/process acceptance must explicitly bind Natural78')
    require(acceptance['source_fingerprints'] == docs['fingerprints'], 'Visual/process acceptance is for a different delivery')
    require(set(acceptance['process_exit_codes']) == {'reload', 'qa', 'reimport', 'review'}
            and all(type(v) is int and v == 0 for v in acceptance['process_exit_codes'].values()), 'Actual four native exit0 results required')
    require(acceptance['full_motion_reviewed'] is True and acceptance['unresolved_blockers'] == [], 'Source visual blockers remain')
    require(acceptance['review_method'] in ('realtime_playback', 'all_temporal_samples'), 'Explicit actual motion review method required')
    verify_fingerprints(acceptance['evidence_fingerprints'])
