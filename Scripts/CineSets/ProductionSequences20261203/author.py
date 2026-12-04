"""Plan by default; author one new sequence, or place three previously authored endings."""
import hashlib
import json
import math
import os
import re
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from layout import ACTORS, DEST, FIELD, HALL, MAOU_REPORT, MARKERS, PATHS, PENDING, PLAYER, PLAYER_PATH, SPECS, known_clip

ROOT = HERE.parents[2]
TICKS = 24000
CAT_MESH = "/Game/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final"
A04_HASH = {"LookBack": "ab9e0b4cd0ef94bc44ecec648fdf2df33c272432d9e555b0c22f287220a62aba",
            "HeldGaze": "9ad78da449f3a88aae38dfdade2a767a7056222a4f0151227d3eb51f706a0f68"}
REJECTED_STEP01 = "5f698e512ba09507f877d006b2030cb4ef7385087dc66039f6922d6c815cfe34"


def need(test, message):
    if not test:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def checked_file(row):
    p = Path(row["path"])
    need(p.is_absolute(), f"Evidence requires an absolute path: {p}")
    p = p.resolve(strict=True)
    need(sha(p) == row["sha256"].lower(), f"Evidence changed: {p}")
    return p


def package_path(asset, ext=".uasset"):
    need(re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", asset), f"Invalid asset path: {asset}")
    return (ROOT / "Content" / asset[6:]).with_suffix(ext)


def check_curve(rows, span, relative):
    first, last = span
    need(isinstance(rows, list) and len(rows) >= 2, f"Missing keys for {span}")
    frames = []
    for row in rows:
        need(isinstance(row, list) and len(row) == 7 and type(row[0]) is int, "Expected frame,x,y,z,roll,pitch,yaw")
        need(all(type(x) in (int, float) and math.isfinite(x) for x in row[1:]), "Nonfinite transform")
        frames.append(row[0])
    need(frames == sorted(set(frames)) and (frames[0], frames[-1]) == (first, last), f"Path must span {span}")
    if relative:
        need(all(v == 0 for v in rows[0][1:]), "Player displacement must start at neutral on actual entry")


def inventory():
    result = {}
    for name, (_, world, end, cuts, cues) in SPECS.items():
        need(cuts[0][0] == 0 and cuts[-1][1] == end and
             all(a[1] == b[0] for a, b in zip(cuts, cuts[1:])), f"Gap in cuts: {name}")
        for role in {c[0] for c in cues}:
            spans = [(s, e) for who, s, e, _, _ in cues if who == role]
            need(all(0 <= s < e <= end for s, e in spans) and
                 all(a[1] == b[0] for a, b in zip(spans, spans[1:])), f"Actor sections: {name}/{role}")
        assets = {key: known_clip(role, key) for role, _, _, key, _ in cues}
        result[name] = dict(map=world, map_sha256=sha(package_path(world, ".umap")), frames=end, cuts=cuts,
                            motion=cues, existing={k: v for k, v in assets.items() if v and package_path(v).is_file()},
                            needs_clip_input=[k for k, v in assets.items() if v is None],
                            missing_packages=[v for v in assets.values() if v and not package_path(v).is_file()],
                            path_ranges=PATHS[name], player_relative=PLAYER_PATH.get(name), pending=PENDING[name])
    return result


def template(name):
    layout = inventory()[name]
    pin = {"path": None, "sha256": None}
    g = {"schema": 1, "mode": "author", "runner_label": None, "sequence": name,
         "map_sha256": layout["map_sha256"], "staging_evidence": pin.copy(),
         "clip_inputs": {k: {"asset": None, "sha256": None, "review": pin.copy()} for k in layout["needs_clip_input"]},
         "base_cat_sha256": {k: sha(package_path(path)) for k, path in layout["existing"].items() if k in ("Walk", "Idle")},
         "paths": {k: [] for k in PATHS[name]}}
    if name in PLAYER_PATH:
        g["paths"]["player_delta"] = []
    if any(row[0] == "maou" for row in layout["motion"]):
        g.update(maou_actor=None, maou_mesh={"asset": None, "sha256": None})
    if name == "hall":
        g["cat_actor"] = None
    if name == "e1":
        g["stepturn_contract"] = pin.copy()
        g["prewalk_contract"] = pin.copy()
    return g


def check_inputs(g):
    """Collect missing shot inputs together before loading a map or making packages."""
    kind = g["sequence"]
    blank = template(kind)
    problems = []

    def check(label, work):
        try:
            work()
        except (KeyError, OSError, TypeError, ValueError, AttributeError) as exc:
            problems.append(f"{label}: {exc}")

    check("map", lambda: need(g["map_sha256"].lower() == blank["map_sha256"], "changed saved map"))
    for k in ("maou_actor", "cat_actor"):
        if k in blank:
            check(k, lambda: need(isinstance(g[k], str) and g[k].strip(), "missing placed actor label"))
    for k in ("staging_evidence", "stepturn_contract", "prewalk_contract"):
        if k in blank:
            check(k, lambda: checked_file(g[k]))
    for key in blank["clip_inputs"]:
        check(key, lambda: need(sha(package_path(g["clip_inputs"][key]["asset"])) ==
                                g["clip_inputs"][key]["sha256"].lower(), "package bytes differ"))
        check(key+" review", lambda: checked_file(g["clip_inputs"][key]["review"]))
    for key, digest in blank["base_cat_sha256"].items():
        check(key, lambda: need(g["base_cat_sha256"][key].lower() == digest, "changed base clip"))
    if "maou_mesh" in blank:
        check("maou_mesh", lambda: need(sha(package_path(g["maou_mesh"]["asset"])) ==
                                        g["maou_mesh"]["sha256"].lower(), "changed mesh"))
    spans = dict(PATHS[kind])
    if kind in PLAYER_PATH:
        spans["player_delta"] = PLAYER_PATH[kind]
    check("paths", lambda: need(set(g["paths"]) == set(spans), f"expected {list(spans)}"))
    for label, span in spans.items():
        check(label, lambda: check_curve(g["paths"][label], span, label == "player_delta"))
    allowed_cameras={label for _,_,label in SPECS[kind][3]}
    for label, rows in g.get('camera_paths',{}).items():
        check(label,lambda:need(label in allowed_cameras and label not in g['paths'],'Invalid additional camera path'))
        check(label,lambda:check_curve(rows,(0,SPECS[kind][2]-1),False))
    if 'camera_settings' in g:
        allowed={label for _,_,label in SPECS[kind][3]}
        check('camera_settings',lambda:need(set(g['camera_settings'])<=allowed and all(
            set(v)=={'lens_mm','aperture','focus_cm'} and 13<=v['lens_mm']<=200 and
            1<=v['aperture']<=32 and 1<=v['focus_cm']<=10000 for v in g['camera_settings'].values()),'Invalid shot camera settings'))
    if 'quarter_reference' in g:
        check('quarter_reference',lambda:need(kind=='e1' and g['quarter_reference']==g['paths']['CAM_E2_QuarterView_Fixed'][-1], 'Quarter handoff must use the same final evaluated camera'))
    return problems


def check_clean(u):
    dirty = [*u.EditorLoadingAndSavingUtils.get_dirty_map_packages(), *u.EditorLoadingAndSavingUtils.get_dirty_content_packages()]
    need(not dirty, f"Existing dirty packages in commandlet: {[p.get_path_name() for p in dirty]}")


def level(u, game_path, expected):
    path = package_path(game_path, ".umap")
    need(sha(path) == expected.lower(), f"Saved map changed: {path}; refresh staging inputs")
    check_clean(u)
    need(u.get_editor_subsystem(u.LevelEditorSubsystem).load_level(game_path), f"Load {game_path}")
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    need(world.get_path_name().split(".")[0] == game_path, "Unexpected editor world")
    actors = {}
    for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        actors.setdefault(a.get_actor_label(), []).append(a)
    return world, actors


def one(items, reason):
    need(len(items) == 1, reason)
    return items[0]


def prepare(u, g, name):
    _, game_map, end, cuts, cues = SPECS[name]
    world, actors = level(u, game_map, g["map_sha256"])
    roles = {"cat": ("S3_Player" if name in ACTORS else
                     "SCALE_Cat_PlayMesh" if game_map == FIELD else g["cat_actor"])}
    if any(role == "maou" for role, *_ in cues):
        roles["maou"] = g["maou_actor"]
    curves = dict(PATHS[name])
    if name in PLAYER_PATH:
        curves["player_delta"] = PLAYER_PATH[name]
    need(set(g.get("paths", {})) == set(curves), f"Required authored paths: {list(curves)}")
    for target, span in curves.items():
        check_curve(g["paths"][target], span, target == "player_delta")
    require_labels = set(MARKERS[game_map]) | {row[2] for row in cuts} | set(roles.values())
    visible_actors = g.get('visible_actors', [])
    need(isinstance(visible_actors,list) and len(visible_actors)<=64
         and all(isinstance(x,str) and x.startswith('CINE_') for x in visible_actors), 'Invalid explicit cinematic visibility cast')
    require_labels.update(visible_actors)
    require_labels.update(key for key in PATHS[name] if key not in roles)
    if name == "field":
        require_labels.add("Night_Lightning")
    missing = [label for label in sorted(require_labels) if len(actors.get(label, [])) != 1]
    need(not missing, f"Missing or nonunique saved level actors: {missing}")
    resolved = {label: actors[label][0] for label in require_labels}
    need(len(set(roles.values())) == len(roles), "Cat and Maou must be distinct")
    for _, _, label in cuts:
        need(isinstance(resolved[label], u.CineCameraActor), f"Wrong camera class: {label}")
    if name == "e1":
        quarter = resolved["CAM_E2_QuarterView_Fixed"]
        position = quarter.get_actor_location().to_tuple()
        rot = quarter.get_actor_rotation()
        last = g["paths"]["CAM_E2_QuarterView_Fixed"][-1]
        # The paused sequence retains this actual camera through E2. A reviewed
        # sequence-owned reference may replace the old map camera's base pose.
        if 'quarter_reference' in g:
            need(last==g['quarter_reference'],'Quarter handoff reference changed')
            position=last[1:4]
            rot=u.Rotator(roll=last[4],pitch=last[5],yaw=last[6])
        need(max(abs(a-b) for a,b in zip(position,last[1:4])) < 0.01 and
             max(abs((a-b+180)%360-180) for a,b in zip([rot.roll, rot.pitch, rot.yaw],last[4:])) < 0.01,
             "Last E1 camera must coincide with saved E2 camera")
    meshes = {}
    for role, label in roles.items():
        actor = resolved[label]
        components = actor.get_components_by_class(u.SkeletalMeshComponent)
        comp = one(components, f"{label} must have one skeletal mesh for the actor-level Sequencer track")
        mesh = comp.get_skeletal_mesh_asset()
        ref = CAT_MESH if role == "cat" else g["maou_mesh"]["asset"]
        need(mesh and mesh.get_path_name().split(".")[0] == ref, f"Wrong {role} mesh: {label}")
        if role == "maou":
            need(sha(package_path(ref)) == g["maou_mesh"]["sha256"].lower(), "Changed Maou mesh")
            need(label not in MARKERS[game_map] and not label.startswith("SCALE_"), "Maou staging marker is not cast")
        if role == "cat" and name in ACTORS:
            need(actor.get_class().get_path_name() == "/Game/Characters/BlackCat/Blueprints/BP_Cat.BP_Cat_C"
                 and comp.get_name() == "CharacterMesh0", "Must bind actual placed playable BP_Cat")
        meshes[role] = mesh
    for k in PATHS[name]:
        a = resolved[roles.get(k, k)]
        need(not a.get_attach_parent_actor(), f"{k} has a parent: world and local tracks differ; review attachment")
        need(a.root_component.get_editor_property("mobility") == u.ComponentMobility.MOVABLE, f"Immovable track target {k}")
    review = checked_file(g["staging_evidence"])
    maou = read(ROOT / MAOU_REPORT) if "maou" in roles else {}
    if maou:
        need(maou["status"] == "fresh_readback_passed_requires_visual_review" and len(maou["clips"]) == 17, "Maou readback")
    clips = {}
    inputs = {}
    for role, _, _, key, _ in cues:
        if key in clips:
            continue
        asset = known_clip(role, key)
        if asset is None:
            item = g["clip_inputs"][key]
            asset = item["asset"]
            checked_file(item["review"])
            expected = item["sha256"]
        elif role == "maou":
            # Receipts can predate the C: -> D: junction migration. Compare
            # resolved physical paths, preserving the recorded byte hash.
            matches = [digest for path, digest in maou["candidate_files_after"].items()
                       if Path(path).resolve() == package_path(asset).resolve()]
            expected = one(matches, f"Missing or ambiguous Maou package receipt: {asset}")
        else:
            expected = A04_HASH.get(key) or g["base_cat_sha256"][key]
        path = package_path(asset)
        need(sha(path) == expected.lower(), f"Changed animation package {key}")
        clip = u.load_asset(asset)
        need(isinstance(clip, u.AnimSequence) and clip.get_play_length() > 0 and
             clip.get_editor_property("skeleton") == meshes[role].get_editor_property("skeleton"), f"Incompatible clip: {key}")
        need(abs(clip.get_editor_property("rate_scale")-1) < 1e-6, f"Unexpected animation RateScale: {key}")
        inputs[key] = {"asset": asset, "sha256": expected.lower()}
        clips[key] = clip
    if name == "e1":
        prewalk = read(checked_file(g["prewalk_contract"]))
        need(prewalk["owner"] == "native" and prewalk["swept_from_live_entry"] is True and
             prewalk["sequencer_pawn_transform"] is False and prewalk["forward_frames"] == [60, 120],
             "Need the entry-dependent swept native prewalk contract")
        checked_file(prewalk["implementation"])
        info = read(checked_file(g["stepturn_contract"]))
        need(info["asset"] == inputs["StepTurn"]["asset"] and info["sha256"].lower() == inputs["StepTurn"]["sha256"]
             and info["source_action"] == "AN_BlackCat_Ending_StepTurnToMaou"
             and info["source_reviewed"] is True and info["ue_fresh_readback"] is True
             and info["source_keys"] == 44 and info["consume_frame"] == 208 and info["rate_fps"] == 30,
             "Missing reviewed StepTurn package and single-consume contract")
        for k in ("source_blend", "source_fbx", "source_review", "ue_readback", "consumer_implementation"):
            checked_file(info[k])
        need(info["source_blend"]["sha256"].lower() != REJECTED_STEP01, "StepTurn01 failed full-motion review")
        step = clips["StepTurn"]
        need(abs(step.get_play_length() - 43/30) < 1e-4 and not step.get_editor_property("enable_root_motion")
             and not step.get_editor_property("force_root_lock"), "StepTurn duration/extraction/lock incompatible")
        need(all(abs(clips[k].get_play_length() - 1.5) < 1e-4 for k in A04_HASH), "Wrong Author04 lengths")
    return world, resolved, roles, clips, dict(sequence=name, frames=end, clips=inputs,
        map=game_map, map_sha256=g["map_sha256"], review=str(review), pending=PENDING[name],
        markers={n: list(resolved[n].get_actor_location().to_tuple()) for n in MARKERS[game_map]})


def section(u, track, start, end, keep=False):
    s = track.add_section()
    s.set_range(start, end)
    s.set_completion_mode(u.MovieSceneCompletionMode.KEEP_STATE if keep else u.MovieSceneCompletionMode.RESTORE_STATE)
    return s


def key_value(u, ch, frame, value):
    ch.add_key(u.FrameNumber(frame), value, 0., u.MovieSceneTimeUnit.DISPLAY_RATE, u.MovieSceneKeyInterpolation.LINEAR)


def transform(u, binding, actor, rows, relative):
    s = section(u, binding.add_track(u.MovieScene3DTransformTrack), rows[0][0], rows[-1][0]+1, keep=relative)
    if relative:
        s.set_blend_type(u.MovieSceneBlendType.RELATIVE)
    channels = s.get_channels_by_type(u.MovieSceneScriptingDoubleChannel)
    need(len(channels) == 9, "Unexpected transform channel order/count")
    scales = [0.0]*3 if relative else actor.get_actor_scale3d().to_tuple()
    for c, val in zip(channels, [*rows[0][1:], *scales]):
        c.set_default(val)
    for frame, *values in rows:
        for c, value in zip(channels, values):
            key_value(u, c, frame, value)


def build(u, name, g, folder, data):
    world, objects, roles, clips, receipt = data
    title, _, end, cuts, cues = SPECS[name]
    seq = u.AssetToolsHelpers.get_asset_tools().create_asset(title, folder, u.LevelSequence, u.LevelSequenceFactoryNew())
    need(seq, f"Create {folder}/{title}")
    seq.set_display_rate(u.FrameRate(30, 1))
    seq.set_tick_resolution_directly(u.FrameRate(TICKS, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(end)
    bindings = {}

    def bind(label):
        if label not in bindings:
            b = seq.add_possessable(objects[label])
            b.set_name(label)
            bindings[label] = b
        return bindings[label]

    cut_track = seq.add_track(u.MovieSceneCameraCutTrack)
    for first, last, label in cuts:
        c = section(u, cut_track, first, last)
        c.set_camera_binding_id(seq.get_binding_id(bind(label)))
    for label, values in g.get('camera_settings',{}).items():
        child=seq.add_possessable(objects[label].get_cine_camera_component());child.set_parent(bind(label))
        for prop, value in [('CurrentFocalLength',values['lens_mm']),('CurrentAperture',values['aperture']),
                            ('FocusSettings.ManualFocusDistance',values['focus_cm'])]:
            track=child.add_track(u.MovieSceneFloatTrack)
            track.set_property_name_and_path(prop.split('.')[-1],prop)
            s=section(u,track,0,end)
            one(s.get_channels_by_type(u.MovieSceneScriptingFloatChannel),'Camera property').set_default(value)
    # Some engine cut-track implementations fix neighbouring bounds when adding
    # a section. Read the authored inventory only after every cut has been added.
    actual = [(c.get_start_frame(), c.get_end_frame(), c.get_camera_binding_id().export_text()) for c in cut_track.get_sections()]
    expected = [(s, e, seq.get_binding_id(bind(n)).export_text()) for s, e, n in cuts]
    need(sorted(actual) == sorted(expected), "Camera cut readback differs from editorial layout")
    if SPECS[name][1] == FIELD:
        for label in ("SCALE_Mannequin_Kneel_C05", "SCALE_Mannequin_170cm"):
            vt = bind(label).add_track(u.MovieSceneVisibilityTrack)
            vt.set_property_name_and_path("bHidden", "bHidden")
            off = section(u, vt, 0, end)
            one(off.get_channels_by_type(u.MovieSceneScriptingBoolChannel), "Scale mannequin visibility").set_default(False)
    anim = {}
    for label in g.get('visible_actors', []):
        vt = bind(label).add_track(u.MovieSceneVisibilityTrack)
        vt.set_property_name_and_path('bHidden','bHidden')
        vs = section(u,vt,0,end)
        one(vs.get_channels_by_type(u.MovieSceneScriptingBoolChannel),'Cinematic visibility').set_default(True)
        # The existing hall filler is hidden at both actor and primitive level.
        # Revealing only bHidden leaves its mesh invisible in the real renderer.
        for component in objects[label].get_components_by_class(u.PrimitiveComponent):
            if component.get_editor_property('is_editor_only'):
                continue
            if component.get_editor_property('hidden_in_game'):
                child=seq.add_possessable(component);child.set_parent(bind(label))
                ct=child.add_track(u.MovieSceneVisibilityTrack)
                ct.set_property_name_and_path('bHiddenInGame','bHiddenInGame')
                cs=section(u,ct,0,end)
                one(cs.get_channels_by_type(u.MovieSceneScriptingBoolChannel),'Cinematic component visibility').set_default(True)
    for role, label in roles.items():
        b = bind(label)
        if role == "cat" and name in ACTORS:
            b.tag_binding(PLAYER)
        else:
            # Visible only during the intended staging window. Let section
            # restoration or paused E1 retain control across the explicit handoff.
            vt = b.add_track(u.MovieSceneVisibilityTrack)
            vt.set_property_name_and_path("bHidden", "bHidden")
            vs = section(u, vt, 0, end)
            vc = one(vs.get_channels_by_type(u.MovieSceneScriptingBoolChannel), "Visibility channel")
            vc.set_default(True)
            if role == "maou":
                # Visibility track values mean visible, even though its bound
                # property is bHidden; the engine inverts that property.
                visible_from = 150 if name == "field" else (165 if name == "e1" else 0)
                if visible_from > 0:
                    vc.add_key(u.FrameNumber(0), False)
                vc.add_key(u.FrameNumber(visible_from), True)
                vc.add_key(u.FrameNumber(end - 1), True)
        anim[role] = b.add_track(u.MovieSceneSkeletalAnimationTrack)
    for role, start, stop, action, speed in cues:
        part = section(u, anim[role], start, stop)
        p = u.MovieSceneSkeletalAnimationParams()
        clip = clips[action]
        length = clip.get_play_length()
        rate = length*30/(stop-start) if speed == "fit" else 1.
        if speed == "end_pose":
            # Freeze source time one tick before its exclusive loop boundary.
            rate = 0.
            p.set_editor_property("first_loop_start_frame_offset", u.FrameNumber(max(0, round(length*TICKS)-1)))
        for k, v in (("animation", clip), ("play_rate", u.MovieSceneTimeWarpExtensions.make_time_warp(rate)),
                     ("skip_anim_notifiers", True), ("force_custom_mode", True)):
            p.set_editor_property(k, v)
        part.set_editor_property("params", p)
        need(part.get_editor_property("params").get_editor_property("animation") == clip and
             (part.get_start_frame(), part.get_end_frame()) == (start, stop), f"Wrong section {action}")
    for key, rows in g.get("paths", {}).items():
        relative = key == "player_delta"
        label = roles["cat"] if relative else roles.get(key, key)
        transform(u, bind(label), objects[label], rows, relative)
    for label, rows in g.get('camera_paths',{}).items():
        transform(u,bind(label),objects[label],rows,False)
    if name == "field":
        label = "Night_Lightning"
        parent = bind(label)
        component = objects[label].light_component
        child = seq.add_possessable(component)
        child.set_parent(parent)
        track = child.add_track(u.MovieSceneFloatTrack)
        track.set_property_name_and_path("Intensity", "Intensity")
        s = section(u, track, 0, end)
        curve = one(s.get_channels_by_type(u.MovieSceneScriptingFloatChannel), "Lightning curve")
        for frame, value in ((0, 0.), (125, 0.), (126, 25.), (130, 0.), (269, 0.)):
            key_value(u, curve, frame, value)
    if name in ("field", "a"):
        opening = name == "field"
        first = 0 if opening else 195
        fade = section(u, seq.add_track(u.MovieSceneFadeTrack), first, end)
        v = 0.0 if opening else 1.0
        fade.set_editor_property("fade_color", u.LinearColor(v, v, v, 1.0))
        fade.set_editor_property("fade_audio", False)
        ch = one(fade.get_channels_by_type(u.MovieSceneScriptingFloatChannel), "Camera fade channel")
        keys = [(0, 1.), (90, 1.), (120, 0.), (269, 0.)] if opening else [(195, 0.), (224, 1.)]
        for f, amount in keys:
            key_value(u, ch, f, amount)
    if name == "e1":
        need(not bindings[roles["cat"]].find_tracks_by_type(u.MovieScene3DTransformTrack),
             "E1 pawn capsule transform must be exclusively native-owned")
    need(not seq.get_spawnables(), "Unexpected spawnable")
    receipt.update(asset=folder+"/"+title, cuts=cuts, actor_paths={k: v.get_path_name() for k,v in objects.items()},
                   bindings={l: {"guid": b.get_id().export_text(), "tags": list(map(str,b.get_binding_tags()))}
                             for l,b in bindings.items()})
    return seq


def settings(u, actor):
    s = actor.get_editor_property("playback_settings")
    values = {"auto_play": False, "play_rate": 1., "start_time": 0., "random_start_time": False,
              "pause_at_end": True, "disable_movement_input": False, "disable_look_at_input": False,
              "hide_player": False, "hide_hud": False, "disable_camera_cuts": False}
    loop = s.get_editor_property("loop_count")
    loop.set_editor_property("value", 0)
    s.set_editor_property("loop_count", loop)
    for key, value in values.items():
        s.set_editor_property(key, value)
    actor.set_editor_property("playback_settings", s)
    got = actor.get_editor_property("playback_settings")
    need(all(got.get_editor_property(k) == v for k, v in values.items()) and
         got.get_editor_property("loop_count").get_editor_property("value") == 0, "Playback settings readback")


def dirty_names(u):
    io = u.EditorLoadingAndSavingUtils
    return {p.get_path_name() for p in [*io.get_dirty_map_packages(), *io.get_dirty_content_packages()]}


def place(u, g, run, check_lock):
    before_hash = g["map_sha256"].lower()
    world, actors = level(u, HALL, before_hash)
    map_file = package_path(HALL, ".umap")
    backup = read(run/"backup.json")
    need(Path(backup["source"]).resolve() == map_file.resolve() and
         backup["sha256"].lower() == before_hash and sha(Path(backup["backup"])) == before_hash,
         "Current runner's -BackupStage3 receipt must match current map")
    need(set(g["receipts"]) == set(ACTORS), "Need exactly E1, A and B receipts")
    existing = [a for group in actors.values() for a in group]
    tags = {tag for _, tag in ACTORS.values()}
    need(not any(a.get_actor_label() in {l for l,t in ACTORS.values()} or tags.intersection(map(str,a.tags))
                 for a in existing), "Production actor label/tag already in use; preserve existing placement")
    seqs = {}
    inputs = {}
    for kind in ACTORS:
        r = read(checked_file(g["receipts"][kind]))
        name, _, end, cuts, _ = SPECS[kind]
        need(r["ok"] is True and r["sequence"] == kind and r["map"] == HALL and r["map_sha256"].lower() == before_hash and
             re.fullmatch(re.escape(DEST)+r"/Run_[A-Za-z0-9_-]+/"+name, r["asset"]) and
             sha(package_path(r["asset"])) == r["asset_sha256"], f"Stale/incompatible sequence receipt: {kind}")
        seq = u.load_asset(r["asset"])
        need(isinstance(seq, u.LevelSequence) and not seq.get_spawnables() and seq.get_playback_start() == 0 and
             seq.get_playback_end() == end, f"Bad saved sequence {kind}")
        ptr = one([b for b in seq.get_bindings() if PLAYER in map(str,b.get_binding_tags())], "Expected one named live player")
        need(ptr.get_id().export_text() == r["bindings"]["S3_Player"]["guid"], "Player GUID mismatch")
        for label, path in r["actor_paths"].items():
            a = one(actors.get(label, []), f"Level actor changed: {label}")
            need(a.get_path_name() == path, f"Level actor path changed: {label}")
        for item in r["clips"].values():
            need(sha(package_path(item["asset"])) == item["sha256"], "Clip bytes changed after authoring")
        seqs[kind] = seq
        inputs[kind] = {"asset": r["asset"], "sha256": r["asset_sha256"], "player_guid": ptr.get_id().export_text(),
                        "cameras": list(dict.fromkeys(row[2] for row in cuts))}
    check_clean(u)
    check_lock()
    sub = u.get_editor_subsystem(u.EditorActorSubsystem)
    old = {a.get_path_name(): a.get_actor_transform().export_text() for a in existing}
    placed = []
    for kind, (label, tag) in ACTORS.items():
        a = sub.spawn_actor_from_class(u.LevelSequenceActor.static_class(), u.Vector(), u.Rotator())
        need(a, f"Spawn {label}")
        a.set_actor_label(label)
        a.set_editor_property("tags", [u.Name(tag)])
        a.set_editor_property("level_sequence_asset", seqs[kind])
        settings(u, a)
        need(a.get_sequence() == seqs[kind], f"Sequence asset readback {label}")
        placed.append(a.get_path_name())
    now = {a.get_path_name(): a.get_actor_transform().export_text() for a in sub.get_all_level_actors()}
    need(set(now)-set(placed) == set(old) and all(now[p] == t for p,t in old.items()), "Unexpected actor delta")
    need(dirty_names(u) == {HALL}, "Unexpected dirty packages; use dedicated OFPA handling for external actors")
    check_lock()
    need(sha(map_file) == before_hash, "Concurrent Stage3 change while staging")
    need(u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level(), "Stage3 placement save failed")
    return dict(kind="three_placed_sequence_actors", ok=True, placed=placed, sequences=inputs,
                backup=backup, map_sha256_before=before_hash, map_sha256_after=sha(map_file),
                pending=["Native director wiring and runtime possession, entry, endpoints and both branch traversals"])


def main():
    mode = os.environ.get("CATRUN_SEQUENCE_MODE", "plan")
    if mode == "plan":
        if len(sys.argv) == 3 and sys.argv[1] == "--template":
            print(json.dumps(template(sys.argv[2]), indent=2))
            return
        if len(sys.argv) == 3 and sys.argv[1] == "--check":
            issues = check_inputs(read(Path(sys.argv[2])))
            print(json.dumps({"checked_disk_inputs_only": True, "missing_or_changed": issues}, indent=2))
            if issues:
                raise SystemExit(2)
            return
        print(json.dumps(dict(mode="read_only_plan", layout=inventory()), indent=2))
        return
    need(mode in ("author", "place"), "Mode must be plan, author or place")
    import unreal as u
    run = Path(os.environ["CINESET_RUN"]).resolve(strict=True)
    need(ROOT == Path(u.Paths.project_dir()).resolve() and run.parent == ROOT/"Saved/CineSets20261202", "Wrong project/runner")
    lock = ROOT/"Saved/ClaudeParallel/editor.lock/owner.txt"
    owner = lock.read_text()
    def check_lock():
        need(owner.startswith("cine-sets cmd "+run.name+" pid=") and lock.read_text() == owner, "Runner lock changed")
    check_lock()
    out = run/"production_sequence.json"
    need(not out.exists(), "Receipt already exists")
    report = {"ok": False, "mode": mode}
    try:
        guard_path = Path(os.environ["CATRUN_SEQUENCE_GUARD"]).resolve(strict=True)
        guard_sha = os.environ["CATRUN_SEQUENCE_GUARD_SHA256"].lower()
        need(sha(guard_path) == guard_sha, "Guard changed after review")
        g = read(guard_path)
        need(g["schema"] == 1 and g["mode"] == mode and g["runner_label"] == run.name, "Guard scoped to different operation")
        report.update(guard=str(guard_path), guard_sha256=guard_sha)
        if mode == "place":
            report.update(place(u, g, run, check_lock))
        else:
            kind = g["sequence"]
            issues = check_inputs(g)
            need(not issues, json.dumps(issues, ensure_ascii=False))
            data = prepare(u, g, kind)
            title, game_map, *_ = SPECS[kind]
            folder = DEST + "/Run_" + run.name
            target = folder+"/"+title
            dest = package_path(target).parent
            need(not dest.exists() and not u.EditorAssetLibrary.does_directory_exist(folder), f"Run folder exists: {folder}")
            check_clean(u)
            check_lock()
            seq = build(u, kind, g, folder, data)
            report.update(data[-1])
            need(dirty_names(u) <= {target}, "Unexpected dirty package; abort before save")
            check_lock()
            need(not dest.exists() or not any(dest.iterdir()), "Concurrent output in isolated folder")
            need(sha(package_path(game_map, ".umap")) == g["map_sha256"].lower(), "Map changed while authoring")
            need(u.EditorAssetLibrary.save_loaded_asset(seq, False), "New sequence package save failed")
            need(sha(package_path(game_map, ".umap")) == g["map_sha256"].lower(), "Saved map protection failed")
            report.update(ok=True, kind="new_sequence_candidate", asset_sha256=sha(package_path(target)))
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        with out.open("x", encoding="utf8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("CINESET_PRODUCTION_SEQUENCE " + json.dumps({"ok": report["ok"], "receipt": str(out)}))


if __name__ == "__main__":
    main()
