"""Export actual shared shader probe's Cover channel for offline opening edits; no saves."""
import json,os,time,traceback
from pathlib import Path
import unreal as u
ROOT=Path(u.Paths.project_dir()).resolve();RUN=Path(os.environ['CINESET_RUN'])
P=json.loads((ROOT/'Saved/CineSets20261202/watercolor_wipe_latest.json').read_text())
S={'done':False};R={'ok':False,'source':P,'method':'Actual shared HLSL Surface probe twin, red channel is linear Cover. Slate rendering remains separate.'}
def tick(dt):
 if S['done']:return
 try:
  w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
  if not w or u.GameplayStatics.get_time_seconds(w)<2:return
  S['done']=True
  mid=u.MaterialLibrary.create_dynamic_material_instance(w,u.load_asset(P['probe_material']))
  rt=u.RenderingLibrary.create_render_target2d(w,1920,1080,u.TextureRenderTargetFormat.RTF_RGBA8,u.LinearColor(0,0,0,1),False)
  rt.set_editor_property('target_gamma',1.)
  for k,v in {'PreviewMode':0.,'Seed':0.,'Softness':.12,'NoiseScale':4.,'DirectionRadians':0.,'DirectionWeight':.35}.items():mid.set_scalar_parameter_value(k,v)
  for count in (9,30):
   for n in range(count):
    p=n/(count-1);p=p*p*(3-2*p);mid.set_scalar_parameter_value('Progress',p)
    u.RenderingLibrary.draw_material_to_render_target(w,rt,mid)
    u.RenderingLibrary.export_render_target(w,rt,str(RUN),f'cover{count}_{n:02d}.png')
  R['ok']=all((RUN/f'cover{count}_{n:02d}.png').is_file() for count in (9,30) for n in range(count))
 except Exception:R['error']=traceback.format_exc();S['done']=True
 if S['done']:
  (RUN/'mask_export.json').write_text(json.dumps(R,indent=2));print('CINESET_OPENING_MASK',R['ok'])
  u.unregister_slate_post_tick_callback(S['h']);u.SystemLibrary.quit_editor()
S['h']=u.register_slate_post_tick_callback(tick)

