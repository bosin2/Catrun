"""Import the stage BGM (2026-12-07) — runs inside Unreal (run_in_editor.py).

Source WAVs: Saved/CatAudioDirector/BGM_20261207/Source (copied unchanged from the user's CatRun_BGM folder;
all six are already -17.2 LUFS and loop-clean, so no processing).
Creates/updates only: /Game/Audio/Music/SW_BGM_* and /Game/Audio/Mix/SC_Catrun_Music
(volume 0.7, child of SC_Catrun_Master, which gets the new child added).
The C++ UCatrunMusicSubsystem (Project Settings > Game > Catrun Music) picks the track per map and loops it.
Music is 2D: no attenuation, no reverb send, no SFX submix (goes straight to the main submix,
so the master volume slider still applies).
"""
import json
import os
import unreal

SRC = os.path.join(unreal.Paths.project_saved_dir(), "CatAudioDirector", "BGM_20261207", "Source")
DEST = "/Game/Audio/Music"
MIX = "/Game/Audio/Mix"
WAVES = [
    "SW_BGM_MainMenu_Loop",
    "SW_BGM_Tutorial_Loop",
    "SW_BGM_Stage1_Loop",
    "SW_BGM_Stage2_Loop",
    "SW_BGM_Stage3_Loop",
    "SW_BGM_Chase_Loop",
    "SW_BGM_EndingHall_Loop",  # final hall, Stage3 (2026-12-07)
]
MUSIC_CLASS_VOLUME = 0.7
tools = unreal.AssetToolsHelpers.get_asset_tools()
lib = unreal.EditorAssetLibrary
log = []


def say(*a):
    msg = " ".join(str(x) for x in a)
    log.append(msg)
    unreal.log("[BGM] " + msg)


mus_path = f"{MIX}/SC_Catrun_Music"
mus = lib.load_asset(mus_path) if lib.does_asset_exist(mus_path) else tools.create_asset(
    "SC_Catrun_Music", MIX, unreal.SoundClass, unreal.SoundClassFactory())
props = mus.get_editor_property("properties")
props.set_editor_property("volume", MUSIC_CLASS_VOLUME)
mus.set_editor_property("properties", props)
master = lib.load_asset(f"{MIX}/SC_Catrun_Master")
children = list(master.get_editor_property("child_classes"))
if mus not in children:
    master.set_editor_property("child_classes", children + [mus])  # PostEditChange sets the parent
parent = mus.get_editor_property("parent_class")
say(f"SC_Catrun_Music volume {MUSIC_CLASS_VOLUME} parent", parent.get_name() if parent else None)

tasks = []
for name in WAVES:
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", os.path.join(SRC, name + ".wav"))
    t.set_editor_property("destination_path", DEST)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", False)
    tasks.append(t)
tools.import_asset_tasks(tasks)

for name in WAVES:
    w = lib.load_asset(f"{DEST}/{name}")
    if not w:
        say("IMPORT FAILED", name)
        continue
    w.set_editor_property("volume", 1.0)
    w.set_editor_property("looping", True)
    # Uncompressed so the loop seam does not click (same rule as the E2 and fire loops).
    w.set_editor_property("sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM)
    w.set_editor_property("sound_class_object", mus)
    w.set_editor_property("attenuation_settings", None)
    w.set_editor_property("sound_submix_sends", [])
    say(f"{name}: dur={w.get_editor_property('duration'):.2f}s loop=True")

lib.save_directory(DEST, only_if_is_dirty=False, recursive=True)
for a in (mus, master):
    lib.save_loaded_asset(a, only_if_is_dirty=False)
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
