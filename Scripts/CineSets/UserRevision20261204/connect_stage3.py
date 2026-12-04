"""Serially connect Claude's revision and the geometry-bounded sanctuary."""
import sys, traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'World'))
from common import *

R={'ok':False,'map_saved':False,'sequences':{}}
try:
    locked=serial_lock();need(not dirty(),'Preexisting dirty packages')
    prior=Path(os.environ['CATRUN_PRIOR_STAGE3_RECEIPT']);creative=Path(os.environ['CATRUN_ENDING_CREATIVE_RECEIPT'])
    baseline=read(prior);candidate=read(creative);path=ROOT/'Content/Maps/Stage3.umap'
    need(baseline['ok'] and sha(path)==baseline['map_sha256_after'] and candidate['ok'],'Input receipt mismatch')
    protected=snapshot(exclude=[path]);R['backup']=backup(path)
    le=u.get_editor_subsystem(u.LevelEditorSubsystem);need(le.load_level('/Game/Maps/Stage3'),'Load Stage3')
    labels={a.get_actor_label():a for a in actors()};before=signature()
    threshold=labels['S3_Art26_Threshold_GateHall'];origin,extent=threshold.get_actor_bounds(False)
    need(abs(origin.y+2915)<3 and abs(extent.y-15)<3,'Gate hall entrance geometry changed')
    directors=[a for a in actors() if isinstance(a,u.CatrunEndingDirector)]
    need(len(directors)==1,'Expected one saved ending director');director=directors[0]
    volume=director.get_editor_property('sanctuary_volume');need(volume,'Native SanctuaryVolume missing')
    for kind,label in [('e1','CINE_Ending_E1'),('a','CINE_Ending_A'),('b','CINE_Ending_B')]:
        a=labels[label];old=a.get_sequence();need(old.get_path_name()==baseline['sequences'][kind]['new'],'Existing sequence changed')
        seq=u.load_asset(candidate['sequences'][kind]['sequence'])
        need(seq and not seq.get_spawnables() and seq.get_playback_end()==old.get_playback_end(),'Unexpected candidate timing/spawnables')
        a.modify();a.set_editor_property('level_sequence_asset',seq)
        R['sequences'][kind]={'old':old.get_path_name(),'new':seq.get_path_name()}
    director.modify();volume.modify();director.set_editor_property('enable_sanctuary',True)
    volume.set_world_location(u.Vector(-250,-3735,225),False,True)
    volume.set_box_extent(u.Vector(720,835,275),False)
    need(volume.get_collision_enabled()==u.CollisionEnabled.NO_COLLISION,'Sanctuary must not block player')
    need(director.contains_sanctuary_point(u.Vector(-250,-3000,30)),'Hall interior absent')
    need(not director.contains_sanctuary_point(u.Vector(-250,-2820,30)),'Entrance exterior included')
    after=signature()
    for key,row in before.items():
        if key==director.get_path_name():
            row['components'].pop(volume.get_name(),None);after[key]['components'].pop(volume.get_name(),None)
    need(after==before,'Unrelated scene transform/collision changed')
    R['sanctuary']={'director':director.get_path_name(),'center':[-250,-3735,225],'extent':[720,835,275],
       'entrance_threshold':threshold.get_actor_label(),'entrance_bounds':[list(origin.to_tuple()),list(extent.to_tuple())]}
    if os.environ.get('CATRUN_WALL_TRANSLUCENT_RECEIPT'):
        from apply_wall_translucent import apply_current
        R['walls']=apply_current(os.environ['CATRUN_WALL_TRANSLUCENT_RECEIPT'])
    if os.environ.get('CATRUN_DAY_CONSUMER_RECEIPT'):
        epi_path=Path(os.environ['CATRUN_DAY_CONSUMER_RECEIPT']);epi=read(epi_path)
        need(epi['ok'] and epi['protected_unchanged'] and epi['duration_seconds']==8,'Invalid new day consumer')
        need(all(sha(disk(p))==h for p,h in epi['asset_hashes'].items()),'Day consumer assets changed')
        old=director.get_editor_property('epilogue_class')
        need(old.get_path_name()==epi['prior_consumer']+'/WBP_Epilogue.WBP_Epilogue_C','Existing epilogue changed')
        new=u.load_class(None,epi['widget_class']);need(new,'New day consumer missing')
        director.set_editor_property('epilogue_class',new)
        R['epilogue']={'old':old.get_path_name(),'new':new.get_path_name(),'receipt':str(epi_path)}
    locked();need(sha(path)==baseline['map_sha256_after'] and preserved(protected),'Concurrent writer')
    need(le.save_current_level(),'Stage3 save failed')
    R.update(ok=True,map_saved=True,map_sha256_before=baseline['map_sha256_after'],map_sha256_after=sha(path),
      protected_unchanged=preserved(protected),creative_receipt=str(creative),prior_layout_receipt=str(prior))
    need(R['protected_unchanged'] and not dirty(),'Save preservation failed')
except Exception:R.update(ok=False,error=traceback.format_exc())
write('layout_applied.json',R);need(R['ok'],R.get('error','Failed'))
