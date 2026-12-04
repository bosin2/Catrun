"""Read-only probe for the Stage1 portal FX work (2026-12-02). Saves no package."""
import json
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir())
OUT = ROOT / 'Saved/PortalCinematic/FX'
OUT.mkdir(parents=True, exist_ok=True)
AS = u.EditorAssetLibrary
EDIT = u.MaterialEditingLibrary
rep = {}


def v(x):
    return [round(x.x, 3), round(x.y, 3), round(x.z, 3)]


def comps(bp):
    sys_ = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    lib = u.SubobjectDataBlueprintFunctionLibrary
    out = {}
    for h in sys_.k2_gather_subobject_data_for_blueprint(bp):
        d = lib.get_data(h)
        o = lib.get_associated_object(d)
        if not isinstance(o, u.ActorComponent):
            continue
        row = {'class': o.get_class().get_name()}
        try:
            row['attach_parent'] = str(lib.get_display_name(d))
        except Exception:
            pass
        if isinstance(o, u.SceneComponent):
            t = o.get_relative_transform()
            r = t.rotation.rotator()
            row.update(loc=v(t.translation), rot=[r.roll, r.pitch, r.yaw], scale=v(t.scale3d),
                       hidden=o.get_editor_property('hidden_in_game'), visible=o.get_editor_property('visible'))
        if isinstance(o, u.StaticMeshComponent):
            m = o.get_editor_property('static_mesh')
            row['mesh'] = m.get_path_name() if m else None
            if m:
                b = m.get_bounds()
                row['mesh_bounds'] = [v(b.origin), v(b.box_extent)]
            row['mats'] = [o.get_material(i).get_path_name() if o.get_material(i) else None for i in range(o.get_num_materials())]
            row['translucency_sort'] = o.get_editor_property('translucency_sort_priority')
        if isinstance(o, u.LightComponent):
            for k in ('intensity', 'light_color', 'attenuation_radius', 'source_radius', 'cast_shadows', 'intensity_units',
                      'use_inverse_squared_falloff', 'light_falloff_exponent', 'volumetric_scattering_intensity', 'mobility'):
                try:
                    val = o.get_editor_property(k)
                    row[k] = str(val) if not isinstance(val, (int, float, bool)) else val
                except Exception:
                    pass
        out[o.get_name().removesuffix('_GEN_VARIABLE')] = row
    return out


for path in ('/Game/Cinematics/Stage1/Portal/BP_Stage1PortalPresentation', '/Game/Cinematics/Stage2/Arrival/BP_Stage2ArrivalPortal'):
    bp = AS.load_asset(path)
    rep[path] = {'components': comps(bp)}
    try:
        rep[path]['graphs'] = [g.get_name() for g in u.BlueprintEditorLibrary.find_event_graph(bp) and [u.BlueprintEditorLibrary.find_event_graph(bp)] or []]
    except Exception as e:
        rep[path]['graphs'] = str(e)
    try:
        cdo = u.get_default_object(bp.generated_class())
        rep[path]['vars'] = [p for p in dir(cdo) if 'portal' in p.lower() or 'energy' in p.lower()]
    except Exception as e:
        rep[path]['vars'] = str(e)


