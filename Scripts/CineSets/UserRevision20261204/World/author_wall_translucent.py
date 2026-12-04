"""Fresh lit translucent copies only. No Stage3 map or existing material saves."""
import re,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
ML=u.MaterialEditingLibrary
DEST='/Game/Environment/Stage3/UserRevision20261204/Run_wall_uniform01'
HIT='if(Hit && Exit>2.0 && Enter<=Exit) return 0.1;'
SURFACE=('BASE_COLOR','NORMAL','TANGENT','METALLIC','SPECULAR','ROUGHNESS','EMISSIVE_COLOR','WORLD_POSITION_OFFSET','AMBIENT_OCCLUSION')
def surface(material):
    result={}
    for name in SURFACE:
        prop=getattr(u.MaterialProperty,'MP_'+name);node=ML.get_material_property_input_node(material,prop)
        result[name]=[node.get_name() if node else None,str(ML.get_material_property_input_node_output_name(material,prop)) if node else None]
    return result
def custom_node(material):
    found=[n for n in ML.get_material_expressions(material) if isinstance(n,u.MaterialExpressionCustom) and HIT in str(n.get_editor_property('code'))]
    need(len(found)==1,'Expected one camera-AABB predicate: '+material.get_path_name());return found[0]
R={'ok':False,'map_saved':False,'originals_saved':False,'dest':DEST,'opacity':0.1,'transparency':0.9,'parents':[],'mapping':{},'uses':[],'asset_hashes':{}}
try:
    need(RUN.name=='wall_uniform01' and os.environ.get('CINESET_FRESH_PACKAGE_ROOT')==DEST,'Exact fresh-package runner declaration required')
    need(not EA.does_directory_exist(DEST),'Fresh material destination required')
    need(not dirty(),'Pre-existing dirty packages')
    before=snapshot();R['protected_count']=len(before)
    need(u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3'),'Load Stage3')
    need(not dirty(),'Stage3 load dirtied packages');state=signature()
    parents={};materials={}
    known=read(ROOT/'Saved/CineSets20261202/wall_opacity01/wall_opacity.json')
    allowed={r['material'] for r in known['changed']}|set(known.get('already_correct',[]))
    need(len(allowed)==13,'Expected original thirteen cutaway parents')
    for a in actors():
        for c in a.get_components_by_class(u.PrimitiveComponent):
            for slot in range(c.get_num_materials()):
                mat=c.get_material(slot)
                if not mat:continue
                parent=mat.get_base_material()
                if not parent or parent.get_path_name() not in allowed:continue
                need(not EA.get_metadata_tag(mat,'Stage3InteractiveOwner'),'Interactive material excluded')
                parents[parent.get_path_name()]=parent;materials[mat.get_path_name()]=mat
                R['uses'].append({'actor':a.get_actor_label(),'actor_name':a.get_name(),'component':c.get_name(),'slot':slot,'old':mat.get_path_name()})
    need(len(parents)==13,'Live parent inventory differs')
    parent_map={}
    for path,source in sorted(parents.items()):
        source_node=custom_node(source);old_code=str(source_node.get_editor_property('code'))
        need(source.get_editor_property('blend_mode')==u.BlendMode.BLEND_MASKED,'Expected existing masked material')
        backup(disk(source));dest=DEST+'/M_Uniform_'+source.get_name().removeprefix('M_Cutaway_')
        mat=EA.duplicate_asset(path,dest);need(mat,'Material duplicate failed');node=custom_node(mat)
        code,count=re.subn(r'if\s*\(\s*World\.z\s*<\s*24(?:\.0)?\s*\)\s*return\s+1(?:\.0)?\s*;', '',old_code)
        need(count==1,'Expected exactly one old24cm foot exception')
        code='// Uniform true alpha: no world-height exception or temporal dithering.\n'+code
        node.set_editor_property('code',code)
        mat.set_editor_property('blend_mode',u.BlendMode.BLEND_TRANSLUCENT)
        mat.set_editor_property('translucency_lighting_mode',u.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        mat.set_editor_property('dithered_lod_transition',False)
        need(ML.connect_material_property(node,'',u.MaterialProperty.MP_OPACITY),'Direct uniform opacity wiring failed')
        one=ML.create_material_expression(mat,u.MaterialExpressionConstant,300,1450);one.set_editor_property('r',1.)
        need(ML.connect_material_property(one,'',u.MaterialProperty.MP_OPACITY_MASK),'Disconnect old dither root')
        # Old unconnected functions may remain for source provenance; neither alpha root uses them.
        need(surface(mat)==surface(source),'Non-alpha material root changed')
        need(ML.get_material_property_input_node(mat,u.MaterialProperty.MP_OPACITY)==node,'Opacity not direct predicate')
        EA.set_metadata_tag(mat,'UniformCutawaySource',path)
        ML.recompile_material(mat);need(EA.save_loaded_asset(mat),'Save fresh parent')
        parent_map[path]=mat
        R['parents'].append({'old':path,'new':mat.get_path_name(),'code':code,'source_code':old_code,'lighting':'SurfaceForwardShading','uniform_foot_included':True,'surface_roots_preserved':True,'opacity_node':node.get_name()})
    for path,source in sorted(materials.items()):
        parent=parent_map[source.get_base_material().get_path_name()]
        if isinstance(source,u.MaterialInstanceConstant):
            backup(disk(source));dest=DEST+'/MI_Uniform_'+sha(disk(source))[:12]
            mat=EA.duplicate_asset(path,dest);need(mat,'Fresh instance duplicate failed')
            ML.set_material_instance_parent(mat,parent)
            overrides=mat.get_editor_property('base_property_overrides')
            overrides.set_editor_property('override_blend_mode',False)
            overrides.set_editor_property('override_opacity_mask_clip_value',False)
            mat.set_editor_property('base_property_overrides',overrides)
            ML.update_material_instance(mat);need(EA.save_loaded_asset(mat),'Save fresh instance')
        else:mat=parent
        R['mapping'][path]=mat.get_path_name()
    for asset in EA.list_assets(DEST,recursive=True,include_folder=False):R['asset_hashes'][asset]=sha(disk(asset))
    need(signature()==state,'Authoring modified actor state');need(not dirty(),'Unexpected dirty packages')
    R['protected_unchanged']=preserved(before);need(R['protected_unchanged'],'Original changed')
    created={str(p) for p in (ROOT/'Content').rglob('*') if p.is_file() and str(p) not in before}
    allowed_root=(ROOT/'Content'/DEST[6:]).resolve()
    need(all(Path(p).resolve().is_relative_to(allowed_root) for p in created),'New asset outside declared package scope')
    R['created_files']=sorted(created)
    R['stage3_sha256']=sha(ROOT/'Content/Maps/Stage3.umap');R['ok']=True
except Exception:R['error']=traceback.format_exc()
write('wall_translucent.json',R)
need(R['ok'],R.get('error','Uniform wall author failed'))
