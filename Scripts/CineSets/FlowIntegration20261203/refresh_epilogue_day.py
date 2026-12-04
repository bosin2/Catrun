"""Duplicate the epilogue consumer with corrected day media; preserve existing assets."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
DEST='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_'+RUN.name
OLD='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue01'
AS=u.EditorAssetLibrary;AT=u.AssetToolsHelpers.get_asset_tools()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
before={str(p):sha(p) for p in [*list((ROOT/'Content').rglob('*.umap')),*list((ROOT/'Config').glob('*.ini')),*list((ROOT/'Content/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue01').rglob('*.uasset')),ROOT/'Content/Movies/CatrunEnding20261203/field_day01.mp4']}
r={'ok':False,'destination':DEST,'appearance_approved':False,'packages_saved':0,'prior_consumer':OLD,'reuse_existing_images_material':True}
try:
    video=json.loads((ROOT/'Saved/CineSets20261202/ending_day03/encoded_movie.json').read_text());movie=ROOT/'Content/Movies/CatrunEnding20261203/field_day02.mp4'
    assert video['ok'] and sha(movie)==video['sha256'];assert not AS.does_directory_exist(DEST)
    source=AT.create_asset('MS_Ending_FieldDay',DEST,u.FileMediaSource,u.FileMediaSourceFactoryNew());source.set_file_path(str(movie));source.set_editor_property('precache_file',True)
    bp=AS.duplicate_asset(OLD+'/WBP_Epilogue',DEST+'/WBP_Epilogue');assert isinstance(bp,u.WidgetBlueprint)
    u.BlueprintEditorLibrary.compile_blueprint(bp);cls=u.BlueprintEditorLibrary.generated_class(bp);defaults=u.get_default_object(cls)
    oldcls=u.load_class(None,OLD+'/WBP_Epilogue.WBP_Epilogue_C');olddefaults=u.get_default_object(oldcls)
    defaults.set_editor_property('LeaveDayMovie',source)
    for key in ('LeavePictures','StayPictures','MovieMaterial','WipeMaterial','PictureSeconds'):assert defaults.get_editor_property(key)==olddefaults.get_editor_property(key),key
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    for asset in (source,bp):assert AS.save_loaded_asset(asset,False);r['packages_saved']+=1
    r.update(ok=True,widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),movie=str(movie),movie_sha256=sha(movie),source=source.get_path_name(),assets=[source.get_path_name(),bp.get_path_name()])
except Exception:r['error']=traceback.format_exc()
r['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());r['ok']=r['ok'] and r['protected_unchanged']
(RUN/'epilogue_candidate.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print('CINESET_EPILOGUE_DAY_REFRESH',r['ok'])
if not r['ok']:raise RuntimeError(r.get('error','Protected file changed'))
