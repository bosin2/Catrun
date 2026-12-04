"""2026-12-02: lower BP_S3Polish_Presenter.OutsideGround below the elevator dock pit.

The Stage3 arrival cabin starts 120 cm under the dock (z=0) and rises; the plane at z=-8 sliced the cabin and stood in for
its floor. Only the OutsideGround relative Z changes (default -190, env S3P_GROUND_Z). Same value is recorded in
fix_presenter_20261126b.py 'ground_loc'. Run with UnrealEditor-Cmd -run=pythonscript after backing up the BP.
Also reports whether the Stage3 level instance overrides the component location (map is not modified)."""
import json, os, traceback
import unreal as u

Z = float(os.environ.get('S3P_GROUND_Z', '-190'))
BPP = '/Game/Environment/Stage3/Polish_20261126/BP_S3Polish_Presenter'
OUT = u.Paths.project_saved_dir() + 'ElevatorFloor/lower_outside_ground.json'
R = {'z': Z}
try:
    bp = u.load_asset(BPP)
    sub = u.get_engine_subsystem(u.SubobjectDataSubsystem)
    g = None
    for h in sub.k2_gather_subobject_data_for_blueprint(bp):
        o = u.SubobjectDataBlueprintFunctionLibrary.get_object(u.SubobjectDataBlueprintFunctionLibrary.get_data(h))
        if o is not None and o.get_name().replace('_GEN_VARIABLE', '') == 'OutsideGround': g = o
    assert g is not None, 'OutsideGround not found'
    before = g.get_editor_property('relative_location'); R['before'] = list(before.to_tuple())
    g.set_editor_property('relative_location', u.Vector(before.x, before.y, Z))
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    assert u.EditorAssetLibrary.save_loaded_asset(bp, False)
    R['after'] = list(g.get_editor_property('relative_location').to_tuple())
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
    inst = []
    for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
        if a.get_class().get_name().startswith('BP_S3Polish_Presenter'):
            for c in a.get_components_by_class(u.StaticMeshComponent):
                if c.get_name() == 'OutsideGround':
                    inst.append({'actor': a.get_actor_label(), 'actor_loc': list(a.get_actor_location().to_tuple()),
                                 'rel': list(c.get_editor_property('relative_location').to_tuple()), 'world': list(c.get_world_location().to_tuple())})
    R['instances'] = inst
    R['dirty_maps'] = [p.get_name() for p in u.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
    R['ok'] = True
except Exception:
    R['ok'] = False; R['error'] = traceback.format_exc()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, 'w', encoding='utf8').write(json.dumps(R, indent=1))
print('FLOORPROBE_DONE', json.dumps(R)[:600])
