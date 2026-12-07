import bpy, json, sys, hashlib, math
from pathlib import Path
from mathutils import Vector,Matrix
ROOT=Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v11_ModelInkLines")
(ROOT/"CatIDs").mkdir(parents=True,exist_ok=True)
sys.path.insert(0,r"C:/Users/whghk/.codex/skills/blender-core/scripts")
import env_report
(ROOT/"blender_environment.json").write_text(json.dumps(env_report.run(),default=str,indent=2))
SOURCE=Path(bpy.data.filepath)
mesh=bpy.data.objects["SK_BlackCat_Final"];arm=bpy.data.objects["ARM_BlackCat_Final"]
def geometry_hash():
 return hashlib.sha256(repr(([(tuple(v.co)) for v in mesh.data.vertices],[(tuple(p.vertices),p.material_index) for p in mesh.data.polygons],[(b.name,tuple(b.head_local),tuple(b.tail_local)) for b in arm.data.bones])).encode()).hexdigest()
before=geometry_hash()
for path,names in [(r"D:/Catrun/SourceArt/BlackCat/SitSleep20261125/SK_BlackCat_SeatedLowPoly.blend",["AN_BlackCat_SitPose"]),(r"D:/CatrunCandidates/Opening/Run_20261203_OpeningHugSlow02/Opening_KneelHug_work.blend",["AN_BlackCat_Opening_HeldInArmsSlow"])]:
 with bpy.data.libraries.load(path,link=False) as (src,dst): dst.actions=names
sc=bpy.context.scene
sc.render.engine='BLENDER_EEVEE'
sc.render.resolution_x=700;sc.render.resolution_y=700;sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGBA'
sc.render.film_transparent=True;sc.view_settings.view_transform='Standard'
sc.render.use_freestyle=False
fs=bpy.context.view_layer.freestyle_settings
ls=fs.linesets[0]
ls.select_crease=False;ls.select_border=False
ls.select_silhouette=True;ls.select_contour=True;ls.select_external_contour=True
ls.select_material_boundary=False
ls.select_by_face_marks=True;ls.face_mark_condition='ONE';ls.face_mark_negation='EXCLUSIVE'
ls.linestyle=bpy.data.linestyles.new('ModelContour')
ls.linestyle.color=(.025,.025,.025);ls.linestyle.thickness=.7
if sc.world is None:sc.world=bpy.data.worlds.new('InkWorld')
sc.world.color=(0,0,0)
camdata=bpy.data.cameras.new("InkCamera");cam=bpy.data.objects.new("InkCamera",camdata);sc.collection.objects.link(cam);sc.camera=cam
camdata.type='ORTHO';camdata.lens=50
for m in mesh.data.materials:
 m.use_nodes=True;n=m.node_tree.nodes;n.clear();out=n.new('ShaderNodeOutputMaterial');em=n.new('ShaderNodeEmission')
 # Flat semantic regions; no new geometry, lighting or texture interpretation
 v={'Cat_Fur':.16,'Cat_Eye':.85,'Cat_Pupil':.035,'Cat_Nose':.40,'Collar_Red':.30,'Bell_Gold':.60,'Bell_Clapper':.13}.get(m.name,.35)
 em.inputs['Color'].default_value=(v,v,v,1);m.node_tree.links.new(em.outputs[0],out.inputs['Surface'])
 if m.name=='Cat_Fur':
  geo=n.new('ShaderNodeNewGeometry');dot=n.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT';dot.inputs[1].default_value=(-.3,-.8,.7)
  ramp=n.new('ShaderNodeMapRange');ramp.inputs['From Min'].default_value=-1;ramp.inputs['From Max'].default_value=1;ramp.inputs['To Min'].default_value=.08;ramp.inputs['To Max'].default_value=.28
  m.node_tree.links.new(geo.outputs['Normal'],dot.inputs[0]);m.node_tree.links.new(dot.outputs['Value'],ramp.inputs['Value']);m.node_tree.links.new(ramp.outputs['Result'],em.inputs['Color'])
# A separate material-ID render supplies exact original feature boundaries.
for m in mesh.data.materials:
 nt=m.node_tree
 em=next(n for n in nt.nodes if n.type=='EMISSION')
 for link in list(em.inputs['Color'].links):nt.links.remove(link)
 color={'Cat_Fur':(.7,0,0,1),'Cat_Eye':(0,.7,0,1),'Cat_Pupil':(0,0,.7,1),'Cat_Nose':(.7,.7,0,1),'Collar_Red':(0,.7,.7,1),'Bell_Gold':(.7,0,.7,1),'Bell_Clapper':(.3,.3,.3,1)}.get(m.name,(.7,0,0,1))
 em.inputs['Color'].default_value=color
