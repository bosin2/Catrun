"""Import the 1차 SFX set (Saved/.../Final, 2026-11-30) and build the shared mix (runs inside Unreal).

Run headless:  UnrealEditor-Cmd.exe Catrun.uproject -run=pythonscript -script="<this file>"
Creates only NEW assets: /Game/Audio/SFX/R1/* (sound waves) and /Game/Audio/Mix/* (classes, submixes,
effect presets, attenuation). Re-running updates those same assets; nothing else is touched.

Mix design (team feedback 2026-12: machine-like, muddy, uneven volume, no common theme/space):
- Even volume: per-wave volume trims from measured loudness (unreal_volumes.json) + a gentle bus
  compressor and a -1 dB limiter on the SFX submix.
- Not muddy / not harsh ("말랑"): bus EQ cuts low-mid mud (~220 Hz) and softens the 3-9 kHz edge.
- One shared space: every gameplay sound sends a little to one small stone-room reverb (UI stays dry).
- Machine-like repeats: random pitch spread per event lives in code (UCatrunSfxSettings).
"""
import json
import os
import unreal

# CATRUN_SFX_SET picks the wave set: R1 = 1차 세트 (Final/), E1 = ElevenLabs set cut to the animations (E1_Final/, 2026-12-06).
SET = os.environ.get("CATRUN_SFX_SET", "R1").upper()
SRC = os.path.join(unreal.Paths.project_saved_dir(), "CatAudioDirector", "SFX_Request_20261129",
                   {"R1": "Final", "E1": "E1_Final", "E2": "E2_Final"}[SET])
WAVES = f"/Game/Audio/SFX/{SET}"
MIX = "/Game/Audio/Mix"
tools = unreal.AssetToolsHelpers.get_asset_tools()
lib = unreal.EditorAssetLibrary
log = []


def say(*a):
    msg = " ".join(str(x) for x in a)
    log.append(msg)
    unreal.log(f"[SFX {SET}] " + msg)


def get_or_create(name, path, cls, factory):
    full = f"{path}/{name}"
    if lib.does_asset_exist(full):
        return lib.load_asset(full)
    a = tools.create_asset(name, path, cls, factory)
    say("created", full if a else f"FAILED {full}")
    return a


def preset(name, cls):
    full = f"{MIX}/{name}"
    if lib.does_asset_exist(full):
        return lib.load_asset(full)
    a = None
    for make in (lambda: tools.create_asset(name, MIX, cls, None),
                 lambda: tools.create_asset(name, MIX, cls, _preset_factory(cls))):
        try:
            a = make()
        except Exception as e:  # noqa: BLE001
            say("preset attempt failed", name, e)
        if a:
            break
    say("created", full if a else f"FAILED {full}")
    return a


def _preset_factory(cls):
    f = unreal.SoundEffectSubmixPresetFactory()
    f.set_editor_property("sound_effect_submix_preset_class", cls)
    return f


def set_struct(obj, prop, **values):
    s = obj.get_editor_property(prop)
    for k, v in values.items():
        s.set_editor_property(k, v)
    obj.set_editor_property(prop, s)


# ---------- Effect presets ----------
def band(freq, bw, gain):
    b = unreal.SubmixEffectEQBand()
    b.set_editor_property("frequency", freq)
    b.set_editor_property("bandwidth", bw)
    b.set_editor_property("gain_db", gain)
    b.set_editor_property("enabled", True)
    return b


eq = preset("EQ_Catrun_Soften", unreal.SubmixEffectSubmixEQPreset)
eq_s = unreal.SubmixEffectSubmixEQSettings()
eq_s.set_editor_property("eq_bands", [band(220.0, 1.2, -2.5),    # low-mid mud
                                      band(3500.0, 1.0, -1.5),   # hard edge
                                      band(8000.0, 1.5, -3.0)])  # 쨍한 high, softer theme
eq.set_editor_property("settings", eq_s)

eq_ui = preset("EQ_Catrun_UI", unreal.SubmixEffectSubmixEQPreset)
eq_ui_s = unreal.SubmixEffectSubmixEQSettings()
eq_ui_s.set_editor_property("eq_bands", [band(7000.0, 1.5, -2.0)])
eq_ui.set_editor_property("settings", eq_ui_s)

D = unreal.SubmixEffectDynamicsProcessorType
comp = preset("DYN_Catrun_Glue", unreal.SubmixEffectDynamicsProcessorPreset)
cs = comp.get_editor_property("settings")
for k, v in dict(dynamics_processor_type=D.COMPRESSOR, threshold_db=-18.0, ratio=2.5, knee_bandwidth_db=8.0,
                 attack_time_msec=8.0, release_time_msec=180.0, look_ahead_msec=3.0, output_gain_db=1.5).items():
    cs.set_editor_property(k, v)
comp.set_settings(cs)

lim = preset("DYN_Catrun_Limit", unreal.SubmixEffectDynamicsProcessorPreset)
ls_ = lim.get_editor_property("settings")
for k, v in dict(dynamics_processor_type=D.LIMITER, threshold_db=-1.0, attack_time_msec=1.0,
                 release_time_msec=80.0, look_ahead_msec=5.0).items():
    ls_.set_editor_property(k, v)
lim.set_settings(ls_)

rev = preset("RV_Catrun_StoneRoom", unreal.SubmixEffectReverbPreset)
rs = rev.get_editor_property("settings")
for k, v in dict(density=0.75, diffusion=0.85, gain=0.5, gain_hf=0.55, decay_time=0.9, decay_hf_ratio=0.45,
                 reflections_gain=0.4, reflections_delay=0.008, late_gain=1.0, late_delay=0.016,
                 air_absorption_gain_hf=0.95, wet_level=1.0, dry_level=0.0).items():
    rs.set_editor_property(k, v)
