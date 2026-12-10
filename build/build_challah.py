import numpy as np, subprocess
from PIL import Image, ImageDraw, ImageFont

SRC = np.asarray(Image.open('/downloads/image-21d32b07.jpg').convert('RGB')).astype(np.float32)
H, W, _ = SRC.shape  # 1600x1218

# ---- background: mirror-tile a plain flour strip ----
strip = SRC[340:1100, 0:72].copy()              # plain left margin
flour = np.median(strip.reshape(-1,3), axis=0)
print('flour:', flour)
strip_v = np.concatenate([strip, strip[::-1]], axis=0)   # 1520 tall
CH, CW = 1080, 1920
tiles = []
need = CW // 72 + 2
for i in range(need):
    tiles.append(strip_v if i % 2 == 0 else strip_v[:, ::-1])
bg_full = np.concatenate(tiles, axis=1)[:CH, :CW].copy()

def dist_alpha(crop, bg, lo=20, hi=60, gain=1.0):
    d = np.abs(crop - bg).sum(axis=2)
    a = np.clip((d - lo) / hi, 0, 1) * gain
    return a.astype(np.float32)

def feather_rect(h, w, f):
    a = np.ones((h, w), np.float32)
    for i in range(f):
        v = (i + 1) / (f + 1)
        a[i, :] = np.minimum(a[i, :], v); a[-1 - i, :] = np.minimum(a[-1 - i, :], v)
        a[:, i] = np.minimum(a[:, i], v); a[:, -1 - i] = np.minimum(a[:, -1 - i], v)
    return a

# ---- element cuts (1:1 from source) ----
elems = {}

# heart watermark: below the title, tucked at the photo's top-left (pasted first)
c = SRC[25:340, 120:470].copy()
a = dist_alpha(c, flour, lo=8, hi=35, gain=0.75)
elems['heart'] = (c, a, (570, 400), False)

from scipy import ndimage
R0, G0, B0 = SRC[:,:,0], SRC[:,:,1], SRC[:,:,2]
teal_g = ((B0>150) & (G0>130) & (R0<100)).astype(np.uint8)

# title הפרשת חלה (purple brush on flour)
c = SRC[145:533, 505:940].copy()
a = dist_alpha(c, flour)
a[ndimage.binary_dilation(teal_g[145:533, 505:940], iterations=6) > 0] = 0
a[:, 424:] = 0  # wall-lamp sliver at the crop's right edge
elems['title'] = (c, a, (70, 70), True)

# teal banner ופיעוקים מתוקים (already rotated in source)
c = SRC[505:665, 450:975].copy()
m = teal_g[505:665, 450:975]
m = ndimage.binary_closing(m, iterations=3)
lab, n = ndimage.label(m, structure=np.ones((3, 3), np.uint8))
sizes = ndimage.sum(m, lab, range(1, n + 1))
m = (lab == (1 + int(np.argmax(sizes))))
a = ndimage.binary_fill_holes(m).astype(np.float32)
a = ndimage.binary_dilation(a, iterations=2).astype(np.float32)
a = ndimage.gaussian_filter(a, 1.0)
elems['banner'] = (c, a, (55, 470), True)

# women's photo (opaque rectangle)
c = SRC[660:1240, 72:1150].copy()
elems['photo'] = (c, np.ones(c.shape[:2], np.float32), (820, 230), False)

# round challah badge
c = SRC[1100:1425, 0:300].copy()
hh, ww = c.shape[:2]
cy, cx, rr = 162.0, 150.0, 148.0
yy, xx = np.mgrid[0:hh, 0:ww]
r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
a = np.clip((rr + 1 - r) / 2.0, 0, 1).astype(np.float32)
elems['badge'] = (c, a, (750, 640), False)

# purple lines יום חמישי בשעה 20:00 / בית חב"ד קומה 4
c = SRC[1265:1435, 350:880].copy()
elems['purple'] = (c, dist_alpha(c, flour), (70, 660), True)

