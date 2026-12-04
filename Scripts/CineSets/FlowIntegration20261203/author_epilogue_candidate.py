"""Import the existing seven illustrations and the real rendered day movie into a new run."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
DEST='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_'+RUN.name
AT=u.AssetToolsHelpers.get_asset_tools();AS=u.EditorAssetLibrary;ME=u.MaterialEditingLibrary
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
images=ROOT/'SourceArt/Cutscene/Production/20261203_Redraw_v2/Epilogue'
names=['EP_A1_Field','EP_A2_Meet','EP_A3_Kittens','EP_A4_Hill','EP_B1_Hug','EP_B2_BellOff','EP_B3_Lap']
movie=ROOT/'Content/Movies/CatrunEnding20261203/field_day01.mp4'
video=json.loads((ROOT/'Saved/CineSets20261202/ending_day02/encoded_movie.json').read_text());assert video['ok'] and sha(movie)==video['sha256']
before={str(p):sha(p) for p in list((ROOT/'Content').rglob('*.umap'))+list((ROOT/'Config').glob('*.ini'))+[images/(n+'.png') for n in names]}
r={'ok':False,'appearance_approved':False,'destination':DEST,'art_limits':['EP_A1 and EP_B1 are authored illustrations, not pixel-matched paintovers.','Final menu picture match remains separate opening/menu work.'],'source_images':{n:sha(images/(n+'.png')) for n in names},'movie_sha256':sha(movie)}
try:
    assert not AS.does_directory_exist(DEST)
    textures=[]
    for n in names:
        task=u.AssetImportTask()
        for k,v in {'filename':str(images/(n+'.png')),'destination_path':DEST,'destination_name':'T_'+n,'automated':True,'save':False,'replace_existing':False}.items():task.set_editor_property(k,v)
        AT.import_asset_tasks([task]);texture=u.load_asset(DEST+'/T_'+n);assert isinstance(texture,u.Texture2D)
        texture.set_editor_property('lod_group',u.TextureGroup.TEXTUREGROUP_UI);textures.append(texture)
    source=AT.create_asset('MS_Ending_FieldDay',DEST,u.FileMediaSource,u.FileMediaSourceFactoryNew());source.set_file_path(str(movie));source.set_editor_property('precache_file',True)
    mt=AT.create_asset('MT_DayDefault',DEST,u.MediaTexture,u.MediaTextureFactoryNew());mt.set_editor_property('new_style_output',True)
    mat=AT.create_asset('M_UI_DayMovie',DEST,u.Material,u.MaterialFactoryNew());mat.set_editor_property('material_domain',u.MaterialDomain.MD_UI);mat.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
    sample=ME.create_material_expression(mat,u.MaterialExpressionTextureSampleParameter2D,-300,0);sample.set_editor_property('parameter_name','MediaTexture');sample.set_editor_property('texture',mt);sample.set_editor_property('sampler_type',u.MaterialSamplerType.SAMPLERTYPE_COLOR)
    assert ME.connect_material_property(sample,'RGB',u.MaterialProperty.MP_EMISSIVE_COLOR);ME.recompile_material(mat)
    pointer=json.loads((ROOT/'Saved/CineSets20261202/watercolor_wipe_latest.json').read_text());wipe=u.load_asset(pointer['ui_material']);assert wipe
    settings=u.get_default_object(u.load_class(None,'/Script/UMGEditor.UMGEditorProjectSettings'))
    oldroot=settings.get_editor_property('DefaultRootWidget');oldselector=settings.get_editor_property('bUseWidgetTemplateSelector')
    factory=u.WidgetBlueprintFactory();factory.set_editor_property('ParentClass',u.CatrunEpilogueWidget)
    try:
        settings.set_editor_property('DefaultRootWidget',None);settings.set_editor_property('bUseWidgetTemplateSelector',False)
        bp=AT.create_asset('WBP_Epilogue',DEST,u.WidgetBlueprint,factory)
    finally:
        settings.set_editor_property('DefaultRootWidget',oldroot);settings.set_editor_property('bUseWidgetTemplateSelector',oldselector)
    u.BlueprintEditorLibrary.compile_blueprint(bp);cls=u.BlueprintEditorLibrary.generated_class(bp);defaults=u.get_default_object(cls)
    for k,v in {'LeavePictures':textures[:4],'StayPictures':textures[4:],'LeaveDayMovie':source,'MovieMaterial':mat,'WipeMaterial':wipe,'PictureSeconds':4.}.items():defaults.set_editor_property(k,v)
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    for a in [*textures,source,mt,mat,bp]:assert AS.save_loaded_asset(a,False)
    r.update(ok=True,widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),assets=[a.get_path_name() for a in [*textures,source,mt,mat,bp]])
except Exception:r['error']=traceback.format_exc()
r['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());r['ok']=r['ok'] and r['protected_unchanged']
(RUN/'epilogue_candidate.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print('CINESET_EPILOGUE_CANDIDATE',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','Preservation failed'))
