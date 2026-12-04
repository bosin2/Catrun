"""Wire the saved ending sequences and epilogue into Stage3, once.

Run only after the matching native build and epilogue authoring have completed:
  CATRUN_EPILOGUE_RECEIPT=<absolute path to epilogue_candidate.json>
  run.ps1 -Mode cmd -Script FlowIntegration20261203/place_ending_director.py
          -Label <fresh label> -BackupStage3
This map-writing operation deliberately requires the original serial runner.
"""
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
sys.path.insert(0, str(ROOT / 'Scripts/CineSets/ProductionSequences20261203'))
import author

HALL = '/Game/Maps/Stage3'
LABELS = {'e1': 'ending_e1_author04', 'a': 'ending_a_author08', 'b': 'ending_b_author04'}
SEQUENCE_BUNDLE = os.environ.get('CATRUN_ENDING_SEQUENCE_BUNDLE', 'ending_runtime_sequences01')
DIRECTOR_LABEL = 'CINE_Ending_Director_20261203'
DIRECTOR_TAG = 'CatrunEndingDirector'


def need(value, message):
    if not value:
        raise RuntimeError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def transform(value):
    return u.Transform(u.Vector(*value['t']), u.Quat(*value['q']).rotator(), u.Vector(*value['s']))


def transform_row(value):
    return {'t': list(value.translation.to_tuple()), 'q': list(value.rotation.to_tuple()),
            's': list(value.scale3d.to_tuple())}


def snapshot(actor):
    return {'label': actor.get_actor_label(), 'transform': actor.get_actor_transform().export_text(),
            'tags': list(map(str, actor.tags)), 'hidden': actor.get_editor_property('hidden'),
            'components': {c.get_path_name(): c.get_world_transform().export_text()
                           for c in actor.get_components_by_class(u.SceneComponent)}}


