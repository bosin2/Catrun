"""Import the fire ambience (2026-12-07) — runs inside Unreal (run_in_editor.py, or headless -run=pythonscript).

Source WAVs: Saved/CatAudioDirector/FireAmbience_20261207/Final (made by fire_ambience_20261207.py).
Creates/updates only: /Game/Audio/Ambience/Fire/AMB_Fire_* and /Game/Audio/Mix/SC_Catrun_Ambience
(volume 0.6, child of SC_Catrun_Master, which gets the new child added).
The C++ UCatrunFireAmbienceSubsystem plays them; distance/low-pass/occlusion come from code (from the cat),
so the waves carry no attenuation asset. Every fire sound sends to the stone-room reverb (SM_Catrun_Room).
"""
import json
import os
import unreal

SRC = os.path.join(unreal.Paths.project_saved_dir(), "CatAudioDirector", "FireAmbience_20261207", "Final")
DEST = "/Game/Audio/Ambience/Fire"
MIX = "/Game/Audio/Mix"
# name: (asset volume, reverb send)
WAVES = {
    "AMB_Fire_Fireplace_Loop": (1.0, 0.18),
    "AMB_Fire_Torch_Loop": (1.0, 0.15),
    "AMB_Fire_Pop_01": (1.0, 0.22),
    "AMB_Fire_Pop_02": (1.0, 0.22),
    "AMB_Fire_Pop_03": (1.0, 0.22),
}
tools = unreal.AssetToolsHelpers.get_asset_tools()
lib = unreal.EditorAssetLibrary
log = []


def say(*a):
    msg = " ".join(str(x) for x in a)
    log.append(msg)
    unreal.log("[Fire] " + msg)


amb_path = f"{MIX}/SC_Catrun_Ambience"
amb = lib.load_asset(amb_path) if lib.does_asset_exist(amb_path) else tools.create_asset(
    "SC_Catrun_Ambience", MIX, unreal.SoundClass, unreal.SoundClassFactory())
props = amb.get_editor_property("properties")
props.set_editor_property("volume", 0.6)
amb.set_editor_property("properties", props)
master = lib.load_asset(f"{MIX}/SC_Catrun_Master")
children = list(master.get_editor_property("child_classes"))
if amb not in children:
    master.set_editor_property("child_classes", children + [amb])  # PostEditChange sets the parent
parent = amb.get_editor_property("parent_class")
say("SC_Catrun_Ambience volume 0.6 parent", parent.get_name() if parent else None)

sm_sfx = lib.load_asset(f"{MIX}/SM_Catrun_SFX")
sm_room = lib.load_asset(f"{MIX}/SM_Catrun_Room")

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

for name, (vol, send) in WAVES.items():
    w = lib.load_asset(f"{DEST}/{name}")
    if not w:
        say("IMPORT FAILED", name)
        continue
    loop = name.endswith("_Loop")
    w.set_editor_property("volume", vol)
    w.set_editor_property("looping", loop)
    if loop:  # uncompressed so the seam does not click (same rule as the E2 loops)
        w.set_editor_property("sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM)
    w.set_editor_property("sound_class_object", amb)
    w.set_editor_property("sound_submix_object", sm_sfx)
    s = unreal.SoundSubmixSendInfo()
    s.set_editor_property("sound_submix", sm_room)
    s.set_editor_property("send_level", send)
    w.set_editor_property("sound_submix_sends", [s])
    w.set_editor_property("attenuation_settings", None)
    say(f"{name}: loop={loop} send={send} dur={w.get_editor_property('duration'):.2f}")

lib.save_directory(DEST, only_if_is_dirty=False, recursive=True)
for a in (amb, master):
    lib.save_loaded_asset(a, only_if_is_dirty=False)
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
