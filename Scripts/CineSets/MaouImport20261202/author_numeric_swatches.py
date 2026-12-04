"""Create unassigned numeric swatches, not production toon/veil materials.

Swatches expose source-converted EEVEE signals, so unsupported radiance, implicit
color conversion and alpha coverage cannot silently become a guessed renderer.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
import uuid
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ROOT, ARTIFACTS, assert_sources_unchanged
from custom_numeric import CustomNumeric

RUN = Path(os.environ['CINESET_RUN']).resolve()
DEST = '/Game/Characters/Maou/NumericCandidate_20261203_' + uuid.uuid4().hex[:12]
STRATEGY = ARTIFACTS / 'material_strategy01/material_strategy.json'
REPORT = {'kind': 'numeric_swatches_not_appearance_or_alpha_coverage', 'ok': False,
          'destination': DEST, 'materials': [], 'mesh_assignment': False}
ME = u.MaterialEditingLibrary
AS = u.EditorAssetLibrary


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


before = {str(p): sha(p) for p in (ROOT / 'Content/Characters/Maou').rglob('*.uasset')}
try:
    assert Path(u.Paths.project_dir()).resolve() == ROOT.resolve()
    assert (ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith(
        'cine-sets cmd ' + RUN.name + ' pid=')
    assert not AS.does_directory_exist(DEST)
    strategy = json.loads(STRATEGY.read_text(encoding='utf8'))
    manifest_path = Path(strategy['source_manifest'])
    assert sha(manifest_path) == strategy['source_manifest_sha256']
    manifest = json.loads(manifest_path.read_text(encoding='utf8'))
    assert_sources_unchanged(manifest['source_snapshot'])
    selected = [m for m in strategy['source_families']['custom'] if m['name'] in (
        'M_Maou_Cloth', 'M_Maou_Gold', 'M_Maou_VeilFront')]
    assert len(selected) == 3
    compiled = [CustomNumeric(m).compile() for m in selected]
    for source, program in zip(selected, compiled):
        name = 'M_NumericOnly_' + source['name'].removeprefix('M_Maou_')
        material = u.AssetToolsHelpers.get_asset_tools().create_asset(name, DEST, u.Material, u.MaterialFactoryNew())
        material.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
        material.set_editor_property('blend_mode', u.BlendMode.BLEND_OPAQUE)
        material.set_editor_property('two_sided', source['two_sided'])
        expr = ME.create_material_expression(material, u.MaterialExpressionCustom, -100, 0)
        expr.set_editor_property('code', program['code'])
        expr.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT3)
        expr.set_editor_property('description', 'Exact connected custom-toon math with explicit renderer boundaries')
        custom_inputs = []
        for signal in program['signals']:
            item = u.CustomInput()
            item.set_editor_property('input_name', signal)
            custom_inputs.append(item)
        expr.set_editor_property('inputs', custom_inputs)
        parameters = {}
        for i, signal in enumerate(program['signals']):
            node = ME.create_material_expression(material, u.MaterialExpressionScalarParameter, -500, i * 150)
            node.set_editor_property('parameter_name', signal)
            # Neutral fixed signals are for numeric readback, not a lighting guess.
            default = .5 if signal == 'SilkScalar' else 0.0
            node.set_editor_property('default_value', default)
            assert ME.connect_material_expressions(node, '', expr, signal)
            parameters[signal] = default
        assert ME.connect_material_property(expr, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
        ME.recompile_material(material)
        assert AS.save_loaded_asset(material, only_if_is_dirty=False)
        REPORT['materials'].append({**program, 'asset': material.get_path_name(),
            'parameters': parameters, 'source_render_method': source['source_render_method'],
            'swatch_render_method': 'Opaque numeric RGB only; source_alpha recorded, not converted or assigned'})
    assert_sources_unchanged(manifest['source_snapshot'])
    REPORT['ok'] = True
except Exception:
    REPORT['error'] = traceback.format_exc()
    raise
finally:
    REPORT['protected_unchanged'] = all(Path(p).is_file() and sha(p) == h for p,h in before.items())
    REPORT['protected_before'] = before
    REPORT['ok'] = REPORT['ok'] and REPORT['protected_unchanged']
    (RUN / 'numeric_swatches.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')
    print('MAOU_NUMERIC_SWATCHES', REPORT['ok'])
    if REPORT['ok']:
        (ARTIFACTS / 'numeric_swatches_latest.json').write_text(
            json.dumps({'report': str(RUN / 'numeric_swatches.json')}, indent=2), encoding='utf8')
    if not REPORT['protected_unchanged']:
        raise RuntimeError('Protected Maou assets changed')
