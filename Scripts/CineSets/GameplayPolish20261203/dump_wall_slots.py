"""Read-only material evidence callable from an existing game fixture."""
import json
from pathlib import Path
import unreal as u
def collect(world,output):
    wall=next(a for a in u.GameplayStatics.get_all_actors_of_class(world,u.Actor) if a.get_actor_label()=='S3_Wall_0003')
    c=wall.get_component_by_class(u.StaticMeshComponent)
    report={'actor':wall.get_actor_label(),'component':c.get_path_name(),'slots':[]}
    def prop(obj,name):
        try:
            value=obj.get_editor_property(name)
            return value if isinstance(value,(bool,float,int,str)) else str(value)
        except Exception as e:return {'unavailable':str(e)}
    report['custom_primitive_data']=prop(c,'custom_primitive_data')
    center,extent=wall.get_actor_bounds(False,False)
    report['actor_bounds']={'center':list(center.to_tuple()),'extent':list(extent.to_tuple())}
    report['component_bounds']={k:prop(c,k) for k in ('bounds_scale','use_attach_parent_bound','visible','hidden_in_game')}
    for i in range(c.get_num_materials()):
        mi=c.get_material(i);parent=mi.get_base_material()
        row={'slot':i,'instance':mi.get_path_name(),'parent':parent.get_path_name(),
             'parent_clip':prop(parent,'opacity_mask_clip_value'),'parent_blend_mode':prop(parent,'blend_mode'),
             'parent_dithered_lod_transition':prop(parent,'dithered_lod_transition')}
        try:
            overrides=mi.get_editor_property('base_property_overrides')
            row['overrides']={k:prop(overrides,k) for k in ('override_blend_mode','blend_mode','override_opacity_mask_clip_value','opacity_mask_clip_value')}
        except Exception as e:row['overrides_error']=str(e)
        for key in ('scalar_parameter_values','vector_parameter_values'):row[key]=prop(mi,key)
        try:
            ml=u.MaterialEditingLibrary
            opacity=ml.get_material_property_input_node(parent,u.MaterialProperty.MP_OPACITY_MASK)
            row['opacity_output']=opacity.get_path_name() if opacity else None
            expressions=ml.get_material_expressions(parent)
            row['graph']=[]
            for node in expressions:
                kind=node.get_class().get_name()
                if not any(k in kind for k in ('Custom','MaterialFunctionCall','ScalarParameter','VectorParameter')):continue
                n={'name':node.get_name(),'class':kind,'inputs':[x.get_name() if x else None for x in ml.get_inputs_for_material_expression(parent,node)]}
                if 'MaterialExpressionCustom'==kind:n['code']=prop(node,'code')
                if 'Parameter' in kind:
                    n.update({k:prop(node,k) for k in ('parameter_name','default_value','use_custom_primitive_data','primitive_data_index')})
                if 'MaterialFunctionCall' in kind:
                    n.update({k:prop(node,k) for k in ('material_function','function_inputs','function_outputs')})
                row['graph'].append(n)
        except Exception as e:row['editor_graph_unavailable']=str(e)
        report['slots'].append(row)
    try:
        function=u.load_asset('/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA')
        report['engine_dither_function']={k:prop(function,k) for k in ('function_expressions','description','state_id')}
        # UE5.8 stores expressions under editor-only data, accessible through
        # ObjectIterator even when the function's legacy property is absent.
        report['engine_dither_nodes']=[]
        for node in u.ObjectIterator(u.MaterialExpression):
            if not node.get_path_name().startswith(function.get_path_name().split('.')[0]+'.'):continue
            kind=node.get_class().get_name()
            if not any(x in kind for x in ('FunctionInput','Custom','Constant','Multiply','Add')):continue
            report['engine_dither_nodes'].append({'path':node.get_path_name(),'class':kind,
                **{k:prop(node,k) for k in ('input_name','preview_value','use_preview_value_as_default','code','const_a','const_b','r')}})
    except Exception as e:report['engine_function_unavailable']=str(e)
    Path(output).write_text(json.dumps(report,indent=2),encoding='utf8')
    return report