# yellow marker line
c = SRC[1438:1600, 378:915].copy()
a = dist_alpha(c, flour, lo=25, hi=70)
elems['marker'] = (c, a, (850, 860), True)

# Chabad logo card
c = SRC[1448:1600, 935:1213].copy()
elems['logo'] = (c, feather_rect(c.shape[0], c.shape[1], 15), (1620, 880), False)

# ---- Hanukkah strip (new, in the flyer's own language: teal strip, white text) ----
banner_crop = elems['banner'][0]
teal_mask = (banner_crop[:,:,2] > 140) & (banner_crop[:,:,1] > 120) & (banner_crop[:,:,0] < 90)
teal = np.median(banner_crop[teal_mask], axis=0)
print('teal:', teal)
FONT = '/home/sandbox/fonts/Rubik-var.ttf'
f = ImageFont.truetype(FONT, 66, layout_engine=ImageFont.Layout.RAQM)
f.set_variation_by_axes([800])
txt = 'חנוכה שמח'
tmp = Image.new('L', (10, 10)); d = ImageDraw.Draw(tmp)
tw = d.textlength(txt, font=f, direction='rtl')
pw, ph = int(tw + 90), 110
strip_img = Image.new('RGBA', (pw, ph), (0, 0, 0, 0))
ds = ImageDraw.Draw(strip_img)
ds.rounded_rectangle([4, 4, pw - 4, ph - 4], radius=22, fill=tuple(int(v) for v in teal) + (255,))
ds.text((pw / 2, ph / 2), txt, font=f, fill=(255, 255, 255, 255), anchor='mm', direction='rtl')
strip_img = strip_img.rotate(3, resample=Image.BICUBIC, expand=True)
sa = np.asarray(strip_img).astype(np.float32)
elems['hanukkah'] = (sa[:,:,:3], sa[:,:,3] / 255.0, (1470, 175), True)

txt2 = 'ספיישל חנוכה'
tw2 = d.textlength(txt2, font=f, direction='rtl')
pw2 = int(tw2 + 90)
strip2 = Image.new('RGBA', (pw2, ph), (0, 0, 0, 0))
d2 = ImageDraw.Draw(strip2)
d2.rounded_rectangle([4, 4, pw2 - 4, ph - 4], radius=22, fill=tuple(int(v) for v in teal) + (255,))
d2.text((pw2 / 2, ph / 2), txt2, font=f, fill=(255, 255, 255, 255), anchor='mm', direction='rtl')
strip2 = strip2.rotate(-3, resample=Image.BICUBIC, expand=True)
sa2 = np.asarray(strip2).astype(np.float32)
elems['special'] = (sa2[:,:,:3], sa2[:,:,3] / 255.0, (1420, 45), True)

XSHIFT = -45  # v6: whole composition nudged left (~2.3%)

# ---- preview sheet ----
sheet = bg_full.copy()
def paste(canvas_img, rgb, alpha, x0, y0, dy=0, angle=0):
    if angle:
        rgba = np.dstack([rgb, alpha * 255]).astype(np.uint8)
        im = np.asarray(Image.fromarray(rgba).rotate(angle, resample=Image.BICUBIC, center=(rgb.shape[1] / 2, rgb.shape[0] / 2)))
        rgb = im[:, :, :3].astype(np.float32); alpha = im[:, :, 3].astype(np.float32) / 255.0
    x0 = x0 + XSHIFT
    y0 = int(round(y0 + dy))
    h0, w0 = alpha.shape
    sx0, sy0 = max(0, -x0), max(0, -y0)
    sx1 = min(w0, canvas_img.shape[1] - x0); sy1 = min(h0, canvas_img.shape[0] - y0)
    if sx1 <= sx0 or sy1 <= sy0: return
    reg = canvas_img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
    a = alpha[sy0:sy1, sx0:sx1, None]
    reg[:] = rgb[sy0:sy1, sx0:sx1] * a + reg * (1 - a)

