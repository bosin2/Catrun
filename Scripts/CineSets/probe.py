"""Read-only probe for the opening/ending set work. Saves nothing.
Writes CINESET_RUN/probe.json: cat mesh/anims, GeometryScript availability, Stage3 actor dump."""
import json
import os
import traceback
from pathlib import Path

import unreal as u

RUN = Path(os.environ['CINESET_RUN'])
EAL = u.EditorAssetLibrary
out = {}


def v3(p):
    return [round(p.x, 1), round(p.y, 1), round(p.z, 1)]


try:
    cls = u.load_class(None, '/Game/Characters/BlackCat/Blueprints/BP_Cat.BP_Cat_C')
    cdo = u.get_default_object(cls)
    mesh = cdo.get_editor_property('mesh')
    out['cat'] = {'class': cls.get_path_name(), 'mesh': str(mesh.get_editor_property('skeletal_mesh_asset').get_path_name() if mesh.get_editor_property('skeletal_mesh_asset') else None),
                  'mesh_rel_loc': v3(mesh.get_editor_property('relative_location')),
                  'mesh_rel_rot': str(mesh.get_editor_property('relative_rotation')), 'mesh_rel_yaw': mesh.get_editor_property('relative_rotation').yaw,
                  'mesh_rel_scale': v3(mesh.get_editor_property('relative_scale3d')),
                  'capsule_half': cdo.get_editor_property('capsule_component').get_editor_property('capsule_half_height'),
                  'anim_class': str(mesh.get_editor_property('anim_class').get_path_name() if mesh.get_editor_property('anim_class') else None)}
    out['cat_anims'] = [a for a in EAL.list_assets('/Game/Characters/BlackCat', recursive=True) if 'Anim' in a or 'AN_' in a or 'AS_' in a][:200]
    out['geometry_script'] = {n: hasattr(u, n) for n in ('GeometryScript_Primitives', 'GeometryScript_MeshDeformers', 'GeometryScript_AssetUtils',
                                                         'GeometryScript_MeshTransforms', 'GeometryScript_MeshBasicEdits', 'GeometryScript_MeshNormals',
                                                         'GeometryScript_MeshUVs', 'GeometryScript_VertexColors', 'DynamicMesh', 'GeometryScript_MeshMaterialFunctions')}
    out['demonking'] = EAL.list_assets('/Game/Characters/DemonKing/Meshes', recursive=True)
    out['lantern'] = [p for p in ('/Game/Environment/ElevatorTransition/Meshes/SM_E23_LanternBody', '/Game/Environment/Stage3/Overnight_20261126/Meshes/SM_S3_GuardLantern') if EAL.does_asset_exist(p)]
    out['engine_assets'] = {p: EAL.does_asset_exist(p) for p in ('/Engine/BasicShapes/Cube', '/Engine/BasicShapes/Sphere', '/Engine/BasicShapes/Cylinder', '/Engine/BasicShapes/Plane',
                                                              '/Engine/BasicShapes/BasicShapeMaterial', '/Engine/EngineMaterials/DefaultMaterial',
                                                              '/Engine/Functions/Engine_MaterialFunctions01/WorldPositionOffset/SimpleGrassWind')}
    le = u.get_editor_subsystem(u.LevelEditorSubsystem)
    assert le.load_level('/Game/Maps/Stage3')
    acts = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    rows = []
    for a in acts:
        try:
            o, e = a.get_actor_bounds(False, False)
            rows.append({'label': a.get_actor_label(), 'class': a.get_class().get_name(), 'folder': str(a.get_folder_path()),
                         'loc': v3(a.get_actor_location()), 'rot': [round(x, 1) for x in (a.get_actor_rotation().pitch, a.get_actor_rotation().yaw, a.get_actor_rotation().roll)],
                         'bo': v3(o), 'be': v3(e), 'hidden': a.is_hidden_ed(), 'hig': a.get_editor_property('hidden'),
                         'tags': [str(t) for t in a.tags]})
        except Exception as ex:
            rows.append({'label': a.get_name(), 'err': str(ex)})
    out['stage3_count'] = len(rows)
    (RUN / 'stage3_actors.json').write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding='utf8')
    ws = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world().get_world_settings()
    out['stage3_gamemode'] = str(ws.get_editor_property('default_game_mode'))
    print('CINESET_PROBE_OK', len(rows))
except Exception:
    out['error'] = traceback.format_exc()
    print('CINESET_PROBE_FAIL', out['error'])
(RUN / 'probe.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda o: list(o) if hasattr(o, "__iter__") else str(o)), encoding='utf8')
