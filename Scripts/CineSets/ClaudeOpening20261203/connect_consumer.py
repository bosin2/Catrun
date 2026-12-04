"""Serial MainMenu update: current consumer02 -> completed fresh Claude consumer.

CATRUN_OPENING_CONSUMER_RECEIPT is absolute. No spawning or other asset saves.
An optional menu_image_override is accepted only with exact fresh texture,
original PNG provenance and package coverage; every other fixed default remains.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
MAP = '/Game/Maps/MainMenu'
MAP_FILE = ROOT/'Content/Maps/MainMenu.umap'
OLD_CLASS = '/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_consumer02/WBP_OpeningPlayer.WBP_OpeningPlayer_C'
NEW_ROOT = '/Game/Cinematics/OpeningEnding/ClaudeOpening20261203/'

def need(value,message):
    if not value:
        raise RuntimeError(message)

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def package_file(asset):
    package=asset.split('.')[0]
    need(package.startswith('/Game/') and '..' not in package,'Invalid asset path')
    return ROOT/'Content'/(package[6:]+'.uasset')

def snap(actor):
    components={}
    for component in actor.get_components_by_class(u.ActorComponent):
        row={'class':component.get_class().get_path_name(),'tags':list(map(str,component.get_editor_property('component_tags')))}
        if isinstance(component,u.SceneComponent):
            row['transform']=component.get_world_transform().export_text()
        components[component.get_path_name()]=row
    return {'class':actor.get_class().get_path_name(),'label':actor.get_actor_label(),
            'transform':actor.get_actor_transform().export_text(),'tags':list(map(str,actor.tags)),
            'hidden':actor.get_editor_property('hidden'),'components':components}

report={'ok':False,'kind':'connect_final_claude_opening_consumer','map':MAP,'map_saved':False,'runtime_tested':False}
try:
    need(RUN.parent==ROOT/'Saved/CineSets20261202','Unexpected run directory')
    need(not (RUN/'opening_director_update.json').exists(),'Connection receipt already exists')
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner=lock.read_text()
    def locked():
        need(owner.startswith('cine-sets cmd '+RUN.name+' pid=') and lock.read_text()==owner,'This run must own serial map-write lock')
    locked()
    expected_connected_class=OLD_CLASS
    previous_connection=os.environ.get('CATRUN_PRIOR_OPENING_CONNECTION_RECEIPT')
    if previous_connection:
        previous_path=Path(previous_connection)
        need(previous_path.is_absolute() and previous_path.is_file(),'Absolute prior connection required')
        previous=json.loads(previous_path.read_text(encoding='utf-8-sig'))
        need(previous.get('ok') is True and previous.get('map_saved') is True,'Prior connection failed')
        need(sha(MAP_FILE)==previous['map_sha256_after'],'MainMenu changed since previous connection')
        expected_connected_class=previous['widget_class']
        need(expected_connected_class.startswith(NEW_ROOT+'Run_'),'Unexpected previous Claude class')
        report['prior_connection_receipt']=str(previous_path)
        report['prior_connection_sha256']=sha(previous_path)
    receipt=Path(os.environ['CATRUN_OPENING_CONSUMER_RECEIPT'])
    need(receipt.is_absolute() and receipt.is_file(),'Absolute completed consumer receipt required')
    data=json.loads(receipt.read_text(encoding='utf-8-sig'))
    need(data.get('ok') is True and data.get('protected_unchanged') is True and data.get('prior_consumer')==OLD_CLASS,
         'Expected preserved clone of consumer02')
    new_class=data['widget_class']
    need(re.fullmatch(re.escape(NEW_ROOT)+r'Run_[A-Za-z0-9_-]+/WBP_OpeningPlayer\.WBP_OpeningPlayer_C',new_class),'Unexpected fresh consumer class')
    need(new_class==data['destination']+'/WBP_OpeningPlayer.WBP_OpeningPlayer_C','Consumer destination mismatch')
    movie=Path(data['movie_path'])
    need(movie.is_absolute() and movie.parent.resolve()==(ROOT/'Content/Movies/CatrunOpening20261203').resolve() and
         movie.name.startswith('Opening_Claude_') and movie.suffix=='.mp4','Expected freshly published Claude movie')
    need(sha(movie)==data['movie_sha256'],'Published movie hash mismatch')
    image_override=data.get('menu_image_override')
    need(data.get('asset_hashes') and len(data['asset_hashes'])==(3 if image_override else 2),'Expected exact consumer package hash coverage')
    fixed=('MovieMaterial','MenuMatchedImage','WipeMaterial','RevealSeconds','MenuFadeSeconds')
    if image_override:
        image_path=Path(image_override['source'])
        need(image_path.is_absolute() and image_path.is_file() and sha(image_path)==image_override['source_sha256'], 'Menu source image changed')
        raw=image_path.read_bytes()
        need(raw.startswith(b'\x89PNG\r\n\x1a\n') and list(struct.unpack('>II',raw[16:24]))==image_override['size'], 'Menu source PNG metadata mismatch')
        expected_image=data['destination']+'/T_MenuMatchedImage.T_MenuMatchedImage'
        need(image_override['asset']==expected_image and data['menu_reveal_image']==expected_image and expected_image in data['asset_hashes'], 'Menu override must be exact declared fresh texture')
        fixed=tuple(key for key in fixed if key!='MenuMatchedImage')
    need(data['defaults_preserved']==list(fixed), 'Declared fixed defaults mismatch')
    for asset,digest in data['asset_hashes'].items():
        need(asset.startswith(data['destination']+'/') and sha(package_file(asset))==digest,'Consumer package hash mismatch')
    need(new_class.rsplit('.',1)[0]+'.WBP_OpeningPlayer' in data['asset_hashes'] and data['source'] in data['asset_hashes'],'Incomplete consumer hash coverage')
    assembly_receipt=Path(data['assembly_receipt'])
    need(assembly_receipt.is_absolute() and sha(assembly_receipt)==data['assembly_receipt_sha256'],'Assembly receipt changed')
    assembly=json.loads(assembly_receipt.read_text(encoding='utf-8-sig'))
    need(assembly.get('mode')=='assembled' and assembly.get('ok') is True and assembly.get('sources_preserved') is True,
         'Final assembly receipt no longer valid')
    need(assembly['movie_sha256']==data['movie_sha256'],'Published movie differs from final assembly')
    sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    opening=u.load_class(None,new_class)
    need(opening,'Cannot load final opening class')
    defaults=u.get_default_object(opening)
    need(defaults.get_editor_property('OpeningSource').get_path_name()==data['source'],'Opening media binding mismatch')
    old_defaults=u.get_default_object(u.load_class(None,OLD_CLASS))
    for key in fixed:
        need(defaults.get_editor_property(key)==old_defaults.get_editor_property(key),'Consumer02 defaults changed: '+key)
    if image_override:
        texture=defaults.get_editor_property('MenuMatchedImage')
        need(isinstance(texture,u.Texture2D) and texture.get_path_name()==expected_image, 'Menu image binding mismatch')
        need(u.EditorAssetLibrary.get_metadata_tag(texture,'CatrunSourceSHA256')==image_override['source_sha256'], 'Menu image provenance metadata mismatch')
        need([texture.blueprint_get_size_x(),texture.blueprint_get_size_y()]==image_override['size'], 'Menu texture dimensions mismatch')
        report['menu_image_override']=image_override
    author.check_clean(u)
    before=sha(MAP_FILE)
    paths=[p for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*')
           if p.is_file() and p.resolve()!=MAP_FILE.resolve()]+[receipt,assembly_receipt]
    protected={str(p):sha(p) for p in paths}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem)
    need(le.load_level(MAP),'Cannot load MainMenu')
    author.check_clean(u)
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    existing=list(actors.get_all_level_actors())
    candidates=[a for a in existing if isinstance(a,u.CatrunOpeningDirector)]
    need(len(candidates)==1,'Expected exactly one saved opening director')
    director=candidates[0]
    need(director.get_actor_label()=='CINE_Opening_Director_20261203' and 'CatrunOpeningDirector' in map(str,director.tags),'Director identity mismatch')
    need(sum(a.get_actor_label()=='CINE_Opening_Director_20261203' or 'CatrunOpeningDirector' in map(str,a.tags) for a in existing)==1,'Ambiguous reserved director identity')
    prior=director.get_editor_property('opening_class')
    need(prior and prior.get_path_name()==expected_connected_class,'Unexpected current opening consumer')
    old={a.get_path_name():snap(a) for a in existing}
    menu=director.get_editor_property('main_menu_class')
    automatic=director.get_editor_property('auto_start')
    backupdir=ROOT/'Saved/Backups'/('ClaudeOpeningConnection_'+RUN.name)
    backupdir.mkdir(parents=True,exist_ok=False)
    backup=backupdir/'MainMenu.umap'
    shutil.copy2(MAP_FILE,backup)
    need(sha(backup)==before and sha(MAP_FILE)==before,'Backup hash mismatch')
    report.update(backup=str(backup),backup_sha256=before,map_sha256_before=before,
                  opening_receipt=str(receipt),opening_receipt_sha256=sha(receipt),
                  previous_widget_class=expected_connected_class,widget_class=new_class,movie=str(movie),movie_sha256=sha(movie))
    (RUN/'opening_protected_before.json').write_text(json.dumps(protected,indent=2),encoding='utf-8')
    (RUN/'opening_actors_before.json').write_text(json.dumps(old,indent=2),encoding='utf-8')
    locked()
    director.modify()
    director.set_editor_property('opening_class',opening)
    def validate():
        need(director.get_editor_property('opening_class')==opening,'Opening class assignment failed')
        need(director.get_editor_property('main_menu_class')==menu and director.get_editor_property('auto_start')==automatic,'Director menu/startup settings changed')
        need({a.get_path_name():snap(a) for a in actors.get_all_level_actors()}==old,'Actor/component identity/transform/tags changed')
        need(all(Path(p).is_file() and sha(p)==h for p,h in protected.items()),'Protected file changed')
    validate()
    need(author.dirty_names(u)=={MAP},'Only MainMenu may be dirty')
    need(sha(MAP_FILE)==before,'Concurrent MainMenu disk change')
    locked()
    need(le.save_current_level(),'MainMenu save failed')
    report['map_saved']=True
    validate()
    author.check_clean(u)
    report.update(ok=True,protected_unchanged=True,map_sha256_after=sha(MAP_FILE),existing_actor_count=len(existing))
except Exception:
    report.update(ok=False,error=traceback.format_exc())
(RUN/'opening_director_update.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('CINESET_CLAUDE_OPENING_CONNECTION',report['ok'])
if not report['ok']:
    raise RuntimeError(report.get('error','Connection preservation failed'))
