"""Read-only saved flow inventory. No compilation, asset save, play or mutation."""
import hashlib
import json
import os
import traceback
from pathlib import Path

import unreal as u
from editor_toolset.toolsets.blueprint import BlueprintTools as BP

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
REPORT = {'purpose': 'saved_asset_audit_not_runtime', 'maps': {}, 'blueprints': {}, 'errors': []}


def protected():
    paths = list((ROOT / 'Content').rglob('*.umap'))
    paths += list((ROOT / 'Config').glob('*.ini'))
    paths += list((ROOT / 'Saved/SaveGames').rglob('*'))
    paths += [ROOT / 'Content/UI/WBP_MainMenu.uasset', ROOT / 'Content/Cinematics/LS_Tutorial.uasset']
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(paths)) if p.is_file()}


def graph_inventory(bp):
    return [{'name': g.get_name(), 'nodes': [
        {'name': n.node.get_name(), 'type': n.type_id,
         'inputs': [{'name': p.name, 'value': str(p.value), 'links': str(p.connected_pins)} for p in n.input_pins],
         'outputs': [{'name': p.name, 'links': str(p.connected_pins)} for p in n.output_pins]}
        for n in BP.get_node_infos(BP.find_nodes(g))]} for g in BP.list_graphs(bp)]


def inspect_bp(path):
    if path in REPORT['blueprints']:
        return
    bp = u.load_asset(path)
    if not isinstance(bp, u.Blueprint):
        return
    REPORT['blueprints'][path] = {'status': str(bp.get_editor_property('status')), 'graphs': graph_inventory(bp)}


before = protected()
try:
    registry = u.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    assets = registry.get_assets_by_path('/Game', recursive=True)
    REPORT['cinematic_inventory'] = [
        {'package': str(a.package_name), 'class': str(a.asset_class_path)} for a in assets
        if any(k in str(a.asset_class_path) for k in ('LevelSequence', 'MediaPlayer', 'MediaSource', 'MediaTexture'))
        or any(k in str(a.asset_name).lower() for k in ('opening', 'ending', 'epilogue', 'credits', 'mainmenu'))]
    inspect_bp('/Game/UI/WBP_MainMenu')
    editor = u.get_editor_subsystem(u.LevelEditorSubsystem)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)
    for name in ('MainMenu', 'Tutorial', 'Stage3'):
        package = '/Game/Maps/' + name
        if not editor.load_level(package):
            raise RuntimeError('Could not load ' + package)
        world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        rows = []
        for actor in actors.get_all_level_actors():
            cls = actor.get_class().get_path_name()
            label = actor.get_actor_label()
            relevant = name == 'MainMenu' or any(k in (cls + label).lower() for k in (
                'intro', 'sequence', 'final', 'objective', 'ending', 'cine_', 'cam_e', 'cam_o', 'maou', 'demon'))
            if not relevant:
                continue
            row = {'label': label, 'path': actor.get_path_name(), 'class': cls,
                   'location': list(actor.get_actor_location().to_tuple()),
                   'hidden': actor.get_editor_property('hidden'),
                   'tags': [str(t) for t in actor.tags],
                   'components': [{'name': c.get_name(), 'class': c.get_class().get_path_name()}
                                  for c in actor.get_components_by_class(u.ActorComponent)]}
            # Record exact known saved references; absent properties are explicit, not inferred nulls.
            row['properties'] = {}
            for prop in ('sequence', 'final_reveal', 'final_leaf_left', 'final_leaf_right', 'b_require_center_inside'):
                try:
                    row['properties'][prop] = str(actor.get_editor_property(prop))
                except Exception:
                    pass
            rows.append(row)
            if cls.startswith('/Game/') and cls.endswith('_C'):
                inspect_bp(cls.split('.')[0])
        level_bps = [obj for obj in u.ObjectIterator(u.LevelScriptBlueprint)
                     if obj.get_path_name().startswith(world.get_path_name() + ':')]
        REPORT['maps'][name] = {'world': world.get_path_name(), 'actors': rows,
                                'game_mode': str(world.get_world_settings().get_editor_property('default_game_mode')),
                                'level_scripts': {bp.get_path_name(): graph_inventory(bp) for bp in level_bps}}
    REPORT['status'] = 'saved_asset_audit_complete_not_runtime'
except Exception:
    REPORT['errors'].append(traceback.format_exc())
    REPORT['status'] = 'failed'
finally:
    after = protected()
    REPORT['protected_before'] = before
    REPORT['protected_after'] = after
    REPORT['protected_unchanged'] = before == after
    if before != after:
        REPORT['status'] = 'failed'
    (RUN / 'saved_flow_audit.json').write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding='utf8')
    print('CINESET_FLOW_AUDIT', REPORT['status'], 'preserved', before == after)
if REPORT['status'] == 'failed':
    raise RuntimeError('Saved flow audit failed: ' + '\n'.join(REPORT['errors']))
