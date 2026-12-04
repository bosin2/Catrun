"""Desk opening cinematic (Claude Desktop session, 2026-12-03).

Creates, in a fresh folder only:
  /Game/Cinematics/OpeningEnding/OpeningParallel20261203/<label>/Animations/{A_Maou_KneelHug, AN_BlackCat_Opening_HeldInArms}
  /Game/Cinematics/OpeningEnding/OpeningParallel20261203/<label>/LS_Opening_Field
Binds existing Cine_Field actors as possessables. Never saves the map or any existing package.
Config: env DESK_OPENING_CFG -> json (kneelhug run folder, label).
"""
import hashlib, json, math, os, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve()
CFG = json.loads((ROOT / 'Saved/CineSets20261202/desk_open08/desk_opening.json').read_text())['cfg']
CFG.update(kneelhug_run='D:/CatrunCandidates/Opening/Run_20261203_KneelHug07', label='Run_'+RUN.name)
CF = Path('D:/CatrunCandidates/Opening/Run_20261203_CatFront05')
KH = Path(CFG["kneelhug_run"])
DEST = "/Game/Cinematics/OpeningEnding/OpeningParallel20261203/" + CFG["label"]
MAP = "/Game/Maps/Cinematic/Cine_Field"
MAOU_MESH = "/Game/Characters/Maou/CodexCandidate_20261202_structural03/SK_Maou_v3"
MAOU_ANIM = "/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/"
CAT_ANIM = "/Game/Characters/BlackCat/Final/Animations/"
FPS = 30
REP = {"schema": "opening_parallel_author_v1", "ok": False, "dest": DEST, "map_saved": False, "cfg": CFG}

# ---- timeline (display frames @30) ----
T = CFG.get("timeline") or {}
END = T.get("end", 450)
REACH0 = 180              # KneelReach (native length) starts at the C05 cut
FADE_IN = (90, 150)
FADE_OUT = (END - 30, END)
LIGHTNING = 126
CUTS = [(0, 150, "CAM_O_C03_CatEyeCU"), (150, 180, "CAM_O_C04_LanternSweep"), (180, END, "CAM_O_C05_SideMedium")]

# ---- staging (UE world cm / deg) ----
CAT_POS = (0.0, 0.0, 0.0)
MAOU_YAW = CFG.get("maou_yaw", -90.0)      # mesh +Y (Blender -Y) -> world +X, toward the cat
CAT_SCALE = 2.0


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def setp(obj, d):
    for k, v in d.items():
        obj.set_editor_property(k, v)


def import_clip(fbx, name, skeleton):
    path = DEST + "/Animations/" + name
    assert not u.EditorAssetLibrary.does_asset_exist(path), "exists: " + path
    ui = u.FbxImportUI()
    setp(ui, {"automated_import_should_detect_type": False, "mesh_type_to_import": u.FBXImportType.FBXIT_ANIMATION,
              "import_as_skeletal": True, "import_mesh": False, "import_animations": True, "import_materials": False,
              "import_textures": False, "create_physics_asset": False, "skeleton": skeleton, "override_full_name": True})
    setp(ui.get_editor_property("anim_sequence_import_data"), {
        "import_translation": u.Vector(0, 0, 0), "import_rotation": u.Rotator(0, 0, 0), "import_uniform_scale": 100.0,
        "convert_scene": True, "convert_scene_unit": True, "force_front_x_axis": False,
        "animation_length": u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME, "use_default_sample_rate": False,
        "custom_sample_rate": FPS, "import_bone_tracks": True, "remove_redundant_keys": False})
    task = u.AssetImportTask()
    setp(task, {"filename": str(fbx), "destination_path": DEST + "/Animations", "destination_name": name, "automated": True,
                "replace_existing": False, "save": False, "options": ui, "factory": u.FbxFactory()})
    u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    clip = u.load_asset(path)
    assert isinstance(clip, u.AnimSequence), "import failed " + name
    setp(clip, {"enable_root_motion": False, "force_root_lock": False})
    return clip


def frames_of(clip):
    return int(round(clip.get_play_length() * FPS))


