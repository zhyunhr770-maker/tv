import numpy as np, subprocess
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFont

# New text (user's exact words, line breaks chosen in the same style):
# הערב / מאסטר שף לביבות / ומשחק אינטראקטיבי / שיפתיע אותכם / בשעה 9:00
FONT = '/home/sandbox/fonts/Rubik-var.ttf'
FILL = (245, 200, 80)
STROKE = (85, 30, 2)

src = np.asarray(Image.open('final_v2.png').convert('RGB')).astype(np.float32)
H, W, _ = src.shape

# gradient model (identical to type4)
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

# circle photo, cut 1:1 from the approved frame (identical to type4)
ccx, ccy, cr = 540.5, 1095.5, 344.0
cb = 8
cx0,cy0 = int(ccx-cr-cb), int(ccy-cr-cb)
csz = int(2*(cr+cb))
circle = src[cy0:cy0+csz, cx0:cx0+csz].copy()
yy,xx = np.mgrid[0:csz,0:csz]
r = np.sqrt((xx-(cr+cb))**2 + (yy-(cr+cb))**2)
circle_alpha = np.clip((cr+1 - r)/2.0, 0, 1).astype(np.float32)

# star layer (identical to type4)
R,G,B = src[:,:,0],src[:,:,1],src[:,:,2]
bgimg = np.zeros_like(src)
for y in range(H): bgimg[y,:] = bg_color(y)
dist_all = np.abs(src-bgimg).sum(axis=2)
bright = ((dist_all>90) & (G>90)).astype(np.uint8)
excl = np.zeros((H,W), np.uint8)
old_elems = [(250,260,830,430),(160,500,930,640),(170,645,1040,745),(105,1580,950,1690),(220,1725,870,1830)]
for (x0,y0,x1,y1) in old_elems + [(cx0,cy0,cx0+csz,cy0+csz)]:
    excl[max(0,y0-10):y1+10, max(0,x0-10):x1+10] = 1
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

rng = np.random.default_rng(42)
bgcanvas = grad.copy()
mask_zone = np.zeros((CH,CW), bool)
mask_zone[60:1010, 855:1845] = True   # text zone (a bit wider for the longer lines)
yy2,xx2 = np.mgrid[0:CH,0:CW]
mask_zone |= ((xx2-395)**2 + (yy2-540)**2) < (cr+25)**2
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

# ---- render the new text lines with Rubik (weight 800) ----
def render_line(text, target_h, weight=800, stroke_scale=0.045):
    size = 200
    def draw(sz):
        f = ImageFont.truetype(FONT, sz, layout_engine=ImageFont.Layout.RAQM)
        f.set_variation_by_axes([weight])
        sw = max(3, int(round(sz*stroke_scale)))
        tmp = Image.new('L', (10, 10))
        d = ImageDraw.Draw(tmp)
        tw = d.textlength(text, font=f, direction='rtl')
        wimg = int(tw + 4*sw + 40)
        himg = int(sz*1.6 + 4*sw)
        pos = (wimg-20-2*sw, int(sz*0.2)+2*sw)
        full = Image.new('L', (wimg, himg), 0)
        df = ImageDraw.Draw(full)
        df.text(pos, text, font=f, fill=255, anchor='ra', direction='rtl',
                stroke_width=sw, stroke_fill=255)
        inner = Image.new('L', (wimg, himg), 0)
        di = ImageDraw.Draw(inner)
        di.text(pos, text, font=f, fill=255, anchor='ra', direction='rtl',
                stroke_width=0)
        bbox = full.getbbox()
        return full.crop(bbox), inner.crop(bbox), sw
    m, mi, sw = draw(size)
    h0 = m.size[1]
    size2 = int(round(size * target_h / h0))
    m, mi, sw = draw(size2)
    # stroke color layer under the yellow fill layer
    full_a = np.asarray(m).astype(np.float32)/255.0
    inner_a = np.asarray(mi).astype(np.float32)/255.0
    rgb = np.zeros((m.size[1], m.size[0], 3), np.float32)
    for c in range(3):
        rgb[:,:,c] = FILL[c]*inner_a + STROKE[c]*(1.0-inner_a)
    al = full_a
    return rgb, al, size2

