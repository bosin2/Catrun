"""Serial repair of saved test-map actor overrides; never edits sequence assets."""
import sys,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
TEST='/Game/Maps/Tests/Stage3_EndingTest_20261204'
R={'ok':False,'map_saved':False,'production_map_saved':False,'sequence_assets_saved':False,'sequences':{}}

def guid_key(value):
    # str(UScriptStruct wrapper) may include a wrapper address; compare GUID bytes.
    return value.export_text()

def find_director():
    found=[a for a in actors() if isinstance(a,u.CatrunEndingDirector)]
    need(len(found)==1,'Exactly one ending director required');return found[0]

def progress(phase):
    R['phase']=phase;write('ending_test_bindings.json',R)

try:
    locked=serial_lock();need(not dirty(),'Pre-existing dirty packages')
    receipt_path=Path(os.environ.get('CATRUN_ENDING_TEST_MAP_RECEIPT',str(ROOT/'Saved/CineSets20261202/ending_test_map01/ending_test_map.json')))
    receipt=read(receipt_path);need(receipt['ok'] and receipt['protected_unchanged'] and receipt['test_map']==TEST,'Initial saved-map receipt required')
    target=ROOT/'Content/Maps/Tests/Stage3_EndingTest_20261204.umap';source=ROOT/'Content/Maps/Stage3.umap'
    expected=receipt['test_map_sha256'];need(sha(target)==expected,'Test map changed since initial author')
    need(sha(source)==receipt['source_map_sha256'],'Production Stage3 changed since copy')
    before=snapshot(exclude=[target]);R['backup']=backup(target)
    levels=u.get_editor_subsystem(u.LevelEditorSubsystem);editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
    progress('load_source_map');need(levels.load_level('/Game/Maps/Stage3'),'Load source Stage3')
    progress('get_source_world');source_world=editor.get_editor_world()
    progress('source_actor_signature');source_signature=signature()
    progress('find_source_director');director=find_director();contracts={}
    for prop in ('arrival','leave_outcome','stay_outcome'):
        progress('source_sequence_actor_'+prop);actor=director.sequences.get_editor_property(prop)
        progress('source_sequence_asset_'+prop);sequence=actor.get_sequence()
        need(sequence.get_path_name()==receipt['sequences'][prop],'Source sequence changed')
        # Actor.FindNamedBindings dereferences its uninitialized editor player.
        # Read tags directly from the sequence asset's bindings instead.
        progress('source_bindings_and_tags_'+prop)
        roots={};bindings=[];all_bindings={guid_key(b.get_id()):b for b in sequence.get_bindings()}
        tagged=[guid for guid,binding in all_bindings.items() if 'CatrunEndingPlayer' in map(str,binding.get_binding_tags())]
        need(len(tagged)==1,'Single native player tag required');player_guid=tagged[0]
        for guid,binding in all_bindings.items():
            progress('source_binding_parent_'+prop+'_'+guid)
            parent=binding.get_parent();root=guid
            while all_bindings[root].get_parent().is_valid():root=guid_key(all_bindings[root].get_parent().get_id())
            row={'guid':guid,'name':binding.get_name(),'parent':guid_key(parent.get_id()) if parent.is_valid() else None,'root':root}
            bindings.append(row)
            if root==player_guid:continue
            progress('source_locator_'+prop+'_'+guid)
            # SequencerScripting LocateBoundObjects creates only a transient evaluation
            # state, no LevelSequencePlayer/actor, playback or camera evaluation.
            resolved=list(sequence.locate_bound_objects(binding,source_world))
            need(resolved and all(o.get_world()==source_world for o in resolved),'Source binding does not resolve in Stage3: '+str(row))
            row['source_objects']=[{'name':o.get_name(),'class':o.get_class().get_path_name(),'source_path':o.get_path_name()} for o in resolved]
            if not parent.is_valid():
                need(all(isinstance(o,u.Actor) for o in resolved),'Root binding is not actor')
                roots[guid]=row['source_objects']
        need(roots,'No nonplayer roots resolved')
        contracts[prop]={'sequence':sequence.get_path_name(),'player_guid':player_guid,'roots':roots,'bindings':bindings,'sequence_sha256':sha(disk(sequence))}
    progress('source_preservation');need(signature()==source_signature and not dirty(),'Read-only source binding resolution modified Stage3')
    progress('load_test_map');need(levels.load_level(TEST),'Load saved test map')
    progress('get_test_world')
    world=editor.get_editor_world();need(world.get_name()=='Stage3_EndingTest_20261204','Wrong repair world')
    progress('test_actor_signature_and_director')
    state=signature();director=find_director();by_name={}
    for actor in actors():by_name.setdefault(actor.get_name(),[]).append(actor)
    for prop,contract in contracts.items():
        progress('test_sequence_actor_'+prop);actor=director.sequences.get_editor_property(prop)
        progress('test_sequence_asset_'+prop);sequence=actor.get_sequence()
        need(sequence.get_path_name()==contract['sequence'],'Copied sequence differs')
        progress('test_sequence_bindings_'+prop)
        bindings={guid_key(b.get_id()):b for b in sequence.get_bindings()}
        progress('read_serialized_overrides_'+prop)
        overrides=actor.get_editor_property('BindingOverrides');need(overrides,'Missing authored override object')
        old_rows=list(overrides.get_editor_property('BindingData'))
        root_guids=set(contract['roots'])
        retained=[r for r in old_rows if guid_key(r.get_editor_property('ObjectBindingId').get_editor_property('Guid')) not in root_guids]
        replacement=[];remapped=[];target_roots={};actor.modify();overrides.modify()
        for guid,source_objects in contract['roots'].items():
            targets=[]
            for original in source_objects:
                matches=by_name.get(original['name'],[])
                need(len(matches)==1 and matches[0].get_class().get_path_name()==original['class'],'Copied object identity mismatch: '+str(original))
                targets.append(matches[0]);target_roots[original['source_path']]=matches[0]
            progress('override_'+prop+'_'+guid)
            # Actor.SetBinding also dereferences an editor-only uninitialized player's
            # evaluation state. Edit its instanced serialized override array directly.
            for target_actor in targets:
                row=u.MovieSceneBindingOverrideData()
                row.set_editor_property('ObjectBindingId',sequence.get_binding_id(bindings[guid]))
                row.set_editor_property('Object',target_actor)
                row.set_editor_property('bOverridesDefault',True)
                replacement.append(row)
            remapped.append({'guid':guid,'source':source_objects,'targets':[o.get_path_name() for o in targets]})
        progress('write_serialized_overrides_'+prop)
        overrides.set_editor_property('BindingData',retained+replacement)
        readback=list(overrides.get_editor_property('BindingData'))
        need([r.export_text() for r in readback]==[r.export_text() for r in retained+replacement],'Serialized override readback mismatch')
        validation=[]
        for row in contract['bindings']:
            if row['root']==contract['player_guid']:
                validation.append(dict(row,status='excluded_native_possessed_player_override'));continue
            objects=[]
            for original in row['source_objects']:
                matches=[(old,new) for old,new in target_roots.items() if original['source_path']==old or original['source_path'].startswith(old+'.')]
                need(len(matches)==1,'Child object has no unique overridden source root: '+str(original))
                old,new=matches[0];suffix=original['source_path'][len(old):]
                target_object=new if not suffix else u.find_object(None,new.get_path_name()+suffix)
                need(target_object and target_object.get_class().get_path_name()==original['class'] and target_object.get_world()==world,'Copied child identity mismatch: '+str(original))
                objects.append(target_object.get_path_name())
            validation.append(dict(row,status='exact_root_relative_object_and_class_verified',objects=objects))
        R['sequences'][prop]={'sequence':contract['sequence'],'sequence_sha256':contract['sequence_sha256'],'root_overrides':remapped,'all_binding_validation':validation}
    progress('test_preservation');need(signature()==state,'Repair changed actor transforms/tags/collision or actor inventory')
    R['validation_method']='Source SequencerScripting locator; exact copied actor/subobject paths and classes. Native player GetBoundObjects validation remains required in subsequent game runtime.'
    R['spawned_resolvers']=0
    locked();need(sha(target)==expected and preserved(before),'Protected content changed before save')
    dirty_before=dirty();need(all(TEST in p for p in dirty_before),'Unexpected dirty package before test-map save: '+str(dirty_before))
    progress('save_test_map_only');need(levels.save_current_level(),'Save repaired test map failed')
    R.update(map_saved=True,test_map=TEST,test_map_sha256_before=expected,test_map_sha256_after=sha(target),source_map_sha256=sha(source),protected_unchanged=preserved(before))
    need(R['protected_unchanged'] and not dirty(),'Post-save preservation failed')
    R['ok']=True
except Exception:R['error']=traceback.format_exc()
write('ending_test_bindings.json',R);need(R['ok'],R.get('error','Test binding repair failed'))
