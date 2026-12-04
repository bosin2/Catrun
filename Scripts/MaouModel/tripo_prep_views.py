# 파츠 레퍼런스 시트 → Tripo 멀티뷰 입력(정면/측면/후면) 자르기
# 배경·마네킹(밝은 회색)·글자는 흰색으로 지우고 짙은 파츠만 남겨 정사각 1024px로 저장.
# 사용: python tripo_prep_views.py
import os
from PIL import Image
import numpy as np

ROOT = r"C:\Users\whghk\Catrun\SourceArt\Maou"
REF = os.path.join(ROOT, "Refs"); OUT = os.path.join(ROOT, r"Tripo\inputs"); os.makedirs(OUT, exist_ok=True)

# part: (파일, 세로 사용 범위 비율(위,아래), 가로 사용 범위 비율, 파츠로 볼 최대 밝기)
PARTS = {
    "hair":   ("08_hair.webp",   (0.07, 0.86), (0.0, 0.76), 150),
    "dress":  ("09_dress.webp",  (0.07, 0.86), (0.0, 0.74), 150),
    "sleeve": ("05_sleeve.webp", (0.08, 0.84), (0.0, 0.76), 150),
    "shoes":  ("07_shoes.webp",  (0.06, 0.58), (0.0, 1.0), 150),
    "collar": ("03_collar.webp", (0.20, 0.72), (0.0, 1.0), 200),
    "veil":   ("02_veil.webp",   (0.08, 0.84), (0.0, 1.0), 175),
    "horn":   ("01_horn.webp",   (0.08, 0.86), (0.0, 1.0), 150),
}


def runs(mask_cols, min_gap=25, min_w=40):
    out = []; start = None; gap = 0
    for x, on in enumerate(mask_cols):
        if on:
            if start is None:
                start = x
            gap = 0; end = x
        elif start is not None:
            gap += 1
            if gap > min_gap:
                if end - start >= min_w:
                    out.append((start, end))
                start = None
    if start is not None and end - start >= min_w:
        out.append((start, end))
    return out


for name, (fn, (y0, y1), (x0, x1), dark) in PARTS.items():
    im = Image.open(os.path.join(REF, fn)).convert("RGB")
    W, H = im.size
    a = np.asarray(im).astype(np.float32)
    lum = a @ np.array([0.299, 0.587, 0.114])
    keep = lum < dark
    keep[: int(H * y0)] = False; keep[int(H * y1):] = False
    keep[:, : int(W * x0)] = False; keep[:, int(W * x1):] = False
    cols = keep.sum(0) > 3
    rs = sorted(runs(cols, min_gap=8 if name == 'dress' else 25), key=lambda r: r[1] - r[0], reverse=True)[:3]
    rs = sorted(rs)
    clean = np.where(keep[..., None], a, 255).astype(np.uint8)
    labels = ["front", "left", "back"] if len(rs) == 3 else ["front", "left", "back", "top"][: len(rs)]
    for lab, (c0, c1) in zip(labels, rs):
        sub = keep[:, c0:c1 + 1]
        rows = np.where(sub.any(1))[0]
        r0, r1 = rows.min(), rows.max()
        crop = Image.fromarray(clean[r0:r1 + 1, c0:c1 + 1])
        side = int(max(crop.size) * 1.12)
        sq = Image.new("RGB", (side, side), (255, 255, 255))
        sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
        sq.resize((1024, 1024), Image.LANCZOS).save(os.path.join(OUT, f"{name}_{lab}.png"))
    print(name, "views", len(rs), rs)
