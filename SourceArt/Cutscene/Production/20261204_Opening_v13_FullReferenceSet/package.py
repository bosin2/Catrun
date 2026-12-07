from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json,hashlib,shutil,html,zipfile
R=Path(__file__).parent;(R/'Opening').mkdir(exist_ok=True)
rows=json.loads((R/'sources.json').read_text(encoding='utf-8'))
sheet=Image.new('RGB',(1440,1744),'#eee2cb');d=ImageDraw.Draw(sheet)
font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',18)
cards=[];manifest=[]
for i,row in enumerate(rows):
 p=R/'Opening'/(row['id']+'.png');shutil.copy2(row['source'],p)
 im=Image.open(p);w,h=im.size
 assert w/h>1.7 and w/h<1.9
 thumb=im.convert('RGB').resize((710,400),Image.Resampling.LANCZOS)
 x=(i%2)*720;y=(i//2)*436
 d.text((x+8,y+5),row['label'],font=font,fill='#644329');sheet.paste(thumb,(x,y+28))
 cards.append('<figure><figcaption>'+html.escape(row['label'])+'</figcaption><a href="Opening/'+p.name+'"><img src="Opening/'+p.name+'"></a></figure>')
 manifest.append({'id':row['id'],'file':'Opening/'+p.name,'size':[w,h],'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'method':row['method']})
sheet.save(R/'contact_sheet.jpg',quality=95)
(R/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>오프닝 전체 8컷</title><style>body{background:#30271d;color:#edddbf;font:18px sans-serif;max-width:1680px;margin:30px auto}img{width:100%}figure{margin:30px 0}figcaption{margin-bottom:10px}</style><h1>오프닝 전체 8컷</h1><p>선택한 갈색 잉크·양피지 표현 기준. 이미지 클릭 시 원본 크기. 게임 미반영.</p>'+''.join(cards),encoding='utf-8')
(R/'manifest.json').write_text(json.dumps({'scope':'Opening eight illustration images','game_integrated':False,'reference_redraw_not_exact_model_projection':True,'files':manifest},indent=2))
with zipfile.ZipFile(R/'Opening_8_Images.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in sorted((R/'Opening').glob('*.png')):z.write(p,'Opening/'+p.name)
 z.write(R/'manifest.json','manifest.json')
print(json.dumps({'count':len(manifest),'sizes':[x['size'] for x in manifest],'gallery':str(R/'index.html')}))
