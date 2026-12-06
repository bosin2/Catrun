"""Import the ElevenLabs cat footstep set (SFX_Cat_Footstep_XX.wav) into /Game/Audio/SFX/Cat as new SoundWaves.

Add-only: refuses to touch an existing asset, saves only the new SoundWaves, edits no map/BP/DataAsset.
Uses the running editor through unreal_bridge (Unreal MCP + temporary loopback Python remote execution).

    python Scripts/CatAudioDirector/import_cat_footstep.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unreal_bridge as ub  # noqa: E402

PROJECT = ub.PROJECT
SRC = PROJECT / "Saved/CatAudioDirector/SFX_Request_20261129/E_ElevenLabs/Final_Footstep"
DEST = "/Game/Audio/SFX/Cat"

SOURCE = r'''
import json, pathlib, traceback, unreal
rows = json.loads(PAYLOAD)
replace = REPLACE
report = {"assets": []}
try:
    if unreal.EditorLevelLibrary.get_pie_worlds(False):
        raise RuntimeError("PIE active: stop before importing")
    sub = unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)
    for r in rows:
        if sub.does_asset_exist(r["asset"]) and not replace:
            raise RuntimeError("Existing asset refused (use --replace): " + r["asset"])
    for r in rows:
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", r["file"])
        t.set_editor_property("destination_path", r["asset"].rsplit("/", 1)[0])
        t.set_editor_property("destination_name", r["asset"].rsplit("/", 1)[1])
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", replace)
        t.set_editor_property("save", False)
        t.set_editor_property("factory", unreal.SoundFactory())
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
        s = unreal.load_asset(r["asset"])
        if not isinstance(s, unreal.SoundWave):
            raise RuntimeError("Not a SoundWave: " + r["asset"])
        s.set_editor_property("looping", False)
        if not sub.save_loaded_asset(s, only_if_is_dirty=False):
            raise RuntimeError("Save failed: " + r["asset"])
        report["assets"].append({"path": s.get_path_name(), "duration": float(s.get_editor_property("duration")),
                                 "channels": int(s.get_editor_property("num_channels")),
                                 "sample_rate": int(s.get_editor_property("sample_rate"))})
    report["status"] = "passed"
except Exception as e:
    report["error"] = str(e)
    report["traceback"] = traceback.format_exc()
print("CAT_AUDIO_REPORT:" + json.dumps(report))
'''


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Import the cat footstep WAV set")
    ap.add_argument("--src", default=str(SRC), help="folder holding SFX_Cat_Footstep_XX.wav")
    ap.add_argument("--replace", action="store_true",
                    help="reimport over existing SFX_Cat_Footstep_XX assets (only these footstep assets, which this script created)")
    args = ap.parse_args()
    files = sorted(Path(args.src).glob("SFX_Cat_Footstep_*.wav"))
    if not files:
        raise SystemExit(f"No footstep WAVs in {args.src}")
    rows = [{"file": str(f.resolve()), "asset": f"{DEST}/{f.stem}"} for f in files]
    source = SOURCE.replace("PAYLOAD", repr(json.dumps(rows)), 1).replace("REPLACE", repr(args.replace))
    client = ub.UnrealMCP()
    state = ub.inspect_editor(client)
    report = ub.run_remote(client, str(ub.DEFAULT_ENGINE), str(PROJECT), source, state)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("status") == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
