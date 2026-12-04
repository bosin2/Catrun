"""Keep the whole cat in front of the exit card and blend the floor into light."""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
MAP=ROOT/'Content/Maps/Stage3.umap';EXPECTED='a07e486f7f5a7361da154a75ba86f09c0318a9b1c03dfa7c1862d88e7d945a46'
DEST='/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_ExitLight01'
R={'ok':False,'packages_saved':0}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    assert sha(MAP)==EXPECTED
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'));assert backup['sha256'].lower()==EXPECTED and sha(Path(backup['backup']))==EXPECTED
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);assert le.load_level('/Game/Maps/Stage3')
    acts=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors();by={a.get_actor_label():a for a in acts}
    card=by['CINE_HallLight_20261202_214230_8578587f72bb'];floor=by['CINE_Ending_ExitFloor_20261203'];back=by['CINE_Ending_ExitBacklight_20261203']
    assert card.get_editor_property('hidden') and floor.get_editor_property('hidden') and back.get_editor_property('hidden')
    selected={card,floor};untouched={a.get_path_name():a.get_actor_transform().export_text() for a in acts if a not in selected}
    # Final cat center is Y=-5000, so this gives over five metres of clearance.
    oldcard=card.get_actor_transform().export_text();card.set_actor_location(u.Vector(-250,-5600,600),False,True)
    sc=card.get_actor_scale3d();card.set_actor_scale3d(u.Vector(sc.x*2,sc.y,sc.z))
    floor.set_actor_location(u.Vector(-250,-5100,-5),False,True);floor.set_actor_scale3d(u.Vector(24,11,.1))
    name='M_EndingExitFloor';assert not u.EditorAssetLibrary.does_asset_exist(DEST+'/'+name)
    mat=u.AssetToolsHelpers.get_asset_tools().create_asset(name,DEST,u.Material,u.MaterialFactoryNew());mel=u.MaterialEditingLibrary
    def expr(cls,x,y,**props):
        e=mel.create_material_expression(mat,cls,x,y)
        for k,v in props.items():e.set_editor_property(k,v)
        return e
    wp=expr(u.MaterialExpressionWorldPosition,-600,100)
    ramp=expr(u.MaterialExpressionCustom,-300,100,code='float t=saturate((-P.y-4550.0)/450.0); return 8.0*t*t*(3.0-2.0*t);',output_type=u.CustomMaterialOutputType.CMOT_FLOAT1)
    inp=u.CustomInput();inp.set_editor_property('input_name','P');ramp.set_editor_property('inputs',[inp])
    assert mel.connect_material_expressions(wp,'',ramp,'P')
    assert mel.connect_material_property(ramp,'',u.MaterialProperty.MP_EMISSIVE_COLOR)
    color=expr(u.MaterialExpressionConstant3Vector,-300,-150,constant=u.LinearColor(.8,.8,.8,1))
    rough=expr(u.MaterialExpressionConstant,-300,300,r=.8)
    assert mel.connect_material_property(color,'',u.MaterialProperty.MP_BASE_COLOR)
    assert mel.connect_material_property(rough,'',u.MaterialProperty.MP_ROUGHNESS)
    errors=mel.recompile_material(mat);assert not errors,errors
    assert u.EditorAssetLibrary.save_loaded_asset(mat,False);R['packages_saved']+=1
    floor.static_mesh_component.set_material(0,mat)
    back.get_component_by_class(u.RectLightComponent).set_editor_property('contact_shadow_length',.1)
    assert untouched=={a.get_path_name():a.get_actor_transform().export_text() for a in acts if a not in selected}
    assert le.save_current_level();R['packages_saved']+=1
    R.update(ok=True,map_before_sha256=EXPECTED,map_after_sha256=sha(MAP),backup=backup,card_before=oldcard,card_after=card.get_actor_transform().export_text(),floor_material=mat.get_path_name(),normal_game_hidden=True,unrelated_transforms_unchanged=len(untouched))
except Exception:R['error']=traceback.format_exc()
finally:(RUN/'ending_a_scene.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
print('CINESET_ENDING_A_SCENE',R['ok'])
if not R['ok']:raise RuntimeError(R['error'])
