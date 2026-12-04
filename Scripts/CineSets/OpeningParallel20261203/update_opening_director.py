"""Change only the saved MainMenu opening director's consumer01 class to consumer02.

Requires the serial run.ps1 editor lock and CATRUN_OPENING_CONSUMER_RECEIPT
pointing at the completed consumer02 receipt. Creates a verified MainMenu backup.
This helper never spawns/replaces a director or modifies an existing menu widget.
"""
import hashlib,json,os,shutil,sys,traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP='/Game/Maps/MainMenu';MAP_FILE=ROOT/'Content/Maps/MainMenu.umap'
LABEL='CINE_Opening_Director_20261203';TAG='CatrunOpeningDirector'
OLD_CLASS='/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_consumer01/WBP_OpeningPlayer.WBP_OpeningPlayer_C'
NEW_CLASS='/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_consumer02/WBP_OpeningPlayer.WBP_OpeningPlayer_C'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(value,message):
    if not value:raise RuntimeError(message)
def snap(actor):
    return {'class':actor.get_class().get_path_name(),'label':actor.get_actor_label(),
            'transform':actor.get_actor_transform().export_text(),'tags':list(map(str,actor.tags)),
            'hidden':actor.get_editor_property('hidden'),
        'components':{c.get_path_name():c.get_world_transform().export_text() for c in actor.get_components_by_class(u.SceneComponent)}}
def package_file(class_path):return ROOT/'Content'/(class_path.split('.')[0][6:]+'.uasset')

r={'ok':False,'kind':'update_existing_opening_director_class','map':MAP,'map_saved':False,'runtime_tested':False}
try:
    need(RUN.parent==ROOT/'Saved/CineSets20261202','Unexpected run path')
    need(not (RUN/'opening_director_update.json').exists(),'Update receipt already exists')
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    def locked():need(owner.startswith('cine-sets cmd '+RUN.name+' pid=') and lock.read_text()==owner,'This run must own the serial map-write lock')
    locked()
    receipt=Path(os.environ['CATRUN_OPENING_CONSUMER_RECEIPT'])
    need(receipt.is_absolute() and receipt.is_file(),'Provide an existing absolute consumer02 receipt path')
    source=json.loads(receipt.read_text(encoding='utf-8-sig'))
    need(source.get('ok') and source.get('widget_class')==NEW_CLASS,'Expected the completed consumer02 class receipt')
    movie=Path(source['assembly']['movie'])
    need(movie.is_absolute() and movie.is_file() and sha(movie)==source['movie_sha256'],'Consumer02 movie hash mismatch')
    opening=u.load_class(None,NEW_CLASS);need(opening,'Cannot load consumer02 widget class')
    sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'));import author
    author.check_clean(u)
    before=sha(MAP_FILE)
    protected_paths=[*list((ROOT/'Content').rglob('*.umap')),*list((ROOT/'Config').glob('*.ini')),
                     ROOT/'Content/UI/WBP_MainMenu.uasset',package_file(OLD_CLASS),package_file(NEW_CLASS),movie,receipt]
    protected={str(p):sha(p) for p in protected_paths if p.resolve()!=MAP_FILE.resolve()}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level(MAP),'Cannot load MainMenu')
    author.check_clean(u)
    actors=u.get_editor_subsystem(u.EditorActorSubsystem);existing=list(actors.get_all_level_actors())
    directors=[a for a in existing if isinstance(a,u.CatrunOpeningDirector)]
    need(len(directors)==1,'Expected exactly one saved opening director')
    director=directors[0]
    need(director.get_actor_label()==LABEL and TAG in map(str,director.tags),'Unexpected opening director identity')
    prior=director.get_editor_property('opening_class')
    need(prior and prior.get_path_name()==OLD_CLASS,'Existing director must still reference consumer01')
    old={a.get_path_name():snap(a) for a in existing}
    oldmenu=director.get_editor_property('main_menu_class')
    oldauto=director.get_editor_property('auto_start')
    backupdir=ROOT/'Saved/Backups'/('OpeningDirectorUpdate_'+RUN.name);backupdir.mkdir(parents=True,exist_ok=False)
    backup=backupdir/'MainMenu.umap';shutil.copy2(MAP_FILE,backup)
    need(sha(backup)==before and sha(MAP_FILE)==before,'MainMenu backup hash mismatch')
    r.update(backup=str(backup),map_sha256_before=before,opening_receipt=str(receipt),opening_receipt_sha256=sha(receipt),
             previous_widget_class=OLD_CLASS,widget_class=NEW_CLASS,director=director.get_path_name())
    locked();director.modify();director.set_editor_property('opening_class',opening)
    need(director.get_editor_property('opening_class')==opening,'Class assignment failed')
    need(director.get_editor_property('main_menu_class')==oldmenu and director.get_editor_property('auto_start')==oldauto,'Director startup/menu settings changed')
    need({a.get_path_name():snap(a) for a in actors.get_all_level_actors()}==old,'Existing actor identity/transform/components changed')
    need(all(sha(Path(p))==h for p,h in protected.items()),'Protected file changed before save')
    need(sha(MAP_FILE)==before,'MainMenu changed externally before save')
    locked();need(le.save_current_level(),'MainMenu save failed');r['map_saved']=True
    r.update(ok=True,map_sha256_after=sha(MAP_FILE),existing_actor_count=len(existing),protected_unchanged=all(sha(Path(p))==h for p,h in protected.items()))
    r['ok']=r['ok'] and r['protected_unchanged']
except Exception:r['error']=traceback.format_exc()
(RUN/'opening_director_update.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print('CINESET_OPENING_DIRECTOR_UPDATE',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','Preservation failed'))
