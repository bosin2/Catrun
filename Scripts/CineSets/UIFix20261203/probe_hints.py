"""Read-only exact saved Stage3 debug/hint source inventory. No compile/save."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
from editor_toolset.toolsets.blueprint import BlueprintTools as BP
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
paths=[p for base in ('Content','Config') for p in (ROOT/base).rglob('*') if p.is_file()]
before={str(p):sha(p) for p in paths}
r={'ok':False,'blueprints':{},'level_scripts':{},'writes':0}
def graph(bp):
 return [{'name':g.get_name(),'nodes':[{'name':n.node.get_name(),'type':n.type_id,
  'inputs':[{'name':p.name,'value':str(p.value),'links':str(p.connected_pins)} for p in n.input_pins],
  'outputs':[{'name':p.name,'links':str(p.connected_pins)} for p in n.output_pins]}
  for n in BP.get_node_infos(BP.find_nodes(g))]} for g in BP.list_graphs(bp)]
try:
 assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
 w=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
 packages={a.get_class().get_path_name().split('.')[0] for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors() if a.get_class().get_path_name().startswith('/Game/')}
 packages.update(['/Game/UI/Gameplay/WBP_PlayerStatus','/Game/UI/Tutorial/WBP_Tutorial_KeyHint'])
 for package in sorted(packages):
  bp=u.EditorAssetLibrary.load_asset(package)
  if isinstance(bp,u.Blueprint):r['blueprints'][package]=graph(bp)
 for bp in u.ObjectIterator(u.LevelScriptBlueprint):
  if bp.get_path_name().startswith(w.get_path_name()+':'):r['level_scripts'][bp.get_path_name()]=graph(bp)
 r['ok']=True
except Exception:r['error']=traceback.format_exc()
r['protected_unchanged']=all(p.is_file() and sha(p)==before[str(p)] for p in paths)
r['ok']=r['ok'] and r['protected_unchanged']
(RUN/'hint_sources.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
print('CATRUN_UI_HINT_SOURCES',r['ok'])
