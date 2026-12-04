"""Desk: fill the bare clearing around the kneel-hug spot with dense grass clumps.
Builds one merged StaticMesh from SM_FieldGrass_FrameClump copies (GeometryScript) in a new folder and
adds one new StaticMeshActor 'Field_Grass_DeskFill' to Cine_Field (map backed up first). Nothing existing is edited."""
import hashlib, json, math, os, random, shutil, traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ["CINESET_RUN"]).resolve()
MAP = "/Game/Maps/Cinematic/Cine_Field"
MAP_FILE = ROOT / "Content/Maps/Cinematic/Cine_Field.umap"
EXPECT_MAP = os.environ.get("DESK_GRASS_EXPECT", "38ddba16e93c77f4beee21aacaf2d0f94d0677a9e96e2c566ed42adbb8d16bcc")
# low ground cameras (C03 cat-eye CU, C04 sweep) -> keep a sight lane to the cat at the origin
LANES = [(156.0, -52.0), (90.0, -60.0)]
SRC = "/Game/Cinematics/Sets/CineField/FieldRefine20261203/Run_20261203_014814_ec2c7927/SM_FieldGrass_FrameClump"
DEST = "/Game/Cinematics/Sets/CineField/DeskGrass20261203/" + RUN.name + "/SM_FieldGrass_DeskFill"
LABEL = "Field_Grass_DeskFill"
CENTER = (-26.0, -4.0)
COUNT, RADIUS = 2200, 300.0
CAT_CLEAR, CAT_SHORT = 12.0, 50.0
R = {"ok": False, "dest": DEST}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def seg_dist(px, py, ax, ay):
    # distance from (px,py) to the segment camera(ax,ay) -> cat(0,0), extended 40cm behind the camera
    L = math.hypot(ax, ay)
    dx, dy = -ax / L, -ay / L
    t = max(-40.0, min(L, (px - ax) * dx + (py - ay) * dy))
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t)) - (10.0 + 0.3 * max(t, 0.0))


def main():
    assert sha(MAP_FILE) == EXPECT_MAP, "Cine_Field changed"
    assert not u.EditorAssetLibrary.does_asset_exist(DEST)
    bk = RUN / "backup"
    bk.mkdir()
    shutil.copy2(MAP_FILE, bk / "Cine_Field.umap")
    assert sha(bk / "Cine_Field.umap") == EXPECT_MAP
    R["backup"] = str(bk / "Cine_Field.umap")

    src = u.load_asset(SRC)
    clump, res = u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
        src, u.new_object(u.DynamicMesh), u.GeometryScriptCopyMeshFromAssetOptions(), u.GeometryScriptMeshReadLOD())
    assert res == u.GeometryScriptOutcomePins.SUCCESS
    R["clump_tris"] = clump.get_triangle_count()
    # FrameClump verts are baked at their world spot (actor sits at 0,0,0): recentre XY, base to z=0
    bb = u.GeometryScript_MeshQueries.get_mesh_bounding_box(clump)
    off = u.Vector(-(bb.min.x + bb.max.x) / 2, -(bb.min.y + bb.max.y) / 2, -bb.min.z)
    u.GeometryScript_MeshTransforms.translate_mesh(clump, off)
    R["clump_offset"] = [off.x, off.y, off.z]
    dm = u.new_object(u.DynamicMesh)
    rng = random.Random(20261203)
    placed = 0
    while placed < COUNT:
        # area-uniform disc, slightly denser toward the centre
        rr = RADIUS * (rng.random() ** 0.62)
        th = rng.random() * math.tau
        x, y = CENTER[0] + rr * math.cos(th), CENTER[1] + rr * math.sin(th)
        dc = math.hypot(x, y)  # cat sits at the world origin
        if dc < CAT_CLEAR:
            continue
        s_xy = rng.uniform(1.3, 2.4)
        s_z = rng.uniform(1.1, 2.1)
        if dc < CAT_SHORT:
            s_z *= 0.55
        lane = min(seg_dist(x, y, cx, cy) for cx, cy in LANES) - 8.8 * s_xy  # clump blade reach
        if lane < 0.0:
            s_z = min(s_z, 0.32)  # short carpet under the low lenses (~9cm)
        elif lane < 30.0:
            s_z = min(s_z, 0.6)
        xf = u.Transform(location=u.Vector(x, y, -1.5), rotation=u.Rotator(rng.uniform(-6, 6), rng.uniform(-6, 6), rng.uniform(0, 360)),
                         scale=u.Vector(s_xy, s_xy, s_z))
        u.GeometryScript_MeshEdits.append_mesh(dm, clump, xf, True)
        placed += 1
    R["tris"] = dm.get_triangle_count()
    opts = u.GeometryScriptCreateNewStaticMeshAssetOptions()
    for k, v in {"enable_recompute_normals": False, "enable_recompute_tangents": True, "enable_nanite": False, "enable_collision": False}.items():
        opts.set_editor_property(k, v)
    out = u.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dm, DEST, opts)
    mesh, = [o for o in (out if isinstance(out, tuple) else (out,)) if isinstance(o, u.StaticMesh)]
    mesh.set_material(0, src.get_material(0))
    assert u.EditorAssetLibrary.save_loaded_asset(mesh, False)

    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level(MAP)
    acts = u.get_editor_subsystem(u.EditorActorSubsystem)
    old = [a for a in acts.get_all_level_actors() if a.get_actor_label() == LABEL]
    a = old[0] if old else acts.spawn_actor_from_class(u.StaticMeshActor, u.Vector(0, 0, 0), u.Rotator(0, 0, 0))
    R["replaced_mesh"] = a.static_mesh_component.static_mesh.get_path_name() if old else None
    c = a.static_mesh_component
    c.set_static_mesh(mesh)
    c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
    c.set_editor_property("generate_overlap_events", False)
    c.set_editor_property("can_ever_affect_navigation", False)
    c.set_editor_property("cast_shadow", False)
    a.set_actor_enable_collision(False)
    a.set_actor_label(LABEL)
    a.set_folder_path("FieldRefinement")
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level()
    R["map_after"] = sha(MAP_FILE)
    R["ok"] = True


try:
    main()
except Exception:
    R["error"] = traceback.format_exc()
(RUN / "grass_fill.json").write_text(json.dumps(R, indent=1), encoding="utf-8")
print("CINESET_DESK_GRASS", R["ok"])
