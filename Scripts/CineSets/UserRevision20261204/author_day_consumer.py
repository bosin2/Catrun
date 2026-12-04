"""Fresh copy of current epilogue with the new 8-second day source only."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'World'))
from common import *
DEST='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_'+RUN.name
OLD='/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue03'
R={'ok':False,'destination':DEST,'prior_consumer':OLD,'map_saved':False}
try:
    need(not dirty() and not EA.does_directory_exist(DEST),'Fresh clean destination required')
    receipt=Path(os.environ['CATRUN_DAY_MOVIE_RECEIPT']);r=read(receipt);movie=Path(r['movie_path'])
    need(r['ok'] and r['sources_preserved'] and r['frames']==240 and r['duration_seconds']==8,'Final 8sec movie receipt required')
    need(sha(movie)==r['movie_sha256'] and all(sha(p)==h for p,h in r['input_hashes'].items()),'Movie inputs changed')
    before=snapshot();old=u.load_class(None,OLD+'/WBP_Epilogue.WBP_Epilogue_C');need(old,'Current consumer missing')
    previous=u.get_default_object(old);at=u.AssetToolsHelpers.get_asset_tools()
    source=at.create_asset('MS_Ending_FieldDay',DEST,u.FileMediaSource,u.FileMediaSourceFactoryNew())
    source.set_file_path(str(movie));source.set_editor_property('precache_file',True)
    bp=EA.duplicate_asset(OLD+'/WBP_Epilogue',DEST+'/WBP_Epilogue');u.BlueprintEditorLibrary.compile_blueprint(bp)
    defaults=u.get_default_object(u.BlueprintEditorLibrary.generated_class(bp));defaults.set_editor_property('LeaveDayMovie',source)
    u.BlueprintEditorLibrary.compile_blueprint(bp);defaults=u.get_default_object(u.BlueprintEditorLibrary.generated_class(bp))
    for key in ('LeavePictures','StayPictures','MovieMaterial','WipeMaterial','PictureSeconds'):
        need(defaults.get_editor_property(key)==previous.get_editor_property(key),'Unexpected default change '+key)
    need(defaults.get_editor_property('LeaveDayMovie')==source,'Source readback failed')
    allowed={obj.get_path_name().split('.')[0] for obj in (source,bp)};need(set(dirty()).issubset(allowed),'Unexpected dirty packages')
    for obj in (source,bp):need(EA.save_loaded_asset(obj,False),'New asset save failed')
    R.update(ok=True,widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),movie=str(movie),
      movie_path=str(movie),movie_sha256=sha(movie),duration_seconds=8,mux_receipt=str(receipt),
      assets=[obj.get_path_name() for obj in (source,bp)],
      asset_hashes={obj.get_path_name():sha(disk(obj)) for obj in (source,bp)},protected_unchanged=preserved(before))
    need(R['protected_unchanged'] and not dirty(),'Preservation failure')
except Exception:R.update(ok=False,error=traceback.format_exc())
write('epilogue_candidate.json',R);need(R['ok'],R.get('error','Failed'))
