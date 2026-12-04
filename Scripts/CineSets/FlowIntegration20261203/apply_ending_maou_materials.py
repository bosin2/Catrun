"""Reuse the opening's existing Maou per-actor materials on the ending actor.
Reads Cine_Field without saving it, then saves only Stage3 with a current backup.
"""
import hashlib,json,os,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN']).resolve()
R={'ok':False,'packages_saved':0}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
try:
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);ac=u.get_editor_subsystem(u.EditorActorSubsystem)
    field=ROOT/'Content/Maps/Cinematic/Cine_Field.umap';field_sha=sha(field)
    stage=ROOT/'Content/Maps/Stage3.umap';stage_sha=sha(stage)
    backup=json.loads((RUN/'backup.json').read_text(encoding='utf-8-sig'))
    assert backup['sha256'].lower()==stage_sha and sha(Path(backup['backup']))==stage_sha
    assert le.load_level('/Game/Maps/Cinematic/Cine_Field')
    sources=[a for a in ac.get_all_level_actors() if a.get_actor_label()=='CINE_Opening_Maou_Field']
    assert len(sources)==1
    c=sources[0].get_component_by_class(u.SkeletalMeshComponent)
    mesh=c.get_skinned_asset();mesh_path=mesh.get_path_name()
    materials=[c.get_material(i) for i in range(c.get_num_materials())]
    slots=[str(n) for n in c.get_material_slot_names()]
    assert len(materials)==len(slots) and all(materials)
    assert all(m.get_path_name().startswith('/Game/Characters/Maou/') for m in materials)
    pinned={str(ROOT/'Content'/(m.get_path_name().split('.')[0][6:]+'.uasset')):sha(ROOT/'Content'/(m.get_path_name().split('.')[0][6:]+'.uasset')) for m in materials}
    assert le.load_level('/Game/Maps/Stage3')
    actors=ac.get_all_level_actors()
    targets=[a for a in actors if a.get_actor_label()=='CINE_MQ_Maou_Actor'];assert len(targets)==1
    target=targets[0];comp=target.get_component_by_class(u.SkeletalMeshComponent)
    assert comp.get_skinned_asset().get_path_name()==mesh_path
    assert [str(n) for n in comp.get_material_slot_names()]==slots
    before=[str(comp.get_material(i)) for i in range(len(materials))]
    for i,m in enumerate(materials):comp.set_material(i,m)
    assert all(comp.get_material(i)==m for i,m in enumerate(materials))
    assert le.save_current_level()
    assert sha(field)==field_sha and all(sha(Path(p))==h for p,h in pinned.items())
    R.update(ok=True,packages_saved=1,map_before_sha256=stage_sha,map_after_sha256=sha(stage),backup=backup,
             source_map_unchanged=True,source_map_sha256=field_sha,source_mesh=mesh_path,
             materials=[{'slot':s,'asset':m.get_path_name()} for s,m in zip(slots,materials)],
             material_files_unchanged=pinned,previous_materials=before)
except Exception:R['error']=traceback.format_exc()
finally:
    (RUN/'ending_maou_materials.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
    print('CINESET_ENDING_MAOU_MATERIALS',R['ok'])
if not R['ok']:raise RuntimeError(R['error'])
