"""One authorized near-edge mesh + ground-only night MI; create-only packages."""
import copy,json,shutil,sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import author as h
import edge_layout
u=h.u;R=h.report;R['kind']='field_refine_one_edge_night_ground_followup'
TINT=(.30,.35,.25,1.)

def main():
    assert __debug__
    lock=h.PROJECT/'Saved/ClaudeParallel/editor.lock/owner.txt';owner=lock.read_text()
    assert owner.startswith('cine-sets cmd '+h.RUN.name+' pid=')
    h.check_dirty('before_load')
    prior=json.loads((h.PROJECT/'Saved/CineSets20261202/field_refine01/field_refine_report.json').read_text())
    assert prior['ok'] and prior['map_saved']
    map_sha=h.digest(h.MAP_FILE);assert map_sha==prior['map_sha256_after'],'map differs from reviewed field candidate'
    backup=h.PROJECT/'Saved/Backups'/('FieldRefineFollowup_'+h.RUN_ID)/h.MAP_FILE.name
    backup.parent.mkdir(parents=True,exist_ok=False);shutil.copy2(h.MAP_FILE,backup)
    assert h.digest(backup)==map_sha==h.digest(h.MAP_FILE)
    R['backup']={'path':str(backup),'sha256':map_sha}
    assets=list((h.PROJECT/'Content/Cinematics/Sets/CineField').rglob('*.uasset'))
    protected={str(p):h.digest(p) for p in assets};R['protected_assets_before']=protected
    def preserved():return all(Path(p).exists() and h.digest(Path(p))==v for p,v in protected.items())
    assert h.LE.load_level(h.MAP);h.check_dirty('after_load')
    actors=list(h.ACT.get_all_level_actors());before=h.snapshot(actors)
    (h.RUN/'before.json').write_text(json.dumps(before,indent=1),encoding='utf8')
    near,=[a for a in actors if a.get_actor_label()=='Field_Grass_Near']
    ground,=[a for a in actors if a.get_actor_label()=='Field_Ground']
    nc=near.static_mesh_component;gc=ground.static_mesh_component
    expected_near=prior['asset_root']+'/SM_FieldGrass_Near'
    assert h.object_path(nc.static_mesh)==h.object_name(expected_near)
    assert h.object_path(gc.get_material(0))==h.object_name(h.LIT)
    assert not any(str(t).startswith('CineFieldGround') for t in gc.get_editor_property('component_tags'))
    parent=u.load_asset(h.LIT);grass=u.load_asset(h.GRASS);ML=u.MaterialEditingLibrary
    assert set(map(str,ML.get_vector_parameter_names(parent)))=={'Tint'}
    assert set(map(str,ML.get_scalar_parameter_names(parent)))=={'Roughness'}
    assert list(ML.get_material_default_vector_parameter_value(parent,'Tint').to_tuple())==[1,1,1,1]
    assert ML.get_material_default_scalar_parameter_value(parent,'Roughness')==.75
    mesh_path=h.ASSETS+'/SM_FieldGrass_NearEdge';mi_path=h.ASSETS+'/MI_FieldGround_N3'
    assert not h.EAL.does_directory_exist(h.ASSETS)
    geometry,R['geometry']=edge_layout.build()
    h.check_dirty('before_create')
    mesh=h.make_asset(geometry,mesh_path,grass,edge_layout.base.ml)
    mi=u.AssetToolsHelpers.get_asset_tools().create_asset('MI_FieldGround_N3',h.ASSETS,u.MaterialInstanceConstant,u.MaterialInstanceConstantFactoryNew())
    assert mi and h.object_path(mi)==h.object_name(mi_path)
    ML.set_material_instance_parent(mi,parent)
    # UE5.8 MaterialEditingLibrary.cpp:1573-1581 never sets bResult true.
    # Verify the actual parent/parameter readback below, not that broken return.
    ML.set_material_instance_vector_parameter_value(mi,'Tint',u.LinearColor(*TINT))
    ML.update_material_instance(mi)
    assert mi.get_editor_property('parent')==parent
    actual=ML.get_material_instance_vector_parameter_value(mi,'Tint')
    assert max(abs(a-b) for a,b in zip(actual.to_tuple(),TINT))<1e-6
    assert ML.get_material_instance_scalar_parameter_value(mi,'Roughness')==.75
    nc.set_static_mesh(mesh)
    tags=[*gc.get_editor_property('component_tags'),u.Name('CineFieldGroundDay='+h.LIT),u.Name('CineFieldGroundNight='+mi_path)]
    gc.set_editor_property('component_tags',tags);gc.set_material(0,mi)
    expected=copy.deepcopy(before)
    expected[nc.get_path_name()]['mesh']=h.object_path(mesh)
    expected[gc.get_path_name()]['tags']=list(map(str,tags))
    expected[gc.get_path_name()]['materials']=[h.object_path(mi)]
    expected[gc.get_path_name()]['overrides']=[h.object_path(mi)]
    after=h.snapshot(h.ACT.get_all_level_actors())
    R['deltas']={k:{'before':before[k],'after':after.get(k)} for k in before if before[k]!=after.get(k)}
    assert after==expected and len(R['deltas'])==2,'unexpected actor/component change'
    assert preserved()
    allowed={h.MAP,mesh_path,mi_path}
    for path,asset in ((mesh_path,mesh),(mi_path,mi)):
        h.check_dirty('before_save_'+asset.get_name(),allowed)
        assert lock.read_text()==owner and h.digest(h.MAP_FILE)==map_sha and preserved()
        assert h.EAL.save_loaded_asset(asset,False)
        R['assets_created'][path]={'sha256':h.digest(h.package_file(path))}
        allowed.remove(path)
    h.check_dirty('before_map_save',{h.MAP})
    assert h.snapshot(h.ACT.get_all_level_actors())==expected
    assert lock.read_text()==owner and h.digest(h.MAP_FILE)==map_sha and preserved()
    assert h.LE.save_current_level()
    R.update(map_saved=True,map_sha256_after=h.digest(h.MAP_FILE),protected_unchanged=preserved(),
             night_ground={'material':mi_path,'parent':h.LIT,'Tint':TINT,'Roughness':.75},day_ground_material=h.LIT)
    assert R['protected_unchanged'];R['ok']=True

try:
    main();print('CINESET_FIELD_FOLLOWUP_OK')
except Exception:
    R['error']=traceback.format_exc();print('CINESET_FIELD_FOLLOWUP_FAIL',R['error']);raise
finally:
    (h.RUN/'followup_report.json').write_text(json.dumps(R,indent=1),encoding='utf8')
