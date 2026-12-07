"""Render check for the sleeping Maou + blanket. Run inside a rendering editor:
UnrealEditor Catrun.uproject <map> -RenderOffscreen -d3d12 -ExecCmds="py <this>" ; env MAOUBED_OUT, MAOUBED_TAG"""
import math, os
import unreal as u
OUT = os.environ.get("MAOUBED_OUT", "D:/Catrun/Saved/MaouBedSwap20261207/captures")
TAG = os.environ.get("MAOUBED_TAG", "map")
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
SHOTS = {  # name: (loc, target or [pitch,yaw], fov, ev)
    "menu": ((166.5, -283.2, 181.5), (-27, 71), 90, 0.0),
    "foot": ((-40, -330, 260), (230, -250, 85), 50, 2.0),
    "side": ((230, -60, 260), (240, -250, 80), 55, 2.0),
    "quarter": ((-150, -650, 650), (210, -250, 80), 45, 1.5),
    "catwake": ((121, -167, 120), (175, -230, 100), 70, 1.5),
    "face": ((270, -250, 180), (304, -250, 92), 22, 2.0),
}
state = {"n": 0}


def capture():
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    for a in ACT.get_all_level_actors():
        if a.get_actor_label() in ("BP_Cat_Player",):
            l = a.get_actor_location()
            hits = u.SystemLibrary.line_trace_single(world, l, l - u.Vector(0, 0, 200), u.TraceTypeQuery.TRACE_TYPE_QUERY1,
                                                     False, [a], u.DrawDebugTrace.NONE, True)
            print("CATTRACE", l, hits.to_tuple()[4] if hits else None)
    rt = u.RenderingLibrary.create_render_target2d(world, 1280, 720, u.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
    for name, (loc, tgt, fov, ev) in SHOTS.items():
        if len(tgt) == 3:
            d = [tgt[i] - loc[i] for i in range(3)]
            rot = (math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))), math.degrees(math.atan2(d[1], d[0])))
        else:
            rot = tgt
        cap = ACT.spawn_actor_from_class(u.SceneCapture2D, u.Vector(*loc), u.Rotator(0, rot[0], rot[1]))
        sc = cap.capture_component2d
        sc.set_editor_property("texture_target", rt)
        sc.set_editor_property("capture_source", u.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
        sc.set_editor_property("fov_angle", fov)
        pp = sc.get_editor_property("post_process_settings")
        pp.set_editor_property("override_auto_exposure_bias", True)
        pp.set_editor_property("auto_exposure_bias", ev)
        sc.set_editor_property("post_process_settings", pp)
        sc.capture_scene()
        u.RenderingLibrary.export_render_target(world, rt, OUT, TAG + "_" + name + ".png")
        ACT.destroy_actor(cap)
    print("MAOUBED_CAPTURED", TAG)


def tick(dt):
    state["n"] += 1
    if state["n"] == 240:  # let shaders/anim settle
        try:
            capture()
        finally:
            u.unregister_slate_post_tick_callback(state["h"])
            u.SystemLibrary.quit_editor()


state["h"] = u.register_slate_post_tick_callback(tick)
