"""Fresh runtime copies omit editor-only light icon possessables."""
import hashlib,json,os,shutil,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
DEST=os.environ['CINESET_FRESH_PACKAGE_ROOT']
LABELS={'e1':'ending_e1_author04','a':'ending_a_author08','b':'ending_b_author04'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def disk(a):return ROOT/'Content'/(a[6:]+'.uasset')
R={'ok':False,'sequences':{},'packages_saved':0}
try:
    assert u.get_editor_subsystem(u.LevelEditorSubsystem).load_level('/Game/Maps/Stage3')
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    for kind,label in LABELS.items():
        source=ROOT/'Saved/CineSets20261202'/label
        r=json.loads((source/'production_sequence.json').read_text());assert r['ok'] and sha(disk(r['asset']))==r['asset_sha256']
        old=u.load_asset(r['asset']);target=DEST+'/'+old.get_name()
        assert not disk(target).exists()
        seq=u.EditorAssetLibrary.duplicate_asset(r['asset'],target);assert seq
        removed=[]
        for b in list(seq.get_bindings()):
            if not b.get_parent().is_valid():continue
            objects=u.SequencerTools.get_bound_objects(world,seq,[b],seq.get_playback_range())
            resolved=[x for group in objects for x in group.bound_objects]
            if resolved and all(isinstance(x,u.ActorComponent) and x.get_editor_property('is_editor_only') for x in resolved):
                removed.append({'name':b.get_name(),'parent':b.get_parent().get_name(),'objects':[x.get_path_name() for x in resolved]});b.remove()
        assert len(removed)==2,(kind,removed)
        assert u.EditorAssetLibrary.save_loaded_asset(seq,False)
        child=RUN/kind;child.mkdir()
        for filename in ('guard.json','ending_e1_staging.json','ending_a_staging.json','ending_b_readback_staging.json'):
            if (source/filename).exists():shutil.copyfile(source/filename,child/filename)
        r.update(asset=target,asset_sha256=sha(disk(target)),source_receipt=str(source/'production_sequence.json'),removed_editor_only_bindings=removed)
        (child/'production_sequence.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
        R['sequences'][kind]=str(child/'production_sequence.json');R['packages_saved']+=1
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
(RUN/'runtime_sequences.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_RUNTIME_SEQUENCES',R)
