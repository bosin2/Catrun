"""Root-approved Stage3 instance visibility only; backup and exact snapshot guard."""
import copy, hashlib, json, os, shutil, sys, traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN'])
sys.path.insert(0,str(ROOT/'Scripts/CineSets/FieldRefine20261203'))
import author as h
MAP='/Game/Maps/Stage3'; FILE=ROOT/'Content/Maps/Stage3.umap'
R={'ok':False,'map_saved':False,'approval_event':'2962dfaa5285449f85a63679b3395f4f'}

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt'; owner=lock.read_text()
    assert owner.startswith('cine-sets cmd '+RUN.name+' pid=')
    h.check_dirty('before_load')
    for part in ('__ExternalActors__','__ExternalObjects__'):
        folder=ROOT/'Content'/part/'Maps/Stage3'
        assert not(folder.exists() and any(p.is_file() for p in folder.rglob('*')))
    sha=digest(FILE)
    backup=RUN/'backup/Stage3.umap'; backup.parent.mkdir(exist_ok=False)
    shutil.copy2(FILE,backup); assert digest(backup)==sha==digest(FILE)
    R['backup']={'path':str(backup),'sha256':sha}
    paths=list((ROOT/'Content/Environment/Stage3/Polish_20261126').rglob('*.uasset'))
    paths += [p for p in (ROOT/'Content').rglob('*.umap') if p!=FILE]
    paths += list((ROOT/'Config').glob('*.ini'))
    protected={str(p):digest(p) for p in paths}; R['protected_before']=protected
    def unchanged(): return all(Path(p).is_file() and digest(Path(p))==v for p,v in protected.items())
    assert h.LE.load_level(MAP); h.check_dirty('after_load')
    actors=list(h.ACT.get_all_level_actors())
    a,=[a for a in actors if a.get_actor_label()=='S3_Polish_Presenter']
    c,=[c for c in a.get_components_by_class(u.StaticMeshComponent) if c.get_name()=='OutsideGround']
    assert c.is_visible()
    # PresenterBegin sets NoCollision at runtime. Preserve the saved editor value;
    # the fresh game verifier independently requires actual NoCollision.
    R['saved_collision_before']=str(c.get_collision_enabled())
    before=h.snapshot(actors); (RUN/'before.json').write_text(json.dumps(before,indent=1))
    expected=copy.deepcopy(before); expected[c.get_path_name()]['vis']=False
    c.modify(); c.set_visibility(False,False)
    after=h.snapshot(h.ACT.get_all_level_actors())
    (RUN/'after.json').write_text(json.dumps(after,indent=1))
    R['unexpected_deltas']={k:{'expected':expected.get(k),'actual':after.get(k)} for k in set(expected)|set(after) if expected.get(k)!=after.get(k)}
    assert after==expected,'Unrelated instance delta'
    R['delta']={'component':c.get_path_name(),'before':before[c.get_path_name()],'after':after[c.get_path_name()]}
    h.check_dirty('before_save',{MAP})
    assert digest(FILE)==sha and unchanged() and lock.read_text()==owner
    assert h.LE.save_current_level()
    R.update(map_saved=True,map_sha256_after=digest(FILE),protected_unchanged=unchanged(),ok=unchanged())
    assert R['ok']; print('CINESET_OUTSIDE_GROUND_SAVED')
except Exception:
    R['error']=traceback.format_exc(); print('CINESET_OUTSIDE_GROUND_FAIL',R['error']); raise
finally:
    (RUN/'outside_ground_save.json').write_text(json.dumps(R,indent=1),encoding='utf8')
