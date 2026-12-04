"""Read-only actual saved ending binding resolution, no playback or package writes."""
import unreal as u
import os,json,time,traceback
from pathlib import Path
R=Path(os.environ['CINESET_RUN']);S={'start':time.monotonic()}
def tick(dt):
 try:
  assert time.monotonic()-S['start']<90,'world timeout'
  w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
  if not w or u.GameplayStatics.get_time_seconds(w)<3:return
  directors=u.GameplayStatics.get_all_actors_of_class(w,u.CatrunEndingDirector);assert len(directors)==1
  d=directors[0];out={'ok':True,'world':w.get_path_name(),'armed':d.sequences.is_armed(),'failure':str(d.sequences.get_last_arm_failure()),'sequences':{}}
  for k,p in {'e1':'arrival','a':'leave_outcome','b':'stay_outcome'}.items():
   actor=d.sequences.get_editor_property(p);seq=actor.get_sequence();player=actor.get_editor_property('sequence_player')
   rows=[]
   for b in seq.get_bindings():
    parent=b.get_parent();objects=player.get_bound_objects(seq.get_binding_id(b))
    rows.append({'name':b.get_name(),'id':str(b.get_id()),'parent':parent.get_name() if parent.is_valid() else None,'objects':[x.get_path_name() for x in objects],'tracks':[str(t.get_class().get_name()) for t in b.get_tracks()]})
   out['sequences'][k]={'asset':seq.get_path_name(),'bindings':rows,'unresolved':[r for r in rows if not r['objects']]}
  (R/'bindings.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
 except Exception:
  (R/'bindings.json').write_text(json.dumps({'ok':False,'error':traceback.format_exc()},indent=2),encoding='utf-8')
 else:
  pass
 if (R/'bindings.json').exists():
  u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
S['handle']=u.register_slate_post_tick_callback(tick)
