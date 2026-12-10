import numpy as np, cv2, subprocess
from PIL import Image

src = np.asarray(Image.open('final_fixed.png').convert('RGB')).astype(np.float32)
H, W, _ = src.shape

# gradient model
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

# star layer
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

# ---- typewriter schedule ----
# per line: split content region into k letter cells at the k-1 deepest column valleys, reveal RTL
DT = 0.075          # seconds per letter
LINE_GAP = 0.25     # pause between lines
elems_img = {k: extract_text(b) for k,b in elems.items()}
letter_counts = {'title':4,'line2':8,'line3':15,'line5':13,'line6':10}
line_order = ['title','line2','line3','line5','line6']
tops = {'title':123,'line2':326,'line3':473,'line5':660,'line6':800}
TX = 1405

reveal = {}
t_cursor = 0.2
for name in line_order:
    rgb, al = elems_img[name]
    h0, w0 = al.shape
    k = letter_counts[name]
    binary = (al > 0.5)
    colsum = binary.sum(axis=0).astype(np.float32)
    content = np.where(colsum>0)[0]
    c0, c1 = content.min(), content.max()+1
    blk = colsum[c0:c1]
    s = np.convolve(blk, np.ones(3)/3, mode='same')
    cand = []
    for i in range(2, len(s)-2):
        if s[i] <= s[i-1] and s[i] < s[i+1] and s[i] < s.max()*0.65:
            cand.append((s[i], i))
    cand.sort()
    min_dist = max(6, len(s)/(k*2.2))
    chosen = []
    for v,i in cand:
        if all(abs(i-j) > min_dist for j in chosen):
            chosen.append(i)
        if len(chosen) == k-1: break
    bounds = sorted(chosen)
    edges = [0] + [c0+b for b in bounds] + [w0]
    # segments RTL: highest x first
    segs = [(edges[i], edges[i+1]) for i in range(len(edges)-1)]
    segs.sort(key=lambda sg: -sg[1])
    rev_col = np.full(w0, np.inf, dtype=np.float32)
    for i,(a0,a1) in enumerate(segs):
        rev_col[a0:a1] = t_cursor + i*DT
    dur = len(segs)*DT
    reveal[name] = (rev_col, len(segs), t_cursor, t_cursor+dur)
    print(f'{name}: {len(segs)} cells, {t_cursor:.2f}s - {t_cursor+dur:.2f}s')
    t_cursor += dur + LINE_GAP

circle_start = reveal['line3'][3] + 0.1   # pops right after line3
circle_end = circle_start + 0.4
last_visible = max(reveal['line6'][3], circle_end)
HOLD = 5.0
dur_total = last_visible + HOLD
print(f'circle: {circle_start:.2f}s - {circle_end:.2f}s; total {dur_total:.2f}s')

fps=24
nfr=int(round(fps*dur_total))
cmd=['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{CW}x{CH}','-r',str(fps),
     '-i','-','-stream_loop','1','-i','/tmp/clickers/src.mp4','-map','0:v','-map','1:a','-c:v','libx264',
     '-crf','17','-preset','slow','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-shortest','-y',
     '/tmp/clickers/out_type2.mp4']
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

def paste(canvas_img, rgb, alpha, cx, top):
    h0,w0 = alpha.shape
    x0 = int(round(cx-w0/2)); y0 = int(round(top))
    reg = canvas_img[y0:y0+h0, x0:x0+w0]
    a = alpha[:,:,None]
    reg[:] = rgb*a + reg*(1-a)

for fi in range(nfr):
    t = fi/fps
    frame = bgcanvas.copy()
    for name in line_order:
        rev_col, nl, ts, te = reveal[name]
        if t < ts: continue
        rgb, al = elems_img[name]
        al_t = al * (rev_col[None,:] <= t)
        if al_t.max() <= 0: continue
        paste(frame, rgb, al_t, TX, tops[name])
    if t >= circle_start:
        ag = min(1.0, (t-circle_start)/0.4)
        ag = ag*ag*(3-2*ag)
        paste(frame, circle, circle_alpha*ag, 440, 540-cr-cb)
    proc.stdin.write(np.clip(frame,0,255).astype(np.uint8).tobytes())
proc.stdin.close(); proc.wait()
print('done rc=', proc.returncode)
