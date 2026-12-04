"""Translate the reachable custom-toon numeric graph, with explicit EEVEE signals.

This intentionally does not implement EEVEE lighting, color conversion or texture
sampling. Caller supplies the exact scalar outputs at those boundaries. The ramp
and RGBToBW inputs remain separate until source implicit conversion is verified.
No MToon graph is sent through this translator.
"""
from dataclasses import dataclass


@dataclass
class Expr:
    code: str
    width: int


class CustomNumeric:
    SIGNALS = ('DiffuseRampFactor', 'DiffuseLuminance', 'GlossyLuminance', 'SourceFacing', 'SilkScalar')

    def __init__(self, material):
        assert material['name'].startswith('M_Maou_')
        self.material = material
        self.nodes = {n['name']: n for n in material['exact_node_graph']}
        self.cache = {}
        self.active = set()
        self.signals = set()
        self.statements = []

    def constant(self, value, width):
        if isinstance(value, list):
            if width == 1:
                raise ValueError('Unverified constant color-to-float conversion')
            assert len(value) in (3, 4)
            return Expr('float3(' + ','.join(format(float(x), '.17g') for x in value[:3]) + ')', 3)
        return Expr(format(float(value), '.17g'), 1)

    def signal(self, name):
        assert name in self.SIGNALS
        self.signals.add(name)
        return Expr(name, 1)

    def input(self, node, socket, width=1):
        source = node['inputs'][socket]['source']
        if isinstance(source, dict):
            return self.constant(source['constant'], width)
        assert len(source) == 1
        return self.output(source[0]['node'], source[0]['output'], width)

    def radiance_kind(self, node):
        assert node['type'] == 'SHADERTORGB'
        source = node['inputs']['Shader']['source']
        assert len(source) == 1
        bsdf = self.nodes[source[0]['node']]
        assert bsdf['type'] in ('BSDF_DIFFUSE', 'BSDF_GLOSSY')
        return bsdf['type']

    def output(self, name, socket, width):
        key = (name, socket, width)
        if key in self.cache:
            return self.cache[key]
        if key in self.active:
            raise ValueError('Cyclic numeric material graph')
        self.active.add(key)
        node = self.nodes[name]
        assert not node['mute']
        kind = node['type']
        if kind == 'SHADERTORGB':
            assert width == 1 and self.radiance_kind(node) == 'BSDF_DIFFUSE'
            result = self.signal('DiffuseRampFactor')
        elif kind == 'RGBTOBW':
            source = node['inputs']['Color']['source']
            assert len(source) == 1
            shader = self.nodes[source[0]['node']]
            result = self.signal('DiffuseLuminance' if self.radiance_kind(shader) == 'BSDF_DIFFUSE' else 'GlossyLuminance')
        elif kind == 'LAYER_WEIGHT':
            assert socket == 'Facing' and node['inputs']['Blend']['source']['constant'] == .5
            result = self.signal('SourceFacing')
        elif kind == 'TEX_IMAGE':
            assert width == 1 and node['image'] == 'T_Maou_Silk_M' and socket == 'Color'
            result = self.signal('SilkScalar')
        elif kind == 'MATH':
            op = node['operation']
            a, b = self.input(node, 'Value'), self.input(node, 'Value_001')
            assert a.width == b.width == 1
            if op == 'SUBTRACT': code = f'({a.code}-{b.code})'
            elif op == 'MULTIPLY': code = f'({a.code}*{b.code})'
            elif op == 'MULTIPLY_ADD': code = f'({a.code}*{b.code}+{self.input(node, "Value_002").code})'
            else: raise ValueError('Unsupported math: ' + op)
            result = Expr('saturate(' + code + ')' if node['use_clamp'] else code, 1)
        elif kind == 'VALTORGB':
            ramp = node['color_ramp']
            assert ramp['interpolation'] == 'LINEAR' and ramp['color_mode'] == 'RGB' and len(ramp['elements']) == 2
            lo, hi = ramp['elements']
            assert hi['position'] > lo['position']
            factor = self.input(node, 'Fac')
            a, b = self.constant(lo['color'], 3), self.constant(hi['color'], 3)
            fraction = f'saturate(({factor.code}-{lo["position"]:.17g})/{hi["position"]-lo["position"]:.17g})'
            result = Expr(f'lerp({a.code},{b.code},{fraction})', 3)
        elif kind == 'MIX_RGB':
            assert node['blend_type'] == 'ADD'
            factor = self.input(node, 'Fac')
            a, b = self.input(node, 'Color1', 3), self.input(node, 'Color2', 3)
            code = f'({a.code}+{factor.code}*{b.code})'
            result = Expr('saturate(' + code + ')' if node['use_clamp'] else code, 3)
        elif kind == 'EMISSION':
            color, strength = self.input(node, 'Color', 3), self.input(node, 'Strength')
            result = Expr(f'({color.code}*{strength.code})', 3)
        else:
            raise ValueError('Untranslated numeric node: ' + kind)
        assert result.width == width, (name, socket, width, result.width)
        if kind not in ('SHADERTORGB', 'RGBTOBW', 'LAYER_WEIGHT', 'TEX_IMAGE'):
            var = 'n' + str(len(self.statements))
            self.statements.append(f'float{3 if width == 3 else ""} {var} = {result.code};')
            result = Expr(var, width)
        self.cache[key] = result
        self.active.remove(key)
        return result

    def compile(self):
        outputs = [n for n in self.nodes.values() if n['type'] == 'OUTPUT_MATERIAL' and n.get('is_active_output')]
        assert len(outputs) == 1
        surface = outputs[0]['inputs']['Surface']['source']
        assert len(surface) == 1
        root = self.nodes[surface[0]['node']]
        alpha = 1.0
        if root['type'] == 'MIX_SHADER':
            # Exact transparent/emission mix only; preserve source opacity separately.
            alpha = root['inputs']['Fac']['source']['constant']
            links = [v['source'][0] for k,v in root['inputs'].items() if k != 'Fac']
            assert len(links) == 2 and self.nodes[links[0]['node']]['type'] == 'BSDF_TRANSPARENT'
            root = self.nodes[links[1]['node']]
        assert root['type'] == 'EMISSION'
        color = self.output(root['name'], 'Emission', 3)
        return {'source_material': self.material['name'], 'code': '\n'.join(self.statements + ['return ' + color.code + ';']),
                'signals': sorted(self.signals), 'source_alpha': alpha,
                'renderer_equivalence': False,
                'input_contract': 'Caller supplies source-converted radiance/facing/texture signals; this is numeric graph only.'}
