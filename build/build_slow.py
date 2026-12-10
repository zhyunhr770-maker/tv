import numpy as np, cv2, subprocess
from PIL import Image

src = np.asarray(Image.open('final.png').convert('RGB')).astype(np.float32)
H, W, _ = src.shape  # 1920, 1080

# ---- gradient model ----
clean_rows = list(range(0,260)) + list(range(430,500)) + list(range(630,650)) + list(range(1445,1580)) + list(range(1695,1725)) + list(range(1835,1920))
coefs = {}
for c in range(3):
    vals = [np.median(src[y,:,c]) for y in clean_rows]
    a,b = np.polyfit(clean_rows, vals, 1)
    coefs[c]=(a,b)
def bg_color(y):
    return np.array([coefs[c][0]*y+coefs[c][1] for c in range(3)], dtype=np.float32)

CH, CW = 1080, 1920
canvas_y_to_src = np.linspace(420, 1499, CH)
grad = np.zeros((CH, CW, 3), np.float32)
for c in range(3):
    a,b = coefs[c]
    grad[:,:,c] = (a*canvas_y_to_src + b)[:,None]

# ---- element extraction ----
elems = {
 'title': (280,260,800,430),
 'line2': (160,500,930,640),
 'line3': (170,645,1040,745),
 'line5': (105,1580,950,1690),
 'line6': (220,1725,870,1830),
}
def extract_text(bbox):
    x0,y0,x1,y1 = bbox
    crop = src[y0:y1, x0:x1].copy()
    bg = np.zeros_like(crop)
    for i,y in enumerate(range(y0,y1)):
        bg[i,:] = bg_color(y)
    dist = np.abs(crop-bg).sum(axis=2)
    alpha = np.clip((dist-25)/70, 0, 1).astype(np.float32)
    return crop, alpha

ccx, ccy, cr = 540.5, 1095.5, 344.0
cb = 8
cx0,cy0 = int(ccx-cr-cb), int(ccy-cr-cb)
csz = int(2*(cr+cb))
circle = src[cy0:cy0+csz, cx0:cx0+csz].copy()
yy,xx = np.mgrid[0:csz,0:csz]
r = np.sqrt((xx-(cr+cb))**2 + (yy-(cr+cb))**2)
circle_alpha = np.clip((cr+1 - r)/2.0, 0, 1).astype(np.float32)

# ---- star layer ----
R,G,B = src[:,:,0],src[:,:,1],src[:,:,2]
bgimg = np.zeros_like(src)
for y in range(H): bgimg[y,:] = bg_color(y)
dist_all = np.abs(src-bgimg).sum(axis=2)
bright = ((dist_all>90) & (G>90)).astype(np.uint8)
excl = np.zeros((H,W), np.uint8)
for (x0,y0,x1,y1) in list(elems.values()) + [(cx0,cy0,cx0+csz,cy0+csz)]:
    excl[max(0,y0-10):y1+10, max(0,x0-10):x1+10] = 1
bright[excl>0]=0
n, lab, stats, cent = cv2.connectedComponentsWithStats(bright, 8)
stars=[]
for i in range(1,n):
    x,y,w0,h0,a = stats[i]
    if 2<=a<=80 and w0<=12 and h0<=12:
        stars.append((int(cent[i][0]), int(cent[i][1])))
print('stars found:', len(stars))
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
print('star patches:', len(patches))

rng = np.random.default_rng(42)
bgcanvas = grad.copy()
mask_zone = np.zeros((CH,CW), bool)
mask_zone[90:990, 940:1880] = True
yy2,xx2 = np.mgrid[0:CH,0:CW]
mask_zone |= ((xx2-440)**2 + (yy2-540)**2) < (cr+25)**2
placed=0; target=len(patches); tries=0
while placed<target and tries<target*30:
    tries+=1
    tx = rng.integers(PS, CW-PS); ty = rng.integers(PS, CH-PS)
    if mask_zone[ty-PS:ty+PS+1, tx-PS:tx+PS+1].any(): continue
    p_rgb, p_alpha = patches[rng.integers(len(patches))]
    reg = bgcanvas[ty-PS:ty+PS+1, tx-PS:tx+PS+1]
    a = p_alpha[:,:,None]
    reg[:] = p_rgb*a + reg*(1-a)
    placed+=1
print('stars placed:', placed)

# ---- layout ----
elems_img = {k: extract_text(b) for k,b in elems.items()}
order = [
 ('title', 0.0, 1.0),
 ('line2', 5.0, 6.0),
 ('line3', 10.0, 11.0),
 ('circle',15.0, 16.0),
 ('line5', 20.0, 21.0),
 ('line6', 25.0, 26.0),
]
tops = {'title':123,'line2':326,'line3':473,'line5':660,'line6':800}
TX = 1405

def alpha_at(t, t0, t1):
    if t<=t0: return 0.0
    if t>=t1: return 1.0
    u=(t-t0)/(t1-t0)
    return u*u*(3-2*u)

fps=24; dur=30.0; nfr=int(fps*dur)
cmd=['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{CW}x{CH}','-r',str(fps),
     '-i','-','-stream_loop','5','-i','/tmp/clickers/src.mp4','-map','0:v','-map','1:a','-c:v','libx264',
     '-crf','17','-preset','slow','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-shortest','-y',
     '/tmp/clickers/out_slow.mp4']
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

def paste(canvas_img, rgb, alpha, cx, top, a_global):
    h0,w0 = alpha.shape
    x0 = int(round(cx-w0/2)); y0 = int(round(top))
    if a_global<=0: return
    reg = canvas_img[y0:y0+h0, x0:x0+w0]
    a = (alpha*a_global)[:,:,None]
    reg[:] = rgb*a + reg*(1-a)

for fi in range(nfr):
    t = fi/fps
    frame = bgcanvas.copy()
    for name,t0,t1 in order:
        ag = alpha_at(t,t0,t1)
        if ag<=0: continue
        if name=='circle':
            paste(frame, circle, circle_alpha, 440, 540-cr-cb, ag)
        else:
            rgb, al = elems_img[name]
            paste(frame, rgb, al, TX, tops[name], ag)
    proc.stdin.write(np.clip(frame,0,255).astype(np.uint8).tobytes())
proc.stdin.close(); proc.wait()
print('done rc=', proc.returncode)
