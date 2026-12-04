"""Finalize Run03 ending wiring and close two unusable warehouse rear gaps."""
import hashlib,json,os,shutil,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve(); RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(v,s):
    if not v:raise RuntimeError(s)
R={'ok':False,'map_saved':False,'runtime_tested':False,'moves':[],'sequences':{}}
try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    need(owner.startswith('cine-sets cmd '+RUN.name+' pid='),'Serial lock required')
    baseline=json.loads((ROOT/'Saved/CineSets20261202/stage3_user_apply01/layout_applied.json').read_text())
    need(baseline['ok'] and sha(MAP)==baseline['map_sha256_after'],'Stage3 changed since layout pass')
    protected={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file() and p.resolve()!=MAP}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
    ed=u.get_editor_subsystem(u.EditorActorSubsystem);actors=list(ed.get_all_level_actors());labels={a.get_actor_label():a for a in actors}
    before={a.get_path_name():a.get_actor_transform().export_text() for a in actors};moved=set()
    groups=[(['S3_Gothic_WarehouseMaintenance','S3_Placement_Warehouse_SM_S3_LightCandle','S3_Placement_Warehouse_SM_S3_LightFlame'],-37.5),(['S3_Placement_Basket_Warehouse'+s for s in ('','_Body','_Cloth')],-25)]
    for names,dy in groups:
        old={n:labels[n].get_actor_location() for n in names}
        for n in names:
            a=labels[n]
            if a.get_attach_parent_actor() not in [labels[k] for k in names]:
                a.modify();a.set_actor_location(old[n]+u.Vector(0,dy,0),False,True)
            moved.add(a.get_path_name())
        for n in names:
            need((labels[n].get_actor_location()-old[n]-u.Vector(0,dy,0)).length()<.1,'Attached prop movement mismatch')
            R['moves'].append({'label':n,'old':list(old[n].to_tuple()),'new':list(labels[n].get_actor_location().to_tuple())})
    receipt=json.loads((ROOT/'Saved/CineSets20261202/claude_end03/claude_ending.json').read_text());need(receipt['ok'],'Run03 receipt invalid')
    for kind,label in [('e1','CINE_Ending_E1'),('a','CINE_Ending_A'),('b','CINE_Ending_B')]:
        actor=labels[label];old=actor.get_sequence();need('/Run_claude_end02/' in old.get_path_name(),'Unexpected prior sequence')
        seq=u.load_asset(receipt['sequences'][kind]['sequence']);need(seq and not seq.get_spawnables(),'Unexpected legacy spawnable')
        for binding in seq.get_bindings():
            need(not any(isinstance(t,u.MovieSceneSpawnTrack) for t in binding.get_tracks()),'Run03 still contains preplay spawn binding')
        actor.modify();actor.set_editor_property('level_sequence_asset',seq)
        R['sequences'][kind]={'old':old.get_path_name(),'new':seq.get_path_name()}
    labels['S3_SoundGrid'].build_grid()
    after={a.get_path_name():a.get_actor_transform().export_text() for a in ed.get_all_level_actors()}
    need(before.keys()==after.keys() and all(after[k]==v for k,v in before.items() if k not in moved),'Unrelated transforms changed')
    need(all(sha(p)==h for p,h in protected.items()),'Protected files changed')
    backup=RUN/'Before/Stage3.umap';backup.parent.mkdir();shutil.copy2(MAP,backup)
    need(lock.read_text()==owner and sha(MAP)==baseline['map_sha256_after'],'Concurrent writer')
    need(le.save_current_level(),'Save failed')
    R.update(ok=True,map_saved=True,map_sha256_before=baseline['map_sha256_after'],map_sha256_after=sha(MAP),backup=str(backup),protected_unchanged=all(sha(p)==h for p,h in protected.items()),prior_layout_receipt=str(ROOT/'Saved/CineSets20261202/stage3_user_apply01/layout_applied.json'))
    need(R['protected_unchanged'],'Protected file changed during save')
except Exception:R['ok']=False;R['error']=traceback.format_exc()
(RUN/'layout_applied.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
need(R['ok'],R.get('error','failed'))
