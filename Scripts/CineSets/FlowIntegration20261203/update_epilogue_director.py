"""Update only the existing Stage3 director's epilogue01 class to epilogue02.

Requires the serial run.ps1 editor lock and an absolute
CATRUN_EPILOGUE_CONSUMER_RECEIPT pointing to completed epilogue_candidate.json.
Backs up Stage3; never creates actors or saves another package.
"""
import hashlib
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
MAP = '/Game/Maps/Stage3'
MAP_FILE = ROOT / 'Content/Maps/Stage3.umap'
LABEL = 'CINE_Ending_Director_20261203'
TAG = 'CatrunEndingDirector'
BASE = '/Game/Cinematics/OpeningEnding/Epilogue20261203/'
OLD_CLASS = BASE + 'Run_ending_epilogue01/WBP_Epilogue.WBP_Epilogue_C'
NEW_CLASS = BASE + 'Run_ending_epilogue02/WBP_Epilogue.WBP_Epilogue_C'
MOVIE = ROOT / 'Content/Movies/CatrunEnding20261203/field_day02.mp4'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def need(value, message):
    if not value:
        raise RuntimeError(message)


def snapshot(actor):
    return {
        'class': actor.get_class().get_path_name(),
        'label': actor.get_actor_label(),
        'transform': actor.get_actor_transform().export_text(),
        'tags': list(map(str, actor.tags)),
        'hidden': actor.get_editor_property('hidden'),
        'components': {
            component.get_path_name(): {
                'class': component.get_class().get_path_name(),
                'transform': component.get_world_transform().export_text(),
                'tags': list(map(str, component.get_editor_property('component_tags'))),
            }
            for component in actor.get_components_by_class(u.SceneComponent)
        },
    }


def protected_files(receipt):
    # Content hashes cover every pre-existing map/asset/movie, not just the two
    # widget Blueprints. Stage3 alone is the authorized disk mutation.
    paths = [p for p in (ROOT / 'Content').rglob('*')
             if p.is_file() and p.resolve() != MAP_FILE.resolve()]
    paths.extend(p for p in (ROOT / 'Config').rglob('*') if p.is_file())
    paths.extend(p for p in (ROOT / 'Saved/SaveGames').rglob('*') if p.is_file())
    paths.append(receipt)
    return {str(p): sha(p) for p in paths}


report = {'ok': False, 'kind': 'update_existing_ending_director_epilogue_class',
          'map': MAP, 'map_saved': False, 'runtime_tested': False}
try:
    need(RUN.parent == ROOT / 'Saved/CineSets20261202', 'Unexpected run directory')
    need(not (RUN / 'epilogue_director_update.json').exists(), 'Update receipt already exists')
    lock = ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner = lock.read_text()

    def locked():
        need(owner.startswith('cine-sets cmd ' + RUN.name + ' pid=') and lock.read_text() == owner,
             'This run must own the serial map-write lock')

    locked()
    receipt = Path(os.environ['CATRUN_EPILOGUE_CONSUMER_RECEIPT'])
    need(receipt.is_absolute() and receipt.is_file(), 'Provide an absolute epilogue02 receipt path')
    source = json.loads(receipt.read_text(encoding='utf-8-sig'))
    need(source.get('ok') is True and source.get('widget_class') == NEW_CLASS,
         'Expected the completed epilogue02 widget class receipt')
    movie = Path(source['movie'])
    need(movie.is_absolute() and movie.resolve() == MOVIE.resolve() and movie.is_file(),
         'Expected the fresh field_day02.mp4 movie')
    need(sha(movie) == source['movie_sha256'], 'Epilogue02 movie hash mismatch')
    sys.path.insert(0, str(ROOT / 'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    epilogue = u.load_class(None, NEW_CLASS)
    need(epilogue, 'Cannot load epilogue02 widget class')
    author.check_clean(u)
    before = sha(MAP_FILE)
    protected = protected_files(receipt)
    le = u.get_editor_subsystem(u.LevelEditorSubsystem)
    need(le.load_level(MAP), 'Cannot load Stage3')
    author.check_clean(u)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    existing = list(actors.get_all_level_actors())
    directors = [a for a in existing if isinstance(a, u.CatrunEndingDirector)]
    need(len(directors) == 1, 'Expected exactly one saved ending director')
    director = directors[0]
    need(director.get_actor_label() == LABEL and TAG in map(str, director.tags),
         'Unexpected ending director identity')
    need(sum(a.get_actor_label() == LABEL or TAG in map(str, a.tags) for a in existing) == 1,
         'Ambiguous reserved ending director label/tag')
    prior = director.get_editor_property('epilogue_class')
    need(prior and prior.get_path_name() == OLD_CLASS,
         'Existing director must still reference epilogue01; refusing replacement/repeated update')
    old = {a.get_path_name(): snapshot(a) for a in existing}
    fixed_props = ['arm_on_begin_play', 'flow', 'choice', 'sequences', 'leave_volume', 'stay_volume']
    original_props = {name: director.get_editor_property(name) for name in fixed_props}
    backupdir = ROOT / 'Saved/Backups' / ('EpilogueDirectorUpdate_' + RUN.name)
    backupdir.mkdir(parents=True, exist_ok=False)
    backup = backupdir / 'Stage3.umap'
    shutil.copy2(MAP_FILE, backup)
    need(sha(backup) == before and sha(MAP_FILE) == before, 'Stage3 backup hash mismatch')
    report.update(backup=str(backup), backup_sha256=before, map_sha256_before=before,
                  epilogue_receipt=str(receipt), epilogue_receipt_sha256=sha(receipt),
                  previous_widget_class=OLD_CLASS, widget_class=NEW_CLASS,
                  movie=str(movie), movie_sha256=sha(movie), director=director.get_path_name(),
                  protected_file_count=len(protected))
    (RUN / 'epilogue_protected_before.json').write_text(json.dumps(protected, indent=2), encoding='utf-8')
    locked()
    director.modify()
    director.set_editor_property('epilogue_class', epilogue)
    need(director.get_editor_property('epilogue_class') == epilogue, 'Class assignment failed')
    need(all(director.get_editor_property(name) == value for name, value in original_props.items()),
         'Director startup/components changed')
    need({a.get_path_name(): snapshot(a) for a in actors.get_all_level_actors()} == old,
         'Existing actor/component identity, transform or tags changed')
    need(author.dirty_names(u) == {MAP}, 'Only Stage3 may be dirty')
    need(all(Path(p).is_file() and sha(p) == digest for p, digest in protected.items()),
         'Protected file changed before save')
    need(sha(MAP_FILE) == before, 'Stage3 changed externally before save')
    locked()
    need(le.save_current_level(), 'Stage3 save failed')
    report['map_saved'] = True
    report.update(map_sha256_after=sha(MAP_FILE), existing_actor_count=len(existing),
                  protected_unchanged=all(Path(p).is_file() and sha(p) == digest
                                          for p, digest in protected.items()))
    need(report['protected_unchanged'], 'Protected file changed during save')
    need({a.get_path_name(): snapshot(a) for a in actors.get_all_level_actors()} == old,
         'Actor/component snapshot changed during save')
    author.check_clean(u)
    report['ok'] = True
except Exception:
    report['error'] = traceback.format_exc()
(RUN / 'epilogue_director_update.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print('CINESET_EPILOGUE_DIRECTOR_UPDATE', report['ok'])
if not report['ok']:
    raise RuntimeError(report.get('error', 'Preservation failed'))
