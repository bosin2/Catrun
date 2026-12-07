"""Read-only: dump material graphs that touch custom depth, plus the dither copies, to Saved/LevelFix/dump.json."""
import unreal as u, json
from pathlib import Path
MEL = u.MaterialEditingLibrary
OUT = Path(u.Paths.project_saved_dir()) / 'LevelFix' / 'dump.json'
OUT.parent.mkdir(parents=True, exist_ok=True)
paths = [
    '/Game/Cinematics/Transitions/Materials/M_PP_StairCatFocus',
    '/Game/Environment/Shared/Castle/Architecture/OcclusionRepairs/BookshelfWallFade/M_Room1Bookshelf_WallFade_FrontLayerHandoff',
    '/Game/Systems/Camera/Occlusion/DitherMasked/M_WallSilhouette_DitherMasked',
    '/Game/Systems/Camera/Occlusion/DitherMasked/M_Stage2_Walls_Occlusion_DitherMasked',
    '/Game/Systems/Camera/Occlusion/DitherMasked/M_Uniform_01e4c55a2330_DitherMasked',
]
def props(e):
    d = {}
    for k in ('code', 'scene_texture_id', 'parameter_name', 'default_value', 'const_a', 'const_b', 'r', 'description', 'output_type'):
        try: d[k] = str(e.get_editor_property(k))
        except Exception: pass
    try: d['inputs'] = [str(x.get_editor_property('input_name')) for x in e.get_editor_property('inputs')]
    except Exception: pass
    return d
res = {}
for p in paths:
    m = u.load_asset(p)
    if not m: res[p] = 'missing'; continue
    info = {'blend': str(m.get_editor_property('blend_mode')), 'clip': m.get_editor_property('opacity_mask_clip_value'),
            'two_sided': m.get_editor_property('two_sided'),
            'allow_cd': m.get_editor_property('allow_translucent_custom_depth_writes'), 'nodes': []}
    for e in MEL.get_material_expressions(m) if hasattr(MEL, 'get_material_expressions') else []:
        n = {'name': e.get_name(), 'cls': e.get_class().get_name(), **props(e)}
        try: n['in'] = [x.get_name() if x else None for x in MEL.get_inputs_for_material_expression(m, e)]
        except Exception as ex: n['in_err'] = str(ex)
        info['nodes'].append(n)
    for prop in ('opacity', 'opacity_mask', 'base_color', 'emissive_color'):
        try:
            x = MEL.get_material_property_input_node(m, getattr(u.MaterialProperty, 'MP_' + prop.upper()))
            info['pin_' + prop] = x.get_name() if x else None
        except Exception as ex: info['pin_' + prop] = 'err ' + str(ex)
    res[p] = info
OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf8')
print('DUMP_OK', OUT)
