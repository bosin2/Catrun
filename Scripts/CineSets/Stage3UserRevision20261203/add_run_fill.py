"""Add three initially hidden, cinematic-only run lights; preserve other map actors."""
import hashlib,json,os,shutil,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(v,msg):
    if not v:raise RuntimeError(msg)
R={'ok':False,'map_saved':False,'lights':[]}
try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    need(owner.startswith('cine-sets cmd '+RUN.name+' pid='),'Serial map owner required')
    prior=ROOT/'Saved/CineSets20261202/stage3_user_connect04/layout_applied.json'
    baseline=json.loads(prior.read_text());need(baseline['ok'] and sha(MAP)==baseline['map_sha256_after'],'Stage3 baseline changed')
    protected={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file() and p.resolve()!=MAP}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
    ed=u.get_editor_subsystem(u.EditorActorSubsystem)
    original=list(ed.get_all_level_actors());labels={a.get_actor_label():a for a in original}
    def snap(actors):return {a.get_path_name():{'transform':a.get_actor_transform().export_text(),'hidden':a.get_editor_property('hidden'),'tags':list(map(str,a.tags)),'components':{c.get_path_name():c.get_world_transform().export_text() for c in a.get_components_by_class(u.SceneComponent)}} for a in actors}
    before=snap(original)
    for index,y in enumerate((-2950.,-3300.,-3650.)):
        label='CINE_Ending_RunFill_'+str(index);need(label not in labels,'Existing label '+label)
        actor=ed.spawn_actor_from_class(u.PointLight,u.Vector(-120.,y,230.),u.Rotator())
        need(actor,'Spawn '+label);actor.set_actor_label(label)
        actor.set_folder_path('Cinematics/EndingRunFill')
        actor.tags=[u.Name('CatrunEndingRunFill'),u.Name('CatrunCinematicOnly')]
        component=actor.get_component_by_class(u.PointLightComponent)
        component.set_mobility(u.ComponentMobility.MOVABLE)
        component.set_editor_property('intensity_units',u.LightUnits.CANDELAS)
        component.set_intensity(40.)
        component.set_attenuation_radius(700.)
        component.set_editor_property('light_color',u.Color(r=255,g=214,b=170,a=255))
        component.set_cast_shadows(False)
        component.set_visibility(True,False)
        component.set_hidden_in_game(False,False)
        actor.set_actor_hidden_in_game(True);actor.set_actor_enable_collision(False)
        need(actor.get_editor_property('hidden') and not component.get_editor_property('cast_shadows'),'Default visibility/shadow guard')
        R['lights'].append({'label':label,'path':actor.get_path_name(),'location':[-120.,y,230.],'color_rgb':[255,214,170],'intensity_cd':40,'radius_cm':700,'hidden':True,'cast_shadows':False,'mobility':'Movable'})
    need(snap(original)==before,'Existing actors changed')
    need(len(ed.get_all_level_actors())==len(original)+3,'Unexpected actor count')
    need(all(sha(p)==h for p,h in protected.items()),'Protected files changed')
    backup=RUN/'Before/Stage3.umap';backup.parent.mkdir();shutil.copy2(MAP,backup)
    need(lock.read_text()==owner and sha(MAP)==baseline['map_sha256_after'],'Concurrent writer')
    need(le.save_current_level(),'Save Stage3')
    R.update(ok=True,map_saved=True,map_sha256_before=baseline['map_sha256_after'],map_sha256_after=sha(MAP),sequences=baseline['sequences'],backup=str(backup),protected_unchanged=all(sha(p)==h for p,h in protected.items()),prior_layout_receipt=str(prior),existing_actors_preserved=True)
    need(R['protected_unchanged'],'Protected files changed during save')
except Exception:R['ok']=False;R['error']=traceback.format_exc()
(RUN/'layout_applied.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
need(R['ok'],R.get('error','failed'))
