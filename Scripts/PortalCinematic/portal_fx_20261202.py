"""Stage1 departure portal FX pass (2026-12-02): grander portal via light, motion and depth.

Run: run_editor_fx.ps1 -Mode probe -Label <x> -Script portal_fx_20261202.py   (NullRHI commandlet, no map loaded)
Idempotent: re-running rewrites the custom-node code / rebuilds the new assets.

Changes
  shared (Stage1 + Stage2 portals): M_Stage1PortalBlue, M_PortalDepthCore, M_PortalAetherHalo, M_PortalOrbitSparks
      emissive custom node code replaced, + input FX (= MPC_PortalFX.PortalEnergy). Parameter names, opacity, blend kept.
  new in /Game/Cinematics/Stage1/Portal/PortalFX20261202/:
      MPC_PortalFX (PortalEnergy=1.0), M_PortalFX_Runes, M_PortalFX_Stone (duplicate of M_PortalFrame_Stone + emissive),
      M_PortalFX_FloorPool, M_PortalFX_Rays, M_PortalFX_Motes, SM_PortalFX_Motes
  BP_Stage1PortalPresentation only: Runes/Stone material override -> new materials;
      + PortalFXFloorPool, PortalFXRays, PortalFXMotes (static mesh), PortalFXGlowLight (point light, no shadow).
Saves only those packages; asserts nothing else is dirty.
"""
import datetime
import json
import shutil
import sys
import traceback
from pathlib import Path

import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
sys.path[:0] = [str(ROOT / 'Scripts/PortalCinematic'), str(ROOT / 'Scripts/GameplayRepair')]
import portal_fx_20261202_shaders as fx
import portal_style_shader_20261119 as style

AS = u.EditorAssetLibrary
EDIT = u.MaterialEditingLibrary
STAMP = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
OUT = ROOT / 'Saved/PortalCinematic/FX'
BACKUP = ROOT / f'Saved/Backups/PortalFX_{STAMP}'
S1 = '/Game/Cinematics/Stage1/Portal/'
SHARED = S1 + 'Followup20261112/'
NEW = S1 + 'PortalFX20261202/'
BP = S1 + 'BP_Stage1PortalPresentation'
MAT_SURFACE, MAT_CORE, MAT_HALO, MAT_SPARK = S1 + 'M_Stage1PortalBlue', SHARED + 'M_PortalDepthCore', SHARED + 'M_PortalAetherHalo', SHARED + 'M_PortalOrbitSparks'
MPC = NEW + 'MPC_PortalFX'
M_RUNES, M_STONE, M_FLOOR, M_RAYS, M_MOTES = (NEW + n for n in ('M_PortalFX_Runes', 'M_PortalFX_Stone', 'M_PortalFX_FloorPool', 'M_PortalFX_Rays', 'M_PortalFX_Motes'))
SM_MOTES = NEW + 'SM_PortalFX_Motes'
SRC_STONE = '/Game/Environment/Stage2/Architecture/PortalFrame/Materials/M_PortalFrame_Stone'
SRC_RUNES_MI = '/Game/Environment/Stage2/Architecture/PortalFrame/Materials/MI_PortalFrame_Runes_Blue'
PLANE = '/Engine/BasicShapes/Plane'
FLOAT1, FLOAT3 = u.CustomMaterialOutputType.CMOT_FLOAT1, u.CustomMaterialOutputType.CMOT_FLOAT3
EMISSIVE, ALPHA, WPO = u.MaterialProperty.MP_EMISSIVE_COLOR, u.MaterialProperty.MP_OPACITY, u.MaterialProperty.MP_WORLD_POSITION_OFFSET
BASE, ROUGH, METAL = u.MaterialProperty.MP_BASE_COLOR, u.MaterialProperty.MP_ROUGHNESS, u.MaterialProperty.MP_METALLIC

FX_COLORS = {'FXCyan': (0.03, 0.62, 1.0, 1.0), 'FXViolet': (0.36, 0.06, 1.0, 1.0),
             'GlowCyan': (0.03, 0.55, 1.0, 1.0), 'GlowViolet': (0.34, 0.07, 1.0, 1.0)}
