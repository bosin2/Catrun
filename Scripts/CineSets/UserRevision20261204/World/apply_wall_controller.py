"""Root serial integration: initial opaque bindings plus one opt-in native controller."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *

def apply_current(receipt_path):
    receipt=read(receipt_path);need(receipt['ok'] and receipt['protected_unchanged'],'Companion receipt required')
    for asset,h in receipt['asset_hashes'].items():need(sha(disk(asset))==h,'Opaque companion changed')
    pairs={p['translucent']:p for p in receipt['pairs']}
    for path,pair in pairs.items():need(sha(disk(path))==pair['translucent_sha256'],'Uniform material changed')
    native=u.load_class(None,'/Script/Catrun.CatrunWallTransparencyController');need(native,'Build controller first')
    need(not u.get_default_object(native).get_editor_property('enabled'),'Controller must be default-off')
    current=actors();need(not any(a.get_class()==native for a in current),'Existing controller; refuse duplicate integration')
    state=signature();changes=[]
    for actor in current:
        for component in actor.get_components_by_class(u.PrimitiveComponent):
            for slot in range(component.get_num_materials()):
                material=component.get_material(slot)
                if not material or material.get_path_name() not in pairs:continue
                opaque=u.load_asset(pairs[material.get_path_name()]['opaque']);need(opaque,'Missing opaque companion')
                component.modify();component.set_material(slot,opaque)
                changes.append({'actor':actor.get_actor_label(),'component':component.get_name(),'slot':slot,'translucent':material.get_path_name(),'opaque':opaque.get_path_name()})
    source=read(receipt['source_receipt'])
    need(len(changes)==len(source['uses']),'Wall assignment inventory changed')
    need(signature()==state,'Existing actor state changed beyond materials')
    controller=u.get_editor_subsystem(u.EditorActorSubsystem).spawn_actor_from_class(native,u.Vector(0,0,0),u.Rotator())
    need(controller,'Controller spawn failed')
    controller.set_actor_label('S3_WallTransparencyController_20261204')
    native_pairs=[]
    for pair in receipt['pairs']:
        item=u.CatrunWallMaterialPair()
        item.set_editor_property('opaque',u.load_asset(pair['opaque']))
        item.set_editor_property('translucent',u.load_asset(pair['translucent']))
        native_pairs.append(item)
    controller.set_editor_property('material_pairs',native_pairs);controller.set_editor_property('enabled',True)
    return {'controller':controller.get_path_name(),'pairs':len(native_pairs),'slots':len(changes),'changes':changes}

def main():
    R={'ok':False,'map_saved':False}
    try:
        locked=serial_lock();need(not dirty(),'Pre-existing dirty packages')
        path=ROOT/'Content/Maps/Stage3.umap';expected=os.environ['CATRUN_STAGE3_EXPECTED_SHA256']
        need(sha(path)==expected,'Stage3 baseline changed')
        before=snapshot(exclude=[path]);R['backup']=backup(path)
        le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
        R['controller']=apply_current(os.environ['CATRUN_WALL_CONTROLLER_RECEIPT'])
        locked();need(sha(path)==expected and preserved(before),'Concurrent mutation')
        need(le.save_current_level(),'Stage3 save failed')
        R.update(map_saved=True,map_sha256_before=expected,map_sha256_after=sha(path),protected_unchanged=preserved(before))
        need(R['protected_unchanged'] and not dirty(),'Post-save audit failed');R['ok']=True
    except Exception:R['error']=traceback.format_exc()
    write('wall_controller_applied.json',R);need(R['ok'],R.get('error','Controller apply failed'))
if __name__=='__main__':main()