rev.set_settings(rs)

# ---------- Submixes ----------
sm_sfx = get_or_create("SM_Catrun_SFX", MIX, unreal.SoundSubmix, unreal.SoundSubmixFactory())
sm_room = get_or_create("SM_Catrun_Room", MIX, unreal.SoundSubmix, unreal.SoundSubmixFactory())
sm_ui = get_or_create("SM_Catrun_UI", MIX, unreal.SoundSubmix, unreal.SoundSubmixFactory())
sm_sfx.set_editor_property("submix_effect_chain", [eq, comp, lim])
sm_room.set_editor_property("submix_effect_chain", [rev, eq])  # the tail is softened like the dry bus
sm_ui.set_editor_property("submix_effect_chain", [eq_ui, lim])
# Submix parents are read-only from Python, so all three route to the master submix.

# ---------- Sound classes ----------
CLASS_VOL = {"SC_Catrun_Master": 1.0, "SC_Catrun_SFX": 1.0, "SC_Catrun_Cat": 1.0, "SC_Catrun_Armor": 0.85,
             "SC_Catrun_World": 0.85, "SC_Catrun_Magic": 0.8, "SC_Catrun_UI": 0.7}
PARENT = {"SC_Catrun_SFX": "SC_Catrun_Master", "SC_Catrun_UI": "SC_Catrun_Master", "SC_Catrun_Cat": "SC_Catrun_SFX",
          "SC_Catrun_Armor": "SC_Catrun_SFX", "SC_Catrun_World": "SC_Catrun_SFX", "SC_Catrun_Magic": "SC_Catrun_SFX"}
classes = {n: get_or_create(n, MIX, unreal.SoundClass, unreal.SoundClassFactory()) for n in CLASS_VOL}
for n, sc in classes.items():
    set_struct(sc, "properties", volume=CLASS_VOL[n])
for child, parent in PARENT.items():
    c, p = classes[child], classes[parent]
    ch = list(p.get_editor_property("child_classes"))
    if c not in ch:
        try:
            p.set_editor_property("child_classes", ch + [c])  # PostEditChange sets the child's parent
        except Exception as e:  # noqa: BLE001
            say("class parent not set", child, e)
    say(child, "parent ->", c.get_editor_property("parent_class").get_name() if c.get_editor_property("parent_class") else None)

# ---------- Attenuation (fixed quarter-view camera = listener) ----------
att = get_or_create("SA_Catrun_SFX", MIX, unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
a = att.get_editor_property("attenuation")
a.set_editor_property("attenuate", True)
a.set_editor_property("spatialize", True)
a.set_editor_property("attenuation_shape_extents", unreal.Vector(2500.0, 0.0, 0.0))  # full volume on screen
a.set_editor_property("falloff_distance", 3500.0)                                   # fades off screen
att.set_editor_property("attenuation", a)

# ---------- Sound waves ----------
VOL = json.load(open(os.path.join(SRC, "unreal_volumes.json"), encoding="utf-8"))


def category(n):
    if n.startswith("SFX_UI_"):
        return "SC_Catrun_UI"
    if n.startswith(("SFX_Cat_", "SFX_Basket_")):
        return "SC_Catrun_Cat"
    if n.startswith("SFX_Armor_"):
        return "SC_Catrun_Armor"
    if n.startswith(("SFX_Mark_", "SFX_Portal_")):
        return "SC_Catrun_Magic"
    return "SC_Catrun_World"


def reverb_send(n):
    if n.startswith("SFX_UI_"):
        return 0.0
    if "Footstep" in n:
        return 0.12
    if "Loop" in n:
        return 0.15
    if n.startswith("SFX_Portal_"):
        return 0.25
    return 0.2


tasks = []
for name in sorted(VOL):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", os.path.join(SRC, name + ".wav"))
    t.set_editor_property("destination_path", WAVES)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", False)
    tasks.append(t)
tools.import_asset_tasks(tasks)

for name, vol in sorted(VOL.items()):
    w = lib.load_asset(f"{WAVES}/{name}")
    if not w:
        say("IMPORT FAILED", name)
        continue
    ui = name.startswith("SFX_UI_")
    w.set_editor_property("volume", vol)
    w.set_editor_property("looping", "_Loop" in name)
    # Loops stay uncompressed: the lossy codec pads each loop pass and that clicks at the seam (portal hum, 2026-12-07).
    if "_Loop" in name:
        w.set_editor_property("sound_asset_compression_type", unreal.SoundAssetCompressionType.PCM)
    w.set_editor_property("sound_class_object", classes[category(name)])
    w.set_editor_property("sound_submix_object", sm_ui if ui else sm_sfx)
    sends = []
    if reverb_send(name) > 0:
        s = unreal.SoundSubmixSendInfo()
        s.set_editor_property("sound_submix", sm_room)
        s.set_editor_property("send_level", reverb_send(name))
        sends.append(s)
    w.set_editor_property("sound_submix_sends", sends)
    # 3D for world sounds; UI and portal (cinematic) play 2D from code anyway.
    w.set_editor_property("attenuation_settings", None if ui else att)
    say(f"{name}: class={category(name)} vol={vol} send={reverb_send(name)} loop={'_Loop' in name}")

say("EQ bands:", [(b.get_editor_property("frequency"), b.get_editor_property("gain_db"))
                   for b in eq.get_editor_property("settings").get_editor_property("eq_bands")])
for path in [WAVES, MIX]:
    lib.save_directory(path, only_if_is_dirty=False, recursive=True)
say("set", SET, "from", SRC)
print("CAT_AUDIO_REPORT:" + json.dumps({"lines": log}, ensure_ascii=False))
