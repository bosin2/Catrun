"""Fresh opaque companions for CPU-controlled true-alpha walls; no map writes."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
DEST='/Game/Environment/Stage3/UserRevision20261204/Run_wall_controller01'
R={'ok':False,'dest':DEST,'map_saved':False,'pairs':[],'asset_hashes':{}}
try:
    need(RUN.name=='wall_controller01' and os.environ.get('CINESET_FRESH_PACKAGE_ROOT')==DEST,'Exact fresh runner scope required')
    need(not EA.does_directory_exist(DEST) and not dirty(),'Fresh clean authoring required')
    receipt=read(os.environ['CATRUN_WALL_TRANSLUCENT_RECEIPT'])
    need(receipt['ok'] and receipt['protected_unchanged'],'Validated uniform alpha materials required')
    before=snapshot()
    for asset,h in receipt['asset_hashes'].items():need(sha(disk(asset))==h,'Uniform source changed')
    for path in sorted(receipt['mapping'].values()):
        source=u.load_asset(path);need(isinstance(source,u.MaterialInstanceConstant),'Expected uniform material instance')
        dest=DEST+'/MI_Opaque_'+source.get_name().removeprefix('MI_Uniform_')
        mat=EA.duplicate_asset(path,dest);need(mat,'Opaque companion copy failed')
        overrides=mat.get_editor_property('base_property_overrides')
        overrides.set_editor_property('override_blend_mode',True)
        overrides.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
        mat.set_editor_property('base_property_overrides',overrides)
        EA.set_metadata_tag(mat,'CatrunUniformTranslucentPair',path)
        u.MaterialEditingLibrary.update_material_instance(mat)
        need(EA.save_loaded_asset(mat),'Save new opaque companion failed')
        R['pairs'].append({'opaque':mat.get_path_name(),'translucent':path,'translucent_sha256':sha(disk(source))})
    need(len(R['pairs'])==13,'Expected thirteen material pairs')
    for path in EA.list_assets(DEST,recursive=True,include_folder=False):R['asset_hashes'][path]=sha(disk(path))
    need(len(R['asset_hashes'])==13,'Expected thirteen new packages')
    R['protected_unchanged']=preserved(before);need(R['protected_unchanged'] and not dirty(),'Preservation/dirty audit failed')
    created={str(p) for p in (ROOT/'Content').rglob('*') if p.is_file() and str(p) not in before}
    allowed=(ROOT/'Content'/DEST[6:]).resolve()
    need(created and all(Path(p).resolve().is_relative_to(allowed) for p in created),'Unexpected new file outside scope')
    R.update(created_files=sorted(created),source_receipt=os.environ['CATRUN_WALL_TRANSLUCENT_RECEIPT'],ok=True)
except Exception:R['error']=traceback.format_exc()
write('wall_controller_materials.json',R);need(R['ok'],R.get('error','Wall companion author failed'))