def mat_info(path):
    m = AS.load_asset(path)
    row = {'class': m.get_class().get_name()}
    if isinstance(m, u.MaterialInstance):
        p = m.get_editor_property('parent')
        row['parent'] = p.get_path_name() if p else None
        row['scalars'] = {str(x.get_editor_property('parameter_info').name): x.get_editor_property('parameter_value')
                          for x in m.get_editor_property('scalar_parameter_values')}
        row['vectors'] = {str(x.get_editor_property('parameter_info').name): str(x.get_editor_property('parameter_value'))
                          for x in m.get_editor_property('vector_parameter_values')}
        row['textures'] = {str(x.get_editor_property('parameter_info').name): (x.get_editor_property('parameter_value').get_path_name() if x.get_editor_property('parameter_value') else None)
                           for x in m.get_editor_property('texture_parameter_values')}
        base = m.get_base_material()
        row['base'] = base.get_path_name()
        m = base
    row['blend'] = str(m.get_editor_property('blend_mode'))
    row['shading'] = str(m.get_editor_property('shading_model'))
    row['scalar_names'] = [str(n) for n in EDIT.get_scalar_parameter_names(m)]
    row['vector_names'] = [str(n) for n in EDIT.get_vector_parameter_names(m)]
    row['texture_names'] = [str(n) for n in EDIT.get_texture_parameter_names(m)]
    outs = {}
    for name, prop in (('emissive', u.MaterialProperty.MP_EMISSIVE_COLOR), ('opacity', u.MaterialProperty.MP_OPACITY),
                       ('mask', u.MaterialProperty.MP_OPACITY_MASK), ('base', u.MaterialProperty.MP_BASE_COLOR),
                       ('wpo', u.MaterialProperty.MP_WORLD_POSITION_OFFSET)):
        n = EDIT.get_material_property_input_node(m, prop)
        if n:
            d = {'node': n.get_class().get_name()}
            if isinstance(n, u.MaterialExpressionCustom):
                d['code'] = n.get_editor_property('code')
                d['inputs'] = [str(i.get_editor_property('input_name')) for i in n.get_editor_property('inputs')]
            else:
                d['inputs'] = [x.get_class().get_name() + ':' + (str(x.get_editor_property('parameter_name')) if hasattr(x, 'parameter_name') or isinstance(x, (u.MaterialExpressionScalarParameter, u.MaterialExpressionVectorParameter)) else '')
                               for x in EDIT.get_inputs_for_material_expression(m, n) if x]
            outs[name] = d
    row['outputs'] = outs
    row['num_expr'] = EDIT.get_num_material_expressions(m)
    return row


mats = set()
for p, d in list(rep.items()):
    for c in d['components'].values():
        for mm in c.get('mats', []) or []:
            if mm:
                mats.add(mm.split('.')[0])
rep['materials'] = {}
for mm in sorted(mats):
    try:
        rep['materials'][mm] = mat_info(mm)
    except Exception as e:
        rep['materials'][mm] = str(e)

reg = u.AssetRegistryHelpers.get_asset_registry()
flt = u.ARFilter(class_paths=[u.TopLevelAssetPath('/Script/Niagara', 'NiagaraSystem')], recursive_classes=True)
rep['niagara_systems'] = [str(a.package_name) for a in reg.get_assets(flt)][:200]
flt = u.ARFilter(class_paths=[u.TopLevelAssetPath('/Script/Engine', 'MaterialParameterCollection')])
rep['mpcs'] = [str(a.package_name) for a in reg.get_assets(flt)]
rep['portal_folder'] = AS.list_assets('/Game/Cinematics/Stage1/Portal', recursive=True)

seq = AS.load_asset('/Game/Cinematics/Stage1/Portal/LS_Stage1_PortalExit')
rows = []


def walk(b, depth=0):
    rows.append({'name': b.get_name(), 'depth': depth, 'tracks': [t.get_class().get_name() + ':' + (str(t.get_property_name()) if hasattr(t, 'get_property_name') else '') for t in b.get_tracks()]})
    for c in b.get_child_possessables():
        walk(c, depth + 1)


for b in seq.get_bindings():
    rows.append({'name': b.get_name(), 'tracks': [t.get_class().get_name() for t in b.get_tracks()],
                 'children': [c.get_name() for c in b.get_child_possessables()]})
rep['stage1_seq_bindings'] = rows
rep['stage1_seq_master_tracks'] = [t.get_class().get_name() for t in seq.get_tracks()]
seq2 = AS.load_asset('/Game/Cinematics/Stage2/Arrival/LS_Stage2_PortalArrival')
rep['stage2_seq_bindings'] = [{'name': b.get_name(), 'tracks': [t.get_class().get_name() for t in b.get_tracks()]} for b in seq2.get_bindings()]

(OUT / 'probe_20261202.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
print('PORTALCINE_PROBE_DONE fx', len(rep))
