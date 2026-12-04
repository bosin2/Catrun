"""Shared graph for the watercolor wipe (OpeningEnding.md 2-3, 6-6: one UI material reused by the menu reveal and the
ending->epilogue transition). 2026-12-02, Claude.

ONE HLSL function (WIPE_HLSL) drives both:
  M_UI_WatercolorWipe          - Material Domain User Interface, translucent. The real reusable asset.
  M_WatercolorWipe_PreviewProbe - Surface/Unlit/Opaque twin used ONLY for render-target numeric checks and preview PNGs
                                  (UI-domain materials cannot be drawn with DrawMaterialToRenderTarget). Same HLSL string,
                                  same parameter names and composite nodes. Auxiliary only: actual MD_UI correctness
                                  is verified separately through SImage/FWidgetRenderer in the native Slate QA.

Contract (Cover = opacity multiplier of the covering image):
  Progress 0 -> Cover exactly 1 (image fully covers), Progress 1 -> Cover exactly 0 (fully revealed), independent of
  Softness/Seed/NoiseScale/Direction. Cover is non-increasing in Progress for every pixel. NaN/negative Progress -> 0
  (covered); >1 -> 1. Softness <= 0 or NaN -> clamped to 1e-4 / default .15 (no division by zero). Same Seed -> same
  pattern. Mask (noise/direction), edge colour/strength and Progress are independent parameters.
  The image keeps its own UV (TexCoord0) and its own alpha: Opacity = Image.a * Cover.
  Edge pigment ring: Edge = 4 R (1-R) is 0 at both ends, so endpoint colours are the untouched image.
No Tick, no actor: pixel cost only while a widget shows it (4 octaves, 16 sin/pixel; GPU cost not measured).
"""
import unreal as u

MEL = u.MaterialEditingLibrary

WIPE_HLSL = r"""
// Inputs: UV, P(progress), S(softness), Seed, Scale(noise scale), Ang(direction, radians), DirW(direction weight)
// NaN test by bit pattern: compilers may fold (x == x) to true under fast-math.
#define WIPE_NAN(x) ((asuint(x) & 0x7fffffffu) > 0x7f800000u)
float p = WIPE_NAN(P) ? 0.0 : saturate(P);
float s = WIPE_NAN(S) ? 0.15 : max(S, 1e-4);
float sd = WIPE_NAN(Seed) ? 0.0 : Seed;
float sc = WIPE_NAN(Scale) ? 4.0 : max(Scale, 0.01);
float an = WIPE_NAN(Ang) ? 0.0 : Ang;
float dw = WIPE_NAN(DirW) ? 0.0 : saturate(DirW);
float2 q = UV * sc + sd * float2(17.137, 31.791);
float n = 0.0; float amp = 0.5; float fr = 1.0;
for (int o = 0; o < 4; o++)
{
    float2 qi = floor(q * fr); float2 qf = frac(q * fr); qf = qf * qf * (3.0 - 2.0 * qf);
    float h00 = frac(sin(dot(qi,                  float2(127.1, 311.7))) * 43758.5453);
    float h10 = frac(sin(dot(qi + float2(1, 0),   float2(127.1, 311.7))) * 43758.5453);
    float h01 = frac(sin(dot(qi + float2(0, 1),   float2(127.1, 311.7))) * 43758.5453);
    float h11 = frac(sin(dot(qi + float2(1, 1),   float2(127.1, 311.7))) * 43758.5453);
    n += amp * lerp(lerp(h00, h10, qf.x), lerp(h01, h11, qf.x), qf.y);
    amp *= 0.5; fr *= 2.03;
}
// fbm clusters around .5 (measured 5-95% ~ .30-.73): stretch so the reveal spreads over the whole 0..1 Progress
n = saturate((n / 0.9375 - 0.28) / 0.47);
float g = saturate(dot(UV - 0.5, float2(cos(an), sin(an))) * 0.7071 + 0.5);
float field = saturate(lerp(n, g, dw));
float R = saturate((p * (1.0 + s) - field) / s);
if (p <= 0.0) R = 0.0;
if (p >= 1.0) R = 1.0;
return float3(R, 4.0 * R * (1.0 - R), field);
"""

PARAMS = {  # name: default
    'Progress': 0.0, 'Softness': .12, 'Seed': 0.0, 'NoiseScale': 4.0, 'DirectionRadians': 0.0, 'DirectionWeight': .35,
    'EdgeStrength': .35,
}
EDGE_COLOR = (.16, .12, .10, 1.)
DEFAULT_IMAGE = '/Engine/EngineResources/WhiteSquareTexture'


