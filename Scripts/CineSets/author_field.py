"""Opening / ending-A field set (2026-12-02). NullRHI commandlet, GeometryScripting enabled.
Creates only NEW assets under /Game/Cinematics/Sets/CineField and the NEW map /Game/Maps/Cinematic/Cine_Field.
Touches no existing asset. Re-runnable: deletes/re-creates only its own assets and its own map.

Layout (cm): cat spot at origin, facing +X. Rock beside it. Background (-X) trees in fog.
Lighting: folder 'Lighting/Night' and 'Lighting/Day'; field_lighting.set_mode() switches (Night is saved active).
"""
import importlib.util
import json
import math
import os
import random
import sys
import traceback
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meshlib as ml  # noqa: E402
importlib.reload(ml)
import field_lighting as fl  # noqa: E402
importlib.reload(fl)

RUN = Path(os.environ['CINESET_RUN'])
ROOT = '/Game/Cinematics/Sets/CineField'
MAP = '/Game/Maps/Cinematic/Cine_Field'
TAG = 'CineField20261202'
EAL = u.EditorAssetLibrary
MEL = u.MaterialEditingLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
CAT_MESH = '/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final'   # replaced by probe value if given
report = {'assets': [], 'actors': []}


# ------------------------------------------------------------------ materials
def new_material(name):
    path = f'{ROOT}/Materials/{name}'
    if EAL.does_asset_exist(path):
        assert EAL.delete_asset(path), path
    m = AT.create_asset(name, f'{ROOT}/Materials', u.Material, u.MaterialFactoryNew())
    assert m, path
    report['assets'].append(path)
    return m


def expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def material_vertex_lit():
    m = new_material('M_CineField_VertexLit')
    m.set_editor_property('two_sided', True)
    vc = expr(m, u.MaterialExpressionVertexColor, -600, 0)
    tint = expr(m, u.MaterialExpressionVectorParameter, -600, -200, parameter_name='Tint', default_value=u.LinearColor(1, 1, 1, 1))
    mult = expr(m, u.MaterialExpressionMultiply, -300, 0)
    MEL.connect_material_expressions(vc, '', mult, 'A'); MEL.connect_material_expressions(tint, '', mult, 'B')
    MEL.connect_material_property(mult, '', u.MaterialProperty.MP_BASE_COLOR)
    rough = expr(m, u.MaterialExpressionScalarParameter, -300, 200, parameter_name='Roughness', default_value=.75)
    MEL.connect_material_property(rough, '', u.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(m); EAL.save_loaded_asset(m, False)
    return m


def material_grass():
    """Vertex color: R = height along blade (0 root .. 1 tip), G = per-blade variation, B = dry tint."""
    m = new_material('M_CineField_Grass')
    m.set_editor_property('two_sided', True)
    vc = expr(m, u.MaterialExpressionVertexColor, -1000, 0)
    root = expr(m, u.MaterialExpressionVectorParameter, -1000, -300, parameter_name='RootColor', default_value=u.LinearColor(.018, .040, .012, 1))
    tip = expr(m, u.MaterialExpressionVectorParameter, -1000, -150, parameter_name='TipColor', default_value=u.LinearColor(.15, .27, .06, 1))
    dry = expr(m, u.MaterialExpressionVectorParameter, -1000, 250, parameter_name='DryColor', default_value=u.LinearColor(.16, .14, .05, 1))
    lerp_h = expr(m, u.MaterialExpressionLinearInterpolate, -700, -200)
    MEL.connect_material_expressions(root, '', lerp_h, 'A'); MEL.connect_material_expressions(tip, '', lerp_h, 'B')
    MEL.connect_material_expressions(vc, 'R', lerp_h, 'Alpha')
    lerp_d = expr(m, u.MaterialExpressionLinearInterpolate, -450, -100)
    MEL.connect_material_expressions(lerp_h, '', lerp_d, 'A'); MEL.connect_material_expressions(dry, '', lerp_d, 'B')
    MEL.connect_material_expressions(vc, 'B', lerp_d, 'Alpha')
    var = expr(m, u.MaterialExpressionLinearInterpolate, -450, 100, const_a=.7, const_b=1.3)
    MEL.connect_material_expressions(vc, 'G', var, 'Alpha')
    mult = expr(m, u.MaterialExpressionMultiply, -250, 0)
    MEL.connect_material_expressions(lerp_d, '', mult, 'A'); MEL.connect_material_expressions(var, '', mult, 'B')
    MEL.connect_material_property(mult, '', u.MaterialProperty.MP_BASE_COLOR)
    rough = expr(m, u.MaterialExpressionScalarParameter, -250, 200, parameter_name='Roughness', default_value=.55)
    MEL.connect_material_property(rough, '', u.MaterialProperty.MP_ROUGHNESS)
    try:
        fn = u.load_asset('/Engine/Functions/Engine_MaterialFunctions01/WorldPositionOffset/SimpleGrassWind')
        wind = expr(m, u.MaterialExpressionMaterialFunctionCall, -450, 400)
        wind.set_editor_property('material_function', fn)
        inten = expr(m, u.MaterialExpressionScalarParameter, -700, 350, parameter_name='WindIntensity', default_value=.25)
        speed = expr(m, u.MaterialExpressionScalarParameter, -700, 500, parameter_name='WindSpeed', default_value=1.5)
        zero = expr(m, u.MaterialExpressionConstant3Vector, -700, 650, constant=u.LinearColor(0, 0, 0, 0))
        MEL.connect_material_expressions(inten, '', wind, 'WindIntensity')
        MEL.connect_material_expressions(vc, 'R', wind, 'WindWeight')
        MEL.connect_material_expressions(speed, '', wind, 'WindSpeed')
        MEL.connect_material_expressions(zero, '', wind, 'AdditionalWPO')
        MEL.connect_material_property(wind, '', u.MaterialProperty.MP_WORLD_POSITION_OFFSET)
        report['grass_wind'] = True
    except Exception as ex:
        report['grass_wind'] = str(ex)
    MEL.recompile_material(m); EAL.save_loaded_asset(m, False)
    return m


def material_rain():
    """Translucent unlit streaks. Each streak (vertical quad) is pushed down by frac(time + hash(xy)) * fall height (WPO)."""
    m = new_material('M_CineField_Rain')
    m.set_editor_property('blend_mode', u.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property('two_sided', True)
    wp = expr(m, u.MaterialExpressionWorldPosition, -1200, 300)
    t = expr(m, u.MaterialExpressionTime, -1200, 450)
    speed = expr(m, u.MaterialExpressionScalarParameter, -1200, 550, parameter_name='FallSpeed', default_value=900.)
    height = expr(m, u.MaterialExpressionScalarParameter, -1200, 650, parameter_name='FallHeight', default_value=1000.)
    cu = expr(m, u.MaterialExpressionCustom, -800, 400)
    cu.set_editor_property('code', 'float h = frac(sin(dot(floor(P.xy), float2(12.9898, 78.233))) * 43758.5453);\n'
                                   'float d = frac(T * S / H + h) * H;\n'
                                   'return float3(d * 0.12, d * 0.05, -d);')
    cu.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT3)
    ins = []
    for n in ('P', 'T', 'S', 'H'):
        ci = u.CustomInput(); ci.set_editor_property('input_name', n); ins.append(ci)
    cu.set_editor_property('inputs', ins)
    MEL.connect_material_expressions(wp, '', cu, 'P'); MEL.connect_material_expressions(t, '', cu, 'T')
    MEL.connect_material_expressions(speed, '', cu, 'S'); MEL.connect_material_expressions(height, '', cu, 'H')
    MEL.connect_material_property(cu, '', u.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    col = expr(m, u.MaterialExpressionVectorParameter, -500, -200, parameter_name='RainColor', default_value=u.LinearColor(.35, .42, .55, 1))
    MEL.connect_material_property(col, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
    vc = expr(m, u.MaterialExpressionVertexColor, -800, 0)
    op = expr(m, u.MaterialExpressionScalarParameter, -800, 150, parameter_name='Opacity', default_value=.22)
    mo = expr(m, u.MaterialExpressionMultiply, -500, 50)
    MEL.connect_material_expressions(vc, 'A', mo, 'A'); MEL.connect_material_expressions(op, '', mo, 'B')
    MEL.connect_material_property(mo, '', u.MaterialProperty.MP_OPACITY)
    MEL.recompile_material(m); EAL.save_loaded_asset(m, False)
    return m


# ------------------------------------------------------------------ noise
def vnoise(x, y, seed=0):
    def h(i, j):
        n = (i * 374761393 + j * 668265263 + seed * 1442695041) & 0xffffffff
        n = (n ^ (n >> 13)) * 1274126177 & 0xffffffff
        return ((n ^ (n >> 16)) & 0xffff) / 65535.
    xi, yi = math.floor(x), math.floor(y); xf, yf = x - xi, y - yi
    sx, sy = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = h(xi, yi), h(xi + 1, yi), h(xi, yi + 1), h(xi + 1, yi + 1)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x, y, seed=0, octaves=3):
    s, amp, f, tot = 0., 1., 1., 0.
    for o in range(octaves):
        s += vnoise(x * f, y * f, seed + o * 17) * amp; tot += amp; amp *= .5; f *= 2
    return s / tot


def ground_z(x, y):
    """Flat cat spot, gentle rise toward the edges (fog swallows beyond ~15 m)."""
    r = math.hypot(x, y)
    base = (fbm(x / 600., y / 600., 3) - .5) * 22.
    near = min(1., max(0., (r - 150.) / 600.))
    swell = (fbm(x / 1500., y / 1500., 9) - .35) * 140. * min(1., max(0., (r - 900.) / 1200.))
    return base * near + swell


# ------------------------------------------------------------------ meshes
ROCK = {'center': (38., 34., 0.), 'r': 34.}
TREES = [{'name': 'TreeA', 'pos': (-620., 230.), 'h': 640., 'seed': 11, 'lean': 4},
         {'name': 'TreeB', 'pos': (-470., -560.), 'h': 470., 'seed': 23, 'lean': -6}]


def build_ground():
    m = ml.Mesh(); rng = random.Random(5)
    R, step = 3200., 25.
    idx = {}
    n = int(R / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = i * step, j * step
            if math.hypot(x, y) > R + step:
                continue
            g = fbm(x / 300., y / 300., 41)
            col = (.030 + .02 * g, .034 + .018 * g, .016 + .008 * g, 1)
            idx[(i, j)] = m.add_v((x, y, ground_z(x, y)), col)
    for i in range(-n, n):
        for j in range(-n, n):
            a, b, c, d = idx.get((i, j)), idx.get((i + 1, j)), idx.get((i + 1, j + 1)), idx.get((i, j + 1))
            if None in (a, b, c, d):
                continue
            m.tri(a, c, b); m.tri(a, d, c)
    return m


def build_grass(r0, r1, density, seed, hmin, hmax):
    m = ml.Mesh(); rng = random.Random(seed)
    area = math.pi * (r1 * r1 - r0 * r0) / 10000.
    count = int(area * density)
    made = 0
    for _ in range(count):
        rr = math.sqrt(rng.uniform(r0 * r0, r1 * r1)); a = rng.uniform(0, 2 * math.pi)
        x, y = rr * math.cos(a), rr * math.sin(a)
        if math.hypot(x - ROCK['center'][0], y - ROCK['center'][1]) < ROCK['r'] * .9:
            continue
        if any(math.hypot(x - t['pos'][0], y - t['pos'][1]) < 30 for t in TREES):
            continue
        clump = fbm(x / 90., y / 90., 77)
        if rng.random() > .35 + .75 * clump:
            continue
        h = rng.uniform(hmin, hmax) * (.6 + .7 * clump)
        cat_r = math.hypot(x, y)
        if cat_r < 45:            # cat lies here: shorter, sparser blades so the body reads
            if rng.random() < .55:
                continue
            h *= .45
        w = rng.uniform(.9, 1.7)
        yaw = rng.uniform(0, 360)
        bend = rng.uniform(.15, .6) * h
        z = ground_z(x, y) - 1
        var = rng.random(); dry = max(0., rng.random() - .82) * 3
        base = (x, y, z)
        d = ml.rot_z((1, 0, 0), yaw); side = ml.rot_z((0, 1, 0), yaw)
        pts = []
        for k, f in enumerate((0., .45, .8, 1.)):
            off = ml.add(base, ml.add(ml.mul(d, bend * f * f), (0, 0, h * f)))
            ww = w * (1 - f) + .05
            pts.append((ml.add(off, ml.mul(side, -ww)), ml.add(off, ml.mul(side, ww)), f))
        ids = []
        for (pl, pr, f) in pts[:-1]:
            ids.append((m.add_v(pl, (f, var, dry, 1)), m.add_v(pr, (f, var, dry, 1))))
        tip = m.add_v(pts[-1][0], (1., var, dry, 1))
        for k in range(len(ids) - 1):
            (a, b), (c, dd) = ids[k], ids[k + 1]
            m.tri(a, b, dd); m.tri(a, dd, c)
        m.tri(ids[-1][0], ids[-1][1], tip)
        made += 1
    report.setdefault('grass_blades', {})[f'{int(r0)}-{int(r1)}'] = made
    return m


def build_rock():
    m = ml.Mesh(); rng = random.Random(3)
    ml.ico(m, (0, 0, 14), 34, (.11, .105, .10, 1), scale=(1.15, .85, .62), sub_div=1, rng=rng, noise=.16, cj=.18, yaw=20)
    ml.ico(m, (24, -18, 6), 16, (.10, .095, .09, 1), scale=(1, .9, .7), sub_div=1, rng=rng, noise=.2, cj=.18)
    return m


def build_tree(spec):
    rng = random.Random(spec['seed']); h = spec['h']
    trunk, crown = ml.Mesh(), ml.Mesh()
    bark = (.035, .030, .026, 1)
    top = (spec['lean'], 0, h * .62)
    ml.segment(trunk, (0, 0, -20), top, h * .045, h * .028, bark, sides=7, rng=rng, cj=.15)
    # roots
    for k in range(4):
        a = k * 90 + rng.uniform(-20, 20)
        ml.segment(trunk, (0, 0, 8), ml.add(ml.rot_z((h * .09, 0, 0), a), (0, 0, -6)), h * .02, h * .008, bark, sides=5, rng=rng, cj=.15)
    # branches + leaf clusters
    clusters = [(top, h * .26)]
    for k in range(5):
        a = k * 72 + rng.uniform(-25, 25)
        base_z = h * rng.uniform(.38, .6)
        start = (spec['lean'] * base_z / (h * .62), 0, base_z)
        end = ml.add(start, ml.add(ml.rot_z((h * rng.uniform(.18, .28), 0, 0), a), (0, 0, h * rng.uniform(.12, .25))))
        ml.segment(trunk, start, end, h * .016, h * .007, bark, sides=5, rng=rng, cj=.15)
        clusters.append((end, h * rng.uniform(.13, .19)))
    leaf = (.030, .055, .022, 1)
    for c, r in clusters:
        ml.ico(crown, ml.add(c, (0, 0, r * .25)), r, leaf, scale=(1, 1, .8), sub_div=1, rng=rng, noise=.22, cj=.25, yaw=rng.uniform(0, 360))
    return trunk, crown


def build_mannequin(kneel):
    """Human-scale placeholder (170 cm standing). Pivot at feet, facing +X. Kneel = one knee down, right hand reaching forward."""
    m = ml.Mesh(); c = (.42, .40, .46, 1); rng = random.Random(1)
    S = lambda a, b, r0, r1: ml.segment(m, a, b, r0, r1, c, sides=8)
    if not kneel:
        S((0, -11, 0), (0, -10, 48), 7, 6); S((0, -10, 48), (0, -10, 90), 8.5, 7)       # left leg
        S((0, 11, 0), (0, 10, 48), 7, 6); S((0, 10, 48), (0, 10, 90), 8.5, 7)           # right leg
        S((0, 0, 88), (0, 0, 140), 15, 18)                                                # torso
        S((0, -21, 136), (3, -26, 108), 5, 4.5); S((3, -26, 108), (8, -27, 82), 4.5, 3.8)  # left arm
        S((0, 21, 136), (3, 26, 108), 5, 4.5); S((3, 26, 108), (8, 27, 82), 4.5, 3.8)      # right arm
        S((0, 0, 140), (0, 0, 150), 5, 5)
        ml.ico(m, (2, 0, 160), 11, c, scale=(1.05, .9, 1.1), sub_div=1)
    else:
        # left knee down (shin on ground), right foot planted forward
        S((-38, -11, 4), (0, -11, 5), 6, 6.5); S((0, -11, 5), (-6, -11, 48), 8, 8.5)     # left shin / thigh
        S((22, 11, 0), (22, 11, 46), 6, 6.5); S((22, 11, 46), (-6, 11, 50), 8, 8.5)     # right shin / thigh
        S((-6, 0, 47), (2, 0, 98), 15, 18)                                                # torso (slight lean fwd)
        S((2, -21, 94), (6, -25, 68), 5, 4.5); S((6, -25, 68), (14, -22, 46), 4.5, 3.8)   # left arm on knee
        S((2, 21, 94), (24, 20, 80), 5, 4.5); S((24, 20, 80), (50, 14, 62), 4.5, 3.8)     # right arm reaching
        ml.ico(m, (54, 13, 60), 4.5, c, sub_div=0)
        S((2, 0, 98), (4, 0, 108), 5, 5)
        ml.ico(m, (8, 0, 118), 11, c, scale=(1.05, .9, 1.1), sub_div=1)
    return m


def build_rain():
    m = ml.Mesh(); rng = random.Random(9)
    H = 1000.
    for _ in range(7000):
        r = math.sqrt(rng.random()) * 900.; a = rng.uniform(0, 2 * math.pi)
        x, y = r * math.cos(a), r * math.sin(a)
        x, y = math.floor(x) + .5, math.floor(y) + .5     # quad shares one integer cell -> one hash per streak
        L = rng.uniform(25, 55); w = rng.uniform(.18, .35)
        z0 = H + rng.uniform(0, 120)
        a_ = rng.uniform(.5, 1.)
        p = [(x - w, y, z0), (x + w, y, z0), (x + w, y, z0 + L), (x - w, y, z0 + L)]
        i0 = m.add_v(p[0], (1, 1, 1, a_ * .0)); i1 = m.add_v(p[1], (1, 1, 1, a_ * .0))
        i2 = m.add_v(p[2], (1, 1, 1, a_)); i3 = m.add_v(p[3], (1, 1, 1, a_))
        m.tri(i0, i1, i2); m.tri(i0, i2, i3)
    # invisible anchors so the mesh bounds cover the whole fall range (WPO moves verts outside the raw bounds)
    for x, y in ((-950, -950), (950, -950), (950, 950), (-950, 950)):
        for z in (-50., H + 200.):
            a0 = m.add_v((x, y, z), (1, 1, 1, 0)); a1 = m.add_v((x + .01, y, z), (1, 1, 1, 0)); a2 = m.add_v((x, y + .01, z), (1, 1, 1, 0))
            m.tri(a0, a1, a2)
    return m


# ------------------------------------------------------------------ actors
def spawn_mesh(mesh, label, loc, rot=(0, 0, 0), folder='Set', scale=(1, 1, 1), shadow=True):
    a = ACT.spawn_actor_from_class(u.StaticMeshActor, u.Vector(*loc), u.Rotator(roll=rot[2], pitch=rot[0], yaw=rot[1]))
    c = a.static_mesh_component
    c.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    c.set_static_mesh(mesh)
    c.set_collision_profile_name('NoCollision')
    c.set_editor_property('cast_shadow', shadow)
    a.set_actor_scale3d(u.Vector(*scale))
    finish(a, label, folder)
    return a


def finish(a, label, folder):
    a.set_actor_label(label); a.set_folder_path(folder)
    a.tags = list(a.tags) + [u.Name(TAG)]
    report['actors'].append({'label': label, 'class': a.get_class().get_name(), 'folder': folder, 'loc': [round(x, 1) for x in a.get_actor_location().to_tuple()]})


def look_rot(src, dst):
    r = u.MathLibrary.find_look_at_rotation(u.Vector(*src), u.Vector(*dst))
    return r


def spawn_cam(label, src, dst, focal, folder='Cameras', aperture=2.8):
    cam = ACT.spawn_actor_from_class(u.CineCameraActor, u.Vector(*src), look_rot(src, dst))
    cc = cam.get_cine_camera_component()
    cc.set_editor_property('current_focal_length', focal)
    fs = cc.get_editor_property('focus_settings')
    fs.set_editor_property('focus_method', u.CameraFocusMethod.MANUAL)
    fs.set_editor_property('manual_focus_distance', (u.Vector(*src) - u.Vector(*dst)).length())
    cc.set_editor_property('focus_settings', fs)
    cc.set_editor_property('current_aperture', aperture)
    finish(cam, label, folder)
    return cam


def main():
    probe = RUN.parent / 'probe01' / 'probe.json'
    cat_mesh = CAT_MESH; cat_rel = None
    if probe.is_file():
        pj = json.loads(probe.read_text(encoding='utf8'))
        cat_mesh = (pj.get('cat') or {}).get('mesh') or cat_mesh
        cat_rel = pj.get('cat')
    cat_mesh = cat_mesh.split('.')[0]
    report['cat_mesh'] = cat_mesh
    play_cat_class = u.load_class(None, '/Game/Characters/BlackCat/Blueprints/BP_Cat.BP_Cat_C')
    assert play_cat_class, 'play-cat class missing'
    play_cat_mesh = u.get_default_object(play_cat_class).get_editor_property('mesh')
    cat_scale = list(play_cat_mesh.get_editor_property('relative_scale3d').to_tuple())
    assert len(cat_scale) == 3 and all(math.isfinite(value) and value > 0 for value in cat_scale), cat_scale
    report['cat_mesh_scale'] = cat_scale
    report['cat_scale_source'] = play_cat_class.get_path_name()

    vlit = material_vertex_lit(); grass_m = material_grass(); rain_m = material_rain()
    meshes = {}
    meshes['ground'] = ml.save_static_mesh(build_ground(), f'{ROOT}/Meshes/SM_CineField_Ground', vlit, report)
    meshes['grass_near'] = ml.save_static_mesh(build_grass(0, 420, 520, 101, 14, 34), f'{ROOT}/Meshes/SM_CineField_GrassNear', grass_m, report)
    meshes['grass_mid'] = ml.save_static_mesh(build_grass(420, 1100, 150, 202, 18, 42), f'{ROOT}/Meshes/SM_CineField_GrassMid', grass_m, report)
    meshes['grass_far'] = ml.save_static_mesh(build_grass(1100, 1900, 45, 303, 22, 50), f'{ROOT}/Meshes/SM_CineField_GrassFar', grass_m, report)
    meshes['rock'] = ml.save_static_mesh(build_rock(), f'{ROOT}/Meshes/SM_CineField_Rock', vlit, report)
    for t in TREES:
        tr, cr = build_tree(t)
        meshes[t['name'] + '_trunk'] = ml.save_static_mesh(tr, f'{ROOT}/Meshes/SM_CineField_{t["name"]}_Trunk', vlit, report)
        meshes[t['name'] + '_crown'] = ml.save_static_mesh(cr, f'{ROOT}/Meshes/SM_CineField_{t["name"]}_Crown', vlit, report)
    meshes['mq_stand'] = ml.save_static_mesh(build_mannequin(False), f'{ROOT}/Meshes/SM_Cine_Mannequin_Stand', vlit, report)
    meshes['mq_kneel'] = ml.save_static_mesh(build_mannequin(True), f'{ROOT}/Meshes/SM_Cine_Mannequin_Kneel', vlit, report)
    meshes['rain'] = ml.save_static_mesh(build_rain(), f'{ROOT}/Meshes/SM_CineField_RainStreaks', rain_m, report)
    u.EditorAssetLibrary.save_directory(ROOT, only_if_is_dirty=True, recursive=True)

    # ---- map (new, ours only)
    if EAL.does_asset_exist(MAP):
        assert LE.load_level(MAP)
        for a in ACT.get_all_level_actors():
            if TAG in [str(t) for t in a.tags]:
                ACT.destroy_actor(a)
    else:
        assert LE.new_level(MAP), MAP
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    ws = world.get_world_settings()
    ws.set_editor_property('default_game_mode', u.GameModeBase)

    spawn_mesh(meshes['ground'], 'Field_Ground', (0, 0, 0))
    spawn_mesh(meshes['grass_near'], 'Field_Grass_Near', (0, 0, 0))
    spawn_mesh(meshes['grass_mid'], 'Field_Grass_Mid', (0, 0, 0))
    spawn_mesh(meshes['grass_far'], 'Field_Grass_Far', (0, 0, 0), shadow=False)
    spawn_mesh(meshes['rock'], 'Field_Rock_CatSpot', (ROCK['center'][0], ROCK['center'][1], -6))
    for t in TREES:
        z = ground_z(*t['pos'])
        spawn_mesh(meshes[t['name'] + '_trunk'], f'Field_{t["name"]}_Trunk', (t['pos'][0], t['pos'][1], z))
        spawn_mesh(meshes[t['name'] + '_crown'], f'Field_{t["name"]}_Crown', (t['pos'][0], t['pos'][1], z))
    ps = ACT.spawn_actor_from_class(u.PlayerStart, u.Vector(0, 4000, 300), u.Rotator(0, 0, 0)); finish(ps, 'PlayerStart_OutOfShot', 'Set')

    # ---- scale references (temporary)
    cat = ACT.spawn_actor_from_class(u.SkeletalMeshActor, u.Vector(0, 0, 0), u.Rotator(0, 0, 0))
    sk = cat.skeletal_mesh_component
    sk.set_skeletal_mesh_asset(u.load_asset(cat_mesh)) if hasattr(sk, 'set_skeletal_mesh_asset') else sk.set_editor_property('skeletal_mesh_asset', u.load_asset(cat_mesh))
    if cat_rel:
        # keep the BP mesh offset so the actor pivot sits on the ground like the play cat
        rel = cat_rel['mesh_rel_loc']; cap = cat_rel.get('capsule_half') or 0
        sk.set_editor_property('relative_location', u.Vector(rel[0], rel[1], rel[2] + cap))
    sk.set_editor_property('relative_rotation', u.Rotator(roll=0, pitch=0, yaw=(cat_rel or {}).get('mesh_rel_yaw', -90.)))
    sk.set_editor_property('relative_scale3d', u.Vector(*cat_scale))
    sk.set_editor_property('cast_shadow', True)
    idle = u.load_asset('/Game/Characters/BlackCat/Final/Animations/AN_BlackCat_Idle')
    if idle:
        sk.set_editor_property('animation_mode', u.AnimationMode.ANIMATION_SINGLE_NODE)
        sk.override_animation_data(idle, True, True, 0., 1.)
        report['cat_anim'] = idle.get_path_name()
    finish(cat, 'SCALE_Cat_PlayMesh', 'ScaleRefs')
    mq = spawn_mesh(meshes['mq_stand'], 'SCALE_Mannequin_170cm', (-210, 70, ground_z(-210, 70)), (0, -15, 0), folder='ScaleRefs')
    mk = spawn_mesh(meshes['mq_kneel'], 'SCALE_Mannequin_Kneel_C05', (-95, -18, ground_z(-95, -18)), (0, 8, 0), folder='ScaleRefs')

    # ---- lantern placeholder (orange point light at Maou hand height)
    lan_loc = (-185, 95, 72)
    lp = ACT.spawn_actor_from_class(u.PointLight, u.Vector(*lan_loc), u.Rotator(0, 0, 0))
    lc = lp.point_light_component
    lc.set_editor_property('mobility', u.ComponentMobility.MOVABLE)
    lc.set_editor_property('intensity_units', u.LightUnits.CANDELAS)
    lc.set_editor_property('intensity', 12.)
    lc.set_editor_property('light_color', u.Color(r=255, g=140, b=55, a=255))
    lc.set_editor_property('attenuation_radius', 900.)
    lc.set_editor_property('source_radius', 4.)
    finish(lp, 'Lantern_Light_Placeholder', 'Lighting/Night')
    lmesh = '/Game/Environment/Stage3/Overnight_20261126/Meshes/SM_S3_GuardLantern'
    if EAL.does_asset_exist(lmesh):
        la = spawn_mesh(u.load_asset(lmesh), 'Lantern_Prop_Placeholder', (lan_loc[0], lan_loc[1], lan_loc[2] - 12), folder='Lighting/Night', shadow=False)
        la.set_actor_scale3d(u.Vector(.5, .5, .5))
        report['lantern_mesh_bounds'] = [round(x, 1) for x in la.get_actor_bounds(False, False)[1].to_tuple()]

    fl.build(world, finish, meshes['rain'])

    # ---- shot placeholder cameras (documented shots in OpeningEnding.md 2-1 / 4 E3-A)
    # Preserve the original cat close-up composition at the actual play scale.
    spawn_cam('CAM_O_C03_CatEyeCU', (156, -52, 26), (0, 0, 26), 50)
    spawn_cam('CAM_O_C04_LanternSweep', (90, -60, 20), (-40, 15, 18), 35)
    spawn_cam('CAM_O_C05_SideMedium', (-25, -330, 70), (-45, 0, 40), 28)
    spawn_cam('CAM_O_C05b_CraneUp_End', (-30, -210, 180), (-70, 0, 95), 35)
    spawn_cam('CAM_EA_FieldDay_CatByRock', (150, -95, 48), (5, 8, 20), 28)
    spawn_cam('CAM_Set_Overview', (900, -700, 420), (-150, 0, 50), 24)

    fl.set_mode(world, 'night')
    assert LE.save_current_level()
    report['map'] = MAP
    report['ok'] = True


try:
    main()
    print('CINESET_FIELD_OK')
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_FIELD_FAIL', report['error'])
(RUN / 'field_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf8')
