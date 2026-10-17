#!/usr/bin/env python3
"""glass_floor.py IMG [IMG...]: the two knobs of glass legibility. For each wallpaper (tandem dark stack: blur32 sat.9 then dim, unblurred pane):
min pane alpha at each wallpaper dim, and the min dim at which a given pane alpha (--alpha, default .52 = tandem pane-main) passes fg-1..3 >=4.5 over fill-1..4.
Model = wallpaper_contrast.py (worst pixel). --theme light uses tandem-light fg/fill/pane tokens (dim there is the wallpaper layer's brightness, tandem light ships .98). Prints 'x' where even alpha 1 fails.
CAUTION (research/43): a dim of ~.26 makes the wallpaper near-black (not glass) - treat min-dim as a bound, prefer the alpha floor at the shipped dim. The floor is set by fg-3 x fill-4 over fill-1..4 (fg-4 not solved), not by the worst-pixel choice; no safety margin on the 4.5 target (model within ~2% lum of Chrome).
shortcut: worst pixel, no text-position weighting; Chrome-validated model only for dim .42/1 (research/25)."""
import os, sys
sys.argv, args = sys.argv[:1], sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wallpaper_contrast as w

DIMS = (1.0, .8, .6, .42)


def alpha_at(px1, d, pane="pane-main"): return w.min_alpha_v(px1 * d, pane)


def min_dim(px1, a, pane="pane-main"):
    """largest dim (least change) in (0,1] where pane alpha `a` passes; None if even dim 0.05 fails"""
    ok = lambda d: w.passes_v(px1 * d, pane, a)
    if ok(1.0): return 1.0
    if not ok(0.05): return None
    lo, hi = .05, 1.0
    for _ in range(20):
        m = (lo + hi) / 2; lo, hi = (m, hi) if ok(m) else (lo, m)
    return lo


if __name__ == "__main__":
    TH = args.pop(args.index("--theme") + 1) if "--theme" in args else "dark"
    if "--theme" in args: args.remove("--theme")
    w.set_theme(TH)
    A = float(args.pop(args.index("--alpha") + 1)) if "--alpha" in args else .52
    if "--alpha" in args: args.remove("--alpha")
    print(f"theme {TH}; cols = min pane alpha at wallpaper dim; last = largest dim where alpha {A} passes ('x' = even dim .05 fails)")
    for pane in ("pane-main", "pane-sidebar"):
        print(f"{pane:28} " + " ".join(f"a@dim{d:<4}" for d in DIMS) + f"  dim@a{A}")
        for p in args:
            px = w.pixels(p, dim=1, wp=(32, .9))
            f = lambda v: "x" if v is None else f"{v:.2f}"
            md = min_dim(px, A, pane)
            print(f"  {os.path.basename(p)[:26]:26} " + " ".join(f"{f(alpha_at(px, d, pane)):>9}" for d in DIMS) + f"  {f(md)}" + ("  (dimming darkens the backdrop: cannot help dark text)" if md is None and TH == "light" else ""))