for name, (rgb, al, (x, y), fl) in elems.items():
    paste(sheet, rgb, al, x, y)
Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8)).save('/tmp/challah_layout.png')
print('layout saved')

# ---- video: typewriter RTL reveal (same column method as type9), then hold ----
DT = 0.075
LINE_GAP = 0.25
text_order = ['title', 'banner', 'purple', 'marker', 'special', 'hanukkah']
cells = {'title': 9, 'banner': 14, 'purple': 18, 'marker': 20, 'special': 12, 'hanukkah': 9}

def column_reveal(al, k, t0):
    h0, w0 = al.shape
    binary = (al > 0.5)
    colsum = binary.sum(axis=0).astype(np.float32)
    content = np.where(colsum > 0)[0]
    rev_col = np.full(w0, np.inf, dtype=np.float32)
    if len(content) == 0:
        return rev_col, 0, t0, t0
    c0, c1 = content.min(), content.max() + 1
    blk = colsum[c0:c1]
    s = np.convolve(blk, np.ones(3) / 3, mode='same')
    cand = []
    for i in range(2, len(s) - 2):
        if s[i] <= s[i-1] and s[i] < s[i+1] and s[i] < s.max() * 0.65:
            cand.append((s[i], i))
    cand.sort()
    min_dist = max(6, len(s) / (k * 2.2))
    chosen = []
    for v, i in cand:
        if all(abs(i - j) > min_dist for j in chosen):
            chosen.append(i)
        if len(chosen) == k - 1: break
    bounds = sorted(chosen)
    if len(bounds) < k - 1:
        bounds = [int(round(v)) for v in np.linspace(0, c1 - c0, k + 1)[1:-1]]
    edges = [0] + [c0 + b for b in bounds] + [w0]
    segs = [(edges[i], edges[i+1]) for i in range(len(edges) - 1)]
    segs.sort(key=lambda sg: -sg[1])
    for i, (a0, a1) in enumerate(segs):
        rev_col[a0:a1] = t0 + i * DT
    dur = len(segs) * DT
    return rev_col, len(segs), t0, t0 + dur

reveal = {}
t_cursor = 0.2
for name in text_order:
    rgb, al, (x, y), fl = elems[name]
    rev_col, n, ts, te = column_reveal(al, cells[name], t_cursor)
    reveal[name] = (rev_col, ts, te)
    print(f'{name}: {n} cells, {ts:.2f}s - {te:.2f}s')
    t_cursor = te + LINE_GAP
last_reveal = max(reveal[n][2] for n in text_order)
HOLD = 5.0
dur_total = last_reveal + HOLD
print(f'total {dur_total:.2f}s')

fps = 24
nfr = int(round(fps * dur_total))
cmd = ['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{CW}x{CH}', '-r', str(fps),
       '-i', '-', '-c:v', 'libx264', '-crf', '17', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-y',
       '/home/sandbox/tv/challah-evening-v6.mp4']
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for fi in range(nfr):
    t = fi / fps
    frame = bg_full.copy()
    fade = min(1.0, t / 0.5)
    for name in ['heart', 'photo', 'badge', 'logo']:
        rgb, al, (x, y), fl = elems[name]
        paste(frame, rgb, al * fade, x, y)
    floating = t >= last_reveal
    dy = 7 * np.sin(2 * np.pi * (t - last_reveal) / 4.5) if floating else 0
    ang = 0.5 * np.sin(2 * np.pi * (t - last_reveal) / 4.5 + 1.0) if floating else 0
    for name in text_order:
        rgb, al, (x, y), fl = elems[name]
        rev_col, ts, te = reveal[name]
        if t < ts: continue
        al_t = al * (rev_col[None, :] <= t)
        if al_t.max() <= 0: continue
        paste(frame, rgb, al_t, x, y, dy=dy, angle=ang)
    proc.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
proc.stdin.close(); proc.wait()
print('done rc=', proc.returncode)
