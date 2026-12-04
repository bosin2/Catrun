"""One guarded Stage3 save: warehouse cover/access and Claude ending references."""
import hashlib
import json
import os
import shutil
import traceback
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
MAP = ROOT/'Content/Maps/Stage3.umap'
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def vec(v): return list(v.to_tuple())
def need(v, message):
    if not v: raise RuntimeError(message)
report = dict(ok=False, map_saved=False, moves=[], sweeps=[], sight=[], runtime_tested=False)
try:
    lock=ROOT/'Saved/ClaudeParallel/editor.lock/owner.txt'
    owner=lock.read_text()
    def locked(): need(lock.read_text()==owner and owner.startswith('cine-sets cmd '+RUN.name+' pid='),'Serial ownership lost')
    locked()
    need(not (RUN/'layout_applied.json').exists(),'Fresh receipt required')
    before_hash=sha(MAP)
    protected={str(p):sha(p) for folder in ('Content','Config','Saved/SaveGames') for p in (ROOT/folder).rglob('*') if p.is_file() and p.resolve()!=MAP}
    le=u.get_editor_subsystem(u.LevelEditorSubsystem)
    need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    ed=u.get_editor_subsystem(u.EditorActorSubsystem)
    actors=list(ed.get_all_level_actors()); labels={a.get_actor_label():a for a in actors}
    before={a.get_path_name():a.get_actor_transform().export_text() for a in actors}
    moved=set()
    def move(label, delta):
        a=labels[label]; old=a.get_actor_location(); a.modify()
        a.set_actor_location(old+u.Vector(*delta),False,True)
        moved.add(a.get_path_name())
        report['moves'].append(dict(label=label,old=vec(old),new=vec(a.get_actor_location())))
    # Stagger existing solid cover, keep attached back boards aligned.
    for label, target, attached in [
        ('S3_Cabinet1',(550,-1100,0),['S3_Art26_CabinetBack_1']),
        ('S3_Cabinet2',(810,-1020,0),['S3_Art26_CabinetBack_2']),
        ('S3_Shield1',(520,-1240,0),['S3_Art26_RackBack_Warehouse1']),
        ('S3_Shield2',(800,-1240,0),['S3_Art26_RackBack_Warehouse2']),
        ('S3_ArmorRack1',(1030,-960,0),[]),
        ('S3_ArmorRack2',(1030,-1200,0),[]),
        ('S3_SupplyBox',(450,-1435,0),[]),
    ]:
        delta=u.Vector(*target)-labels[label].get_actor_location()
        for name in [label]+attached: move(name,vec(delta))
    # Clear H3's north continuation; move linked mechanics and chains together.
    family=[k for k in labels if k.startswith('S3_Release2_') or k.startswith('S3_GothicConnections_E2_')]
    need('S3_Release2_Housing' in family and 'S3_Release2_Ring' in family,'Release2 family missing')
    need((labels['S3_Release2_Housing'].get_actor_location()-u.Vector(1090,-1660,0)).length()<.1,'Unexpected Release2 baseline')
    family_before={name:labels[name].get_actor_location() for name in family}
    for name in family:
        if not labels[name].get_attach_parent_actor(): move(name,[-190,0,0])
    for name in family:
        need((labels[name].get_actor_location()-family_before[name]-u.Vector(-190,0,0)).length()<.1,'Release2 attachment moved incorrectly: '+name)
        moved.add(labels[name].get_path_name())
    presenter=labels.get('S3_PolishPresenter')
    if presenter is None:
        presenter=next((a for a in actors if 'BP_S3Polish_Presenter' in a.get_class().get_path_name()),None)
    need(presenter,'Missing Stage3 presentation actor')
    for c in presenter.get_components_by_class(u.SceneComponent):
        if c.get_name() in ('LockSigil1','LockLight1','LockBeam1'):
            c.modify(); c.set_world_location(c.get_world_location()+u.Vector(-190,0,0),False,True)
    report['release2_family']=family
    # These props are not wall-group CPD members. Reject stale geometry bindings.
    for a in actors:
        if a.get_path_name() not in moved: continue
        for c in a.get_components_by_class(u.PrimitiveComponent):
            data=list(c.get_editor_property('custom_primitive_data').get_editor_property('data'))
            need(not any(abs(x)>.001 for x in data[16:24]),'Moved actor has wall-group bounds: '+a.get_actor_label())
    cat=labels['S3_Player']; cap=cat.get_component_by_class(u.CapsuleComponent)
    radius=cap.get_scaled_capsule_radius(); half=cap.get_scaled_capsule_half_height()
    def hitrow(hit):
        if not hit: return None
        d=hit.to_dict(); return dict(actor=d['hit_actor'].get_actor_label() if d['hit_actor'] else None,blocking=d['blocking_hit'],overlap=d['initial_overlap'])
    # Actual capsule/profile sweeps in both directions. Runtime walk follows separately.
    routes=[('H3Extended',(1100,-1860),(1100,-1570)),
            ('WarehouseExit',(1000,-1320),(1000,-1580)),
            ('WarehouseMiddle',(650,-900),(650,-1320)),
            ('WarehouseEast',(1135,-900),(1135,-1450)),
            ('Release2Approach',(890,-1550),(890,-1575))]
    for name,p,q in routes:
        for start,end in ((p,q),(q,p)):
            h=u.SystemLibrary.capsule_trace_single_by_profile(world,u.Vector(*start,half+2.2),u.Vector(*end,half+2.2),radius,half,'Pawn',False,[cat],u.DrawDebugTrace.NONE,False)
            row=dict(route=name,start=start,end=end,hit=hitrow(h)); report['sweeps'].append(row)
            need(not h or not h.to_dict()['blocking_hit'],'Blocked candidate route '+str(row))
    candle=labels['S3_Candle_WarehouseNorth']
    # Native perception uses a horizontal complex trace at floor+100cm.
    for target in ((700,-1190),(550,-950)):
        start=candle.get_actor_location(); start.z=102.2
        hit=u.SystemLibrary.line_trace_single(world,start,u.Vector(*target,102.2),u.TraceTypeQuery.TRACE_TYPE_QUERY1,True,[cat,candle],u.DrawDebugTrace.NONE,False)
        row=dict(target=target,hit=hitrow(hit)); report['sight'].append(row)
        need(hit and hit.to_dict()['blocking_hit'],'Cover did not block sight '+str(target))
    receipt=json.loads((ROOT/'Saved/CineSets20261202/claude_end02/claude_ending.json').read_text())
    need(receipt['ok'],'Claude sequence receipt failed')
    report['sequences']={}
    for kind, label in [('e1','CINE_Ending_E1'),('a','CINE_Ending_A'),('b','CINE_Ending_B')]:
        actor=labels[label]; old=actor.get_sequence()
        need('/EndingAudio20261203/Run_ending_audio01/' in old.get_path_name(),'Unexpected current ending')
        sequence=u.load_asset(receipt['sequences'][kind]['sequence'])
        need(sequence and sequence.get_playback_end()==receipt['sequences'][kind]['end'],'Sequence duration mismatch')
        actor.modify(); actor.set_editor_property('level_sequence_asset',sequence)
        report['sequences'][kind]=dict(old=old.get_path_name(),new=sequence.get_path_name())
    labels['S3_SoundGrid'].build_grid()
    after={a.get_path_name():a.get_actor_transform().export_text() for a in ed.get_all_level_actors()}
    need(set(before)==set(after),'Actor identity/count changed')
    need(all(after[k]==v for k,v in before.items() if k not in moved),'Unrelated actor transform changed')
    need(all(sha(p)==h for p,h in protected.items()),'Protected file changed')
    backup=RUN/'Before/Stage3.umap'; backup.parent.mkdir(); shutil.copy2(MAP,backup)
    need(sha(backup)==before_hash and sha(MAP)==before_hash,'Concurrent Stage3 write')
    locked(); need(le.save_current_level(),'Stage3 save failed')
    report.update(map_saved=True,map_sha256_before=before_hash,map_sha256_after=sha(MAP),backup=str(backup),actor_count=len(actors),protected_unchanged=all(sha(p)==h for p,h in protected.items()))
    need(report['protected_unchanged'],'Protected write occurred')
    report['ok']=True
except Exception:
    report['error']=traceback.format_exc()
finally:
    (RUN/'layout_applied.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
need(report['ok'],report.get('error','apply failed'))
