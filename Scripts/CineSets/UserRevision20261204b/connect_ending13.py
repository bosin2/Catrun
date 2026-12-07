"""2026-12-04 user revision: point Stage3's three ending sequence actors at the revised Claude ending run.
Serial (run.ps1 -Mode cmd). Backs up Stage3.umap first; changes only level_sequence_asset of CINE_Ending_E1/A/B.
env CATRUN_PRIOR_STAGE3_RECEIPT  : receipt whose map_sha256_after equals the current Stage3 file
env CATRUN_ENDING_CREATIVE_RECEIPT: claude_ending.json of the new run (sequences e1/a/b)
"""
import os, sys, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'UserRevision20261204/World'))
from common import *

R = {'ok': False, 'map_saved': False, 'sequences': {}}
try:
    locked = serial_lock(); need(not dirty(), 'Preexisting dirty packages')
    prior = read(os.environ['CATRUN_PRIOR_STAGE3_RECEIPT']); creative = read(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT'])
    path = ROOT / 'Content/Maps/Stage3.umap'
    need(prior['ok'] and sha(path) == prior['map_sha256_after'] and creative['ok'], 'Input receipt mismatch')
    protected = snapshot(exclude=[path]); R['backup'] = backup(path)
    le = u.get_editor_subsystem(u.LevelEditorSubsystem); need(le.load_level('/Game/Maps/Stage3'), 'Load Stage3')
    labels = {a.get_actor_label(): a for a in actors()}; before = signature()
    for kind, label in [('e1', 'CINE_Ending_E1'), ('a', 'CINE_Ending_A'), ('b', 'CINE_Ending_B')]:
        a = labels[label]; old = a.get_sequence()
        need(old.get_path_name() == prior['sequences'][kind]['new'], 'Existing sequence changed: ' + kind)
        seq = u.load_asset(creative['sequences'][kind]['sequence'])
        need(seq and not seq.get_spawnables() and seq.get_playback_end() == old.get_playback_end(), 'Unexpected candidate timing/spawnables')
        a.modify(); a.set_editor_property('level_sequence_asset', seq)
        R['sequences'][kind] = {'old': old.get_path_name(), 'new': seq.get_path_name()}
    need(signature() == before, 'Unrelated scene transform/collision changed')
    locked(); need(preserved(protected), 'Concurrent writer')
    need(le.save_current_level(), 'Stage3 save failed')
    R.update(ok=True, map_saved=True, map_sha256_before=prior['map_sha256_after'], map_sha256_after=sha(path),
             protected_unchanged=preserved(protected))
    need(R['protected_unchanged'] and not dirty(), 'Save preservation failed')
except Exception:
    R.update(ok=False, error=traceback.format_exc())
write('layout_applied.json', R); need(R['ok'], R.get('error', 'Failed'))