def key(ch, f, v, interp=None):
    if interp is None:
        ch.add_key(u.FrameNumber(int(f)), float(v))
    else:
        ch.add_key(u.FrameNumber(int(f)), float(v), 0.0, u.MovieSceneTimeUnit.DISPLAY_RATE, interp)


def transform_track(binding, rows, start, end, interp=None):
    """rows: [(frame, (x,y,z), (roll,pitch,yaw), scale or None)]"""
    tr = binding.add_track(u.MovieScene3DTransformTrack)
    sec = tr.add_section()
    sec.set_range(start, end)
    ch = sec.get_all_channels()  # loc xyz, rot x(roll) y(pitch) z(yaw), scale xyz
    for f, loc, rot, sc in rows:
        for i in range(3):
            key(ch[i], f, loc[i], interp)
            key(ch[3 + i], f, rot[i], interp)
            key(ch[6 + i], f, sc if sc is not None else 1.0, interp)
    return sec


def anim_section(binding_track, clip, start, end, rate=1.0, start_offset_frames=0):
    sec = binding_track.add_section()
    sec.set_range(start, end)
    p = sec.get_editor_property("params")
    p.set_editor_property("animation", clip)
    # 5.8: PlayRate is a MovieSceneTimeWarpVariant; holds use a 1-frame tail loop instead of a rate.
    if start_offset_frames:
        tick = 24000 // FPS
        p.set_editor_property("start_frame_offset", u.FrameNumber(int(start_offset_frames * tick)))
    sec.set_editor_property("params", p)
    return sec


def blender_to_ue_rel(loc_m, q_wxyz):
    """Blender (RH, m) relative to Maou object -> UE mesh space (LH, cm). Mirror Y."""
    x, y, z = loc_m
    w, qx, qy, qz = q_wxyz
    loc = u.Vector(x * 100.0, -y * 100.0, z * 100.0)
    q = u.Quat(-qx, qy, -qz, w)
    return loc, q


