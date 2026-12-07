"""Original projected model -> thin ink lines. No redraw or geometric warp.
The user explicitly asked for original model proportions and material-only changes.
"""
from pathlib import Path
import hashlib,json
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter,binary_erosion,sobel,distance_transform_edt
R=Path(__file__).parent
OLD=R.parent/'20261204_Opening_v10_SimpleGrounded'
for d in ['Opening','ModelMasks','CatInk']:(R/d).mkdir(exist_ok=True)
specs={'OP_03_Command':(820,870,340,355),'OP_04b_HeadsTurn':(365,885,330,355)}
proof=[]
palette=np.array([[.854,0,0],[0,.854,0],[0,0,.854],[.854,.854,0],[0,.854,.854],[.854,0,.854],[.584,.584,.584]])
for name,(cx,base,mw,mh) in specs.items():
 raw=Image.open(R/'CatRenders'/f'{name}.png').convert('RGBA')
 ids=Image.open(R/'CatIDs'/f'{name}.png').convert('RGBA')
 bb=raw.getchannel('A').getbbox();raw=raw.crop(bb);ids=ids.crop(bb)
 scale=min(mw/raw.width,mh/raw.height);size=(round(raw.width*scale),round(raw.height*scale))
 raw=raw.resize(size,Image.Resampling.LANCZOS);ids=ids.resize(size,Image.Resampling.LANCZOS)
 ar=np.asarray(raw).astype(float)/255;alpha=ar[:,:,3];g=ar[:,:,0]
 ia=np.asarray(ids).astype(float)/255
 labels=np.argmin(np.sum((ia[:,:,:3,None]-palette.T[None,None,:,:])**2,axis=2),axis=2)
 inside=alpha>.5;fur=(labels==0)&inside;eyes=(labels==1)&inside;pupils=(labels==2)&inside
 # Every line follows an original projected boundary; no new drawn anatomy.
 outer=np.clip(2.8-distance_transform_edt(inside),0,1)*inside
 feature=np.zeros(alpha.shape)
 for n in range(1,7):
  region=(labels==n)&inside
  feature=np.maximum(feature,np.clip(2.5-distance_transform_edt(region),0,1)*region*.78)
 rng=np.random.default_rng(830)
 noise=gaussian_filter(rng.random(alpha.shape),1.0)
 variation=.72+.28*(noise-noise.min())/(noise.max()-noise.min())
 pigment=np.zeros(alpha.shape)
 pigment[fur]=.09+np.clip((.60-g[fur])*.20,0,.07)
 pigment[(labels>=3)&inside]=.025
 pigment[pupils]=.60
 pigment=np.maximum(pigment,outer*.94*variation)
 pigment=np.maximum(pigment,feature*variation)
 # Existing Freestyle occlusion marks describe paws/overlapping body pieces.
 internal=np.clip((.30-g)/.15,0,1)*fur
 pigment=np.maximum(pigment,internal*.65*variation)
 # Strong original shading discontinuities supply jaw/paw separation; faint
 # coplanar facet differences are excluded so this is not a wireframe drawing.
 smooth=gaussian_filter(g,.55)
 grad=np.hypot(sobel(smooth,0),sobel(smooth,1))/4
 structural=np.clip((grad-.045)*9,0,.55)*binary_erosion(fur,iterations=2)
 pigment=np.maximum(pigment,structural*variation)
 # Loose, interrupted thin hatching: ink texture only, never a new contour.
 yy,xx=np.indices(alpha.shape)
 phase=(xx+.50*yy+1.2*np.sin(yy/24))/8.1
 thin=np.exp(-(np.sin(np.pi*phase)/.22)**2)
 segments=(np.sin(yy/15+xx/49)>.0)&(noise>.46)
 shaded=(g<.55)&fur
 pigment=np.maximum(pigment,thin*.42*segments*shaded*variation)
 pigment=gaussian_filter(pigment,.30)*alpha
 ink=np.zeros((*alpha.shape,4),dtype=np.uint8)
 ink[:,:,:3]=[139,85,39];ink[:,:,3]=np.uint8(np.clip(pigment,0,1)*255)
 Image.fromarray(ink).save(R/'CatInk'/f'{name}.png')
 mask=Image.fromarray(np.uint8(alpha*255));mask.save(R/'ModelMasks'/f'{name}.png')
 oldmask=Image.open(OLD/'ModelMasks'/f'{name}.png')
 assert mask.size==oldmask.size and mask.tobytes()==oldmask.tobytes(), 'Projection changed'
 bg=Image.open(R/'Backgrounds'/f'{name}.png').convert('RGBA').resize((1672,941),Image.Resampling.LANCZOS)
 x=round(cx-size[0]/2);y=round(base-size[1])
 # The original parchment remains visible through every stroke, no opaque patch.
 bg.alpha_composite(Image.fromarray(ink),(x,y))
 contact=Image.new('RGBA',bg.size);dr=ImageDraw.Draw(contact)
 for dx,dy,l in [(-37,1,27),(-4,4,36),(27,0,22)]:
  dr.line([(cx+dx,base+dy),(cx+dx+l,base+dy-1)],fill=(139,85,39,60),width=1)
 bg=Image.alpha_composite(bg,contact)
 bg.convert('RGB').save(R/'Opening'/f'{name}.png')
 proof.append({'id':name,'uniform_scale':scale,'model_pixels':size,'placement':[x,y],'projection_identical_to_v10':True,'projection_mask_sha256':hashlib.sha256(mask.tobytes()).hexdigest(),'spatial_warp':False,'ai_redrawn_cat':False,'opaque_paper_patch':False})
(R/'composite_proof.json').write_text(json.dumps(proof,indent=2))
print('Original projection matches:',len(proof))