def main():
    report = {'ok': False, 'kind': 'placed_native_ending_director', 'map': HALL,
              'map_saved': False, 'runtime_tested': False, 'appearance_approved': False,
              'known_issues': ['Continuous gameplay, both branches, real epilogue and menu return require the final integrated run.',
                               'Minor camera crops and hair presentation have not received final integrated review.',
                               'Opening remains separately authored; this operation only changes Stage3.']}
    try:
        need(RUN.parent == ROOT / 'Saved/CineSets20261202', 'Unexpected run directory')
        need(not (RUN / 'ending_director_placement.json').exists(), 'Receipt already exists')
        lock = ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt'
        owner = lock.read_text()

        def check_lock():
            need(owner.startswith('cine-sets cmd ' + RUN.name + ' pid=') and lock.read_text() == owner,
                 'Map writes require this run to own the serial editor lock')

        check_lock()
        map_file = author.package_path(HALL, '.umap')
        map_before = sha(map_file)
        backup = read(RUN / 'backup.json')
        need(Path(backup['source']).resolve() == map_file.resolve() and
             backup['sha256'].lower() == map_before and sha(backup['backup']) == map_before,
             'The current run requires a matching -BackupStage3 receipt')
        report.update(backup=backup, map_sha256_before=map_before)
        receipts = {}
        pins = {}
        for kind, label in LABELS.items():
            path = (ROOT / 'Saved/CineSets20261202' / SEQUENCE_BUNDLE / kind / 'production_sequence.json'
                    if SEQUENCE_BUNDLE else ROOT / 'Saved/CineSets20261202' / label / 'production_sequence.json')
            receipt = read(path)
            need(receipt['ok'] and receipt['sequence'] == kind and receipt['map'] == HALL,
                 'Missing or incompatible sequence receipt: ' + kind)
            need(receipt['map_sha256'].lower() == map_before, 'Stage3 changed since sequence authoring: ' + kind)
            need(sha(author.package_path(receipt['asset'])) == receipt['asset_sha256'], 'Sequence bytes changed: ' + kind)
            for clip in receipt['clips'].values():
                need(sha(author.package_path(clip['asset'])) == clip['sha256'], 'Animation bytes changed: ' + clip['asset'])
            receipts[kind] = receipt
            pins[kind] = {'receipt': str(path), 'receipt_sha256': sha(path),
                          'asset': receipt['asset'], 'asset_sha256': receipt['asset_sha256']}
        e1dir = ROOT / 'Saved/CineSets20261202' / SEQUENCE_BUNDLE / 'e1' if SEQUENCE_BUNDLE else ROOT / 'Saved/CineSets20261202' / LABELS['e1']
        bdir = ROOT / 'Saved/CineSets20261202' / SEQUENCE_BUNDLE / 'b' if SEQUENCE_BUNDLE else ROOT / 'Saved/CineSets20261202' / LABELS['b']
        e1stage = read(e1dir / 'ending_e1_staging.json')
        bstage = read(bdir / 'ending_b_readback_staging.json')
        epi_path = Path(os.environ['CATRUN_EPILOGUE_RECEIPT'])
        need(epi_path.is_absolute() and epi_path.is_file(), 'Provide the absolute epilogue receipt path')
        epi = read(epi_path)
        need(epi['ok'] and epi.get('widget_class'), 'Actual epilogue candidate is not authored')
        epi_class = u.load_class(None, epi['widget_class'])
        need(epi_class, 'Epilogue widget class could not be loaded')
        # Loading and dirty checks happen before any level mutation.
        world, actors = author.level(u, HALL, map_before)
        sub = u.get_editor_subsystem(u.EditorActorSubsystem)
        existing = list(sub.get_all_level_actors())
        reserved_labels = {DIRECTOR_LABEL} | {v[0] for v in author.ACTORS.values()}
        reserved_tags = {DIRECTOR_TAG} | {v[1] for v in author.ACTORS.values()}
        need(not any(isinstance(a, u.CatrunEndingDirector) or a.get_actor_label() in reserved_labels or
                     reserved_tags.intersection(map(str, a.tags)) for a in existing),
             'An ending director/sequence actor is already placed; preserving it without replacement')
        objectives = author.one([a for a in existing if isinstance(a, u.CatrunStage3Objectives)], 'Expected one Stage3 objective actor')
        cameras = list(dict.fromkeys(row[2] for r in receipts.values() for row in r['cuts']))
        for endpoint in ('CAM_E1_01_CatOTS_Low', 'CAM_E2_QuarterView_Fixed'):
            if endpoint not in cameras:
                cameras.append(endpoint)
        camera_objects = {label: author.one(actors.get(label, []), 'Missing or ambiguous camera: ' + label) for label in cameras}
        seqs = {}
        for kind, receipt in receipts.items():
            seq = u.load_asset(receipt['asset'])
            need(isinstance(seq, u.LevelSequence) and not seq.get_spawnables(), 'Expected possessable-only level sequence')
            need(seq.get_playback_start() == 0 and seq.get_playback_end() == {'e1': 600, 'a': 225, 'b': 210}[kind], 'Wrong sequence duration')
            author.one([b for b in seq.get_bindings() if 'CatrunEndingPlayer' in map(str, b.get_binding_tags())], 'Expected one player tag')
            for label, actor_path in receipt['actor_paths'].items():
                need(author.one(actors.get(label, []), 'Bound actor missing: ' + label).get_path_name() == actor_path,
                     'Bound actor path changed: ' + label)
            seqs[kind] = seq
        author.check_clean(u)
        old = {a.get_path_name(): snapshot(a) for a in existing}
        protected = {str(p): sha(p) for p in [*list((ROOT/'Content').rglob('*.umap')), *list((ROOT/'Config').glob('*.ini'))]
                     if p.resolve() != map_file.resolve()}
        for receipt in receipts.values():
            protected[str(author.package_path(receipt['asset']))] = receipt['asset_sha256']
        report.update(sequences=pins, epilogue={'receipt': str(epi_path), 'sha256': sha(epi_path), 'widget_class': epi['widget_class']})
        check_lock()
        placed = {}
        for kind, (label, tag) in author.ACTORS.items():
            actor = sub.spawn_actor_from_class(u.LevelSequenceActor, u.Vector(), u.Rotator())
            need(actor, 'Could not spawn ' + label)
            actor.set_actor_label(label)
            actor.set_editor_property('tags', [u.Name(tag)])
            actor.set_editor_property('level_sequence_asset', seqs[kind])
            author.settings(u, actor)
            need(actor.get_sequence() == seqs[kind], 'Sequence assignment failed')
            placed[kind] = actor
        director = sub.spawn_actor_from_class(u.CatrunEndingDirector, u.Vector(), u.Rotator())
        need(director, 'Could not spawn native ending director')
        director.set_actor_label(DIRECTOR_LABEL)
        director.set_editor_property('tags', [u.Name(DIRECTOR_TAG)])
        director.set_editor_property('epilogue_class', epi_class)
        director.set_editor_property('arm_on_begin_play', True)
        bridge = director.sequences
        values = {'objectives': objectives, 'flow': director.flow, 'choice': director.choice,
                  'arrival': placed['e1'], 'leave_outcome': placed['a'], 'stay_outcome': placed['b'],
                  'first_camera': camera_objects['CAM_E1_01_CatOTS_Low'], 'quarter_view': camera_objects['CAM_E2_QuarterView_Fixed'],
                  'presentation_cameras': list(camera_objects.values()), 'leave_box': director.leave_volume, 'stay_box': director.stay_volume,
                  'step_turn_clip': u.load_asset(receipts['e1']['clips']['StepTurn']['asset']),
                  'held_gaze_clip': u.load_asset(receipts['e1']['clips']['HeldGaze']['asset']), 'entry_walk_cm': 100.,
                  'adapt_outcome_player': True, 'stay_reference_entry': transform(bstage['fixture_entry'])}
        for key, value in values.items():
            bridge.set_editor_property(key, value)
        leave = u.Vector(-250, -4500, 30)
        stay = u.Vector(*bstage['fixture_entry']['t'])
        director.leave_volume.set_world_location(leave, False, True)
        director.leave_volume.set_box_extent(u.Vector(90, 5, 60), True)
        director.stay_volume.set_world_location(stay, False, True)
        director.stay_volume.set_box_extent(u.Vector(12, 5, 60), True)
        relative = os.environ.get('CATRUN_ENDING_ENTRY_RELATIVE', '1') == '1'
        refs = {'use_entry_relative_arrival': relative, 'arrival_reference_entry': transform(e1stage['entry']),
                'arrival_reference_first_camera': camera_objects['CAM_E1_01_CatOTS_Low'].get_actor_transform(),
                'arrival_reference_leave_box': director.leave_volume.get_world_transform(),
                'arrival_reference_stay_box': director.stay_volume.get_world_transform()}
        for key, value in refs.items():
            bridge.set_editor_property(key, value)
        need(director.get_editor_property('arm_on_begin_play') is True and director.get_editor_property('epilogue_class') == epi_class,
             'Director properties did not survive readback')
        need(all((list(bridge.get_editor_property(key)) == value if key == 'presentation_cameras'
                  else bridge.get_editor_property(key) == value) for key, value in values.items()),
             'Bridge reference readback mismatch')
        new_paths = {a.get_path_name() for a in [*placed.values(), director]}
        now = {a.get_path_name(): snapshot(a) for a in sub.get_all_level_actors()}
        need(set(now) - new_paths == set(old) and all(now[path] == value for path, value in old.items()),
             'An existing actor or its component transforms changed')
        need(author.dirty_names(u) == {HALL}, 'Only Stage3 may be dirty; external actors need dedicated handling')
        need(all(sha(path) == digest for path, digest in protected.items()), 'A protected package/config changed')
        check_lock()
        need(sha(map_file) == map_before, 'Concurrent Stage3 disk change before save')
        report.update(director=director.get_path_name(), placed={kind: actor.get_path_name() for kind, actor in placed.items()},
                      auto_arm=True, entry_relative=relative, adapt_outcome_player=True,
                      reference_entry=e1stage['entry'], stay_reference_entry=bstage['fixture_entry'],
                      leave={'transform': transform_row(director.leave_volume.get_world_transform()), 'extent_cm': [90, 5, 60]},
                      stay={'transform': transform_row(director.stay_volume.get_world_transform()), 'extent_cm': [12, 5, 60]},
                      preserved_actor_count=len(old), presentation_cameras=cameras)
        need(u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level(), 'Stage3 save failed')
        report['map_saved'] = True
        report['map_sha256_after'] = sha(map_file)
        report['protected_unchanged'] = all(sha(path) == digest for path, digest in protected.items())
        need(report['protected_unchanged'], 'A protected file changed during save')
        report['ok'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        (RUN/'ending_director_placement.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('CINESET_ENDING_DIRECTOR_PLACEMENT', report['ok'], report.get('error', ''))
    if not report['ok']:
        raise RuntimeError(report.get('error', 'Ending placement failed'))


main()
