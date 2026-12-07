"""Replace only /Game/UI/Continue/Thumbnails/T_Chapter_* from chosen runtime captures.
Env: CATRUN_THUMB_PICK = JSON {"Tutorial": "<png>", ...}; CATRUN_THUMB_OUT = report/backup dir."""
import unreal as u, json, os, shutil, traceback
from pathlib import Path

ROOT = Path(u.Paths.project_dir()).resolve()
OUT = Path(os.environ['CATRUN_THUMB_OUT']); OUT.mkdir(parents=True, exist_ok=True)
PICK = json.loads(os.environ['CATRUN_THUMB_PICK'])
AS = u.EditorAssetLibrary
R = {'ok': False, 'done': {}}
try:
    (OUT / 'Backup').mkdir(exist_ok=True)
    for stage, png in PICK.items():
        package = '/Game/UI/Continue/Thumbnails/T_Chapter_' + stage
        disk = ROOT / 'Content/UI/Continue/Thumbnails' / ('T_Chapter_' + stage + '.uasset')
        assert disk.is_file() and Path(png).is_file(), stage
        shutil.copy2(disk, OUT / 'Backup' / disk.name)
        task = u.AssetImportTask()
        for k, v in dict(filename=png, destination_path='/Game/UI/Continue/Thumbnails',
                         destination_name='T_Chapter_' + stage, automated=True, replace_existing=True,
                         replace_existing_settings=False, save=False).items():
            task.set_editor_property(k, v)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        tex = AS.load_asset(package)
        assert isinstance(tex, u.Texture2D), stage
        for k, v in dict(compression_settings=u.TextureCompressionSettings.TC_EDITOR_ICON,
                         lod_group=u.TextureGroup.TEXTUREGROUP_UI,
                         mip_gen_settings=u.TextureMipGenSettings.TMGS_NO_MIPMAPS, srgb=True).items():
            tex.set_editor_property(k, v)
        assert AS.save_loaded_asset(tex, False), stage
        R['done'][stage] = [png, tex.blueprint_get_size_x(), tex.blueprint_get_size_y()]
    R['dirty_maps'] = [p.get_name() for p in u.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
    R['ok'] = True
except Exception:
    R['error'] = traceback.format_exc()
(OUT / 'import.json').write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding='utf8')
