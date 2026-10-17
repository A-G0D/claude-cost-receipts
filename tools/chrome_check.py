"""Validate wallpaper_contrast.pixels() vs real Chrome backdrop-filter. usage: python3 tools/chrome_check.py /tmp/wp/*.png
Renders bg-only and bg+pane(.5 alpha, blur(24px) saturate(1.4)), compares model composite vs Chrome per-pixel (360px grid)."""
import sys, os, subprocess, tempfile
import numpy as np
from PIL import Image
files = sys.argv[1:]; sys.argv = sys.argv[:1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wallpaper_contrast as w
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
def shot(html, out):
    subprocess.run([CH, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-color-profile=srgb", "--window-size=1440,900", f"--screenshot={out}", "file://" + html], capture_output=True, check=True)
d = tempfile.mkdtemp(); H = round(900 * 360 / 1440); PA = .5; pane = np.array([22, 24, 23.])
for f in files:
    f = os.path.abspath(f); r = []
    for k, pn in (("bd", ""), ("out", '<div style="position:absolute;inset:0;backdrop-filter:blur(24px) saturate(1.4);background:rgb(22 24 23/.5)"></div>')):
        h = f'{d}/{k}.html'; open(h, "w").write(f'<body style="margin:0;width:1440px;height:900px;background:url(file://{f}) center/cover">{pn}</body>'); shot(h, f'{d}/{k}.png')
    pred = (pane * PA + w.pixels(f'{d}/bd.png') * (1 - PA)).reshape(H, 360, 3)
    o = np.asarray(Image.open(f'{d}/out.png').convert('RGB').resize((360, H), Image.BOX), float)
    lp, lo = w.lum_v(pred), w.lum_v(o)
    print(f"{os.path.basename(f):28s} meanabs {np.abs(pred-o).mean():5.2f}  maxlum model {lp.max():.4f} chrome {lo.max():.4f} ({(lp.max()/lo.max()-1)*100:+.1f}%)  minlum {lp.min():.4f}/{lo.min():.4f}")