specs=[
("OP_00_HallPaint","AN_BlackCat_SitPose",31,(.55,-1,.5),False),
("OP_01_Window","AN_BlackCat_CautiousWalk",32,(.9,-.5,.3),False),
("OP_02_Caught","AN_BlackCat_Idle",1,(-.65,-1,.2),False),
("OP_03_Command","AN_BlackCat_SitPose",31,(.55,-1,.25),False),
("OP_04a_Bell","AN_BlackCat_SitPose",31,(.55,-1,.25),True),
("OP_04b_HeadsTurn","AN_BlackCat_SitPose",31,(-.55,-1,.25),True),
("OP_05_WindowNight","AN_BlackCat_SitPose",31,(.5,1,.25),True),
("OP_06_Sleep","AN_BlackCat_Sleep",100,(1,-.3,.65),True)]
report=[]
for name,action,frame,view,bell in specs:
 if name not in ['OP_03_Command','OP_04b_HeadsTurn']:continue
 a=bpy.data.actions[action];arm.animation_data_create();arm.animation_data.action=a
 if len(a.slots):arm.animation_data.action_slot=a.slots[0]
 for track in arm.animation_data.nla_tracks:track.mute=True
 marks=mesh.data.attributes.get('freestyle_face') or mesh.data.attributes.new('freestyle_face','BOOLEAN','FACE')
 for p in mesh.data.polygons:
  marks.data[p.index].value=(not bell and mesh.data.materials[p.material_index].name in ['Bell_Clapper','Bell_Gold','Collar_Red'])
 # Bell continuity only, material transparency; mesh data untouched.
 for m in mesh.data.materials:
  if m.name in ['Bell_Clapper','Bell_Gold','Collar_Red']:
   nt=m.node_tree;out=next(n for n in nt.nodes if n.type=='OUTPUT_MATERIAL')
   if bell:shader=next(n for n in nt.nodes if n.type=='EMISSION')
   else:shader=next((n for n in nt.nodes if n.type=='BSDF_TRANSPARENT'),None) or nt.nodes.new('ShaderNodeBsdfTransparent')
   nt.links.new(shader.outputs[0],out.inputs['Surface'])
 sc.frame_set(frame);bpy.context.view_layer.update()
 original_matrix=arm.matrix_world.copy()
 original_pose={b.name:b.matrix_basis.copy() for b in arm.pose.bones}
 if name=='OP_02_Caught':
  arm.animation_data.action=None
  for bn,mat in original_pose.items():arm.pose.bones[bn].matrix_basis=mat
  arm.rotation_euler.x=math.radians(-65)
  for bn,angle in [('head',65),('upperarm_L',60),('upperarm_R',60),('thigh_L',45),('thigh_R',45)]:
   pb=arm.pose.bones[bn];pivot=pb.head.copy()
   pb.matrix=Matrix.Translation(pivot)@Matrix.Rotation(math.radians(angle),4,'X')@Matrix.Translation(-pivot)@pb.matrix
   bpy.context.view_layer.update()
 ev=mesh.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
 verts=[ev.matrix_world@v.co for v in me.vertices]
 center=sum(verts,Vector())/len(verts)
 mn=Vector([min(v[k] for v in verts) for k in range(3)]);mx=Vector([max(v[k] for v in verts) for k in range(3)])
 center=(mn+mx)/2
 direction=Vector(view).normalized()
 cam.location=center+direction*2;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
 inv=cam.rotation_euler.to_matrix().transposed()
 pts=[inv@(v-center) for v in verts]
 xr=[v.x for v in pts];yr=[v.y for v in pts]
 camdata.ortho_scale=max(max(xr)-min(xr),max(yr)-min(yr))*1.10
 shift=cam.rotation_euler.to_matrix()@Vector(((max(xr)+min(xr))/2,(max(yr)+min(yr))/2,0))
 cam.location+=shift
 ev.to_mesh_clear()
 sc.render.filepath=str(ROOT/"CatIDs"/(name+".png"))
 bpy.ops.render.render(write_still=True)
 arm.matrix_world=original_matrix
 for bn,mat in original_pose.items():arm.pose.bones[bn].matrix_basis=mat
 arm.animation_data.action=a
 if len(a.slots):arm.animation_data.action_slot=a.slots[0]
 report.append(dict(id=name,action=action,frame=frame,camera_direction=view,geometry_hash=geometry_hash(),vertices=len(mesh.data.vertices),triangles=sum(len(p.vertices)-2 for p in mesh.data.polygons)))
assert geometry_hash()==before
(ROOT/"model_proof.json").write_text(json.dumps(dict(source=str(SOURCE),source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),geometry_before=before,geometry_after=geometry_hash(),geometry_unchanged=True,method="Original mesh+rig rendered. Existing animation actions and camera only; material colors flattened. No AI receives final cat layer.",shots=report),indent=2))
print("MODEL_RENDER_DONE",len(report))

