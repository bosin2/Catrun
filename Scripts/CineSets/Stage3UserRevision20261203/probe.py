"""Read the current Stage3 layout and presentation; never save a package."""
import hashlib
import json
import os
from pathlib import Path
import unreal as u

root = Path(u.Paths.project_dir()).resolve()
run = Path(os.environ['CINESET_RUN']).resolve()
source = root/'Content/Maps/Stage3.umap'
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = digest(source)
assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
def vec(value):
    return list(value.to_tuple())
def prop(obj, name):
    try:
        value = obj.get_editor_property(name)
        if isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, u.Vector):
            return vec(value)
        if isinstance(value, u.Object):
            return value.get_path_name()
        return str(value)
    except Exception:
        return None

rows = []
for actor in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors():
    origin, extent = actor.get_actor_bounds(False)
    row = dict(label=actor.get_actor_label(), path=actor.get_path_name(),
               type=actor.get_class().get_path_name(), location=vec(actor.get_actor_location()),
               rotation=vec(actor.get_actor_rotation()), scale=vec(actor.get_actor_scale3d()),
               origin=vec(origin), extent=vec(extent), tags=list(map(str, actor.tags)), components=[])
    for c in actor.get_components_by_class(u.SceneComponent):
        item = dict(name=c.get_name(), type=c.get_class().get_path_name(),
                    location=vec(c.get_world_location()), tags=list(map(str,c.component_tags)))
        if isinstance(c, u.PrimitiveComponent):
            co, ce, radius = u.SystemLibrary.get_component_bounds(c)
            item.update(origin=vec(co), extent=vec(ce), collision=str(c.get_collision_enabled()),
                        visibility_response=str(c.get_collision_response_to_channel(u.CollisionChannel.ECC_VISIBILITY)),
                        pawn_response=str(c.get_collision_response_to_channel(u.CollisionChannel.ECC_PAWN)))
        if isinstance(c, u.StaticMeshComponent):
            item['mesh'] = c.static_mesh.get_path_name() if c.static_mesh else None
        if isinstance(c, u.TextRenderComponent):
            item['text'] = str(c.get_editor_property('text'))
        if isinstance(c, u.WidgetComponent):
            item['widget_class'] = prop(c,'widget_class')
        row['components'].append(item)
    if any(s.lower() in (row['label']+' '+row['type']).lower() for s in ('candle','basket','seal','device','gate','door','objective','route','portal')):
        row['properties'] = {k:v for k in ('HiddenPoint','ExitPoint','StageIndex','DeviceIndex','InteractionRadius','PatrolPoints','PatrolRoute','SightRadius','SightAngle','ExitDirection','ReleaseDistance') if (v:=prop(actor,k)) is not None}
    rows.append(row)
report = dict(ok=digest(source)==before, map_sha256=before, actors=rows,
              dirty_maps=[p.get_path_name() for p in u.EditorLoadingAndSavingUtils.get_dirty_map_packages()],
              packages_saved=0)
(run/'stage3_layout.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
assert report['ok']
print('STAGE3_USER_REVISION_PROBE',len(rows))
