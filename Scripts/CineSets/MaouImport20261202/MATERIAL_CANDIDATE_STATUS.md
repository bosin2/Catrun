# Maou material candidate evidence, 2026-12-03 01:38 KST

No material has been assigned to the existing Maou mesh. Source appearance is not approved.

## Completed

- `author_material_data.py`, run `maou_material_data03`: native exit0,21 original textures (19 packed extracts and2 snapshot-pinned external Silk textures), exact linear source outline emission in an unassigned material. Destination `/Game/Characters/Maou/MaterialCandidate_20261203_ea00f8db7871`. Input and protected hashes unchanged. Texture settings read back after save: uncompressed RGBA8 `TC_EDITOR_ICON`, source sRGB flag, alpha retained, no green flip, identity adjustments. Pixel readback remains unverified.
- `custom_numeric.py` + `author_numeric_swatches.py`, run `maou_numeric_author03`: native exit0, three unassigned opaque numeric swatches for Cloth, Gold, VeilFront. Destination `/Game/Characters/Maou/NumericCandidate_20261203_01762abd4396`. The exact reachable custom source graph is lowered to HLSL, with explicit inputs at renderer/color-conversion boundaries.
- `verify_numeric_swatches.py`, run `maou_numeric_gpu01`: native exit0,27/27 actual D3D12 render-target readbacks (64pixels each) agree with a separate closed-form source reference. Maximum RGB error `1.12485148306973e-7`, tolerance `2e-6`; all preexisting Maou package hashes unchanged.

Reports are `Saved/CineSets20261202/<run>/`. SHA256:

| Report | SHA256 |
|---|---|
| data03/material_data.json | 30588847C5E34CA1C0F924912822D0B37C51F9D621543DF9AD2CAAABB696B180 |
| numeric_author03/numeric_swatches.json | 2732C0A8FC95579F30FFB01AD3D3E0ADC0AF7EDFA0D4ACB9F5A5DB52D51F951A |
| numeric_gpu01/numeric_readback.json | 0CAD418161C286C1892AD7C5BB0EA065A11A8C50303EE1C6F791803B69B67C20 |

## Boundaries still open

The GPU comparison proves numeric graph arithmetic. It does not prove EEVEE radiance, implicit color-to-scalar conversion, world lighting, normals, MToon Face materials, veil alpha coverage/occlusion, tonemapping, or matched-camera appearance. VeilFront source alpha0.949999988 is recorded; the numeric swatch deliberately does not convert alpha. The source outline modifier is disabled for FBX, so no outline geometry is invented. Full candidate conversion and Claude matched-camera comparison remain required.

Failed runs remain evidence: data01 rejected the original two external Silk paths before writes; data02 found `CompressionNone` is not Python-exposed. Numeric author01 found Material `desc` unexposed; author02 found CustomInput does not accept keyword construction. Fixed by the engine-declared uncompressed enum, removing optional description, and default struct construction followed by `set_editor_property`. No protected asset was changed by these failures.

The runtime log also contains existing engine Toolset init errors for AgentSkill/PythonTestRunner. The explicit script completed, all27samples passed, and the process exited0; this is not a zero-error-log claim.
