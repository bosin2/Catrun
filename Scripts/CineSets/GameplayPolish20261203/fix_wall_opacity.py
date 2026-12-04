"""Serial, asset-only Stage3 camera-cutaway opacity correction.

Only existing material parents actually used by Stage3 and carrying the known
foreground-ray cutaway shader are eligible. Preserve its test and shadow path;
turn its hidden result into 10% temporal coverage. Never save a map or change
collision, MPC state, interactive opacity, or enemy visibility rules.
"""
import hashlib
import json
import os
import shutil
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
EA, ML = u.EditorAssetLibrary, u.MaterialEditingLibrary
MAP = '/Game/Maps/Stage3'
DITHER = '/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA'
OLD = 'if(Hit && Exit>2.0 && Enter<=Exit) return 0.0;'
NEW = 'if(Hit && Exit>2.0 && Enter<=Exit) return 0.1;'
report = {'ok': False, 'map_saved': False, 'opacity_when_occluding': 0.1,
          'transparency_when_occluding': 0.9, 'changed': [], 'already_correct': [],
          'preserves': ['ray test', 'shadow depth', 'collision', 'enemy perception',
                        'interactive material exclusions', 'all maps', 'non-opacity graph']}


def need(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def package_file(obj):
    name = obj.get_path_name().split('.')[0]
    need(name.startswith('/Game/'), 'Only project materials may change')
    return ROOT/'Content'/(name[6:]+'.uasset')


def dirty():
    return sorted(p.get_name() for p in (
        *u.EditorLoadingAndSavingUtils.get_dirty_map_packages(),
        *u.EditorLoadingAndSavingUtils.get_dirty_content_packages()))


def surface(material):
    result = {}
    for name in ('BASE_COLOR', 'METALLIC', 'SPECULAR', 'ROUGHNESS', 'EMISSIVE_COLOR',
                 'NORMAL', 'TANGENT', 'WORLD_POSITION_OFFSET', 'AMBIENT_OCCLUSION', 'OPACITY'):
        prop = getattr(u.MaterialProperty, 'MP_'+name)
        node = ML.get_material_property_input_node(material, prop)
        result[name] = [node.get_name() if node else None,
                       ML.get_material_property_input_node_output_name(material, prop) if node else None]
    return result


def connections(material):
    return {node.get_name(): [x.get_name() if x else None
                             for x in ML.get_inputs_for_material_expression(material, node)]
            for node in ML.get_material_expressions(material)}


try:
    need(RUN.parent == ROOT/'Saved/CineSets20261202', 'Unexpected run directory')
    need(not (RUN/'wall_opacity.json').exists(), 'Receipt already exists')
    lock = ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner = lock.read_text()

    def locked():
        need(owner.startswith('cine-sets cmd '+RUN.name+' pid=') and lock.read_text() == owner,
             'This existing-asset writer requires the serial runner lock')

    locked()
    need(not dirty(), 'Refusing pre-existing dirty packages')
    need(u.get_editor_subsystem(u.LevelEditorSubsystem).load_level(MAP), 'Cannot load saved Stage3')
    need(not dirty(), 'Loading Stage3 unexpectedly dirtied a package')
    parents = {}
    uses = {}
    for actor in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        for component in actor.get_components_by_class(u.PrimitiveComponent):
            for slot in range(component.get_num_materials()):
                material = component.get_material(slot)
                if not material:
                    continue
                parent = material.get_base_material()
                if parent:
                    parents[parent.get_path_name()] = parent
                    uses.setdefault(parent.get_path_name(), []).append({
                        'actor': actor.get_actor_label(), 'component': component.get_name(), 'slot': slot})
    targets = []
    for path, parent in sorted(parents.items()):
        custom = [node for node in ML.get_material_expressions(parent)
                  if isinstance(node, u.MaterialExpressionCustom)
                  and (OLD in str(node.get_editor_property('code')) or NEW in str(node.get_editor_property('code')))]
        if not custom:
            continue
        need(len(custom) == 1, 'Ambiguous foreground shader: '+path)
        need(not EA.get_metadata_tag(parent, 'Stage3InteractiveOwner'), 'Interactive material must stay opaque')
        need(parent.get_editor_property('blend_mode') == u.BlendMode.BLEND_MASKED, 'Expected masked cutaway')
        node = custom[0]
        code = str(node.get_editor_property('code'))
        need('if(IsShadowDepthShader()) return 1.0;' in code and 'if(Cat.a<0.5) return 1.0;' in code,
             'Unrecognized shadow/gameplay cutaway guards')
        output = ML.get_material_property_input_node(parent, u.MaterialProperty.MP_OPACITY_MASK)
        if NEW in code:
            need(isinstance(output, u.MaterialExpressionMaterialFunctionCall)
                 and output.get_editor_property('material_function').get_path_name().split('.')[0] == DITHER
                 and node in ML.get_inputs_for_material_expression(parent, output),
                 '0.1 must feed temporal dither; a raw masked 0.1 is invisible')
            report['already_correct'].append(path)
            continue
        need(output == node, 'Unexpected existing opacity wiring: '+path)
        targets.append((parent, node, code))
    need(targets or report['already_correct'], 'No recognized live Stage3 cutaway parents')
    changed_files = {package_file(parent) for parent, _, _ in targets}
    protected_files = [p for folder in ('Content', 'Config', 'Saved/SaveGames')
                       for p in (ROOT/folder).rglob('*') if p.is_file() and p not in changed_files]
    protected = {str(p): sha(p) for p in protected_files}
    report['protected_file_count'] = len(protected)
    report['stage3_before'] = sha(ROOT/'Content/Maps/Stage3.umap')
    dither_function = EA.load_asset(DITHER)
    need(dither_function, 'Missing engine temporal dither function')
    # Back up every eligible parent before touching any material.
    for parent, _, _ in targets:
        source = package_file(parent)
        destination = RUN/'Before'/source.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        need(sha(source) == sha(destination), 'Material backup mismatch')
    for parent, node, code in targets:
        locked()
        source = package_file(parent)
        before_sha = sha(source)
        before_surface, before_links = surface(parent), connections(parent)
        node.set_editor_property('code', code.replace(OLD, NEW))
        dither = ML.create_material_expression(parent, u.MaterialExpressionMaterialFunctionCall, 300, 1100)
        need(dither.set_material_function(dither_function), 'Cannot bind temporal dither')
        need(ML.connect_material_expressions(node, '', dither, 'Alpha Threshold'), 'Cannot bind coverage input')
        need(ML.connect_material_property(dither, 'Result', u.MaterialProperty.MP_OPACITY_MASK), 'Cannot bind opacity mask')
        need(surface(parent) == before_surface, 'Non-opacity material output changed')
        after_links = connections(parent)
        need(all(after_links[name] == value for name, value in before_links.items()), 'Existing node wiring changed')
        need(str(node.get_editor_property('code')).replace(NEW, OLD) == code, 'Cutaway predicate changed')
        ML.recompile_material(parent)
        need(EA.save_loaded_asset(parent), 'Material save failed')
        report['changed'].append({'material': parent.get_path_name(), 'uses': uses[parent.get_path_name()],
                                  'before_sha256': before_sha, 'sha256': sha(source),
                                  'backup': str(RUN/'Before'/source.relative_to(ROOT)),
                                  'opacity_mask': dither.get_name(), 'source_node': node.get_name()})
    locked()
    need(not dirty(), 'Unexpected remaining dirty packages')
    report['protected_unchanged'] = all(Path(path).is_file() and sha(path) == digest
                                        for path, digest in protected.items())
    need(report['protected_unchanged'], 'Protected content/config/save file changed')
    need(report['stage3_before'] == sha(ROOT/'Content/Maps/Stage3.umap'), 'Stage3 map changed')
    report['ok'] = True
except Exception:
    report['error'] = traceback.format_exc()
    u.log_error(report['error'])
finally:
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN/'wall_opacity.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
if not report['ok']:
    raise RuntimeError('Wall opacity correction failed; see wall_opacity.json')
