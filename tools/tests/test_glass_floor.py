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
assert g.min_dim(px, 1.0) == 1.0  # an opaque pane never needs dimming here
black = Image.new("RGB", (64, 40), (0, 0, 0)); black.save(os.path.join(d, "k.png"))
w.set_theme("light"); kp = w.pixels(os.path.join(d, "k.png"), dim=1, wp=(32, .9))
assert g.min_dim(kp, .1) is None  # light: black wallpaper under a mostly clear pane, dimming cannot help
w.set_theme("dark")
print("glass_floor ok")
