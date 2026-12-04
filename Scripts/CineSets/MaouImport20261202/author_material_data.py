"""Stage A: original packed textures and exact outline in a new candidate only.

No mesh assignment, renderer approximation, source edit or appearance approval.
Run through the canonical CineSets commandlet runner after the heavy slot handoff.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import traceback
import uuid
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
from maou_common import ROOT, ARTIFACTS, assert_sources_unchanged

RUN = Path(os.environ['CINESET_RUN']).resolve()
STRATEGY_PATH = ARTIFACTS / 'material_strategy01/material_strategy.json'
DEST = '/Game/Characters/Maou/MaterialCandidate_20261203_' + uuid.uuid4().hex[:12]
AS = u.EditorAssetLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
ME = u.MaterialEditingLibrary
REPORT = {'schema': 1, 'kind': 'source_data_candidate_not_appearance_approval',
          'ok': False, 'destination': DEST, 'mesh_assignment': False, 'textures': []}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def protected():
    paths = list((ROOT / 'Content').rglob('*.umap')) + list((ROOT / 'Config').glob('*.ini'))
    paths += list((ROOT / 'Content/Characters/Maou').rglob('*.uasset'))
    paths += list((ROOT / 'Saved/SaveGames').rglob('*'))
    return {str(p): sha(p) for p in paths if p.is_file()}


before = protected()
inputs = {}
try:
    assert Path(u.Paths.project_dir()).resolve() == ROOT.resolve()
    assert (ROOT / 'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith(
        'cine-sets cmd ' + RUN.name + ' pid=')
    assert not AS.does_directory_exist(DEST)
    strategy = json.loads(STRATEGY_PATH.read_text(encoding='utf8'))
    manifest_path = Path(strategy['source_manifest'])
    assert sha(manifest_path) == strategy['source_manifest_sha256']
    manifest = json.loads(manifest_path.read_text(encoding='utf8'))
    assert_sources_unchanged(manifest['source_snapshot'])
    inputs = {str(STRATEGY_PATH): sha(STRATEGY_PATH), str(manifest_path): sha(manifest_path)}
    specs = strategy['textures']
    assert len(specs) == 21 and len({s['name'] for s in specs}) == 21
    for spec in specs:
        assert len(spec['files']) == 1
        source = Path(spec['files'][0]['path']).resolve(strict=True)
        silk_sources = {(ROOT / ('SourceArt/Maou/Textures/T_Maou_Silk_' + suffix + '.png')).resolve()
                        for suffix in ('M', 'N')}
        if source not in silk_sources:
            source.relative_to(manifest_path.parent.resolve())
        else:
            # These two source textures were external in the final blend and are
            # already pinned by its snapshot; the other19 are extracted packed bytes.
            record = next(r for r in manifest['source_snapshot']['files'] if Path(r['path']).resolve() == source)
            assert sha(source) == record['sha256']
        assert sha(source) == spec['files'][0]['sha256']
        assert spec['source_colorspace'] in ('sRGB', 'Non-Color')
        inputs[str(source)] = sha(source)
    # Use lossless RGBA for the first conversion candidate. Disable texture-name
    # normal inference: tangent convention has not been verified, so retain channels.
    for index, spec in enumerate(specs):
        source = Path(spec['files'][0]['path'])
        name = 'T_Source_%02d_' % index + re.sub(r'[^A-Za-z0-9_]', '_', spec['name'])
        task = u.AssetImportTask()
        for key, value in {'filename': str(source), 'destination_path': DEST + '/Textures',
                           'destination_name': name, 'automated': True, 'save': False,
                           'replace_existing': False}.items():
            task.set_editor_property(key, value)
        AT.import_asset_tasks([task])
        texture = u.load_asset(DEST + '/Textures/' + name)
        assert isinstance(texture, u.Texture2D), spec['name']
        settings = {'compression_settings': u.TextureCompressionSettings.TC_EDITOR_ICON,
                    'compression_no_alpha': False,
                    'srgb': spec['source_colorspace'] == 'sRGB', 'flip_green_channel': False,
                    'adjust_brightness': 1.0, 'adjust_brightness_curve': 1.0,
                    'adjust_saturation': 1.0, 'adjust_vibrance': 0.0,
                    'adjust_rgb_curve': 1.0, 'adjust_hue': 0.0,
                    'adjust_min_alpha': 0.0, 'adjust_max_alpha': 1.0}
        for key, value in settings.items():
            texture.set_editor_property(key, value)
        assert AS.save_loaded_asset(texture, only_if_is_dirty=False)
        readback = {key: texture.get_editor_property(key) for key in settings}
        assert all(readback[key] == value for key, value in settings.items())
        REPORT['textures'].append({'source_name': spec['name'], 'source_file': str(source),
            'source_sha256': inputs[str(source)], 'source_dimensions': spec['dimensions'],
            'asset': texture.get_path_name(), 'settings': {k: str(v) if k == 'compression_settings' else v
                                                        for k, v in readback.items()}})
    outline = next(m for m in strategy['source_families']['custom'] if m['name'] == 'M_Maou_Outline3')
    emission = next(n for n in outline['exact_node_graph'] if n['type'] == 'EMISSION')
    color = emission['inputs']['Color']['source']['constant']
    strength = emission['inputs']['Strength']['source']['constant']
    material = AT.create_asset('M_Source_Outline3_Unassigned', DEST, u.Material, u.MaterialFactoryNew())
    material.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    material.set_editor_property('blend_mode', u.BlendMode.BLEND_OPAQUE)
    material.set_editor_property('two_sided', outline['two_sided'])
    node = ME.create_material_expression(material, u.MaterialExpressionConstant3Vector, -200, 0)
    value = [v * strength for v in color[:3]]
    node.set_editor_property('constant', u.LinearColor(*value, 1.0))
    assert ME.connect_material_property(node, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
    ME.recompile_material(material)
    assert AS.save_loaded_asset(material, only_if_is_dirty=False)
    observed = node.get_editor_property('constant')
    assert max(abs(a-b) for a,b in zip(value, (observed.r, observed.g, observed.b))) < 1e-8
    REPORT['outline'] = {'asset': material.get_path_name(), 'linear_emission_rgb': value,
        'two_sided': material.get_editor_property('two_sided'),
        'unassigned_reason': 'Source outline modifiers disabled for FBX; no outline geometry is invented.'}
    assert_sources_unchanged(manifest['source_snapshot'])
    REPORT['ok'] = True
except Exception:
    REPORT['error'] = traceback.format_exc()
    raise
finally:
    # Only preexisting protected paths belong in the preservation comparison.
    after = {p: sha(p) if Path(p).is_file() else None for p in before}
    REPORT.update(protected_before=before, protected_after=after,
                  protected_unchanged=before == after, inputs_before=inputs,
                  inputs_unchanged=all(Path(p).is_file() and sha(p) == h for p,h in inputs.items()),
                  pixel_readback_verified=False, appearance_approved=False)
    REPORT['ok'] = REPORT['ok'] and REPORT['protected_unchanged'] and REPORT['inputs_unchanged']
    path = RUN / 'material_data.json'
    path.write_text(json.dumps(REPORT, indent=2), encoding='utf8')
    print('MAOU_MATERIAL_DATA', REPORT['ok'], str(path))
    if REPORT['ok']:
        (ARTIFACTS / 'material_data_latest.json').write_text(
            json.dumps({'report': str(path)}, indent=2), encoding='utf8')
    if not REPORT['protected_unchanged'] or not REPORT['inputs_unchanged']:
        raise RuntimeError('Source or protected files changed')
