"""Transient material A/B diagnostic only; never production playback proof."""
import os,json,traceback
from pathlib import Path
import unreal as u
root=Path(u.Paths.project_dir()).resolve();source=root/'Scripts/CineSets/Stage3UserRevision20261203/film_epilogue_ui.py'
ctx={'__name__':'__transient_material_probe__','__file__':str(source)};exec(compile(source.read_text(encoding='utf-8-sig'),str(source),'exec'),ctx)
S,R,ns=ctx['S'],ctx['R'],ctx['ns'];u.unregister_slate_post_tick_callback(S['handle']);base_tick=ctx['tick']
R['transient_material_diagnostic']={'production_proof':False,'persistent_writes':0,'samples':[],'replacement':None}
opening=json.loads((root/'Saved/CineSets20261202/claude_opening_consumer02/opening_consumer.json').read_text(encoding='utf-8'))
working=u.load_asset(opening['material']);assert working

def tick(dt):
 try:
  base_tick(dt)
  if S.get('done') or S.get('phase')!='play':return
  w=next((i.get_world() for i in u.ObjectIterator(u.GameInstance) if not i.get_name().startswith('Default__') and i.get_world()),None)
  if not w or w.get_name()!='Stage3':return
  widgets=[x for x in u.WidgetLibrary.get_all_widgets_of_class(w,u.CatrunEpilogueWidget,False) if x.is_in_viewport()]
  if not widgets or widgets[0].get_presentation_phase()!='Movie':return
  widget=widgets[0];t=widget.get_media_seconds()
  front=next(x for x in u.ObjectIterator(u.Image) if x.get_name()=='CurrentPicture' and x.get_path_name().startswith(widget.get_path_name()))
  mid=front.get_editor_property('brush').get_editor_property('resource_object');texture=mid.get_texture_parameter_value('MediaTexture')
  for target in (.5,1.2,2.):
   if t>=target and target not in S.setdefault('material_samples',set()):
    row={'target_seconds':target,'observed_seconds':t,'brush_resource':mid.get_path_name(),'material_parent':mid.get_editor_property('parent').get_path_name(),'texture':texture.get_path_name(),'width':texture.get_width(),'height':texture.get_height(),'new_style_output':texture.get_editor_property('new_style_output'),'media_player':texture.get_media_player().get_path_name(),'brush_draw_as':str(front.get_editor_property('brush').get_editor_property('draw_as')),'widget_size':list(u.SlateLibrary.get_local_size(widget.get_cached_geometry()).to_tuple()),'front_size':list(u.SlateLibrary.get_local_size(front.get_cached_geometry()).to_tuple())}
    R['transient_material_diagnostic']['samples'].append(row);S['material_samples'].add(target)
    # The base fixture already requests its first movie shot at .5s. A second
    # Shot in that tick would replace the pending screenshot request.
    if target>.5:ctx['shot'](w,S['pc'],'material_'+str(target).replace('.','_'))
    ns['persist']();break
  if t>=.8 and not R['transient_material_diagnostic']['replacement']:
   replacement=u.MaterialLibrary.create_dynamic_material_instance(w,working);replacement.set_texture_parameter_value('MediaTexture',texture)
   front.set_brush_from_material(replacement);S['probe_mid']=replacement;S['probe_original_mid']=mid
   R['transient_material_diagnostic']['replacement']={'media_seconds':t,'original':mid.get_path_name(),'replacement':replacement.get_path_name(),'replacement_parent':working.get_path_name(),'texture_unchanged':replacement.get_texture_parameter_value('MediaTexture')==texture}
   ns['persist']()
 except Exception:ctx['finish'](traceback.format_exc())
S['handle']=u.register_slate_post_tick_callback(tick)
