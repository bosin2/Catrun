"""Builds /Game/Systems/Camera/Occlusion/FrontFade/<name>_FrontFade from each dither-masked wall copy.

Each copy is Translucent again (smooth alpha, no dither noise / TSR smearing) but writes custom depth
and keeps only the front-most wall layer: a wall pixel behind another custom-depth surface returns
opacity 0, so the side/inner faces of neighbouring wall pieces never show through.
The dither copies and the original materials are left untouched. Safe to run again (overwrites FrontFade only).
"""
import unreal as u
MEL = u.MaterialEditingLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
EAL = u.EditorAssetLibrary
SRC = '/Game/Systems/Camera/Occlusion/DitherMasked'
DST = '/Game/Systems/Camera/Occlusion/FrontFade'
CODE = ('// Front-most wall layer only: smooth alpha, no inner faces, no dither.\n'
        'float O = saturate(Opacity);\n'
        'return MeshDepth <= CustomDepth.r + max(1.0, MeshDepth * 0.002) ? O : 0.0;')
done = []
for path in sorted(EAL.list_assets(SRC, recursive=False)):
    src_name = path.split('.')[-1]
    if not src_name.endswith('_DitherMasked'):
        continue
    name = src_name[:-len('_DitherMasked')] + '_FrontFade'
    dst_path = DST + '/' + name
    if EAL.does_asset_exist(dst_path):
        EAL.delete_asset(dst_path)
    m = AT.duplicate_asset(name, DST, u.load_asset(path))
    dither = next(e for e in MEL.get_material_expressions(m)
                  if isinstance(e, u.MaterialExpressionCustom) and e.get_editor_property('description') == 'ScreenDitherMask')
    faded = MEL.get_inputs_for_material_expression(m, dither)[0]  # 1 - (1 - opacity) * DitherFadeStrength
    x, y = dither.get_editor_property('material_expression_editor_x'), dither.get_editor_property('material_expression_editor_y')
    depth = MEL.create_material_expression(m, u.MaterialExpressionSceneTexture, x - 260, y + 120)
    depth.set_editor_property('scene_texture_id', u.SceneTextureId.PPI_CUSTOM_DEPTH)
    pixel = MEL.create_material_expression(m, u.MaterialExpressionPixelDepth, x - 260, y + 240)
    front = MEL.create_material_expression(m, u.MaterialExpressionCustom, x + 40, y + 160)
    front.set_editor_property('description', 'FrontLayerFade')
    front.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT1)
    ins = []
    for n in ('Opacity', 'CustomDepth', 'MeshDepth'):
        ci = u.CustomInput(); ci.set_editor_property('input_name', n); ins.append(ci)
    front.set_editor_property('inputs', ins)
    front.set_editor_property('code', CODE)
    assert MEL.connect_material_expressions(faded, '', front, 'Opacity')
    assert MEL.connect_material_expressions(depth, 'Color', front, 'CustomDepth')
    assert MEL.connect_material_expressions(pixel, '', front, 'MeshDepth')
    MEL.delete_material_expression(m, dither)
    assert MEL.connect_material_property(front, '', u.MaterialProperty.MP_OPACITY)
    m.set_editor_property('blend_mode', u.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property('allow_translucent_custom_depth_writes', True)
    m.set_editor_property('opacity_mask_clip_value', 0.01)  # custom depth is written where opacity > this
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m, False)
    done.append(name)
print('FRONTFADE_OK', len(done), done)
