"""Read-only dimensions/materials for the already documented H1 upper-hall gaps."""
import json
import os
from pathlib import Path
import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
LE = u.get_editor_subsystem(u.LevelEditorSubsystem)
ACT = u.get_editor_subsystem(u.EditorActorSubsystem)
assert LE.load_level('/Game/Maps/Stage3')
rows = []
for actor in ACT.get_all_level_actors():
    name = actor.get_actor_label()
    if not any(word in name.lower() for word in ('wall', 'gate', 'arch', 'pillar', 'column', 'ceiling')):
        continue
    origin, extent = actor.get_actor_bounds(False, False)
    if not (-1900 < origin.x < 1400 and -4850 < origin.y < -2400):
        continue
    meshes = []
    for component in actor.get_components_by_class(u.StaticMeshComponent):
        mesh = component.static_mesh
        if mesh:
            meshes.append({'component': component.get_name(), 'mesh': mesh.get_path_name(),
                           'materials': [component.get_material(i).get_path_name() if component.get_material(i) else None
                                         for i in range(component.get_num_materials())]})
    rows.append({'name': name, 'class': actor.get_class().get_path_name(),
                 'transform': actor.get_actor_transform().export_text(),
                 'origin': list(origin.to_tuple()), 'extent': list(extent.to_tuple()), 'meshes': meshes})
RUN.mkdir(parents=True, exist_ok=True)
(RUN / 'hall_fill_probe.json').write_text(json.dumps({'actors': rows, 'count': len(rows)}, ensure_ascii=False, indent=1), encoding='utf8')
print('CINESET_HALL_PROBE_OK', len(rows))
