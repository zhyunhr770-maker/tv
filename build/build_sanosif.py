import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw

# purple gradient model (same source as the clickers creations)
src = np.asarray(Image.open('final_v2.png').convert('RGB')).astype(np.float32)
H, W, _ = src.shape
clean_rows = list(range(0,260)) + list(range(430,500)) + list(range(630,650)) + list(range(1445,1580)) + list(range(1695,1725)) + list(range(1835,1920))
coefs = {}
for c in range(3):
    vals = [np.median(src[y,:,c]) for y in clean_rows]
    a,b = np.polyfit(clean_rows, vals, 1)
    coefs[c]=(a,b)
CH, CW = 1080, 1920
canvas_y_to_src = np.linspace(420, 1499, CH)
bg = np.zeros((CH, CW, 3), np.float32)
for c in range(3):
    a,b = coefs[c]
    bg[:,:,c] = (a*canvas_y_to_src + b)[:,None]

# star patches from the original art, scattered outside the photo zone
R,G,B = src[:,:,0],src[:,:,1],src[:,:,2]
bgimg = np.zeros_like(src)
for y in range(H):
    for c in range(3):
        bgimg[y,:,c] = coefs[c][0]*y + coefs[c][1]
dist_all = np.abs(src-bgimg).sum(axis=2)
bright = ((dist_all>90) & (G>90)).astype(np.uint8)
excl = np.zeros((H,W), np.uint8)
old_elems = [(250,260,830,430),(160,500,930,640),(170,645,1040,745),(105,1580,950,1690),(220,1725,870,1830),(188,743,892,1447)]
for (x0e,y0e,x1e,y1e) in old_elems:
    excl[max(0,y0e-10):y1e+10, max(0,x0e-10):x1e+10] = 1
bright[excl>0]=0
lab, n = ndimage.label(bright, structure=np.ones((3,3), np.uint8))
objs = ndimage.find_objects(lab)
stars=[]
for i, sl in enumerate(objs, start=1):
    if sl is None: continue
    ys, xs = sl
    h0, w0 = ys.stop-ys.start, xs.stop-xs.start
    a = int((lab[sl]==i).sum())
    if 2<=a<=80 and w0<=12 and h0<=12:
        cy, cx = ndimage.center_of_mass(bright, lab, i)
        stars.append((int(cx), int(cy)))
PS = 5
patches=[]
for (sx,sy) in stars:
    if sx<PS or sy<PS or sx>=W-PS or sy>=H-PS: continue
    p_rgb = src[sy-PS:sy+PS+1, sx-PS:sx+PS+1].copy()
    p_bg = bgimg[sy-PS:sy+PS+1, sx-PS:sx+PS+1]
    p_dist = np.abs(p_rgb-p_bg).sum(axis=2)
    p_alpha = np.clip((p_dist-20)/60,0,1).astype(np.float32)
    if p_alpha.max()<0.4: continue
    patches.append((p_rgb, p_alpha))
rng = np.random.default_rng(11)
mask_zone = np.zeros((CH,CW), bool)
mask_zone[40:1040, 620:1300] = True   # photo zone
placed=0; target=len(patches); tries=0
while placed<target and tries<target*30:
    tries+=1
    tx = rng.integers(PS, CW-PS); ty = rng.integers(PS, CH-PS)
    if mask_zone[ty-PS:ty+PS+1, tx-PS:tx+PS+1].any(): continue
    p_rgb, p_alpha = patches[rng.integers(len(patches))]
    reg = bg[ty-PS:ty+PS+1, tx-PS:tx+PS+1]
    a = p_alpha[:,:,None]
    reg[:] = p_rgb*a + reg*(1-a)
    placed+=1

# photo: centered, height 940, gold border in the clickers style
GOLD = (245, 200, 80)
photo = Image.open('/downloads/image-195350e2.jpg').convert('RGB')
ph_h = 940
ph_w = int(round(photo.size[0] * ph_h / photo.size[1]))
photo = photo.resize((ph_w, ph_h), Image.LANCZOS)
BORD = 7
RAD = 26
fw, fh = ph_w + 2*BORD, ph_h + 2*BORD
frame = Image.new('RGBA', (fw, fh), (0,0,0,0))
d = ImageDraw.Draw(frame)
d.rounded_rectangle([0,0,fw-1,fh-1], radius=RAD, fill=GOLD + (255,))
mask = Image.new('L', (fw, fh), 0)
dm = ImageDraw.Draw(mask)
dm.rounded_rectangle([0,0,fw-1,fh-1], radius=RAD, fill=255)
dm.rounded_rectangle([BORD,BORD,BORD+ph_w-1,BORD+ph_h-1], radius=max(4,RAD-BORD), fill=0)
fa = np.asarray(mask).astype(np.float32)/255.0
frgb = np.asarray(frame).astype(np.float32)[:,:,:3]

canvas = bg.copy()
x0, y0 = (CW-fw)//2, (CH-fh)//2
reg = canvas[y0:y0+fh, x0:x0+fw]
reg[:] = frgb*fa[:,:,None] + reg*(1-fa[:,:,None])
pa = np.asarray(photo).astype(np.float32)
canvas[y0+BORD:y0+BORD+ph_h, x0+BORD:x0+BORD+ph_w] = pa

Image.fromarray(np.clip(canvas,0,255).astype(np.uint8)).save('/home/sandbox/tv/sanosif-photo.png')
print('saved', ph_w, ph_h)
