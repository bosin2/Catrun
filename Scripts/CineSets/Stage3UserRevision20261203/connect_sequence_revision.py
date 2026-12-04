"""Guarded sequence-only save; do not alter already tested gameplay placement."""
import hashlib,json,os,runpy,shutil,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(v,s):
    if not v:raise RuntimeError(s)
R={'ok':False,'map_saved':False,'runtime_tested':False,'sequences':{}}
try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    need(owner.startswith('cine-sets cmd '+RUN.name+' pid='),'Serial lock required')
    prior=Path(os.environ['CATRUN_PRIOR_STAGE3_RECEIPT']);creative=Path(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT'])
    baseline=json.loads(prior.read_text());candidate=json.loads(creative.read_text())
    need(baseline['ok'] and sha(MAP)==baseline['map_sha256_after'] and candidate['ok'],'Input receipts changed/failed')
    protected={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file() and p.resolve()!=MAP}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
    ed=u.get_editor_subsystem(u.EditorActorSubsystem);actors=list(ed.get_all_level_actors());labels={a.get_actor_label():a for a in actors}
    def snap():return {a.get_path_name():{'transform':a.get_actor_transform().export_text(),'tags':list(map(str,a.tags)),'components':{c.get_path_name():c.get_world_transform().export_text() for c in a.get_components_by_class(u.SceneComponent)}} for a in ed.get_all_level_actors()}
    before=snap()
    if os.environ.get('CATRUN_SET_RUN_FILL_COLOR')=='1':
        R['run_fill_color']=[]
        for index in range(3):
            actor=labels['CINE_Ending_RunFill_'+str(index)]
            component=actor.get_component_by_class(u.PointLightComponent)
            need(actor.get_editor_property('hidden'),'Run fill must stay hidden in saved map')
            old_color=component.get_editor_property('light_color')
            component.modify();component.set_editor_property('light_color',u.Color(r=255,g=214,b=170,a=255))
            component.set_intensity(25.)
            color=component.get_editor_property('light_color')
            need((color.r,color.g,color.b)==(255,214,170),'Run fill RGB mismatch '+str((color.r,color.g,color.b)))
            R['run_fill_color'].append({'label':actor.get_actor_label(),'before':[old_color.r,old_color.g,old_color.b],'after':[color.r,color.g,color.b],'intensity_cd':25.})
    if os.environ.get('CATRUN_DUMP_WALL_SLOTS')=='1':
        runpy.run_path(str(ROOT/'Scripts/CineSets/GameplayPolish20261203/dump_wall_slots.py'))['collect'](u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world(),RUN/'wall_slots.json')
    for kind,label in [('e1','CINE_Ending_E1'),('a','CINE_Ending_A'),('b','CINE_Ending_B')]:
        actor=labels[label];old=actor.get_sequence();need(old.get_path_name()==baseline['sequences'][kind]['new'],'Existing binding changed')
        seq=u.load_asset(candidate['sequences'][kind]['sequence']);need(seq and not seq.get_spawnables(),'Missing sequence/legacy spawnable')
        need(seq.get_playback_end()==old.get_playback_end(),'Timing changed')
        for b in seq.get_bindings():need(not any(isinstance(t,u.MovieSceneSpawnTrack) for t in b.get_tracks()),'Preplay spawnable unresolved')
        actor.modify();actor.set_editor_property('level_sequence_asset',seq)
        R['sequences'][kind]={'old':old.get_path_name(),'new':seq.get_path_name()}
    need(before==snap(),'Unrelated actor/component changed')
    need(all(sha(p)==h for p,h in protected.items()),'Protected files changed')
    backup=RUN/'Before/Stage3.umap';backup.parent.mkdir();shutil.copy2(MAP,backup)
    need(lock.read_text()==owner and sha(MAP)==baseline['map_sha256_after'],'Concurrent writer')
    need(le.save_current_level(),'Save failed')
    R.update(ok=True,map_saved=True,map_sha256_before=baseline['map_sha256_after'],map_sha256_after=sha(MAP),backup=str(backup),protected_unchanged=all(sha(p)==h for p,h in protected.items()),creative_receipt=str(creative),creative_sha256=sha(creative),prior_layout_receipt=str(prior))
    need(R['protected_unchanged'],'Protected write during save')
except Exception:R['ok']=False;R['error']=traceback.format_exc()
(RUN/'layout_applied.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
need(R['ok'],R.get('error','failed'))