def _e(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def _scalar(m, name, x, y):
    return _e(m, u.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=PARAMS[name])


def build(m, probe):
    """Wire the graph into an empty material. probe=False -> UI domain output; probe=True -> Surface unlit twin whose
    Emissive is float3(Cover, Edge, Field) when PreviewMode=0, or the composite over a stand-in background when 1."""
    tc = _e(m, u.MaterialExpressionTextureCoordinate, -1400, 0)
    cu = _e(m, u.MaterialExpressionCustom, -900, 0)
    cu.set_editor_property('code', WIPE_HLSL)
    cu.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT3)
    cu.set_editor_property('description', 'WatercolorWipe')
    pin_names = ['UV', 'P', 'S', 'Seed', 'Scale', 'Ang', 'DirW']
    ins = []
    for n in pin_names:
        ci = u.CustomInput(); ci.set_editor_property('input_name', n); ins.append(ci)
    cu.set_editor_property('inputs', ins)
    MEL.connect_material_expressions(tc, '', cu, 'UV')
    for (pin, pname), y in zip((('P', 'Progress'), ('S', 'Softness'), ('Seed', 'Seed'), ('Scale', 'NoiseScale'),
                                ('Ang', 'DirectionRadians'), ('DirW', 'DirectionWeight')), range(150, 1100, 150)):
        MEL.connect_material_expressions(_scalar(m, pname, -1250, y), '', cu, pin)
    r = _e(m, u.MaterialExpressionComponentMask, -650, -100, r=True, g=False, b=False, a=False)
    ed = _e(m, u.MaterialExpressionComponentMask, -650, 0, r=False, g=True, b=False, a=False)
    MEL.connect_material_expressions(cu, '', r, ''); MEL.connect_material_expressions(cu, '', ed, '')
    cover = _e(m, u.MaterialExpressionOneMinus, -500, -100)
    MEL.connect_material_expressions(r, '', cover, '')
    img = _e(m, u.MaterialExpressionTextureSampleParameter2D, -900, -450, parameter_name='Image')
    img.set_editor_property('texture', u.load_asset(DEFAULT_IMAGE))
    img.set_editor_property('sampler_type', u.MaterialSamplerType.SAMPLERTYPE_COLOR)
    MEL.connect_material_expressions(tc, '', img, 'UVs')
    # edge pigment ring: lerp(image.rgb, EdgeColor, Edge * EdgeStrength)
    ecol = _e(m, u.MaterialExpressionVectorParameter, -900, -650, parameter_name='EdgeColor', default_value=u.LinearColor(*EDGE_COLOR))
    est = _scalar(m, 'EdgeStrength', -650, 150)
    ew = _e(m, u.MaterialExpressionMultiply, -500, 50)
    MEL.connect_material_expressions(ed, '', ew, 'A'); MEL.connect_material_expressions(est, '', ew, 'B')
    ewc = _e(m, u.MaterialExpressionSaturate, -400, 50)
    MEL.connect_material_expressions(ew, '', ewc, '')
    col = _e(m, u.MaterialExpressionLinearInterpolate, -300, -400)
    MEL.connect_material_expressions(img, 'RGB', col, 'A'); MEL.connect_material_expressions(ecol, '', col, 'B')
    MEL.connect_material_expressions(ewc, '', col, 'Alpha')
    op = _e(m, u.MaterialExpressionMultiply, -300, -150)
    MEL.connect_material_expressions(img, 'A', op, 'A'); MEL.connect_material_expressions(cover, '', op, 'B')
    if not probe:
        m.set_editor_property('material_domain', u.MaterialDomain.MD_UI)
        m.set_editor_property('blend_mode', u.BlendMode.BLEND_TRANSLUCENT)
        MEL.connect_material_property(col, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
        MEL.connect_material_property(op, '', u.MaterialProperty.MP_OPACITY)
        return
    m.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    # stand-in for the live 3D menu behind the picture: a dark blue vertical gradient
    bg = _e(m, u.MaterialExpressionCustom, -600, -800)
    bg.set_editor_property('code', 'return lerp(float3(0.015,0.02,0.04), float3(0.08,0.07,0.06), UV.y);')
    bg.set_editor_property('output_type', u.CustomMaterialOutputType.CMOT_FLOAT3)
    ci = u.CustomInput(); ci.set_editor_property('input_name', 'UV'); bg.set_editor_property('inputs', [ci])
    MEL.connect_material_expressions(tc, '', bg, 'UV')
    comp = _e(m, u.MaterialExpressionLinearInterpolate, -150, -600)
    MEL.connect_material_expressions(bg, '', comp, 'A'); MEL.connect_material_expressions(col, '', comp, 'B')
    MEL.connect_material_expressions(op, '', comp, 'Alpha')
    # numeric channels: (Cover, Edge, Field)
    fld = _e(m, u.MaterialExpressionComponentMask, -650, 100, r=False, g=False, b=True, a=False)
    MEL.connect_material_expressions(cu, '', fld, '')
    a2 = _e(m, u.MaterialExpressionAppendVector, -350, 250)
    MEL.connect_material_expressions(cover, '', a2, 'A'); MEL.connect_material_expressions(ed, '', a2, 'B')
    a3 = _e(m, u.MaterialExpressionAppendVector, -250, 300)
    MEL.connect_material_expressions(a2, '', a3, 'A'); MEL.connect_material_expressions(fld, '', a3, 'B')
    mode = _e(m, u.MaterialExpressionScalarParameter, -250, 450, parameter_name='PreviewMode', default_value=0.)
    sel = _e(m, u.MaterialExpressionLinearInterpolate, 0, 0)
    MEL.connect_material_expressions(a3, '', sel, 'A'); MEL.connect_material_expressions(comp, '', sel, 'B')
    MEL.connect_material_expressions(mode, '', sel, 'Alpha')
    MEL.connect_material_property(sel, '', u.MaterialProperty.MP_EMISSIVE_COLOR)
