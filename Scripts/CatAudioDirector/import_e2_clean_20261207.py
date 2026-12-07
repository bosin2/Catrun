"""Reimport the E2 clean pass (E2_Clean/, clean_e2_20261207.py) over the existing assets — runs inside Unreal.
Keeps each asset's volume, class, submix, attenuation, looping and compression; sets reverb sends to none (dry,
user 2026-12-07) and raises the four sounds the user called too quiet. Backups: SFX_Request_20261129/AssetBackup_20261207."""
import glob, json, os
import unreal

SRC = os.path.join(unreal.Paths.project_saved_dir(), "CatAudioDirector", "SFX_Request_20261129", "E2_Clean")
LOUDER = {"SFX_Armor_Lift": 1.4, "SFX_Statue_Lock": 1.4, "SFX_FinalGate_Move_Loop": 1.4, "SFX_FinalGate_Stop": 1.4}
KEEP = ["volume", "pitch", "looping", "sound_class_object", "sound_submix_object", "attenuation_settings",
        "sound_asset_compression_type", "concurrency_set", "virtualization_mode"]
lib = unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
log = []
for path in sorted(glob.glob(os.path.join(SRC, "*.wav"))):
    name = os.path.splitext(os.path.basename(path))[0]
    folder = "/Game/Audio/Player/BlackCat" if name == "S_CatBell_Test" else "/Game/Audio/SFX/E2"
    asset = lib.load_asset(f"{folder}/{name}")
    if not asset:
        log.append(f"MISSING {name}"); continue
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
    if name in LOUDER:
        w.set_editor_property("volume", saved.get("volume", 1.0) * LOUDER[name])
    w.set_editor_property("sound_submix_sends", [])
    lib.save_loaded_asset(w, only_if_is_dirty=False)
    log.append(f"{name}: dur {w.get_editor_property('duration'):.2f}s vol {w.get_editor_property('volume'):.2f} loop {w.get_editor_property('looping')} sends 0")
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
