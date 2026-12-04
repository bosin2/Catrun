"""Read-only: list every primitive in Stage3 whose bounds cover the elevator dock pit (x 50..250, y 70..320) near floor height.
Writes Saved/ElevatorFloor/dock_floor_probe.json. Saves nothing."""
import unreal as u, json
from pathlib import Path
OUT = Path(u.Paths.project_saved_dir())/'ElevatorFloor'/'dock_floor_probe.json'
LE = u.get_editor_subsystem(u.LevelEditorSubsystem); AC = u.get_editor_subsystem(u.EditorActorSubsystem)
assert LE.load_level('/Game/Maps/Stage3')
PTS = [(150, 170), (70, 100), (230, 300), (150, 80), (60, 260)]
R = {'hits': []}
for a in AC.get_all_level_actors():
    for c in a.get_components_by_class(u.PrimitiveComponent):
        o, e, _ = u.SystemLibrary.get_component_bounds(c)
        if o.z+e.z < -150 or o.z-e.z > 20: continue
        cover = [p for p in PTS if o.x-e.x <= p[0] <= o.x+e.x and o.y-e.y <= p[1] <= o.y+e.y]
        if not cover: continue
        row = {'actor': a.get_actor_label(), 'path': a.get_path_name(), 'class': a.get_class().get_name(), 'comp': c.get_name(), 'cclass': c.get_class().get_name(),
               'min': [round(v, 2) for v in (o-e).to_tuple()], 'max': [round(v, 2) for v in (o+e).to_tuple()], 'covers': cover,
               'visible': c.is_visible(), 'hidden_in_game': c.get_editor_property('hidden_in_game'), 'actor_hidden': a.get_editor_property('hidden'),
               'tags': [str(t) for t in a.tags], 'collision': str(c.get_collision_enabled()),
               'loc': [round(v, 2) for v in a.get_actor_location().to_tuple()], 'rot': [round(v, 3) for v in a.get_actor_rotation().to_tuple()],
               'scale': [round(v, 4) for v in a.get_actor_scale3d().to_tuple()]}
        if isinstance(c, u.StaticMeshComponent) and c.static_mesh:
            row['mesh'] = c.static_mesh.get_path_name()
        if isinstance(c, u.InstancedStaticMeshComponent):
            row['instances'] = c.get_instance_count()
            inst = []
            for i in range(c.get_instance_count()):
                t = c.get_instance_transform(i, True); l = t.translation
                if -50 <= l.x <= 350 and 0 <= l.y <= 400: inst.append([i, [round(v, 2) for v in l.to_tuple()]])
            row['instances_near'] = inst[:50]
        R['hits'].append(row)
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf8')
print('FLOORPROBE_DONE', len(R['hits']))
