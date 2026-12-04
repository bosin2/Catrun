"""Shared bounded receipts and preservation checks; no operation on import."""
import hashlib,json,os,shutil
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve()
RUN=Path(os.environ['CINESET_RUN']).resolve()
EA=u.EditorAssetLibrary
def need(value,message):
    if not value:raise RuntimeError(message)
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(name,value):(RUN/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
def disk(asset):
    package=asset.get_path_name().split('.')[0] if not isinstance(asset,str) else asset.split('.')[0]
    need(package.startswith('/Game/'),'Project asset required')
    return ROOT/'Content'/(package[6:]+('.umap' if isinstance(asset,u.World) else '.uasset'))
def dirty():return sorted(x.get_name() for x in [*u.EditorLoadingAndSavingUtils.get_dirty_map_packages(),*u.EditorLoadingAndSavingUtils.get_dirty_content_packages()])
def snapshot(exclude=()):
    excluded={Path(p).resolve() for p in exclude}
    return {str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file() and p.resolve() not in excluded}
def preserved(before):return all(Path(p).is_file() and sha(p)==h for p,h in before.items())
def serial_lock():
    path=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=path.read_text()
    need(owner.startswith('cine-sets cmd '+RUN.name+' pid='),'Serial runner lock required')
    return lambda:need(path.read_text()==owner,'Serial owner changed')
def backup(path, folder='Before'):
    need(folder in ('Before','TestMapSource'),'Unexpected backup scope')
    path=Path(path);target=RUN/folder/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
    need(not target.exists(),'Fresh backup required');shutil.copy2(path,target);need(sha(path)==sha(target),'Backup mismatch')
    return str(target)
def actors():return list(u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors())
def signature():
    return {a.get_path_name():{'transform':a.get_actor_transform().export_text(),'tags':[str(t) for t in a.tags],
        'components':{c.get_name():{'transform':c.get_world_transform().export_text(),
            'collision':str(c.get_collision_enabled()),'profile':str(c.get_collision_profile_name())}
            for c in a.get_components_by_class(u.PrimitiveComponent)}} for a in actors()}
