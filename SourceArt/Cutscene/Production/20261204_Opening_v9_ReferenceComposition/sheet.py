from PIL import Image,ImageDraw
from pathlib import Path
r=Path(r"D:/Catrun/SourceArt/Cutscene/Production/20261204_Opening_v9_ReferenceComposition")
out=Image.new("RGB",(1440,1744),"#eee2ce");d=ImageDraw.Draw(out)
for i,p in enumerate(sorted((r/"Opening").glob("*.png"))):
 im=Image.open(p);im.thumbnail((710,400))
 x=(i%2)*720;y=(i//2)*436
 out.paste(im,(x,y+25));d.text((x+8,y+6),p.stem,fill="#5c3e22")
out.save(r/"contact_sheet.png")