FX_SCALARS = {'FloorIntensity': 0.30, 'RayIntensity': 0.32, 'MoteIntensity': 7.0, 'MoteSpeed': 1.0,
              'StoneGlow': 3.0, 'RuneGlow': 5.0}
GLOW_LIGHT = {'Unitless': 380.0}
RAY_SCALE = (2.0, 2.45)
COMPONENTS = {  # name: (class, location, rotation(roll,pitch,yaw), scale, mesh, material, sort)
    'PortalFXFloorPool': ('mesh', (0., -95., 1.4), (0., 0., 0.), (1.9, 1.9, 1.), PLANE, M_FLOOR, 1),
    'PortalFXRays': ('mesh', (0., -14., 90.), (90., 0., 0.), (RAY_SCALE[0], RAY_SCALE[1], 1.), PLANE, M_RAYS, 3),
    'PortalFXMotes': ('mesh', (0., 0., 0.), (0., 0., 0.), (1., 1., 1.), SM_MOTES, M_MOTES, 2),
    'PortalFXGlowLight': ('light', (0., -55., 95.), (0., 0., 0.), (1., 1., 1.), None, None, 0),
}
REPORT = {'stamp': STAMP, 'completed': False, 'saved': [], 'backup': str(BACKUP)}


def persist(phase):
    REPORT['phase'] = phase
    (OUT / f'author_{STAMP}.json').write_text(json.dumps(REPORT, indent=1, ensure_ascii=False, default=str), encoding='utf-8')


def file_of(pkg):
    return ROOT / ('Content/' + pkg.removeprefix('/Game/') + '.uasset')


def dirty():
    return sorted(p.get_path_name() for p in (*u.EditorLoadingAndSavingUtils.get_dirty_content_packages(),
                                              *u.EditorLoadingAndSavingUtils.get_dirty_map_packages()))


def load(pkg):
    a = AS.load_asset(pkg)
    assert a, pkg
    return a


def expr(m, cls, x, y):
    n = EDIT.create_material_expression(m, cls, x, y)
    assert n, (m.get_name(), cls)
    return n


def connect(src, dst, name=''):
    assert EDIT.connect_material_expressions(src, '', dst, name), (src.get_name(), dst.get_name(), name)


def set_custom(node, code, inputs, output_type=None, desc=None):
    node.modify()
    if desc:
        node.set_editor_property('description', desc)
    if output_type is not None:
        node.set_editor_property('output_type', output_type)
    items = []
    for name in inputs:
        it = u.CustomInput()
        it.set_editor_property('input_name', name)
        items.append(it)
    node.set_editor_property('inputs', items)
    node.set_editor_property('code', code)
    for name, src in inputs.items():
        connect(src, node, name)
    return node


def custom(m, x, y, desc, code, otype, inputs):
    return set_custom(expr(m, u.MaterialExpressionCustom, x, y), code, inputs, otype, desc)


def input_names(node):
    return [str(i.get_editor_property('input_name')) for i in node.get_editor_property('inputs')]


def mpc_node(m, mpc, x=-820, y=-300, param='PortalEnergy'):
    n = expr(m, u.MaterialExpressionCollectionParameter, x, y)
    n.set_editor_property('collection', mpc)
    n.set_editor_property('parameter_name', param)
    return n


