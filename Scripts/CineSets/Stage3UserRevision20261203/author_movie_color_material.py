"""Fresh diagnostic UI movie material with a genuine Texture2D Color default.

Only this new package may be saved. Runtime binding is deliberately separate.
"""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
DEST='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_movie_color01'
PLACEHOLDER='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue01/T_EP_A1_Field'
EA=u.EditorAssetLibrary;ME=u.MaterialEditingLibrary
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dirty():
    return sorted(p.get_name() for p in (*u.EditorLoadingAndSavingUtils.get_dirty_map_packages(),*u.EditorLoadingAndSavingUtils.get_dirty_content_packages()))
before={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file()}
r={'ok':False,'destination':DEST,'candidate_only':True,'runtime_validated':False,'packages_saved':0}
try:
    assert RUN.name=='ending_movie_color01' and RUN.parent==ROOT/'Saved/CineSets20261202'
    assert not dirty(),('Pre-existing dirty packages',dirty())
    assert not EA.does_directory_exist(DEST),'Fresh package destination required'
    texture=u.load_asset(PLACEHOLDER)
    assert texture and texture.get_class()==u.Texture2D.static_class(),'Default must be ordinary Texture2D, not MediaTexture'
    material=u.AssetToolsHelpers.get_asset_tools().create_asset('M_UI_DayMovie_Color',DEST,u.Material,u.MaterialFactoryNew())
    assert material
    material.set_editor_property('material_domain',u.MaterialDomain.MD_UI)
    material.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
    sample=ME.create_material_expression(material,u.MaterialExpressionTextureSampleParameter2D,-300,0)
    sample.set_editor_property('parameter_name','MediaTexture')
    sample.set_editor_property('texture',texture)
    sample.set_editor_property('sampler_type',u.MaterialSamplerType.SAMPLERTYPE_COLOR)
    assert ME.connect_material_property(sample,'RGB',u.MaterialProperty.MP_EMISSIVE_COLOR)
    ME.recompile_material(material)
    u.SystemLibrary.execute_console_command(None,'Editor.AsyncAssetCompilationFinishAll')
    assert ME.get_material_property_input_node(material,u.MaterialProperty.MP_EMISSIVE_COLOR)==sample
    output=ME.get_material_property_input_node_output_name(material,u.MaterialProperty.MP_EMISSIVE_COLOR)
    assert str(output)=='RGB',str(output)
    assert sample.get_editor_property('texture')==texture
    assert sample.get_editor_property('sampler_type')==u.MaterialSamplerType.SAMPLERTYPE_COLOR
    package=material.get_path_name().split('.')[0]
    assert set(dirty())<={package},('Unexpected dirty packages',dirty())
    assert EA.save_loaded_asset(material,False)
    assert not dirty(),dirty()
    disk=ROOT/'Content'/(package[6:]+'.uasset')
    r.update(ok=True,material=material.get_path_name(),material_path=package,
        material_sha256=sha(disk),asset_hashes={material.get_path_name():sha(disk)},packages_saved=1,
        default_texture=texture.get_path_name(),default_texture_class=texture.get_class().get_path_name(),
        default_texture_sha256=sha(ROOT/'Content'/(PLACEHOLDER[6:]+'.uasset')),
        parameter_name=str(sample.get_editor_property('parameter_name')),
        sampler_type=str(sample.get_editor_property('sampler_type')),
        material_domain=str(material.get_editor_property('material_domain')),
        blend_mode=str(material.get_editor_property('blend_mode')),
        links=[{'from':sample.get_name(),'output':str(output),'to':'MP_EMISSIVE_COLOR'}],
        compilation_requested=True,compilation_barrier_requested=True)
except Exception:r['error']=traceback.format_exc();u.log_error(r['error'])
r['protected_unchanged']=all(Path(p).is_file() and sha(p)==h for p,h in before.items())
r['protected_file_count']=len(before)
r['ok']=r['ok'] and r['protected_unchanged']
(RUN/'material_candidate.json').write_text(json.dumps(r,indent=2),encoding='utf8')
print('CATRUN_MOVIE_COLOR_MATERIAL',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','Protected files changed'))
