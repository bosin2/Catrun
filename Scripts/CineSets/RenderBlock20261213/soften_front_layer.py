"""2026-12-13: the front-fade copies keep only the front-most custom-depth layer with a hard depth test. Where faded wall /
ceiling pieces sit almost on top of each other the test flips per pixel with the TSR jitter, which shows as checker
stipple that trails while moving. Replace the hard step by a soft ramp past the same tolerance (same result for clearly
separated layers). Edits only /Game/Systems/Camera/Occlusion/FrontFade (backup: Saved/RenderBlock20261213/Before/FrontFade).
"""
import json, os
from pathlib import Path
import unreal as u

MEL = u.MaterialEditingLibrary
EAL = u.EditorAssetLibrary
RUN = Path(os.environ['CINESET_RUN'])
CODE = ('// Front-most layer only, soft edge so near-coplanar layers do not flicker with the TSR jitter.\n'
        'float O = saturate(Opacity);\n'
        'float Tol = max(1.0, MeshDepth * 0.002);\n'
        'float Soft = max(3.0, MeshDepth * 0.006);\n'
        'return O * saturate(1.0 - (MeshDepth - CustomDepth.r - Tol) / Soft);')
R = {'done': [], 'missing': []}
for p in sorted(EAL.list_assets('/Game/Systems/Camera/Occlusion/FrontFade', recursive=False)):
    m = u.load_asset(p)
    if not isinstance(m, u.Material):
        continue
    node = next((e for e in MEL.get_material_expressions(m) if isinstance(e, u.MaterialExpressionCustom)
                 and e.get_editor_property('description') == 'FrontLayerFade'), None)
    if not node:
        R['missing'].append(p); continue
    node.set_editor_property('code', CODE)
    MEL.recompile_material(m)
    assert EAL.save_loaded_asset(m, False)
    R['done'].append(p)
(RUN / 'soften.json').write_text(json.dumps(R, indent=1), encoding='utf-8')
print('SOFTEN', len(R['done']), len(R['missing']))