def scalar(m, name, value, x, y):
    n = expr(m, u.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property('parameter_name', name)
    n.set_editor_property('group', 'Portal FX')
    n.set_editor_property('default_value', value)
    return n


def vec(m, name, value, x, y):
    n = expr(m, u.MaterialExpressionVectorParameter, x, y)
    n.set_editor_property('parameter_name', name)
    n.set_editor_property('group', 'Portal FX')
    n.set_editor_property('default_value', u.LinearColor(*value))
    return n


def fresh_material(pkg, blend, lit=False, two_sided=True):
    if AS.does_asset_exist(pkg):
        m = load(pkg)
        EDIT.delete_all_material_expressions(m)
    else:
        folder, name = pkg.rsplit('/', 1)
        m = u.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, u.Material, u.MaterialFactoryNew())
    m.set_editor_property('blend_mode', blend)
    m.set_editor_property('shading_model', u.MaterialShadingModel.MSM_DEFAULT_LIT if lit else u.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property('two_sided', two_sided)
    return m


def make_mpc():
    if AS.does_asset_exist(MPC):
        mpc = load(MPC)
    else:
        folder, name = MPC.rsplit('/', 1)
        mpc = u.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, u.MaterialParameterCollection,
                                                                 u.MaterialParameterCollectionFactoryNew())
    scalars = list(mpc.get_editor_property('scalar_parameters'))
    have = [str(p.get_editor_property('parameter_name')) for p in scalars]
    for name, default in (('PortalEnergy', 1.0), ('PortalTouch', 0.0)):
        if name not in have:
            p = u.CollectionScalarParameter()
            p.set_editor_property('parameter_name', name)
            p.set_editor_property('default_value', default)
            scalars.append(p)
    if len(scalars) != len(have):
        mpc.set_editor_property('scalar_parameters', scalars)
    vectors = list(mpc.get_editor_property('vector_parameters'))
    if 'PortalTouchUV' not in [str(p.get_editor_property('parameter_name')) for p in vectors]:
        p = u.CollectionVectorParameter()
        p.set_editor_property('parameter_name', 'PortalTouchUV')
        p.set_editor_property('default_value', u.LinearColor(0.5, 0.75, 0.0, 0.0))
        vectors.append(p)
        mpc.set_editor_property('vector_parameters', vectors)
    REPORT['mpc'] = {'scalars': {str(p.get_editor_property('parameter_name')): p.get_editor_property('default_value')
                                 for p in mpc.get_editor_property('scalar_parameters')},
                     'vectors': {str(p.get_editor_property('parameter_name')): str(p.get_editor_property('default_value'))
                                 for p in mpc.get_editor_property('vector_parameters')}}
    assert [str(p.get_editor_property('parameter_name')) for p in mpc.get_editor_property('scalar_parameters')][0] == 'PortalEnergy'
    return mpc


# ------------------------------------------------------------------ shared materials
SHARED_SPEC = {
    MAT_SURFACE: (fx.SURFACE_COLOR, style.COLOR_CODE.get(style.SURFACE)),
    MAT_CORE: (fx.CORE_COLOR, style.COLOR_CODE.get(style.CORE)),
    MAT_HALO: (fx.HALO_COLOR, style.COLOR_CODE.get(style.HALO)),
    MAT_SPARK: (fx.SPARK_COLOR, style.SPARK_COLOR),
}


def patch_shared(pkg, mpc):
    m = load(pkg)
    node = EDIT.get_material_property_input_node(m, EMISSIVE)
    assert isinstance(node, u.MaterialExpressionCustom), pkg
    code_new, code_old = SHARED_SPEC[pkg]
    current = node.get_editor_property('code')
    assert current == code_old or current.startswith(fx.MARK), (pkg, 'unexpected emissive graph')
    names = input_names(node)
    srcs = EDIT.get_inputs_for_material_expression(m, node)
    assert len(srcs) == len(names), (pkg, names, len(srcs))
    mpc_inputs = {'FX': 'PortalEnergy'}
    if pkg == MAT_SURFACE:
        mpc_inputs.update(PortalTouch='PortalTouch', PortalTouchUV='PortalTouchUV')
    inputs = {n: s for n, s in zip(names, srcs) if n not in mpc_inputs}
    assert all(inputs.values()), (pkg, names)
    old = dict(zip(names, srcs))
    for i, (key, param) in enumerate(mpc_inputs.items()):
        inputs[key] = old.get(key) or mpc_node(m, mpc, -820, -420 - 120 * i, param)
    m.modify()
    set_custom(node, code_new, inputs)
    return m, {'inputs': list(inputs), 'was_original': current == code_old}


