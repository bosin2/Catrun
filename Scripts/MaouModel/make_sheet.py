# 렌더 여러 장을 한 장으로 이어붙임. 사용: python make_sheet.py <out.png> <height> <img1> <img2> ...
import sys
from PIL import Image
out, h = sys.argv[1], int(sys.argv[2])
ims = []
for p in sys.argv[3:]:
    im = Image.open(p).convert("RGB")
    ims.append(im.resize((round(im.width * h / im.height), h), Image.LANCZOS))
sheet = Image.new("RGB", (sum(i.width for i in ims), h), (40, 40, 44))
x = 0
for im in ims:
    sheet.paste(im, (x, 0))
    x += im.width
sheet.save(out)
print("SHEET", out, sheet.size)