LINES = [
    ('title', 'הערב!', 170, 5),
    ('line2', 'מאסטר שף לביבות', 110, 13),
    ('line3', 'ומשחק אינטראקטיבי', 90, 16),
    ('line4', 'שיפתיע אתכם', 100, 10),
    ('line5', 'בשעה 21:00', 110, 9),
    ('line6', 'מחכים לכם!', 110, 9),
]
elems_img = {}
letter_counts = {}
for name, text, th, k in LINES:
    rgb, al, sz = render_line(text, th)
    elems_img[name] = (rgb, al)
    letter_counts[name] = k
    print(f'{name}: "{text}" size={sz} shape={al.shape}')

line_order = [l[0] for l in LINES]

# ---- fire emoji after לביבות and after אינטראקטיבי (left end of the RTL line) ----
fire = Image.open('/tmp/fire_twemoji.png').convert('RGBA')
def add_emoji(rgb, al, gap=16):
    h0, w0 = al.shape
    eh = int(h0 * 0.92)
    ew = int(round(fire.size[0] * eh / fire.size[1]))
    em = np.asarray(fire.resize((ew, eh), Image.LANCZOS)).astype(np.float32)
    ey = (h0 - eh) // 2
    W2 = w0 + gap + ew
    rgb2 = np.zeros((h0, W2, 3), np.float32)
    al2 = np.zeros((h0, W2), np.float32)
    rgb2[:, gap + ew:] = rgb
    al2[:, gap + ew:] = al
    ea = em[:, :, 3:4] / 255.0
    reg_rgb = rgb2[ey:ey + eh, 0:ew]
    reg_al = al2[ey:ey + eh, 0:ew]
    reg_rgb[:] = em[:, :, :3] * ea + reg_rgb * (1 - ea)
    reg_al[:] = np.maximum(reg_al, ea[:, :, 0])
    return rgb2, al2

for name in ('line2', 'line3'):
    rgb, al = elems_img[name]
    elems_img[name] = add_emoji(rgb, al)
    print(f'{name}: with fire, shape={elems_img[name][1].shape}')

rng2 = np.random.default_rng(7)
twinkles = {}
for name in line_order:
    rgb, al = elems_img[name]
    ys, xs = np.where(al > 0.6)
    npts = max(5, int(al.shape[1]/90))
    idx = rng2.choice(len(xs), size=min(npts, len(xs)), replace=False)
    twinkles[name] = [(int(xs[i]), int(ys[i]), float(rng2.uniform(0,2.0)), float(rng2.uniform(1.6,2.6))) for i in idx]

tops = {'title':90, 'line2':305, 'line3':460, 'line4':600, 'line5':750, 'line6':900}
TX = 1375  # type11: composition shifted left ~2.3%

# ---- typewriter schedule (identical method to type4) ----
DT = 0.075
LINE_GAP = 0.25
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
    segs = [(edges[i], edges[i+1]) for i in range(len(edges)-1)]
    segs.sort(key=lambda sg: -sg[1])
    rev_col = np.full(w0, np.inf, dtype=np.float32)
    for i,(a0,a1) in enumerate(segs):
        rev_col[a0:a1] = t_cursor + i*DT
    dur = len(segs)*DT
    reveal[name] = (rev_col, len(segs), t_cursor, t_cursor+dur)
    print(f'{name}: {len(segs)} cells, {t_cursor:.2f}s - {t_cursor+dur:.2f}s')
    t_cursor += dur + LINE_GAP

circle_start = reveal['line3'][3] + 0.1
circle_end = circle_start + 0.4
last_visible = max(reveal['line6'][3], circle_end)
HOLD = 5.0
dur_total = last_visible + HOLD
print(f'circle: {circle_start:.2f}s - {circle_end:.2f}s; total {dur_total:.2f}s')