# ------------------------------------------------------------------ new materials
def make_runes(mpc):
    mi = load(SRC_RUNES_MI)
    color = EDIT.get_material_instance_vector_parameter_value(mi, 'RuneColor')
    strength = EDIT.get_material_instance_scalar_parameter_value(mi, 'EmissionStrength')
    rough = EDIT.get_material_instance_scalar_parameter_value(mi, 'Roughness')
    metal = EDIT.get_material_instance_scalar_parameter_value(mi, 'Metallic')
    REPORT['rune_source'] = {'RuneColor': [color.r, color.g, color.b], 'EmissionStrength': strength, 'Roughness': rough, 'Metallic': metal}
    m = fresh_material(M_RUNES, u.BlendMode.BLEND_OPAQUE, lit=True, two_sided=False)
    c = vec(m, 'RuneColor', (color.r, color.g, color.b, 1.), -820, 0)
    s = scalar(m, 'EmissionStrength', strength, -820, 120)
    g = scalar(m, 'RuneGlow', FX_SCALARS['RuneGlow'], -820, 240)
    assert EDIT.connect_material_property(c, '', BASE)
    assert EDIT.connect_material_property(scalar(m, 'Roughness', rough, -820, 360), '', ROUGH)
    assert EDIT.connect_material_property(scalar(m, 'Metallic', metal, -820, 480), '', METAL)
    e = custom(m, -400, 0, 'Rune pulse (PortalFX20261202)', fx.RUNE_EMISSIVE, FLOAT3,
               {'RuneColor': c, 'EmissionStrength': s, 'RuneGlow': g, 'T': expr(m, u.MaterialExpressionTime, -820, -120),
                'LP': expr(m, u.MaterialExpressionLocalPosition, -820, -240), 'FX': mpc_node(m, mpc)})
    assert EDIT.connect_material_property(e, '', EMISSIVE)
    return m


def make_stone(mpc):
    if AS.does_asset_exist(M_STONE):
        m = load(M_STONE)
        old = EDIT.get_material_property_input_node(m, EMISSIVE)
        if old:
            EDIT.delete_material_expression(m, old)
    else:
        m = AS.duplicate_asset(SRC_STONE, M_STONE)
        assert m, M_STONE
        assert EDIT.get_material_property_input_node(m, EMISSIVE) is None
    e = custom(m, -400, 600, 'Portal light spill (PortalFX20261202)', fx.STONE_EMISSIVE, FLOAT3,
               {'LP': expr(m, u.MaterialExpressionLocalPosition, -820, 600), 'T': expr(m, u.MaterialExpressionTime, -820, 720),
                'StoneGlow': scalar(m, 'StoneGlow', FX_SCALARS['StoneGlow'], -820, 840),
                'GlowCyan': vec(m, 'GlowCyan', FX_COLORS['GlowCyan'], -820, 960),
                'GlowViolet': vec(m, 'GlowViolet', FX_COLORS['GlowViolet'], -820, 1080), 'FX': mpc_node(m, mpc, -820, 1200)})
    assert EDIT.connect_material_property(e, '', EMISSIVE)
    return m


def make_floor(mpc):
    m = fresh_material(M_FLOOR, u.BlendMode.BLEND_ADDITIVE)
    e = custom(m, -400, 0, 'Floor light pool', fx.FLOOR_COLOR, FLOAT3,
               {'LP': expr(m, u.MaterialExpressionLocalPosition, -820, -240), 'T': expr(m, u.MaterialExpressionTime, -820, -120),
                'FXCyan': vec(m, 'FXCyan', FX_COLORS['FXCyan'], -820, 0), 'FXViolet': vec(m, 'FXViolet', FX_COLORS['FXViolet'], -820, 120),
                'FloorIntensity': scalar(m, 'FloorIntensity', FX_SCALARS['FloorIntensity'], -820, 240), 'FX': mpc_node(m, mpc)})
    assert EDIT.connect_material_property(e, '', EMISSIVE)
    return m


