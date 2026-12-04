"""Film-mode capture of LS_Opening_Field at chosen frames (D3D12, no package writes).
env DESK_FILM_CFG -> {"sequence": "/Game/...", "frames": [..], "res": [w,h]}"""
import json, os, struct, time, traceback
from pathlib import Path
import unreal as u

RUN = Path(os.environ["CINESET_RUN"])
CFG = json.loads(Path(os.environ["DESK_FILM_CFG"]).read_text(encoding="utf-8"))
FR = CFG["frames"]
W, H = CFG.get("res", [1920, 1080])
S = {"start": time.monotonic(), "phase": "boot", "last": None, "rows": [], "i": 0}
R = {"sequence": CFG["sequence"]}


def finish(err=None):
    if S.get("done"):
        return
    S["done"] = True
    R.update(error=err, rows=S["rows"], ok=err is None and len(S["rows"]) == len(FR))
    (RUN / "film.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
    print("CINESET_DESK_FILM", R["ok"])
    u.unregister_slate_post_tick_callback(S["h"])
    u.SystemLibrary.quit_editor()


def tick(dt):
    try:
        assert time.monotonic() - S["start"] < 1200, "timeout"
        w = next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith("Default__") and i.get_world()), None)
        if not w:
            return
        pc = u.GameplayStatics.get_player_controller(w, 0)
        if not pc:
            return
        g = u.GameplayStatics.get_time_seconds(w)
        if g == S["last"]:
            return
        S["last"] = g
        if S["phase"] == "boot":
            if g < 4:
                return
            seq = u.load_asset(CFG["sequence"])
            st = u.MovieSceneSequencePlaybackSettings()
            st.set_editor_property("disable_camera_cuts", False)
            player, actor = u.LevelSequencePlayer.create_level_sequence_player(w, seq, st)
            u.SystemLibrary.execute_console_command(w, "r.SetRes %dx%dw" % (W, H), pc)
            for a in u.GameplayStatics.get_all_actors_of_class(w, u.SkeletalMeshActor):
                c = a.skeletal_mesh_component
                c.set_editor_property("visibility_based_anim_tick_option", u.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
            player.play()
            player.pause()
            S.update(player=player, phase="set")
            return
        if S["phase"] == "set":
            f = FR[S["i"]]
            p = u.MovieSceneSequencePlaybackParams()
            p.set_editor_property("frame", u.FrameTime(u.FrameNumber(int(f))))
            p.set_editor_property("position_type", u.MovieScenePositionType.FRAME)
            p.set_editor_property("update_method", u.UpdatePositionMethod.SCRUB)
            S["player"].set_playback_position(p)
            S.update(phase="settle", since=g)
            return
        if S["phase"] == "settle" and g - S["since"] >= 0.6:
            f = FR[S["i"]]
            path = RUN / ("f%04d.png" % f)
            vt = pc.get_view_target()
            S["rows"].append({"frame": f, "path": str(path), "view_target": vt.get_actor_label() if vt else None})
            u.SystemLibrary.execute_console_command(w, 'HighResShot 1 filename="%s"' % str(path).replace("\\", "/"), pc)
            S.update(phase="capture", since=g)
        elif S["phase"] == "capture" and g - S["since"] >= 0.4:
            path = Path(S["rows"][-1]["path"])
            raw = path.read_bytes() if path.is_file() else b""
            if not (raw.startswith(b"\x89PNG") and raw.endswith(b"IEND\xaeB`\x82")):
                return
            S["rows"][-1]["size"] = struct.unpack(">II", raw[16:24])
            S["i"] += 1
            if S["i"] == len(FR):
                finish()
                return
            S["phase"] = "set"
    except Exception:
        finish(traceback.format_exc())


S["h"] = u.register_slate_post_tick_callback(tick)
