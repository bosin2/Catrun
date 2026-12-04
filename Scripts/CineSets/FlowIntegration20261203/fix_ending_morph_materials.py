"""Copy only morph-affected materials, enable their permutation and bind ending cast."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap';EXPECTED='71d5e31b3ddcc86f8a2f24dee5480ba5ae7fcb8eefffe973b9231054ca14932e'
DEST='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_EndingMorphMaterials01'
R={'ok':False,'packages_saved':0,'copies':[]}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(a):return ROOT/'Content'/(a.split('.')[0][6:]+'.uasset')
before={str(p):sha(p) for p in list((ROOT/'Content/Characters/Maou').rglob('*.uasset'))+list((ROOT/'Content/Maps/Cinematic').rglob('*.umap'))}
try:
    assert sha(MAP)==EXPECTED and not path(DEST).with_suffix('').exists()
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'));assert backup['sha256'].lower()==EXPECTED and sha(Path(backup['backup']))==EXPECTED
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);assert le.load_level('/Game/Maps/Stage3')
    cast=[a for a in u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors() if a.get_actor_label()=='CINE_MQ_Maou_Actor'];assert len(cast)==1
    comp=cast[0].get_component_by_class(u.SkeletalMeshComponent)
    targets=[i for i,n in enumerate(comp.get_material_slot_names()) if any(k in str(n) for k in ('FaceMouth_00_FACE','Face_00_SKIN','EyeWhite_00_EYE'))];assert len(targets)==3
    copies={}
    def clone(source):
        key=source.get_path_name()
        if key in copies:return copies[key]
        assert key.startswith('/Game/Characters/Maou/DeskMaterials_20261203/')
        p=DEST+'/'+source.get_name();assert not u.EditorAssetLibrary.does_asset_exist(p)
        obj=u.AssetToolsHelpers.get_asset_tools().duplicate_asset(source.get_name(),DEST,source);assert obj
        copies[key]=obj
        if isinstance(obj,u.Material):
            obj.set_editor_property('used_with_skeletal_mesh',True)
            obj.set_editor_property('used_with_morph_targets',True)
            errors=u.MaterialEditingLibrary.recompile_material(obj);assert not errors,errors
        else:
            assert isinstance(obj,u.MaterialInstanceConstant)
            parent=clone(source.get_editor_property('parent'))
            u.MaterialEditingLibrary.set_material_instance_parent(obj,parent)
            u.MaterialEditingLibrary.update_material_instance(obj)
        return obj
    for i in targets:comp.set_material(i,clone(comp.get_material(i)))
    # Save masters before instances so cold runtime loads the correct shader map.
    for key,obj in sorted(copies.items(),key=lambda row:not isinstance(row[1],u.Material)):
        assert u.EditorAssetLibrary.save_loaded_asset(obj,False)
        R['packages_saved']+=1;R['copies'].append({'source':key,'asset':obj.get_path_name(),'sha256':sha(path(obj.get_path_name()))})
    assert all(sha(Path(p))==h for p,h in before.items())
    assert le.save_current_level();R['packages_saved']+=1
    R.update(ok=True,map_before_sha256=EXPECTED,map_after_sha256=sha(MAP),backup=backup,slots=targets)
except Exception:R['error']=traceback.format_exc()
finally:
    R['protected_unchanged']=all(sha(Path(p))==h for p,h in before.items());R['ok']=R['ok'] and R['protected_unchanged']
    (RUN/'ending_morph_materials.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_MORPH_MATERIALS',R['ok'])
if not R['ok']:raise RuntimeError(R.get('error','Preservation failed'))