def make_rays(mpc):
    m = fresh_material(M_RAYS, u.BlendMode.BLEND_ADDITIVE)
    rx = expr(m, u.MaterialExpressionConstant, -820, 360)
    rx.set_editor_property('r', RAY_SCALE[0])
    ry = expr(m, u.MaterialExpressionConstant, -820, 480)
    ry.set_editor_property('r', RAY_SCALE[1])
    e = custom(m, -400, 0, 'Light shafts', fx.RAY_COLOR, FLOAT3,
               {'LP': expr(m, u.MaterialExpressionLocalPosition, -820, -240), 'T': expr(m, u.MaterialExpressionTime, -820, -120),
                'FXCyan': vec(m, 'FXCyan', FX_COLORS['FXCyan'], -820, 0), 'FXViolet': vec(m, 'FXViolet', FX_COLORS['FXViolet'], -820, 120),
                'RayIntensity': scalar(m, 'RayIntensity', FX_SCALARS['RayIntensity'], -820, 240), 'RX': rx, 'RY': ry,
                'FX': mpc_node(m, mpc)})
    assert EDIT.connect_material_property(e, '', EMISSIVE)
    return m


def make_motes(mpc):
    m = fresh_material(M_MOTES, u.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property('max_world_position_offset_displacement', 320.)
    uv = expr(m, u.MaterialExpressionTextureCoordinate, -1000, -200)
    t = expr(m, u.MaterialExpressionTime, -1000, -80)
    lp = expr(m, u.MaterialExpressionLocalPosition, -1000, 40)
    speed = scalar(m, 'MoteSpeed', FX_SCALARS['MoteSpeed'], -1000, 160)
    fxn = mpc_node(m, mpc, -1000, 280)
    off = custom(m, -600, -200, 'Mote path (local)', fx.MOTE_OFFSET, FLOAT3,
                 {'UV': uv, 'T': t, 'LP': lp, 'MoteSpeed': speed, 'FX': fxn})
    tr = expr(m, u.MaterialExpressionTransform, -300, -200)
    tr.set_editor_property('transform_source_type', u.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL)
    tr.set_editor_property('transform_type', u.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    connect(off, tr)
    assert EDIT.connect_material_property(tr, '', WPO)
    op = custom(m, -400, 200, 'Mote life', fx.MOTE_OPACITY, FLOAT1, {'UV': uv, 'T': t, 'MoteSpeed': speed, 'FX': fxn})
    assert EDIT.connect_material_property(op, '', ALPHA)
    col = custom(m, -400, 0, 'Mote color', fx.MOTE_COLOR, FLOAT3,
                 {'UV': uv, 'FXCyan': vec(m, 'FXCyan', FX_COLORS['FXCyan'], -1000, 400),
                  'FXViolet': vec(m, 'FXViolet', FX_COLORS['FXViolet'], -1000, 520),
                  'MoteIntensity': scalar(m, 'MoteIntensity', FX_SCALARS['MoteIntensity'], -1000, 640), 'FX': fxn})
    assert EDIT.connect_material_property(col, '', EMISSIVE)
    return m


def make_mote_mesh(material):
    if AS.does_asset_exist(SM_MOTES):
        mesh = load(SM_MOTES)
    else:
        folder, name = SM_MOTES.rsplit('/', 1)
        mesh = u.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, u.StaticMesh, None)
    desc = u.StaticMesh.create_static_mesh_description(mesh)
    group = desc.create_polygon_group()
    mats = mesh.get_editor_property('static_materials')
    if mats:
        slot_name = mats[0].get_editor_property('material_slot_name')
        mesh.set_material(0, material)
    else:
        slot_name = mesh.add_material(material)
    desc.set_polygon_group_material_slot_name(group, slot_name)
    for card in fx.mote_cards():
        corners = []
        for xyz, uvv in card:
            v = desc.create_vertex()
            desc.set_vertex_position(v, u.Vector(*xyz))
            c = desc.create_vertex_instance(v)
            desc.set_vertex_instance_uv(c, u.Vector2D(*uvv), 0)
            corners.append(c)
        desc.create_triangle(group, [corners[0], corners[1], corners[2]])
        desc.create_triangle(group, [corners[0], corners[2], corners[3]])
    mesh.build_from_static_mesh_descriptions([desc], False, False)
    mesh.set_editor_property('positive_bounds_extension', u.Vector(40, 40, 40))
    mesh.set_editor_property('negative_bounds_extension', u.Vector(40, 40, 40))
    return mesh


# ------------------------------------------------------------------ blueprint
def subobjects(bp):
    sub = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    lib = u.SubobjectDataBlueprintFunctionLibrary
    out = {}
    for h in sub.k2_gather_subobject_data_for_blueprint(bp):
        o = lib.get_associated_object(lib.get_data(h))
        if isinstance(o, u.ActorComponent):
            out[o.get_name().removesuffix('_GEN_VARIABLE')] = (h, o)
    return out


def ensure_component(bp, name, kind):
    items = subobjects(bp)
    if name in items:
        return items[name][1], False
    sub = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    root_h = items['DefaultSceneRoot'][0]
    cls = u.StaticMeshComponent if kind == 'mesh' else u.PointLightComponent
    params = u.AddNewSubobjectParams(parent_handle=root_h, new_class=cls, blueprint_context=bp)
    h, reason = sub.add_new_subobject(params)
    assert u.SubobjectDataBlueprintFunctionLibrary.is_handle_valid(h), (name, str(reason))
    assert sub.rename_subobject(h, u.Text(name)), name
    items = subobjects(bp)
    assert name in items, (name, list(items))
    return items[name][1], True


def configure(bp, mesh_assets):
    rows = {}
    items = subobjects(bp)
    blue = items['BlueLight'][1]
    for name, (kind, loc, rot, scale, mesh, mat, sort) in COMPONENTS.items():
        c, added = ensure_component(bp, name, kind)
        c.modify()
        c.set_editor_property('relative_location', u.Vector(*loc))
        c.set_editor_property('relative_rotation', u.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
        c.set_editor_property('relative_scale3d', u.Vector(*scale))
        c.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
        if kind == 'mesh':
            if c.get_editor_property('static_mesh') != mesh_assets[mesh]:
                assert c.set_static_mesh(mesh_assets[mesh]), name
            c.set_material(0, mesh_assets[mat])
            c.set_collision_profile_name('NoCollision')
            c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
            c.set_editor_property('generate_overlap_events', False)
            c.set_editor_property('can_ever_affect_navigation', False)
            c.set_editor_property('cast_shadow', False)
            c.set_editor_property('translucency_sort_priority', sort)
            if name == 'PortalFXMotes':
                c.set_editor_property('bounds_scale', 1.6)
        else:
            units = blue.get_editor_property('intensity_units')
            assert units == u.LightUnits.UNITLESS, units
            c.set_editor_property('intensity_units', units)
            c.set_editor_property('intensity', GLOW_LIGHT['Unitless'])
            c.set_editor_property('light_color', u.Color(r=40, g=125, b=255, a=255))
            c.set_editor_property('attenuation_radius', 340.0)
            c.set_editor_property('source_radius', 30.0)
            c.set_editor_property('cast_shadows', False)
            c.set_editor_property('affect_translucent_lighting', False)
            c.set_editor_property('volumetric_scattering_intensity', 1.0)
        rows[name] = {'added': added, 'kind': kind}
    stone, runes = items['Stone'][1], items['Runes'][1]
    for comp, mat in ((stone, mesh_assets[M_STONE]), (runes, mesh_assets[M_RUNES])):
        comp.modify()
        comp.set_material(0, mat)
    return rows


def bp_state(bp):
    out = {}
    for name, (h, o) in subobjects(bp).items():
        row = {'class': o.get_class().get_name()}
        if isinstance(o, u.StaticMeshComponent):
            row['mats'] = [o.get_material(i).get_path_name() if o.get_material(i) else None for i in range(o.get_num_materials())]
            sm = o.get_editor_property('static_mesh')
            row['mesh'] = sm.get_path_name() if sm else None
        if isinstance(o, u.SceneComponent):
            t = o.get_relative_transform()
            row['loc'] = [t.translation.x, t.translation.y, t.translation.z]
            row['scale'] = [t.scale3d.x, t.scale3d.y, t.scale3d.z]
        out[name] = row
    return out


def surface_uv_map(bp):
    rows = []
    try:
        surf = subobjects(bp)['Surface'][1]
        t = surf.get_relative_transform()
        desc = load(PLANE).get_static_mesh_description(0)
        for i in range(desc.get_vertex_instance_count()):
            vi = u.VertexInstanceID(i)
            v = desc.get_vertex_instance_vertex(vi)
            pos = desc.get_vertex_position(v)
            uvv = desc.get_vertex_instance_uv(vi, 0)
            bpp = t.transform_location(pos)
            rows.append({'uv': [uvv.x, uvv.y], 'local': [pos.x, pos.y, pos.z], 'bp': [round(bpp.x, 2), round(bpp.y, 2), round(bpp.z, 2)]})
    except Exception:
        rows.append(traceback.format_exc())
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        assert not dirty(), dirty()
        BACKUP.mkdir(parents=True)
        for pkg in (BP, MAT_SURFACE, MAT_CORE, MAT_HALO, MAT_SPARK, '/Game/Cinematics/Stage2/Arrival/BP_Stage2ArrivalPortal'):
            src = file_of(pkg)
            dst = BACKUP / src.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        existing_new = ROOT / 'Content/Cinematics/Stage1/Portal/PortalFX20261202'
        if existing_new.exists():
            shutil.copytree(existing_new, BACKUP / 'Content/Cinematics/Stage1/Portal/PortalFX20261202')
        persist('backed_up')
        bp = load(BP)
        REPORT['bp_before'] = bp_state(bp)
        changed = {}
        mpc = make_mpc()
        changed[MPC] = mpc
        REPORT['shared'] = {}
        for pkg in SHARED_SPEC:
            m, info = patch_shared(pkg, mpc)
            changed[pkg] = m
            REPORT['shared'][pkg] = info
        persist('shared_patched')
        changed[M_RUNES] = make_runes(mpc)
        changed[M_STONE] = make_stone(mpc)
        changed[M_FLOOR] = make_floor(mpc)
        changed[M_RAYS] = make_rays(mpc)
        changed[M_MOTES] = make_motes(mpc)
        errors = {}
        for pkg, m in changed.items():
            if isinstance(m, u.Material):
                errs = [str(e) for e in EDIT.recompile_material(m) or []]
                if errs:
                    errors[pkg] = errs
        REPORT['shader_errors'] = errors
        persist('compiled')
        assert not errors, errors
        changed[SM_MOTES] = make_mote_mesh(changed[M_MOTES])
        persist('mesh')
        assets = dict(changed)
        assets[PLANE] = load(PLANE)
        REPORT['components'] = configure(bp, assets)
        u.BlueprintEditorLibrary.compile_blueprint(bp)
        assert bp.get_editor_property('status') == u.BlueprintStatus.BS_UP_TO_DATE, bp.get_editor_property('status')
        changed[BP] = bp
        REPORT['bp_after'] = bp_state(bp)
        REPORT['surface_uv_map'] = surface_uv_map(bp)
        persist('bp')
        allowed = {p.rsplit('/', 1)[0] + '/' + p.rsplit('/', 1)[1] for p in changed}
        d = [x.split('.')[0] for x in dirty()]
        unexpected = sorted(set(d) - allowed)
        REPORT['dirty'] = d
        assert not unexpected, unexpected
        for pkg, a in changed.items():
            assert AS.save_loaded_asset(a, False), pkg
            REPORT['saved'].append(pkg)
        REPORT['completed'] = True
    except Exception:
        REPORT['error'] = traceback.format_exc()
        print('PORTALCINE_FX_ERROR', REPORT['error'][-1500:])
    finally:
        persist('done')
        print('PORTALCINE_FX_AUTHOR', REPORT['completed'], str(OUT / f'author_{STAMP}.json'))


main()
