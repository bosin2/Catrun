"""2026-12-13 user: "outer walls - the light behind breaks into black pixels, like lag".
Cause: the occlusion repairs for doors / gate frame / bookshelf (Scripts/GameplayRepair/repair_architecture_occlusion.py,
repair_stage1_door_occlusion_20261123.py) are Masked + DitherTemporalAA down to 12 %. A 12 % temporal dither cannot be
resolved by TSR while the camera moves, so it shows as black / bright pixel blocks that trail behind.
This builds /Game/Systems/Camera/Occlusion/FrontFade/<name>_FrontFade for every project material that feeds
DitherTemporalAA into its opacity mask: the same fade value, but smooth translucency with the front-most-layer test the
wall front-fade copies use. Originals are untouched; CatrunLevelFixSubsystem swaps them in at level start.
Env MAKE_PROP_FF_MODE=list (default) only reports; =apply creates the copies (skips ones that already exist).
"""
import json, os
from pathlib import Path
import unreal as u

MEL = u.MaterialEditingLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
EAL = u.EditorAssetLibrary
DST = '/Game/Systems/Camera/Occlusion/FrontFade'
DITHER = '/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA.DitherTemporalAA'
SKIP = ('/Game/Developers/', '/Game/Systems/Camera/Occlusion/')
MODE = os.environ.get('MAKE_PROP_FF_MODE', 'list')
RUN = Path(os.environ.get('CINESET_RUN', u.Paths.project_saved_dir()))
CODE = ('// Front-most layer only: smooth alpha, no dither.\n'
        'float O = saturate(Opacity);\n'
        'return MeshDepth <= CustomDepth.r + max(1.0, MeshDepth * 0.002) ? O : 0.0;')


def dither_node(m):
    for e in MEL.get_material_expressions(m):
        if isinstance(e, u.MaterialExpressionMaterialFunctionCall):
            f = e.get_editor_property('material_function')
            if f and f.get_path_name() == DITHER:
                return e
    return None


R = {'mode': MODE, 'found': [], 'made': [], 'skipped': []}
reg = u.AssetRegistryHelpers.get_asset_registry()
flt = u.ARFilter(class_paths=[u.TopLevelAssetPath('/Script/Engine', 'Material')], package_paths=['/Game'], recursive_paths=True)
for a in reg.get_assets(flt):
    pkg = str(a.package_name)
    if pkg.startswith(SKIP):
        continue
    m = a.get_asset()
    if not m or m.get_editor_property('blend_mode') != u.BlendMode.BLEND_MASKED:
        continue
    d = dither_node(m)
    if not d or MEL.get_material_property_input_node(m, u.MaterialProperty.MP_OPACITY_MASK) != d:
        continue
    R['found'].append(pkg)
    if MODE != 'apply':
        continue
    name = pkg.rsplit('/', 1)[1] + '_FrontFade'
    if EAL.does_asset_exist(DST + '/' + name):
        R['skipped'].append(name); continue
    c = AT.duplicate_asset(name, DST, m)
    dc = dither_node(c)
    fade = MEL.get_inputs_for_material_expression(c, dc)[0]   # Alpha Threshold: lerp(1, fade opacity, occluding)
    assert fade, pkg
    x, y = dc.get_editor_property('material_expression_editor_x'), dc.get_editor_property('material_expression_editor_y')
    depth = MEL.create_material_expression(c, u.MaterialExpressionSceneTexture, x - 260, y + 120)
    depth.set_editor_property('scene_texture_id', u.SceneTextureId.PPI_CUSTOM_DEPTH)
    pixel = MEL.create_material_expression(c, u.MaterialExpressionPixelDepth, x - 260, y + 240)
    front = MEL.create_material_expression(c, u.MaterialExpressionCustom, x + 40, y + 160)
    front.set_editor_property('description', 'FrontLayerFade')
    front.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT1)
    ins = []
    for n in ('Opacity', 'CustomDepth', 'MeshDepth'):
        ci = u.CustomInput(); ci.set_editor_property('input_name', n); ins.append(ci)
    front.set_editor_property('inputs', ins)
    front.set_editor_property('code', CODE)
    assert MEL.connect_material_expressions(fade, '', front, 'Opacity')
    assert MEL.connect_material_expressions(depth, 'Color', front, 'CustomDepth')
    assert MEL.connect_material_expressions(pixel, '', front, 'MeshDepth')
    MEL.delete_material_expression(c, dc)
    assert MEL.connect_material_property(front, '', u.MaterialProperty.MP_OPACITY)
    c.set_editor_property('blend_mode', u.BlendMode.BLEND_TRANSLUCENT)
    c.set_editor_property('allow_translucent_custom_depth_writes', True)
    c.set_editor_property('opacity_mask_clip_value', 0.01)
    c.set_editor_property('cast_dynamic_shadow_as_masked', True)   # the masked prop cast a shadow; keep it
    MEL.recompile_material(c)
    assert EAL.save_loaded_asset(c, False)
    R['made'].append(DST + '/' + name)
(RUN / 'prop_front_fade.json').write_text(json.dumps(R, indent=1), encoding='utf-8')
print('PROP_FRONTFADE', json.dumps(R))
