# v2 (default): per-pixel linear-light Gaussian+saturate model (--table, --selftest). --legacy = old region-mean model.
# Usage: python3 tools/wallpaper_contrast.py /tmp/wp   (dir of PNGs). Mirrors tools/contrast.mjs formulas.
# --selftest needs PIL: run it WITHOUT -I. --fills 1,2,3,4 (default) = worst case over those fill tokens.
import json, sys, glob, os
from PIL import Image
T = json.load(open(os.path.join(os.path.dirname(__file__), '../tokens/tokens.json')))['color']
def _opt(k, d=None): return sys.argv[sys.argv.index(k)+1] if k in sys.argv else d
DIM = float(_opt('--dim', 1))  # CSS brightness(): multiplies backdrop RGB (tandem: filter brightness(var(--wallpaper-dim)))
FILLS = ['fill-' + i for i in _opt('--fills', '1,2,3,4').split(',')]
def _c(rgb, a): return {'$value': {'components': [x/255 for x in rgb], 'alpha': a}}
# light fills assumed black-alpha at the dark white-alpha values (fill-2 .06 is verified; 1/3/4 are an assumption)
_TH = {'light': {'fg-1': _c((0,0,0), .88), 'fg-2': _c((0,0,0), .72), 'fg-3': _c((0,0,0), .56), 'fg-4': _c((0,0,0), .50),
                 'fill-1': _c((0,0,0), .04), 'fill-2': _c((0,0,0), .06), 'fill-3': _c((0,0,0), .09), 'fill-4': _c((0,0,0), .12),
                 'pane-main': _c((250,250,250), .45), 'pane-sidebar': _c((250,250,250), .55)},
       'cursor': {'pane-main': _c((28,26,23), .40), 'pane-sidebar': _c((28,26,23), .60)}}
_BASE = dict(T)
def set_theme(n): T.clear(); T.update(_BASE); T.update(_TH.get(n, {}))
set_theme(_opt('--theme', 'dark'))
def tok(n):
    v = T[n]['$value']; return [c*255 for c in v['components']], v['alpha']
def over(c, a, below): return [x*a + b*(1-a) for x, b in zip(c, below)]
def lum(rgb):
    r, g, b = [(s/255/12.92 if s/255 <= .04045 else ((s/255+.055)/1.055)**2.4) for s in rgb]
    return .2126*r + .7152*g + .0722*b
def contrast(a, b):
    h, l = sorted([lum(a), lum(b)], reverse=True); return (h+.05)/(l+.05)
def ratio(bd, pane, pa, fg, fill='fill-2'):
    s = over(*tok(fill), over(tok(pane)[0], pa, bd)); c, a = tok(fg)
    return contrast(over(c, a, s), s)
def regions(path):
    im = Image.open(path).convert('RGB').point(lambda v: v*DIM).resize((64, 36), Image.BOX); px = im.load()
    # one box-blur pass r=1 (24px at 1440p is ~0.6 cell of 64 across 2560)
    bl = [[tuple(sum(px[min(63,max(0,x+i)), min(35,max(0,y+j))][k] for i in (-1,0,1) for j in (-1,0,1))/9 for k in range(3))
           for x in range(64)] for y in range(36)]
    out = []
    for gy in range(6):
        for gx in range(8):
            cells = [bl[y][x] for y in range(gy*6, gy*6+6) for x in range(gx*8, gx*8+8)]
            out.append([sum(c[k] for c in cells)/len(cells) for k in range(3)])
    return out
FG = ('fg-1', 'fg-2', 'fg-3')
def passes(rg, pane, pa):
    return all(ratio(b, pane, pa, fg, f) >= 4.5 for b in rg for fg in FG for f in FILLS)
def min_alpha(rg, pane):
    # bisection assumes pass is monotone in pane alpha (checked on a grid in solve())
    if passes(rg, pane, 0): return 0.0
    if not passes(rg, pane, 1): return None
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if not passes(rg, pane, mid) else (lo, mid)
    return hi
