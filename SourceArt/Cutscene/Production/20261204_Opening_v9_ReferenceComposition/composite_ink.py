"""Deterministic material-only ink conversion of original model renders.
User explicitly requested original game model instead of generative cat redraw.
No spatial warp, nonuniform scale, new contour, feature reconstruction or AI on cat.
"""
from pathlib import Path
import json,hashlib
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter,maximum_filter,minimum_filter
ROOT=Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v9_ReferenceComposition")
for sub in ["Opening","CatInk","ModelMasks"]:(ROOT/sub).mkdir(exist_ok=True)
# pixel layout: center x, baseline, maximum width, maximum height. Uniform scaling ONLY.
specs={
"OP_00_HallPaint":(1070,810,490,580),
"OP_01_Window":(710,770,480,350),
"OP_02_Caught":(1065,650,330,380),
"OP_03_Command":(810,847,300,330),
"OP_04a_Bell":(850,850,450,680),
"OP_04b_HeadsTurn":(380,900,350,400),
"OP_05_WindowNight":(740,860,370,400),
"OP_06_Sleep":(1140,880,440,285)}
proof=[]
for id,(cx,base,maxw,maxh) in specs.items():
 raw=Image.open(ROOT/"CatRenders"/(id+".png")).convert("RGBA")
 original_alpha=raw.getchannel("A")
 bb=original_alpha.getbbox();raw=raw.crop(bb)
 scale=min(maxw/raw.width,maxh/raw.height)
 size=(round(raw.width*scale),round(raw.height*scale))
 raw=raw.resize(size,Image.Resampling.LANCZOS)
 a=np.asarray(raw).astype(np.float32)/255.
 alpha=a[:,:,3];g=a[:,:,0]
 # Physical projection retained exactly, only tonal/material treatment changes.
 body=(g>.30)&(g<.74)&(alpha>.5)
 eye=(g>.90)&(alpha>.5)
 pupil=(g<.28)&(alpha>.5)
 nose=(g>.60)&(g<.73)&(alpha>.5)
 fill=np.full(alpha.shape,.08,dtype=np.float32)
 fill[body]=np.clip(.25+(.72-g[body])*1.9,.25,.82);fill[eye]=.035;fill[pupil]=.86;fill[nose]=.20
 # Edges only derived from original alpha and original material boundaries.
 labels=np.zeros_like(alpha);labels[body]=1;labels[eye]=2;labels[pupil]=3;labels[nose]=4
 boundary=(maximum_filter(labels,3)!=minimum_filter(labels,3)).astype(float)
 silhouette=(maximum_filter(alpha,3)-minimum_filter(alpha,3))
 edge=np.maximum(boundary*.64,silhouette*.8)*alpha
 rng=np.random.default_rng(238)
 noise=gaussian_filter(rng.random(alpha.shape),.65)
 noise=.68+.46*(noise-noise.min())/(noise.max()-noise.min()+1e-8)
 pigment=np.maximum(fill,edge)*noise*alpha
 model_contours=np.clip((.30-g)/.12,0,1)*(g<.30)*alpha
 pigment=np.maximum(pigment,model_contours*.65*noise)
 # Very sparse imperfect scribble pigment within existing body mask; never changes outline.
 yy,xx=np.indices(alpha.shape)
 phase=(xx+.55*yy)/2.7+np.sin(yy/9)*.5+gaussian_filter(rng.standard_normal(alpha.shape),6)*15
 streak=(np.sin(phase)>.97)&body&(noise>.85)
 pigment=np.clip(pigment+streak*.12*noise*alpha,0,.85)
 pigment=gaussian_filter(pigment,.3)*alpha
 ink=np.zeros((*alpha.shape,4),dtype=np.uint8)
 ink[:,:,:3]=[151,99,48];ink[:,:,3]=np.uint8(np.clip(pigment,0,1)*255)
 Image.fromarray(ink).save(ROOT/"CatInk"/(id+".png"))
 mask=Image.fromarray(np.uint8(alpha*255))
 mask.save(ROOT/"ModelMasks"/(id+".png"))
 bg=Image.open(ROOT/"Backgrounds"/(id+".png")).convert("RGBA")
 if bg.size!=(1672,941):bg=bg.resize((1672,941),Image.Resampling.LANCZOS)
 x=round(cx-size[0]/2);y=round(base-size[1])
 # Occlusion by actual drawn foreground hand; no changes to original cat layer.
 # Opaque paper under the model blocks background geometry; pigment remains translucent.
 clean=np.asarray(Image.open(ROOT/'StyleReference.png').convert('RGB'))[750:925,20:90]
 paper=np.tile(clean,(int(size[1]/175)+1,int(size[0]/70)+1,1))[:size[1],:size[0]]
 material=paper.astype(float)*(1-pigment[:,:,None])+np.array([151,99,48])*pigment[:,:,None]
 object_rgba=np.dstack([np.uint8(material),np.uint8(alpha*255)])
 layer=Image.new("RGBA",bg.size);layer.alpha_composite(Image.fromarray(object_rgba),(x,y))
 if id=="unused":
  oc=Image.new("L",bg.size);d=ImageDraw.Draw(oc)
  d.polygon([(614,504),(705,467),(785,469),(850,493),(908,515),(920,543),(901,562),(884,580),(840,595),(735,612),(657,620),(603,591)],fill=255)
  la=np.array(layer);la[:,:,3]=np.uint8(la[:,:,3]*(1-np.asarray(oc)/255))
  layer=Image.fromarray(la)
 final=Image.alpha_composite(bg,layer).convert("RGB")
 final.save(ROOT/"Opening"/(id+".png"))
 proof.append(dict(id=id,source_crop=bb,uniform_scale=scale,output_model_size=size,placement=[x,y],original_projection_alpha_sha256=hashlib.sha256(np.uint8(alpha*255).tobytes()).hexdigest(),saved_projection_alpha_sha256=hashlib.sha256(np.array(mask).tobytes()).hexdigest(),spatial_warp=False,feature_redraw=False,ai_after_model_render=False))
(ROOT/"composite_proof.json").write_text(json.dumps(proof,indent=2))
print("COMPOSITED",len(proof))

