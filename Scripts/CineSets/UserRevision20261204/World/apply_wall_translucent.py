"""Root-coordinated serial Stage3 material assignment; no actor/layout changes."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
def apply_current(receipt):
    r=read(receipt);need(r['ok'] and r['protected_unchanged'],'Successful fresh material receipt required')
    for asset,h in r['asset_hashes'].items():need(sha(disk(asset))==h,'Candidate asset changed')
    expected={(x['actor_name'],x['component'],x['slot']):x['old'] for x in r['uses']}
    changed=[];state=signature()
    for a in actors():
        for c in a.get_components_by_class(u.PrimitiveComponent):
            for slot in range(c.get_num_materials()):
                key=(a.get_name(),c.get_name(),slot)
                if key not in expected:continue
                old=c.get_material(slot);need(old and old.get_path_name()==expected[key],'Current material changed: '+str(key))
                new=u.load_asset(r['mapping'][old.get_path_name()]);need(new,'Candidate material absent')
                c.modify();c.set_material(slot,new)
                changed.append({'actor':a.get_actor_label(),'component':c.get_name(),'slot':slot,'old':old.get_path_name(),'new':new.get_path_name()})
    need(len(changed)==len(expected),'Candidate assignment inventory changed')
    need(signature()==state,'Transforms/tags/collision changed while assigning materials')
    return changed
def main():
    R={'ok':False,'map_saved':False}
    try:
        locked=serial_lock();need(not dirty(),'Pre-existing dirty packages')
        path=ROOT/'Content/Maps/Stage3.umap';expected=os.environ['CATRUN_STAGE3_EXPECTED_SHA256']
        need(sha(path)==expected,'Stage3 baseline changed')
        before=snapshot(exclude=[path]);R['backup']=backup(path)
        le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
        R['changes']=apply_current(os.environ['CATRUN_WALL_TRANSLUCENT_RECEIPT'])
        locked();need(sha(path)==expected and preserved(before),'Concurrent modification')
        need(le.save_current_level(),'Stage3 save failed')
        R.update(map_saved=True,map_sha256_before=expected,map_sha256_after=sha(path),protected_unchanged=preserved(before))
        need(R['protected_unchanged'] and not dirty(),'Protected/dirty audit failed');R['ok']=True
    except Exception:R['error']=traceback.format_exc()
    write('wall_applied.json',R);need(R['ok'],R.get('error','Wall apply failed'))
if __name__=='__main__':main()