fps=24
nfr=int(round(fps*dur_total))
cmd=['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{CW}x{CH}','-r',str(fps),
     '-i','-','-stream_loop','2','-i','src.mp4','-map','0:v','-map','1:a','-c:v','libx264',
     '-crf','17','-preset','slow','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-shortest','-y',
     '/home/sandbox/tv/clickers-evening-type11.mp4']
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

def shimmer_paste(canvas_img, rgb, alpha, cx, top, t, pts):
    h0,w0 = alpha.shape
    x0 = int(round(cx-w0/2)); y0 = int(round(top))
    sx0, sy0 = max(0,-x0), max(0,-y0)
    sx1 = min(w0, canvas_img.shape[1]-x0); sy1 = min(h0, canvas_img.shape[0]-y0)
    if sx1<=sx0 or sy1<=sy0: return
    reg = canvas_img[y0+sy0:y0+sy1, x0+sx0:x0+sx1]
    a = alpha[sy0:sy1, sx0:sx1,None]
    base = rgb[sy0:sy1, sx0:sx1].copy()
    # diagonal light band sweeping right-to-left every 3.2s (subtle, +22% peak)
    period = 3.2
    phase = (t % period)/period
    xc = canvas_img.shape[1] + 200 - phase*(canvas_img.shape[1]+400)
    xs = (np.arange(x0+sx0, x0+sx1)[None,:]).astype(np.float32)
    band = 1.0 + 0.22*np.exp(-((xs-xc)**2)/(2*130.0**2))
    out = base*band[:,:,None]
    # tiny twinkles: short soft brighten pulses at seeded points
    for (px,py,t0,per) in pts:
        if not (sx0<=px<sx1 and sy0<=py<sy1): continue
        u = ((t+t0) % per)
        if u > 0.5: continue
        env = np.sin(np.pi*u/0.5)**2
        pyy, pxx = py-sy0, px-sx0
        y0p, y1p = max(0,pyy-2), min(out.shape[0],pyy+3)
        x0p, x1p = max(0,pxx-2), min(out.shape[1],pxx+3)
        add = np.array([255.0,240.0,180.0])*env*0.55
        out[y0p:y1p, x0p:x1p] += add*a[y0p:y1p, x0p:x1p]
    reg[:] = np.clip(out,0,255)*a + reg*(1-a)

def paste(canvas_img, rgb, alpha, cx, top):
    h0,w0 = alpha.shape
    x0 = int(round(cx-w0/2)); y0 = int(round(top))
    sx0, sy0 = max(0,-x0), max(0,-y0)
    sx1 = min(w0, canvas_img.shape[1]-x0); sy1 = min(h0, canvas_img.shape[0]-y0)
    if sx1<=sx0 or sy1<=sy0: return
    reg = canvas_img[y0+sy0:y0+sy1, x0+sx0:x0+sx1]
    a = alpha[sy0:sy1, sx0:sx1,None]
    reg[:] = rgb[sy0:sy1, sx0:sx1]*a + reg*(1-a)

for fi in range(nfr):
    t = fi/fps
    frame = bgcanvas.copy()
    for name in line_order:
        rev_col, nl, ts, te = reveal[name]
        if t < ts: continue
        rgb, al = elems_img[name]
        al_t = al * (rev_col[None,:] <= t)
        if al_t.max() <= 0: continue
        shimmer_paste(frame, rgb, al_t, TX, tops[name], t, twinkles[name])
    if t >= circle_start:
        ag = min(1.0, (t-circle_start)/0.4)
        ag = ag*ag*(3-2*ag)
        paste(frame, circle, circle_alpha*ag, 395, 540-cr-cb)
    proc.stdin.write(np.clip(frame,0,255).astype(np.uint8).tobytes())
proc.stdin.close(); proc.wait()
print('done rc=', proc.returncode)