def solve(data):
    import math, statistics
    cur = {'pane-main': tok('pane-main')[1], 'pane-sidebar': tok('pane-sidebar')[1]}
    print(f'min pane alpha per image (worst of 48 regions binds; fg-1..3 >= 4.5:1; ceil to .01)')
    print('| image | main min | sidebar min | main @.52 pass | sidebar @.72 pass |')
    print('|---|---|---|---|---|')
    mins = {'pane-main': [], 'pane-sidebar': []}; ok_cur = {'pane-main': 0, 'pane-sidebar': 0}
    nonmono = 0
    for n, rg in data.items():
        row = [n]
        for pane in ('pane-main', 'pane-sidebar'):
            grid = [passes(rg, pane, i / 20) for i in range(21)]
            nonmono += any(grid[i] and not grid[i + 1] for i in range(20))
            m = min_alpha(rg, pane)
            mins[pane].append(m)
            row.append('none (fails at 1.0)' if m is None else f'{math.ceil(m * 100) / 100:.2f}')
        for pane in ('pane-main', 'pane-sidebar'):
            p = passes(rg, pane, cur[pane]); ok_cur[pane] += p
        row += [str(passes(rg, 'pane-main', cur['pane-main'])), str(passes(rg, 'pane-sidebar', cur['pane-sidebar']))]
        print('| ' + ' | '.join(row) + ' |')
    print(f'non-monotone images on 0.05 grid: {nonmono}')
    for pane in ('pane-main', 'pane-sidebar'):
        vals = [m if m is not None else 1.0 for m in mins[pane]]
        print(f'{pane}: median {statistics.median(vals):.3f}, max {max(vals):.3f} '
              f'(none-solvable: {sum(m is None for m in mins[pane])}); '
              f'fine at current {cur[pane]}: {ok_cur[pane]}/{len(data)}')
# ---- v2 model (default; old behaviour = --legacy): per-pixel, linear light, real Gaussian, CSS saturate ----
import numpy as np
from PIL import ImageFilter
SAT = float(_opt('--sat', 1.4))      # tandem --glass-sat / --blur-float: blur(24px) saturate(1.4)
BLUR_CSS, CSS_W, IMG_W = 24, 1440, 360   # sigma = 24 CSS px * IMG_W/CSS_W = 6 px
def s2l(v): v = np.asarray(v, float); return np.where(v <= .04045, v/12.92, ((v+.055)/1.055)**2.4)
def l2s(v): v = np.clip(v, 0, 1); return np.where(v <= .0031308, v*12.92, 1.055*v**(1/2.4)-.055)
def gauss(a, sigma):  # separable Gaussian on float HxWx3 (PIL blur rejects float modes); edge-replicated
    r = int(3*sigma+1); k = np.exp(-np.arange(-r, r+1)**2/(2*sigma**2)); k /= k.sum()
    for ax in (0, 1):
        pad = [(0, 0)]*3; pad[ax] = (r, r); b = np.pad(a, pad, mode='edge')
        a = sum(k[i]*np.take(b, range(i, i+a.shape[ax]), axis=ax) for i in range(2*r+1))
    return a
def saturate(rgb, s):  # CSS filter saturate matrix on gamma-encoded 0..1 rgb (HxWx3), clamped
    m = np.array([[.213+.787*s, .715-.715*s, .072-.072*s], [.213-.213*s, .715+.285*s, .072-.072*s], [.213-.213*s, .715-.715*s, .072+.928*s]])
    return np.clip(rgb @ m.T, 0, 1)
def pixels(path, dim=None, sat=None, wp=None):  # wp=(blur_px, sat): tandem .tk-wallpaper-blur = blur(32px) saturate(.9) brightness(dim); panes sit on it unblurred. Without wp: raw wallpaper under a blur(24px) saturate(1.4) glass pane
    dim = DIM if dim is None else dim; sat = SAT if sat is None else sat
    im = Image.open(path).convert('RGB'); im = im.resize((IMG_W, round(im.height*IMG_W/im.width)), Image.BOX)
    a = np.asarray(im, float)/255
    if wp: return (saturate(gauss(a, wp[0]*IMG_W/CSS_W), wp[1])*dim*255).reshape(-1, 3)  # tandem sidebar/main panes have NO backdrop-filter (base.css; only mat-float/field blur)
    a = gauss(a, BLUR_CSS*IMG_W/CSS_W)                          # Chrome blurs gamma-encoded values (research/25: linear-light blur was 8 levels too bright)
    a = saturate(a, sat)
    return (a*dim*255).reshape(-1, 3)                           # dim last (CSS order)                          # sRGB 0..255 rows for the existing compositing math
def lum_v(rgb): return (s2l(rgb/255) * [.2126, .7152, .0722]).sum(-1)
def ratio_v(bd, pane, pa, fg, fill='fill-2'):
    fc, fa = tok(fill); s = fa*np.array(fc) + (1-fa) * (np.array(tok(pane)[0])*pa + bd*(1-pa))
    c, a = tok(fg); f = np.array(c)*a + s*(1-a)
    l1, l2 = lum_v(f), lum_v(s); return (np.maximum(l1, l2)+.05)/(np.minimum(l1, l2)+.05)
def passes_v(px, pane, pa, q=0):  # q=0 worst pixel; q=.01 practical (99th percentile pixel)
    r = np.min([ratio_v(px, pane, pa, fg, f) for fg in FG for f in FILLS], 0); return np.quantile(r, q) >= 4.5
def min_alpha_v(px, pane, q=0):
    if passes_v(px, pane, 0, q): return 0.0
    if not passes_v(px, pane, 1, q): return None
    lo, hi = 0., 1.
    for _ in range(30):
        mid = (lo+hi)/2; lo, hi = (lo, mid) if passes_v(px, pane, mid, q) else (mid, hi)
    return hi
