"""Runs inside Unreal (run_in_editor.py). 2026-12-07:
1. Stage2->3 wooden lift: real recordings (make_elevator_audio_20261207.py) replace the provisional synthesized
   foley ON the assets the maps already reference (SW_chain_ring_pull / SW_lift_departure / SW_dock_latch), so
   Stage2/Stage3 maps stay untouched. New ride loop /Game/Audio/SFX/E2/SFX_Lift_Ride_Loop (used by C++ class default).
2. The user's cat steps (Downloads/SW_SFX_CatStep_0N_1.wav) -> /Game/Audio/SFX/E2/SFX_Cat_Step_01..06, mixed like
   the old SFX_Cat_Footstep_01 (class, submix, attenuation, sends, volume)."""
import json, os
import unreal

lib = unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
SAVED = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir())
LIFT = os.path.join(SAVED, "CatAudioDirector", "Elevator_20261207")
STEPS = os.path.join(os.path.expanduser("~"), "Downloads")
CAD = "/Game/Audio/CatAudioDirector/CAD_20261125_053416_46364406"
E2 = "/Game/Audio/SFX/E2"
log = []


def reimport(path, folder, name):
    t = unreal.AssetImportTask()
    for k, v in dict(filename=path, destination_path=folder, destination_name=name, replace_existing=True,
                     replace_existing_settings=False, automated=True, save=False).items():
        try: t.set_editor_property(k, v)
        except Exception: pass
    tools.import_asset_tasks([t])
    return lib.load_asset(f"{folder}/{name}")


world_class = lib.load_asset("/Game/Audio/Mix/SC_Catrun_World")
sfx_submix = lib.load_asset("/Game/Audio/Mix/SM_Catrun_SFX")
for src, folder, name, loop in [("SFX_Lift_RingPull", CAD, "SW_chain_ring_pull", False),
                                ("SFX_Lift_Start", CAD, "SW_lift_departure", False),
                                ("SFX_Lift_Dock", CAD, "SW_dock_latch", False),
                                ("SFX_Lift_Ride_Loop", E2, "SFX_Lift_Ride_Loop", True)]:
    w = reimport(os.path.join(LIFT, src + ".wav"), folder, name)
    if not w: log.append(f"FAIL {name}"); continue
    w.set_editor_property("looping", loop)
    if loop: w.set_editor_property("sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM)
    if world_class: w.set_editor_property("sound_class_object", world_class)
    if sfx_submix: w.set_editor_property("sound_submix_object", sfx_submix)
    w.set_editor_property("sound_submix_sends", [])  # dry
    lib.save_loaded_asset(w, only_if_is_dirty=False)
    log.append(f"{name}: {w.get_editor_property('duration'):.2f}s loop {loop}")

ref = lib.load_asset(f"{E2}/SFX_Cat_Footstep_01")
for i in range(1, 7):
    src = os.path.join(STEPS, f"SW_SFX_CatStep_0{i}_1.wav")
    w = reimport(src, E2, f"SFX_Cat_Step_0{i}") if os.path.exists(src) else None
    if not w: log.append(f"FAIL step {i}"); continue
    for k in ["volume", "sound_class_object", "sound_submix_object", "attenuation_settings", "sound_submix_sends",
              "sound_asset_compression_type"]:
        if ref:
            try: w.set_editor_property(k, ref.get_editor_property(k))
            except Exception as e: log.append(f"step {i}: {k} {e}")
    w.set_editor_property("looping", False)
    lib.save_loaded_asset(w, only_if_is_dirty=False)
    log.append(f"SFX_Cat_Step_0{i}: {w.get_editor_property('duration'):.3f}s vol {w.get_editor_property('volume'):.2f}")
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
