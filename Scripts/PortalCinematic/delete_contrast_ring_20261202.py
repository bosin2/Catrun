"""Delete the unused M_PortalPawRingContrast (made 2026-12-02 for the Stage1 paw ripple, abandoned) only if nothing references it."""
import json
from pathlib import Path
import unreal as u

PATH = '/Game/Cinematics/Stage1/Portal/RefinePortal20261126/M_PortalPawRingContrast'
rep = {'path': PATH}
AS = u.EditorAssetLibrary
if not AS.does_asset_exist(PATH):
    rep['result'] = 'absent'
else:
    refs = [str(r) for r in AS.find_package_referencers_for_asset(PATH, True)]
    rep['referencers'] = refs
    rep['result'] = 'deleted' if not refs and AS.delete_asset(PATH) else 'kept'
    rep['exists_after'] = AS.does_asset_exist(PATH)
Path(u.Paths.project_dir(), 'Saved/PortalCinematic/delete_contrast_ring_20261202.json').write_text(json.dumps(rep, indent=1), encoding='utf-8')
print('PORTALCINE_PROBE_DONE', json.dumps(rep))
