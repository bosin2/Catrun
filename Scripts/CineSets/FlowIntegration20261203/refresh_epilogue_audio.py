"""Fresh epilogue consumer for the selected wind movie; no existing asset writes."""
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
DEST = '/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_' + RUN.name
OLD = '/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue02'
AS = u.EditorAssetLibrary
AT = u.AssetToolsHelpers.get_asset_tools()

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

protected = [*list((ROOT/'Content').rglob('*.umap')),
             *list((ROOT/'Config').glob('*.ini')),
             *list((ROOT/'Content/Cinematics/OpeningEnding/Epilogue20261203').rglob('*.uasset')),
             *list((ROOT/'Content/Movies/CatrunEnding20261203').glob('*.mp4'))]
before = {str(path): sha(path) for path in protected}
result = {'ok': False, 'destination': DEST, 'prior_consumer': OLD,
          'reuse_existing_images_material': True, 'packages_saved': 0,
          'runtime_audibility_verified': False, 'listening_review': 'not_performed'}
try:
    sys.path.insert(0, str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    receipt = ROOT/'Saved/CatAudioDirector/Ending20261203_BGMPlan01/day_mux.json'
    mux = json.loads(receipt.read_text(encoding='utf-8-sig'))
    movie = ROOT/'Content/Movies/CatrunEnding20261203/field_day03.mp4'
    assert mux['ok'] and mux['encoded_video_bitstream_preserved'] and mux['sources_preserved']
    assert Path(mux['movie_path']).resolve() == movie.resolve()
    assert sha(movie) == mux['movie_sha256']
    audio = [s for s in mux['output_probe']['streams'] if s['codec_type'] == 'audio']
    assert len(audio) == 1 and audio[0]['codec_name'] == 'aac'
    assert abs(float(audio[0]['duration']) - 2.5) < 1/48000
    assert not AS.does_directory_exist(DEST), 'Destination must be fresh'
    old_class = u.load_class(None, OLD+'/WBP_Epilogue.WBP_Epilogue_C')
    assert old_class, 'Prior epilogue consumer missing'
    old_defaults = u.get_default_object(old_class)
    source = AT.create_asset('MS_Ending_FieldDay', DEST, u.FileMediaSource, u.FileMediaSourceFactoryNew())
    assert source
    source.set_file_path(str(movie))
    source.set_editor_property('precache_file', True)
    bp = AS.duplicate_asset(OLD+'/WBP_Epilogue', DEST+'/WBP_Epilogue')
    assert isinstance(bp, u.WidgetBlueprint)
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    defaults = u.get_default_object(u.BlueprintEditorLibrary.generated_class(bp))
    defaults.set_editor_property('LeaveDayMovie', source)
    for key in ('LeavePictures', 'StayPictures', 'MovieMaterial', 'WipeMaterial', 'PictureSeconds'):
        assert defaults.get_editor_property(key) == old_defaults.get_editor_property(key), key
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    allowed = {asset.get_path_name().split('.')[0] for asset in (source, bp)}
    assert author.dirty_names(u).issubset(allowed), 'Unexpected dirty packages before save'
    for asset in (source, bp):
        assert AS.save_loaded_asset(asset, False)
        result['packages_saved'] += 1
    result.update(ok=True, widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),
                  movie=str(movie), movie_path=str(movie), movie_sha256=sha(movie),
                  mux_receipt=str(receipt), mux_receipt_sha256=sha(receipt),
                  source=source.get_path_name(), assets=[source.get_path_name(), bp.get_path_name()],
                  asset_hashes={asset.get_path_name(): sha(ROOT/'Content'/(asset.get_path_name().split('.')[0][6:]+'.uasset')) for asset in (source, bp)},
                  movie_audio_codec='aac', movie_audio_duration_seconds=2.5)
    author.check_clean(u)
except Exception:
    result['error'] = traceback.format_exc()
result['protected_hashes'] = before
result['protected_unchanged'] = all(Path(path).is_file() and sha(path) == digest for path, digest in before.items())
result['ok'] = result['ok'] and result['protected_unchanged']
(RUN/'epilogue_candidate.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print('CINESET_EPILOGUE_AUDIO_REFRESH', result['ok'])
if not result['ok']:
    raise RuntimeError(result.get('error', 'Protected file changed'))