def main():
    lvl = u.get_editor_subsystem(u.LevelEditorSubsystem)
    assert lvl.load_level(MAP), "load map"
    acts = {a.get_actor_label(): a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()}
    maou, cat = acts["CINE_Opening_Maou_Field"], acts["SCALE_Cat_PlayMesh"]
    maou_mesh = u.load_asset(MAOU_MESH)
    maou_skel = maou_mesh.get_editor_property("skeleton")
    cat_mesh = cat.skeletal_mesh_component.get_skeletal_mesh_asset()
    cat_skel = cat_mesh.get_editor_property("skeleton")
    REP["inputs"] = {p.name: sha(p) for p in (KH / "FBX").glob("*.fbx")}
    REP["inputs"]["cat_carrier_track.json"] = sha(KH / "cat_carrier_track.json")

    hug = import_clip(KH / "FBX" / "A_Maou_KneelHug.fbx", "A_Maou_KneelHug", maou_skel)
    held = import_clip(KH / "FBX" / "AN_BlackCat_Opening_HeldInArms.fbx", "AN_BlackCat_Opening_HeldInArms", cat_skel)
    reach = import_clip(KH / 'FBX/A_Maou_Opening_KneelReach.fbx', 'A_Maou_Opening_KneelReach', maou_skel)
    front = {n: import_clip(CF / ('FBX/AN_BlackCat_Opening_'+n+'.fbx'), 'AN_BlackCat_Opening_'+n, cat_skel) for n in ['CrouchTremble','Alert','HissSwat78']}
    REP['inputs'].update({p.name:sha(p) for p in (CF/'FBX').glob('*.fbx')})
    u.AnimationLibrary.add_curve(hug, 'Fcl_MTH_Fun', u.RawCurveTrackTypes.RCT_FLOAT, False)
    u.AnimationLibrary.add_float_curve_keys(hug, 'Fcl_MTH_Fun', [0.,1.3,2.,4.], [0.,0.,.5,.5])
    walk = u.load_asset(MAOU_ANIM + "A_Maou_LanternWalk")
    idle = u.load_asset(CAT_ANIM + "AN_BlackCat_Idle")
    for c in (reach, walk, idle):
        assert isinstance(c, u.AnimSequence)
    nreach, nhug, nwalk = frames_of(reach), frames_of(hug), frames_of(walk)
    HUG0 = REACH0 + nreach
    HUG1 = HUG0 + nhug
    REP["clip_frames"] = {"KneelReach": nreach, "KneelHug": nhug, "HeldInArms": frames_of(held), "LanternWalk": nwalk,
                          "Idle": frames_of(idle)}
    REP["frames"] = {"reach": [REACH0, HUG0], "hug": [HUG0, HUG1], "end": END}
    assert HUG1 < END - 20, "timeline too short for native clips"

    # --- placement: Maou origin so that the carrier f1 ground spot lands on the cat ---
    track = json.loads((KH / "cat_carrier_track.json").read_text(encoding="utf-8"))["track"]
    maou_rot = u.Rotator(roll=0.0, pitch=0.0, yaw=MAOU_YAW)
    l0, _ = blender_to_ue_rel(track[0]["location_m"], track[0]["rotation_quaternion_wxyz"])
    off = maou_rot.quaternion().rotate_vector(l0)
    O = u.Vector(CAT_POS[0] - off.x, CAT_POS[1] - off.y, 0.0)
    maou_xf = u.Transform(O, maou_rot, u.Vector(1, 1, 1))
    REP["maou_origin"] = [O.x, O.y, O.z]

    def cat_world(row):
        l, q = blender_to_ue_rel(row["location_m"], row["rotation_quaternion_wxyz"])
        rel = u.Transform(l, q.rotator(), u.Vector(CAT_SCALE, CAT_SCALE, CAT_SCALE))
        w = rel * maou_xf
        r = w.rotation.rotator()
        return (w.translation.x, w.translation.y, w.translation.z), (r.roll, r.pitch, r.yaw)

    # --- sequence ---
    seq = u.AssetToolsHelpers.get_asset_tools().create_asset("LS_Opening_Field", DEST, u.LevelSequence, u.LevelSequenceFactoryNew())
    seq.set_display_rate(u.FrameRate(FPS, 1))
    seq.set_tick_resolution(u.FrameRate(24000, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(END)

    b_maou = seq.add_possessable(maou)
    b_cat = seq.add_possessable(cat)

    # Maou animation
    at = b_maou.add_track(u.MovieSceneSkeletalAnimationTrack)
    anim_section(at, walk, 150, REACH0)
    anim_section(at, reach, REACH0, HUG0)
    anim_section(at, hug, HUG0, HUG1)
    anim_section(at, hug, HUG1, END, rate=0.0001, start_offset_frames=nhug - 1)
    # Maou transform: hidden far away before 150, walk in 150-180, kneel spot after
    start_walk = maou_rot.quaternion().rotate_vector(u.Vector(0, -CFG.get("walk_cm", 150.0), 0))
    far = (O.x - 3000.0, O.y, O.z)
    rot = (0.0, 0.0, MAOU_YAW)
    transform_track(b_maou, [(0, far, rot, None), (149, far, rot, None)], 0, 150, u.MovieSceneKeyInterpolation.CONSTANT)
    transform_track(b_maou, [(150, (O.x + start_walk.x, O.y + start_walk.y, O.z), rot, None), (REACH0, (O.x, O.y, O.z), rot, None),
                             (END, (O.x, O.y, O.z), rot, None)], 150, END, u.MovieSceneKeyInterpolation.LINEAR)

    # Cat animation + transform
    ct = b_cat.add_track(u.MovieSceneSkeletalAnimationTrack)
    anim_section(ct, front['CrouchTremble'], 0, 150)
    anim_section(ct, front['Alert'], 150, 180)
    anim_section(ct, front['HissSwat78'], 180, HUG0)
    anim_section(ct, held, HUG0, HUG1)
    anim_section(ct, held, HUG1, END, rate=0.0001, start_offset_frames=frames_of(held) - 1)
    face_cam = (0.0, 0.0, cat.get_actor_rotation().yaw)
    p0, r0 = cat_world(track[0])
    rows = [(0, p0, r0, CAT_SCALE), (REACH0, p0, r0, CAT_SCALE)]
    for row in track:
        p, r = cat_world(row)
        rows.append((HUG0 + row["frame"] - 1, p, r, CAT_SCALE))
    pl, rl = cat_world(track[-1])
    rows.append((END, pl, rl, CAT_SCALE))
    transform_track(b_cat, rows, 0, END, u.MovieSceneKeyInterpolation.LINEAR)
    REP["cat_end_world"] = [pl, rl]
    REP['cat_start_world'] = [p0,r0]
    # Sequence-owned material overrides; map and Desktop materials stay unchanged.
    comp = maou.skeletal_mesh_component
    bm = seq.add_possessable(comp)
    materials = json.loads((ROOT/'Saved/CineSets20261202/ending_morph_materials01/ending_morph_materials.json').read_text())
    replacements = {r['source']:u.load_asset(r['asset']) for r in materials['copies']}
    REP['material_overrides'] = []
    for i in range(comp.get_num_materials()):
        old = comp.get_material(i)
        if old and old.get_path_name() in replacements:
            tr = bm.add_track(u.MovieScenePrimitiveMaterialTrack)
            info = u.ComponentMaterialInfo()
            info.set_editor_property('material_slot_index', i)
            info.set_editor_property('material_slot_name', comp.get_material_slot_names()[i])
            info.set_editor_property('material_type', u.ComponentMaterialType.INDEXED_MATERIAL)
            tr.set_material_info(info)
            sec = tr.add_section(); sec.set_range(0,END)
            sec.get_all_channels()[0].add_key(u.FrameNumber(0),replacements[old.get_path_name()])
            REP['material_overrides'].append(i)
    assert len(REP['material_overrides']) == 3

    # Cameras + cuts
    cut_track = seq.add_track(u.MovieSceneCameraCutTrack)
    cam_b = {}
    for s, e, name in CUTS:
        cam = acts[name]
        if name not in cam_b:
            cam_b[name] = seq.add_possessable(cam)
        sec = cut_track.add_section()
        sec.set_range(s, e)
        sec.set_camera_binding_id(seq.get_binding_id(cam_b[name]))
    c5 = acts["CAM_O_C05_SideMedium"]
    l5, r5 = c5.get_actor_location(), c5.get_actor_rotation()
    cx = (O.x + CAT_POS[0]) / 2.0
    cam_keys = CFG.get("c05_keys") or [
        [REACH0, [cx, l5.y, l5.z], [0, r5.pitch, r5.yaw]],
        [HUG0, [cx - 8, l5.y + 15, l5.z], [0, r5.pitch, r5.yaw]],
        [HUG1 - 20, [cx - 8, l5.y + 15, l5.z], [0, r5.pitch, r5.yaw]],
        [END, [cx - 5, l5.y - 190, l5.z + 55], [0, r5.pitch - 7.0, r5.yaw]]]
    for k in cam_keys[:2]:
        k[1] = [120.0,-245.0,180.0]
        rr = u.MathLibrary.find_look_at_rotation(u.Vector(*k[1]),u.Vector(cx,0,80))
        k[2] = [rr.roll,rr.pitch,rr.yaw]
    transform_track(cam_b["CAM_O_C05_SideMedium"], [(k[0], tuple(k[1]), tuple(k[2]), None) for k in cam_keys], REACH0, END,
                    u.MovieSceneKeyInterpolation.AUTO)
    REP["c05_keys"] = cam_keys

    # Lantern: carried during the walk, set on the ground beside her afterwards
    lant = CFG.get("lantern_ground", [O.x + 20.0, O.y - 45.0, 6.0])
    for name, dz in (("Lantern_Prop_Placeholder", 0.0), ("Lantern_Light_Placeholder", 12.0)):
        b = seq.add_possessable(acts[name])
        hand = maou_rot.quaternion().rotate_vector(u.Vector(-28.0, 0.0, 0.0))
        s0 = (O.x + start_walk.x + hand.x, O.y + start_walk.y + hand.y, 70.0 + dz)
        s1 = (O.x + hand.x, O.y + hand.y, 70.0 + dz)
        g = (lant[0], lant[1], lant[2] + dz)
        far_l = (s0[0] - 3000.0, s0[1], s0[2])
        sc = acts[name].get_actor_scale3d().x
        if CFG.get("lantern_off"):
            # user: no lantern light at all; keep the placeholder far out of every shot
            transform_track(b, [(0, far_l, (0, 0, 0), sc), (END, far_l, (0, 0, 0), sc)], 0, END, u.MovieSceneKeyInterpolation.CONSTANT)
            continue
        transform_track(b, [(0, far_l, (0, 0, 0), sc), (149, far_l, (0, 0, 0), sc)], 0, 150, u.MovieSceneKeyInterpolation.CONSTANT)
        transform_track(b, [(150, s0, (0, 0, 0), sc), (REACH0, s1, (0, 0, 0), sc), (REACH0 + 30, g, (0, 0, 0), sc), (END, g, (0, 0, 0), sc)],
                        150, END, u.MovieSceneKeyInterpolation.LINEAR)

    # Fade
    ft = seq.add_track(u.MovieSceneFadeTrack)
    fs = ft.add_section()
    fs.set_range(0, END)
    fc = fs.get_all_channels()[0]
    for f, v in ((0, 1), (FADE_IN[0], 1), (FADE_IN[1], 0), (FADE_OUT[0], 0), (FADE_OUT[1], 1)):
        key(fc, f, v, u.MovieSceneKeyInterpolation.LINEAR)

    # Soft moonlight: scale the existing Night_MoonKey intensity and tint it pale blue
    if CFG.get("moon"):
        mk = acts["Night_MoonKey"].get_component_by_class(u.DirectionalLightComponent)
        mbase = mk.get_editor_property("intensity")
        bm = seq.add_possessable(mk)
        tr = bm.add_track(u.MovieSceneFloatTrack)
        tr.set_property_name_and_path("Intensity", "Intensity")
        s = tr.add_section()
        s.set_range(0, END)
        key(s.get_all_channels()[0], 0, mbase * CFG["moon"]["scale"], u.MovieSceneKeyInterpolation.CONSTANT)
        tr = bm.add_track(u.MovieSceneColorTrack)
        tr.set_property_name_and_path("LightColor", "LightColor")
        s = tr.add_section()
        s.set_range(0, END)
        for i, v in enumerate(CFG["moon"]["color"] + [1.0]):
            key(s.get_all_channels()[i], 0, v, u.MovieSceneKeyInterpolation.CONSTANT)
        REP["moon"] = {"base": mbase, **CFG["moon"]}

    # Lightning flash on the existing Night_Lightning light component (intensity)
    try:
        la = acts["Night_Lightning"]
        comp = la.get_component_by_class(u.DirectionalLightComponent)
        base = comp.get_editor_property("intensity")
        bl = seq.add_possessable(comp)
        tr = bl.add_track(u.MovieSceneFloatTrack)
        tr.set_property_name_and_path("Intensity", "Intensity")
        s = tr.add_section()
        s.set_range(0, END)
        ch = s.get_all_channels()[0]
        peak = max(base * 8.0, 6.0)
        for f, v in ((0, base), (LIGHTNING - 1, base), (LIGHTNING, peak), (LIGHTNING + 2, base * 1.5), (LIGHTNING + 3, peak * 0.6),
                     (LIGHTNING + 8, base), (END, base)):
            key(ch, f, v, u.MovieSceneKeyInterpolation.LINEAR)
        REP["lightning"] = {"base": base, "peak": peak}
    except Exception:
        REP["lightning_error"] = traceback.format_exc()

    for a in [hug, held, reach, *front.values(), seq]:
        assert u.EditorAssetLibrary.save_loaded_asset(a, False), "save " + a.get_path_name()
    files = {}
    folder = ROOT / "Content" / DEST.replace("/Game/", "")
    for p in folder.rglob("*.uasset"):
        files[str(p)] = sha(p)
    REP["saved"] = files
    REP["sequence"] = seq.get_path_name()
    REP["ok"] = True


try:
    map_before = sha(ROOT / "Content/Maps/Cinematic/Cine_Field.umap")
    main()
    REP["map_unchanged"] = sha(ROOT / "Content/Maps/Cinematic/Cine_Field.umap") == map_before
except Exception:
    REP["error"] = traceback.format_exc()
(RUN / "opening_parallel.json").write_text(json.dumps(REP, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
print("CINESET_OPENING_PARALLEL", REP["ok"])
if not REP["ok"]: raise RuntimeError(REP.get("error", "Author failed"))

