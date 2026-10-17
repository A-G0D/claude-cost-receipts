import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PIL import Image
import glass_floor as g, wallpaper_contrast as w
d = tempfile.mkdtemp(); p = os.path.join(d, "bright.png")
Image.new("RGB", (400, 250), (235, 235, 240)).save(p)  # flat bright wallpaper
px = w.pixels(p, dim=1, wp=(32, .9))
a = [g.alpha_at(px, x) for x in g.DIMS]
assert all(v is not None for v in a) and a == sorted(a, reverse=True), a  # dimmer wallpaper never needs more alpha
m = g.min_dim(px, .52)
assert m is not None and m < 1 and w.passes_v(px * m, "pane-main", .52) and not w.passes_v(px * min(1, m + .02), "pane-main", .52), m
assert g.min_dim(px, 1.0) == 1.0 or w.passes_v(px, "pane-main", 1.0)  # opaque pane needs no dimming if it passes at all
print("glass_floor ok")
