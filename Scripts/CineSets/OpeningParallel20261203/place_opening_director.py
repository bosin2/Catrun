"""Place the configured opening director in MainMenu under the serial editor lock.

Never run this with run_parallel.ps1. A byte-verified MainMenu backup is created
before mutation; only that level is saved. Existing menus and directors are preserved.
"""
import hashlib,json,os,shutil,sys,traceback
from pathlib import Path
import unreal as u

ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP='/Game/Maps/MainMenu';MAP_FILE=ROOT/'Content/Maps/MainMenu.umap'
LABEL='CINE_Opening_Director_20261203';TAG='CatrunOpeningDirector'
RECEIPT=Path(os.environ.get('CATRUN_OPENING_CONSUMER_RECEIPT',str(ROOT/'Saved/CineSets20261202/opening_consumer01/opening_consumer.json')))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(v,message):
    if not v:raise RuntimeError(message)
def snap(a):return {'label':a.get_actor_label(),'transform':a.get_actor_transform().export_text(),'tags':list(map(str,a.tags))}

r={'ok':False,'map':MAP,'map_saved':False,'runtime_tested':False}
try:
    need(RUN.parent==ROOT/'Saved/CineSets20261202','Unexpected run path')
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    def locked():need(owner.startswith('cine-sets cmd '+RUN.name+' pid=') and lock.read_text()==owner,'This run must own the serial map-write lock')
    locked()
    need(RECEIPT.is_absolute() and RECEIPT.is_file(),'Opening receipt must be an existing absolute path')
    source=json.loads(RECEIPT.read_text(encoding='utf-8-sig'))
    need(source.get('ok') and source.get('widget_class'),'Opening content receipt is incomplete')
    opening=u.load_class(None,source['widget_class']);need(opening,'Cannot load authored opening widget')
    menu=u.load_class(None,'/Game/UI/WBP_MainMenu.WBP_MainMenu_C');need(menu,'Existing menu class is missing')
    movie=Path(source['assembly']['movie']);need(movie.is_file() and sha(movie)==source['movie_sha256'],'Opening movie bytes changed')
    sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'));import author
    author.check_clean(u)
    before=sha(MAP_FILE)
    protected={str(p):sha(p) for p in [*list((ROOT/'Content').rglob('*.umap')),*list((ROOT/'Config').glob('*.ini'))] if p.resolve()!=MAP_FILE.resolve()}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level(MAP),'Could not load MainMenu')
    author.check_clean(u)
    actors=u.get_editor_subsystem(u.EditorActorSubsystem);existing=list(actors.get_all_level_actors())
    need(not any(isinstance(a,u.CatrunOpeningDirector) or a.get_actor_label()==LABEL or TAG in map(str,a.tags) for a in existing),'An opening director already exists; refusing replacement')
    old={a.get_path_name():snap(a) for a in existing}
    backupdir=ROOT/'Saved/Backups'/('OpeningDirector_'+RUN.name);backupdir.mkdir(parents=True,exist_ok=False)
    backup=backupdir/'MainMenu.umap';shutil.copy2(MAP_FILE,backup)
    need(sha(backup)==before and sha(MAP_FILE)==before,'MainMenu backup hash mismatch')
    r.update(backup=str(backup),map_sha256_before=before,opening_receipt=str(RECEIPT),opening_receipt_sha256=sha(RECEIPT),widget_class=source['widget_class'])
    locked()
    director=actors.spawn_actor_from_class(u.CatrunOpeningDirector,u.Vector(),u.Rotator());need(director,'Native opening director unavailable')
    director.set_actor_label(LABEL);director.set_editor_property('tags',[u.Name(TAG)])
    director.set_editor_property('opening_class',opening);director.set_editor_property('main_menu_class',menu);director.set_editor_property('auto_start',True)
    need({a.get_path_name():snap(a) for a in existing}==old,'An existing actor changed')
    need(all(sha(Path(p))==h for p,h in protected.items()),'Unrelated map/config changed before save')
    need(sha(MAP_FILE)==before,'MainMenu file changed externally')
    locked();need(le.save_current_level(),'MainMenu save failed');r['map_saved']=True
    r.update(ok=True,director=director.get_path_name(),map_sha256_after=sha(MAP_FILE),existing_actor_count=len(existing))
    r['protected_unchanged']=all(sha(Path(p))==h for p,h in protected.items());r['ok']=r['ok'] and r['protected_unchanged']
except Exception:r['error']=traceback.format_exc()
(RUN/'opening_director_placement.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print('CINESET_OPENING_DIRECTOR_PLACEMENT',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','Preservation failed'))
