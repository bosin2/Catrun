"""Focused diagnostic: whole-viewport first, then isolated widget renders. No full-flow pass claim."""
import os,json,time,traceback
from pathlib import Path
import unreal as u
root=Path(u.Paths.project_dir()).resolve();run=Path(os.environ['CINESET_RUN'])
source=root/'Scripts/CineSets/Stage3UserRevision20261203/film_epilogue_ui.py'
ctx={'__name__':'__movie_texture_probe__','__file__':str(source)};exec(compile(source.read_text(encoding='utf-8-sig'),str(source),'exec'),ctx)
S,R,ns=ctx['S'],ctx['R'],ctx['ns'];u.unregister_slate_post_tick_callback(S['handle']);base_tick=ctx['tick']
R['kind']='focused_movie_texture_diagnostic';R['production_flow_pass']=False
R['diagnostic']={'samples':[],'isolated_draw_after_viewport':True}

def end(error=None):
 if S.get('done'):return
 S['done']=True
 R.update(error=error,protected_unchanged=all(ns['sha'](Path(p))==h for p,h in ns['before'].items()))
 R['ok']=not error and R['protected_unchanged'] and bool(R['diagnostic'].get('draw_exports'))
 (run/'movie_texture_probe.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
 print('MOVIE_TEXTURE_PROBE',R['ok'],error)
 u.unregister_slate_post_tick_callback(S['handle']);u.SystemLibrary.quit_editor()
ctx['finish']=end;ns['finish']=end

def describe(mat):
 rows=[]
 for ex in u.ObjectIterator(u.MaterialExpressionTextureSampleParameter2D):
  if ex.get_outer()!=mat:continue
  row={'expression':ex.get_path_name()}
  for prop in ('parameter_name','sampler_type','texture'):
   try:
    value=ex.get_editor_property(prop)
    row[prop]=value.get_path_name() if isinstance(value,u.Object) else str(value)
    if prop=='texture' and value:
     row['default_texture_class']=value.get_class().get_name()
     if isinstance(value,u.MediaTexture):row['default_texture_new_style_output']=value.get_editor_property('new_style_output')
   except Exception as error:row[prop+'_unavailable']=str(error)
  rows.append(row)
 return rows

def tick(dt):
 try:
  if S.get('draw_done'):
   if time.monotonic()-S['draw_done']>.8:end()
   return
  base_tick(dt)
  if S.get('done') or S.get('phase')!='play':return
  w=S['cat'].get_world();widgets=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunEpilogueWidget,False) if x.is_in_viewport()]
  if not widgets or widgets[0].get_presentation_phase()!='Movie':return
  widget=widgets[0];t=widget.get_media_seconds()
  front=next(x for x in u.ObjectIterator(u.Image) if x.get_name()=='CurrentPicture' and x.get_path_name().startswith(widget.get_path_name()))
  mid=front.get_editor_property('brush').get_editor_property('resource_object');tx=mid.get_texture_parameter_value('MediaTexture')
  if 'original_mid' not in S:
   S['original_mid']=mid;S['movie_texture']=tx
   R['diagnostic']['original_expressions']=describe(mid.get_editor_property('parent'))
  for target in (.5,1.2,2.):
   if t>=target and target not in S.setdefault('sample_targets',set()):
    row={'target':target,'time':t,'parent':mid.get_editor_property('parent').get_path_name(),'texture':tx.get_path_name(),'new_style_output':tx.get_editor_property('new_style_output'),'dimensions':[tx.get_width(),tx.get_height()]}
    R['diagnostic']['samples'].append(row);S['sample_targets'].add(target)
    if target>.5:ctx['shot'](w,S['pc'],'viewport_'+str(target).replace('.','_'))
    break
  if t>=1.3 and not S.get('color_mid'):
   color=u.load_asset('/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_movie_color01/M_UI_DayMovie_Color')
   assert color,'Fresh Color candidate unavailable'
   S['color_mid']=u.MaterialLibrary.create_dynamic_material_instance(w,color);S['color_mid'].set_texture_parameter_value('MediaTexture',tx)
   front.set_brush_from_material(S['color_mid']);R['diagnostic']['color_expressions']=describe(color)
   R['diagnostic']['swap_seconds']=t
  if t>=2.15:
   tx.get_media_player().pause();exports=[]
   for label,material in [('original',S['original_mid']),('color',S['color_mid'])]:
    front.set_brush_from_material(material)
    target=widget.capture_diagnostic_slate(u.IntPoint(888,500));assert target
    S['target_'+label]=target
    u.RenderingLibrary.export_render_target(w,target,str(run),'draw_'+label+'.exr');exports.append(str(run/('draw_'+label+'.exr')))
   # Positive control: same UI Color parent, known ordinary image parameter.
   static=u.load_asset('/Game/Cinematics/OpeningEnding/Epilogue20261203/Run_ending_epilogue01/T_EP_A1_Field')
   S['color_mid'].set_texture_parameter_value('MediaTexture',static)
   front.set_brush_from_material(S['color_mid'])
   target=widget.capture_diagnostic_slate(u.IntPoint(888,500));S['static_target']=target
   u.RenderingLibrary.export_render_target(w,target,str(run),'draw_static_control.exr');exports.append(str(run/'draw_static_control.exr'))
   # Direct texture sampling bypasses the UMG material entirely.
   for label,texture in [('media',tx),('static',static)]:
    try:
     target=u.RenderingLibrary.create_render_target2d(w,888,500,u.TextureRenderTargetFormat.RTF_RGBA16F)
     S['canvas_'+label]=target
     canvas,size,draw_context=u.RenderingLibrary.begin_draw_canvas_to_render_target(w,target)
     canvas.draw_texture(texture,u.Vector2D(0,0),size,u.Vector2D(0,0),u.Vector2D(1,1),u.LinearColor(1,1,1,1),u.BlendMode.BLEND_OPAQUE)
     u.RenderingLibrary.end_draw_canvas_to_render_target(w,draw_context)
     u.RenderingLibrary.export_render_target(w,target,str(run),'canvas_'+label+'.exr');exports.append(str(run/('canvas_'+label+'.exr')))
    except Exception as error:R['diagnostic']['canvas_'+label+'_error']=traceback.format_exc()
   R['diagnostic']['draw_exports']=exports;R['diagnostic']['paused_seconds']=t;S['draw_done']=time.monotonic()
  ns['persist']()
 except Exception:end(traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
