"""User-authorized original model compositing. No generative cat redraw or warp."""
from pathlib import Path
import json, hashlib
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from scipy.ndimage import gaussian_filter
R=Path(__file__).parent
for d in ['Opening','ModelMasks','CatInk']:(R/d).mkdir(exist_ok=True)
specs={'OP_03_Command':(820,870,340,355),'OP_04b_HeadsTurn':(365,885,330,355)}
proof=[]
for name,(cx,base,mw,mh) in specs.items():
 raw=Image.open(R/'CatRenders'/f'{name}.png').convert('RGBA')
 bb=raw.getchannel('A').getbbox();raw=raw.crop(bb)
 scale=min(mw/raw.width,mh/raw.height);size=(round(raw.width*scale),round(raw.height*scale))
 raw=raw.resize(size,Image.Resampling.LANCZOS)
 ar=np.asarray(raw).astype(float)/255;alpha=ar[:,:,3];g=ar[:,:,0]
 # Continuous grayscale retains the actual model's facets and material features.
 # No overlapping threshold that erases fur planes as a false nose region.
 pigment=np.clip(.20+(1-g)*1.16,.04,.96)
 pigment[g>.90]=.035
 rng=np.random.default_rng(238)
 grain=gaussian_filter(rng.random(alpha.shape),.55)
 grain=.90+.18*(grain-grain.min())/(grain.max()-grain.min())
 pigment=np.clip(pigment*grain,0,.96)
 yy,xx=np.indices(alpha.shape)
 # Short, interrupted marks rather than uniform diagonal bands across the face.
 hatch=(np.sin((xx+.43*yy)/4.1)>.98)&(g>.30)&(g<.74)&(grain>1.015)&(np.sin(yy/3.7)>.3)
 pigment=np.clip(pigment+hatch*.06,0,.96)
 pigment=gaussian_filter(pigment,.25)
 bg=Image.open(R/'Backgrounds'/f'{name}.png').convert('RGBA').resize((1672,941),Image.Resampling.LANCZOS)
 paper=np.asarray(bg.convert('RGB'))[100:200,580:680]
 paper=np.tile(paper,(size[1]//100+1,size[0]//100+1,1))[:size[1],:size[0]]
 ink=np.array([99,62,32])
 rgb=paper*(1-pigment[:,:,None])+ink*pigment[:,:,None]
 cat=Image.fromarray(np.dstack([np.uint8(rgb),np.uint8(alpha*255)]))
 cat.save(R/'CatInk'/f'{name}.png')
 mask=Image.fromarray(np.uint8(alpha*255));mask.save(R/'ModelMasks'/f'{name}.png')
 x=round(cx-size[0]/2);y=round(base-size[1])
 shadow=Image.new('RGBA',bg.size);draw=ImageDraw.Draw(shadow)
 draw.ellipse((cx-size[0]*.34,base-7,cx+size[0]*.34,base+5),fill=(99,62,32,35))
 bg=Image.alpha_composite(bg,shadow.filter(ImageFilter.GaussianBlur(2)))
 bg.alpha_composite(cat,(x,y));bg.convert('RGB').save(R/'Opening'/f'{name}.png')
 proof.append({'id':name,'original_render_crop':bb,'uniform_scale':scale,'model_pixels':size,'placement':[x,y], 'projection_mask_sha256':hashlib.sha256(mask.tobytes()).hexdigest(),'spatial_warp':False,'ai_redrawn_cat':False,'original_model_geometry':True})
(R/'composite_proof.json').write_text(json.dumps(proof,indent=2))
print('Composited',len(proof))
