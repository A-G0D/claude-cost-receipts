"""Validate wallpaper_contrast.pixels() vs real Chrome backdrop-filter. usage: python3 tools/chrome_check.py /tmp/wp/*.png
Renders bg-only and bg+pane(.5 alpha, blur(24px) saturate(1.4)), compares model composite vs Chrome per-pixel (360px grid)."""
import sys, os, subprocess, tempfile
import numpy as np
from PIL import Image
DIM = float(sys.argv[sys.argv.index("--dim") + 1]) if "--dim" in sys.argv else 1.0  # tandem: filter:brightness on the wallpaper layer
FILL = float(sys.argv[sys.argv.index("--fill") + 1]) if "--fill" in sys.argv else 0.0  # white overlay alpha on top of the pane (fill-N)
LIGHT = "--light" in sys.argv  # light pane rgb(250 250 250) + black fill instead of dark pane + white fill
WP = "--tandem" in sys.argv  # wallpaper layer filter blur(32px) saturate(.9) brightness(dim), as tandem base.css .tk-wallpaper-blur
files = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and not sys.argv[i - 1].startswith("--")]; sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wallpaper_contrast as w
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
def shot(html, out):
    subprocess.run([CH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-color-profile=srgb", "--window-size=1440,900", f"--screenshot={out}", "file://" + html], capture_output=True, check=True)
d = tempfile.mkdtemp(); H = round(900 * 360 / 1440); PA = .5; pane = np.array([250, 250, 250.] if LIGHT else [22, 24, 23.])
for f in files:
    f = os.path.abspath(f); r = []
    for k, pn in (("bd", ""), ("out", '<div style="position:absolute;inset:0;' + ('' if WP else 'backdrop-filter:blur(24px) saturate(1.4);') + 'background:rgb(' + ('250 250 250' if LIGHT else '22 24 23') + '/.5)"></div><div style="position:absolute;inset:0;background:rgb(' + ('0 0 0' if LIGHT else '255 255 255') + '/' + str(FILL) + ')"></div>')):
        h = f'{d}/{k}.html'; open(h, "w").write(f'<body style="margin:0;width:1440px;height:900px;background:#000"><div style="position:absolute;inset:{'-80px' if WP else 0};background:url(file://{f}) center/cover;filter:{'blur(32px) saturate(.9) ' if WP and k == 'out' else ''}brightness({DIM if k == 'out' else 1})"></div>{pn}</body>'); shot(h, f'{d}/{k}.png')
    pred = (pane * PA + w.pixels(f'{d}/bd.png', DIM, wp=(32, .9) if WP else None) * (1 - PA)).reshape(H, 360, 3); pred = pred * (1 - FILL) + (0 if LIGHT else 255) * FILL
    o = np.asarray(Image.open(f'{d}/out.png').convert('RGB').resize((360, H), Image.BOX), float)
    lp, lo = w.lum_v(pred), w.lum_v(o)
    print(f"{os.path.basename(f):28s} meanabs {np.abs(pred-o).mean():5.2f}  maxlum model {lp.max():.4f} chrome {lo.max():.4f} ({(lp.max()/lo.max()-1)*100:+.1f}%)  minlum {lp.min():.4f}/{lo.min():.4f}")
