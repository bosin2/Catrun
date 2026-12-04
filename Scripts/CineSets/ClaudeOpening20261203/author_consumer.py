"""Publish a finalized Claude assembly into fresh movie/consumer assets only.

CATRUN_OPENING_ASSEMBLY_RECEIPT must point to this project's assemble_delivery.py
assembly.json with mode=assembled. Never modifies a map or an existing package.
Optional CATRUN_OPENING_MENU_IMAGE and CATRUN_OPENING_MENU_IMAGE_SHA256 must be
supplied together to import one fresh matched-menu texture; otherwise preserve it.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
DEST = '/Game/Cinematics/OpeningEnding/ClaudeOpening20261203/Run_'+RUN.name
OLD = '/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_consumer02'
OLD_CLASS = OLD+'/WBP_OpeningPlayer.WBP_OpeningPlayer_C'
MOVIE = ROOT/'Content/Movies/CatrunOpening20261203'/('Opening_Claude_'+RUN.name+'.mp4')
AS = u.EditorAssetLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
FIXED = ('MovieMaterial', 'MenuMatchedImage', 'WipeMaterial', 'RevealSeconds', 'MenuFadeSeconds')

def need(value, message):
    if not value:
        raise RuntimeError(message)

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def package_file(asset):
    package = asset.split('.')[0]
    need(package.startswith('/Game/') and '..' not in package, 'Invalid game asset')
    return ROOT/'Content'/(package[6:]+'.uasset')

def protected():
    return {str(p): sha(p) for folder in ('Content','Config','Saved/SaveGames')
            for p in (ROOT/folder).rglob('*') if p.is_file()}

report = {'ok': False, 'kind':'claude_final_opening_consumer', 'destination':DEST,
          'prior_consumer':OLD_CLASS, 'packages_saved':0, 'production_wiring':False,
          'runtime_tested':False, 'listening_review':False, 'creative_owner':'claude_blender'}
try:
    need(RUN.parent==ROOT/'Saved/CineSets20261202' and re.fullmatch('[A-Za-z0-9_-]+',RUN.name), 'Unexpected run path')
    need(not (RUN/'opening_consumer.json').exists(), 'Consumer receipt exists')
    need(not AS.does_directory_exist(DEST) and not MOVIE.exists(), 'Fresh package/movie names required')
    receipt = Path(os.environ['CATRUN_OPENING_ASSEMBLY_RECEIPT'])
    need(receipt.is_absolute() and receipt.is_file(), 'Absolute final assembly receipt required')
    assembly = json.loads(receipt.read_text(encoding='utf-8-sig'))
    need(assembly.get('ok') is True and assembly.get('mode')=='assembled' and
         assembly.get('sources_preserved') is True and assembly.get('creative_owner')=='claude_blender',
         'Expected completed Claude adapter export, not a plan/draft')
    source_movie = Path(assembly['movie'])
    need(source_movie.is_absolute() and source_movie.is_file() and source_movie.resolve()!=MOVIE.resolve(), 'Distinct existing final movie required')
    need(sha(source_movie)==assembly['movie_sha256'], 'Final movie hash changed')
    need(assembly['fps']==30 and type(assembly['frames']) is int and assembly['frames']>0, 'Explicit 30fps final frame count required')
    need(abs(assembly['frames']/30-assembly['duration_seconds'])<1/48000, 'Assembly duration mismatch')
    # Verify delivered media, rather than trusting copied ffprobe metadata alone.
    process = subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(source_movie)],
                             capture_output=True,text=True,encoding='utf-8',errors='replace')
    need(process.returncode==0, 'Cannot probe final movie: '+process.stderr[-1500:])
    probe = json.loads(process.stdout)
    videos = [s for s in probe['streams'] if s['codec_type']=='video']
    sounds = [s for s in probe['streams'] if s['codec_type']=='audio']
    need(len(probe['streams'])==2 and len(videos)==1 and len(sounds)==1, 'Final movie must contain one video and one actual audio stream')
    video, sound = videos[0], sounds[0]
    need(video['codec_name']=='h264' and video['width']==1920 and video['height']==1080 and
         video['avg_frame_rate']=='30/1' and int(video['nb_frames'])==assembly['frames'], 'Final video contract mismatch')
    need(sound['codec_name']=='aac' and sound['sample_rate']=='48000' and sound['channels']==2 and
         abs(float(sound['duration'])-assembly['duration_seconds'])<=1/48000, 'Final audio contract mismatch')
    need(assembly.get('input_hashes') and all(Path(p).is_absolute() and Path(p).is_file() and sha(p)==h
                                           for p,h in assembly['input_hashes'].items()), 'Assembly input changed')
    sys.path.insert(0,str(ROOT/'Scripts/CineSets/ProductionSequences20261203'))
    import author
    author.check_clean(u)
    prior = u.load_class(None,OLD_CLASS)
    need(prior, 'Current consumer02 class missing')
    prior_defaults = u.get_default_object(prior)
    menu_image_value = os.environ.get('CATRUN_OPENING_MENU_IMAGE')
    menu_image_sha = os.environ.get('CATRUN_OPENING_MENU_IMAGE_SHA256')
    need(bool(menu_image_value)==bool(menu_image_sha), 'Menu image path and SHA256 must be supplied together')
    menu_image = None
    if menu_image_value:
        menu_image = Path(menu_image_value)
        need(menu_image.is_absolute() and menu_image.is_file(), 'Absolute existing menu PNG required')
        need(re.fullmatch('[0-9a-fA-F]{64}',menu_image_sha) and sha(menu_image)==menu_image_sha.lower(), 'Menu image SHA256 mismatch')
        raw = menu_image.read_bytes()
        need(raw.startswith(b'\x89PNG\r\n\x1a\n'), 'Menu image must be PNG')
        menu_size = struct.unpack('>II',raw[16:24])
        need(min(menu_size)>=500 and abs(menu_size[0]/menu_size[1]-16/9)<.005, 'Expected landscape 16:9 menu image')
    fixed_defaults = tuple(key for key in FIXED if not (menu_image and key=='MenuMatchedImage'))
    before = protected()
    before[str(receipt)] = sha(receipt)
    before[str(source_movie)] = sha(source_movie)
    if menu_image:
        before[str(menu_image)] = sha(menu_image)
    # Exclusive destination creation: no replacement even after a partial run.
    MOVIE.parent.mkdir(parents=True,exist_ok=True)
    with source_movie.open('rb') as src, MOVIE.open('xb') as dst:
        shutil.copyfileobj(src,dst)
    need(sha(MOVIE)==assembly['movie_sha256'], 'Copied movie hash mismatch')
    source = AT.create_asset('MS_Opening',DEST,u.FileMediaSource,u.FileMediaSourceFactoryNew())
    need(source, 'Could not create media source')
    source.set_file_path(str(MOVIE))
    source.set_editor_property('precache_file',True)
    bp = AS.duplicate_asset(OLD+'/WBP_OpeningPlayer',DEST+'/WBP_OpeningPlayer')
    need(isinstance(bp,u.WidgetBlueprint), 'Widget clone failed')
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    defaults = u.get_default_object(u.BlueprintEditorLibrary.generated_class(bp))
    for key in FIXED:
        need(defaults.get_editor_property(key)==prior_defaults.get_editor_property(key), 'Clone changed default: '+key)
    defaults.set_editor_property('OpeningSource',source)
    saved_objects = [source,bp]
    if menu_image:
        staged = RUN/'T_MenuMatchedImage.png'
        need(not staged.exists(), 'Staged menu image already exists')
        shutil.copy2(menu_image,staged)
        need(sha(staged)==menu_image_sha.lower(), 'Staged menu PNG changed')
        task = u.AssetImportTask()
        for key,value in dict(filename=str(staged),destination_path=DEST,destination_name='T_MenuMatchedImage',
                              automated=True,replace_existing=False,save=False).items():
            task.set_editor_property(key,value)
        AT.import_asset_tasks([task])
        expected_image_asset=DEST+'/T_MenuMatchedImage.T_MenuMatchedImage'
        need(list(task.get_editor_property('imported_object_paths'))==[expected_image_asset], 'Unexpected imported menu asset')
        texture=AS.load_asset(expected_image_asset)
        need(isinstance(texture,u.Texture2D), 'Menu texture import failed')
        for key,value in dict(compression_settings=u.TextureCompressionSettings.TC_EDITOR_ICON,
                              lod_group=u.TextureGroup.TEXTUREGROUP_UI,
                              mip_gen_settings=u.TextureMipGenSettings.TMGS_NO_MIPMAPS,srgb=True).items():
            texture.set_editor_property(key,value)
        need((texture.blueprint_get_size_x(),texture.blueprint_get_size_y())==menu_size, 'Menu texture size mismatch')
        AS.set_metadata_tag(texture,'CatrunSourceSHA256',menu_image_sha.lower())
        defaults.set_editor_property('MenuMatchedImage',texture)
        saved_objects.append(texture)
        report['menu_image_override']=dict(source=str(menu_image),source_sha256=menu_image_sha.lower(),
                                           asset=expected_image_asset,size=list(menu_size))
    u.BlueprintEditorLibrary.compile_blueprint(bp)
    defaults = u.get_default_object(u.BlueprintEditorLibrary.generated_class(bp))
    need(defaults.get_editor_property('OpeningSource')==source, 'Movie source readback failed')
    for key in fixed_defaults:
        need(defaults.get_editor_property(key)==prior_defaults.get_editor_property(key), 'Existing widget default changed: '+key)
    if menu_image:
        need(defaults.get_editor_property('MenuMatchedImage')==texture, 'Menu image override readback failed')
    allowed = {obj.get_path_name().split('.')[0] for obj in saved_objects}
    need(author.dirty_names(u).issubset(allowed), 'Unexpected dirty packages')
    need(all(sha(p)==h for p,h in before.items()), 'Existing file changed before save')
    for obj in saved_objects:
        need(AS.save_loaded_asset(obj,False), 'Could not save fresh asset')
        report['packages_saved']+=1
    author.check_clean(u)
    report.update(ok=True,widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),
                  source=source.get_path_name(), movie=str(MOVIE), movie_path=str(MOVIE), movie_sha256=sha(MOVIE),
                  source_movie=str(source_movie), source_movie_sha256=sha(source_movie),
                  assembly_receipt=str(receipt), assembly_receipt_sha256=sha(receipt),
                  assembly={**assembly,'movie':str(MOVIE),'sha256':sha(MOVIE)},
                  assets=[obj.get_path_name() for obj in saved_objects],
                  asset_hashes={obj.get_path_name():sha(package_file(obj.get_path_name())) for obj in saved_objects},
                  defaults_preserved=list(fixed_defaults), menu_reveal_image=defaults.get_editor_property('MenuMatchedImage').get_path_name(),
                  material=defaults.get_editor_property('MovieMaterial').get_path_name(), probe=probe,
                  protected_unchanged=all(Path(p).is_file() and sha(p)==h for p,h in before.items()))
    need(report['protected_unchanged'], 'Existing files changed during authoring')
    (RUN/'opening_protected_before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
except Exception:
    report.update(ok=False,error=traceback.format_exc())
(RUN/'opening_consumer.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('CINESET_CLAUDE_OPENING_CONSUMER',report['ok'])
if not report['ok']:
    raise RuntimeError(report.get('error','Consumer preservation failed'))
