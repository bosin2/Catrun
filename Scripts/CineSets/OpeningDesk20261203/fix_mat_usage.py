"""Enable SkeletalMesh usage on the three Desk Maou masters (own assets only)."""
import os, json
from pathlib import Path
import unreal as u
RUN = Path(os.environ["CINESET_RUN"]); R = {}
for n in ("M_DeskMaou_Tex", "M_DeskMaou_Color", "M_DeskMaou_Veil"):
    m = u.load_asset("/Game/Characters/Maou/DeskMaterials_20261203/" + n)
    m.set_editor_property("used_with_skeletal_mesh", True)
    u.MaterialEditingLibrary.recompile_material(m)
    R[n] = u.EditorAssetLibrary.save_loaded_asset(m, False)
(RUN / "fix.json").write_text(json.dumps(R)); print("CINESET_DESK_FIX", all(R.values()))
