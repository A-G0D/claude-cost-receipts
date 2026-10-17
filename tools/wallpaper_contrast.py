# Usage: python3 tools/wallpaper_contrast.py /tmp/wp   (dir of PNGs). Mirrors tools/contrast.mjs formulas.
import json, sys, glob, os
from PIL import Image
T = json.load(open(os.path.join(os.path.dirname(__file__), '../tokens/tokens.json')))['color']
def _opt(k, d=None): return sys.argv[sys.argv.index(k)+1] if k in sys.argv else d
DIM = float(_opt('--dim', 1))  # CSS brightness(): multiplies backdrop RGB (tandem: filter brightness(var(--wallpaper-dim)))
def _c(rgb, a): return {'$value': {'components': [x/255 for x in rgb], 'alpha': a}}
_TH = {'light': {'fg-1': _c((0,0,0), .88), 'fg-2': _c((0,0,0), .72), 'fg-3': _c((0,0,0), .56), 'fill-2': _c((0,0,0), .06),
                 'pane-main': _c((250,250,250), .45), 'pane-sidebar': _c((250,250,250), .55)},
       'cursor': {'pane-main': _c((28,26,23), .40), 'pane-sidebar': _c((28,26,23), .60)}}
T.update(_TH.get(_opt('--theme', 'dark'), {}))
def tok(n):
    v = T[n]['$value']; return [c*255 for c in v['components']], v['alpha']
def over(c, a, below): return [x*a + b*(1-a) for x, b in zip(c, below)]
def lum(rgb):
    r, g, b = [(s/255/12.92 if s/255 <= .04045 else ((s/255+.055)/1.055)**2.4) for s in rgb]
    return .2126*r + .7152*g + .0722*b
def contrast(a, b):
    h, l = sorted([lum(a), lum(b)], reverse=True); return (h+.05)/(l+.05)
def ratio(bd, pane, pa, fg):
    s = over(*tok('fill-2'), over(tok(pane)[0], pa, bd)); c, a = tok(fg)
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
    return all(ratio(b, pane, pa, fg) >= 4.5 for b in rg for fg in FG)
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
if __name__ == '__main__':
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
