"""Reimport the per-note fix pass (fix_e2_notes_20261207.py -> E2_Fix/) over the existing assets — runs inside Unreal.

- E2_Fix/*.wav: keep each asset's current volume/class/submix/attenuation/looping/compression, reverb send stays 0 (dry).
  Volumes are NOT multiplied again: the 4 "too quiet" assets already got x1.4 in the first clean import.
- User kept the originals (2026-12-07 "전 유지") for S_CatBell_Test, SFX_Portal_Depart, SFX_Portal_Close:
  reimport the extracted originals from E2_Final and put back their original reverb send (import_sfx_r1.reverb_send).
- SFX_Mark_Apply / SFX_Mark_Remove are untouched (waiting for the user's pick).
Backups of the pre-clean assets: Saved/CatAudioDirector/SFX_Request_20261129/AssetBackup_20261207/."""
import glob, json, os
import unreal

BASE = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()),
                    "CatAudioDirector", "SFX_Request_20261129")
ORIGINALS = {"S_CatBell_Test": ("CatBell_Test", 0.0), "SFX_Portal_Depart": ("SFX_Portal_Depart", 0.25),
             "SFX_Portal_Close": ("SFX_Portal_Close", 0.25)}
KEEP = ["volume", "pitch", "looping", "sound_class_object", "sound_submix_object", "attenuation_settings",
        "sound_asset_compression_type", "concurrency_set", "virtualization_mode"]
lib = unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
room = lib.load_asset("/Game/Audio/Mix/SM_Catrun_Room")

jobs = [(os.path.splitext(os.path.basename(p))[0], p, 0.0) for p in sorted(glob.glob(os.path.join(BASE, "E2_Fix", "*.wav")))]
jobs += [(a, os.path.join(BASE, "E2_Final", f + ".wav"), send) for a, (f, send) in ORIGINALS.items()]
log = []
for name, path, send in jobs:
    folder = "/Game/Audio/Player/BlackCat" if name == "S_CatBell_Test" else "/Game/Audio/SFX/E2"
    asset = lib.load_asset(f"{folder}/{name}")
    if not asset or not os.path.exists(path):
        log.append(f"SKIP {name} (asset or wav missing)"); continue
    saved = {}
    for k in KEEP:
        try: saved[k] = asset.get_editor_property(k)
        except Exception: pass
    t = unreal.AssetImportTask()
    for k, v in dict(filename=path, destination_path=folder, destination_name=name, replace_existing=True,
                     replace_existing_settings=False, automated=True, save=False).items():
        try: t.set_editor_property(k, v)
        except Exception: pass
    tools.import_asset_tasks([t])
    w = lib.load_asset(f"{folder}/{name}")
    for k, v in saved.items():
        try: w.set_editor_property(k, v)
        except Exception as e: log.append(f"{name}: keep {k} failed {e}")
    sends = []
    if send > 0 and room:
        s = unreal.SoundSubmixSendInfo(); s.set_editor_property("sound_submix", room); s.set_editor_property("send_level", send)
        sends.append(s)
    w.set_editor_property("sound_submix_sends", sends)
    lib.save_loaded_asset(w, only_if_is_dirty=False)
    log.append(f"{name}: {os.path.basename(os.path.dirname(path))} dur {w.get_editor_property('duration'):.2f}s "
               f"vol {w.get_editor_property('volume'):.2f} send {send}")
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