def selftest():
    import unittest
    class T_(unittest.TestCase):
        def test_blur_encoded(self):  # half black/white: blurred edge midpoint is encoded 127.5 (Chrome), not linear-light 188
            im = Image.fromarray(np.kron([[0, 255]], np.ones((360, 180), np.uint8)).astype(np.uint8)).convert('RGB'); im.save('/tmp/_bw.png')
            px = pixels('/tmp/_bw.png', 1.0, 1.0).reshape(360, 360, 3); self.assertAlmostEqual((px[180, 179, 0] + px[180, 180, 0]) / 2, 127.5, delta=1)
        def test_sat_identity(self):
            x = np.random.rand(5, 5, 3); self.assertTrue(np.allclose(saturate(x, 1.0), x))
        def test_gauss_flat(self):
            a = np.full((40, 40, 3), .3); self.assertTrue(np.allclose(gauss(a, 6), a, atol=1e-5))
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(T_)); sys.exit(not r.wasSuccessful())
TW = (32, .9)
def table():
    import math
    rows = [(p, 'dark', 1.0) for p in sorted(glob.glob('/tmp/wp/*.png'))]
    rows += [('/tmp/wp_tandem/f/forest.png', 'dark', .42), ('/tmp/wp_tandem/s/stone.png', 'cursor', .42), ('/tmp/wp_tandem/fo/fog.png', 'light', .98)]
    f = lambda m: 'fail@1' if m is None else f'{math.ceil(m*100)/100:.2f}'
    print('| image (theme, dim) | pane | old | new worst-px | delta | new practical p99 | real alpha | real passes (worst) |'); print('|---|---|---|---|---|---|---|---|')
    for p, th, dim in rows:
        set_theme(th); globals()['DIM'] = dim
        old = regions(p); px = pixels(p, dim, wp=TW if dim < 1 else None)
        for pane in ('pane-main', 'pane-sidebar'):
            o, w, pr = min_alpha(old, pane), min_alpha_v(px, pane), min_alpha_v(px, pane, .01)
            d = '' if o is None or w is None else f'{w-o:+.2f}'
            print(f'| {os.path.basename(p)} ({th}, {dim}) | {pane[5:]} | {f(o)} | {f(w)} | {d} | {f(pr)} | {tok(pane)[1]} | {passes_v(px, pane, tok(pane)[1])} |')
if __name__ == '__main__':
    if '--selftest' in sys.argv: selftest()
    if '--table' in sys.argv: table(); sys.exit(0)
    if '--legacy' not in sys.argv:
        print('v2 model: use --table (13-image old-vs-new), --selftest, or --legacy for the old region model'); sys.exit(0)
    imgs = sorted(glob.glob(sys.argv[1] + '/*.png')); data = {os.path.basename(p): regions(p) for p in imgs}
    if '--solve' in sys.argv:
        solve(data); sys.exit(0)
    print(f'n_images={len(imgs)} regions={sum(map(len, data.values()))}')
    for pane in ('pane-main', 'pane-sidebar'):
        for label, pa in (('current', tok(pane)[1]), ('0.92', .92), ('0.94', .94)):
            row = []
            for fg in ('fg-1', 'fg-2', 'fg-3'):
                fr = ir = 0; worst = 99
                for rg in data.values():
                    r = [ratio(b, pane, pa, fg) for b in rg]
                    fr += sum(x < 4.5 for x in r); ir += min(r) < 4.5; worst = min(worst, min(r))
                row.append(f'{fg}: {ir}/{len(data)} img, {fr}/{sum(map(len,data.values()))} reg, min {worst:.2f}')
            print(f'{pane} @{label} ({pa}): ' + ' | '.join(row))
    print('lum-ranked: worst & p95 region per image')
    for n, rg in data.items():
        ls = sorted(rg, key=lum); w, p = ls[-1], ls[int(.95*len(ls))]
        print(n, 'worst', [round(x) for x in w], 'p95', [round(x) for x in p])
    # worst / p95 backdrop pass per image (highest-luminance region)
    for pane, pa in (('pane-main', .52), ('pane-main', .92), ('pane-sidebar', .72), ('pane-sidebar', .94)):
        for fg in ('fg-1', 'fg-2', 'fg-3'):
            wf = sum(ratio(sorted(rg, key=lum)[-1], pane, pa, fg) < 4.5 for rg in data.values())
            pf = sum(ratio(sorted(rg, key=lum)[int(.95*len(rg))], pane, pa, fg) < 4.5 for rg in data.values())
            print(f'{pane}@{pa} {fg}: worst-region fails {wf}/{len(data)}, p95-region fails {pf}/{len(data)}')
