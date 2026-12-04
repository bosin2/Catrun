"""Read actual saved ground bindings/graph/light inputs. No rendering, mutation or package save."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
paths=list((ROOT/'Content/Cinematics/Sets/CineField').rglob('*.uasset'))+[ROOT/'Content/Maps/Cinematic/Cine_Field.umap']
before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
r={'ok':False,'packages_saved':0}
def path(x):return x.get_path_name() if x else None
try:
    assert (ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets cmd '+RUN.name+' pid=')
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Cinematic/Cine_Field')
    actors=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    ground,=[a for a in actors if a.get_actor_label()=='Field_Ground']
    mi=ground.static_mesh_component.get_material(0);assert isinstance(mi,u.MaterialInstanceConstant)
    m=mi.get_editor_property('parent');assert isinstance(m,u.Material)
    ML=u.MaterialEditingLibrary
    r['ground']={'instance':path(mi),'parent':path(m),'tint':list(ML.get_material_instance_vector_parameter_value(mi,'Tint').to_tuple()),
      'roughness':ML.get_material_instance_scalar_parameter_value(mi,'Roughness'),
      'scalar_parameters':list(map(str,ML.get_scalar_parameter_names(m))),
      'vector_parameters':list(map(str,ML.get_vector_parameter_names(m)))}
    r['property_inputs']={}
    for name in ('MP_BASE_COLOR','MP_ROUGHNESS','MP_SPECULAR','MP_METALLIC','MP_EMISSIVE_COLOR','MP_NORMAL'):
        node=ML.get_material_property_input_node(m,getattr(u.MaterialProperty,name))
        r['property_inputs'][name]={'node':path(node),'class':node.get_class().get_name() if node else None}
    r['expressions']=[]
    for node in ML.get_material_expressions(m):
        row={'path':path(node),'class':node.get_class().get_name()}
        if isinstance(node,(u.MaterialExpressionScalarParameter,u.MaterialExpressionVectorParameter)):
            v=node.get_editor_property('default_value')
            row.update(parameter=str(node.get_editor_property('parameter_name')),default=list(v.to_tuple()) if hasattr(v,'to_tuple') else v)
        if isinstance(node,u.MaterialExpressionMultiply):
            # FExpressionInput A/B are protected in Python. The editor library reads
            # the actual saved connections without changing the material graph.
            row['input_nodes']=[path(x) for x in ML.get_inputs_for_material_expression(m,node)]
        r['expressions'].append(row)
    r['lights']=[]
    for a in actors:
        if not a.get_actor_label().startswith(('Night_','Day_','Lantern')):continue
        for c in a.get_components_by_class(u.LightComponentBase):
            row={'actor':a.get_actor_label(),'component':path(c),'class':c.get_class().get_name(),
                 'visible':c.is_visible(),'hidden':a.get_editor_property('hidden'),'intensity':c.get_editor_property('intensity')}
            for prop in ('specular_scale','indirect_lighting_intensity','volumetric_scattering_intensity','attenuation_radius'):
                try:row[prop]=c.get_editor_property(prop)
                except Exception:pass
            r['lights'].append(row)
    r['dirty']=[p.get_path_name() for p in (*u.EditorLoadingAndSavingUtils.get_dirty_content_packages(),*u.EditorLoadingAndSavingUtils.get_dirty_map_packages())]
    assert not r['dirty'];r['ok']=True
except Exception:r['error']=traceback.format_exc()
finally:
    r['protected_unchanged']=all(Path(p).is_file() and hashlib.sha256(Path(p).read_bytes()).hexdigest()==v for p,v in before.items())
    r['ok']=r['ok'] and r['protected_unchanged']
    (RUN/'ground_graph.json').write_text(json.dumps(r,indent=2),encoding='utf8')
    print('CINESET_GROUND_GRAPH',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','preservation failed'))
