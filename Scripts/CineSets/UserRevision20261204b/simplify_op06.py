"""2026-12-04 user: OP_06 (menu-matched sleep panel) looked far more detailed than OP_01..05.
Same picture-book economy as the other panels: the sleeping cat and the blanket keep their original brushwork,
the room fades to a faint ink wash at the same places (the watercolour wipe then reveals the real 3D room there),
paper fibre comes from OP_04b's empty parchment and the paper tone is matched to OP_05.
Writes a NEW file; originals untouched.
usage: simplify_op06.py OP_06.png OP_04b.png OP_05.png out.png"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd

src, fibre_src, tone_src, dst = sys.argv[1:5]
def load(p): return np.asarray(Image.open(p).convert('RGB')).astype(np.float32) / 255.0
def split(im):
    lum = im.mean(2)
    paper = np.stack([nd.gaussian_filter(nd.maximum_filter(im[..., c], 25), 18) for c in range(3)], 2)
    ink = np.clip((paper.mean(2) - lum) / np.maximum(paper.mean(2), 1e-3), 0, 1)
    return lum, paper, ink
im = load(src); lum, paper, ink = split(im)
H, W = lum.shape
yy, xx = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]
# cat: the solid ink body connected to its centre (not an ellipse, so the rug next to it fades like the room)
lab, _ = nd.label(nd.gaussian_filter(ink, 1.5) > 0.45)
cid = np.bincount(lab[int(H * 0.80):int(H * 0.86), int(W * 0.70):int(W * 0.78)].ravel()[lab[int(H * 0.80):int(H * 0.86), int(W * 0.70):int(W * 0.78)].ravel() > 0]).argmax()
cat = nd.binary_dilation(lab == cid, iterations=14).astype(np.float32)
bed = np.clip((yy - 0.70) / 0.10, 0, 1) * np.clip((0.62 - xx) / 0.15, 0, 1)
keep = nd.gaussian_filter(np.clip(np.maximum(cat, bed), 0, 1), 5)
wash = np.clip((nd.gaussian_filter(ink, 10) - 0.18) / 0.35, 0, 1) * 0.30
lines = np.clip((nd.gaussian_filter(ink, 3.0) - 0.42) / 0.2, 0, 1) * 0.40
room = np.maximum(wash, lines) * (0.6 + 0.4 * np.clip((yy - 0.3) / 0.45, 0, 1))
out_ink = keep * ink + (1 - keep) * room
# paper tone: shift to the median empty-paper colour of OP_05
t = load(tone_src); _, tp, tink = split(t)
ref = np.median(t[tink < 0.03], axis=0); mine = np.median(im[ink < 0.03], axis=0)
paper = paper * (ref / mine)
f = load(fibre_src); fl, _, fink = split(f)
hf = fl - nd.gaussian_filter(fl, 2.5)
empty = nd.maximum_filter(fink, 9) < 0.08
hf = np.where(empty, hf, np.roll(np.where(empty, hf, 0), (H // 3, W // 3), (0, 1)))
color = np.array([0.13, 0.09, 0.06])
res = paper * (1 - out_ink[..., None]) + color * out_ink[..., None] + hf[..., None] * (1 - out_ink[..., None])
Image.fromarray((np.clip(res, 0, 1) * 255).astype(np.uint8)).save(dst)
print('ok', dst, ref, mine)
