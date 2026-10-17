#!/usr/bin/env python3
"""sync_light.py TANDEM_TOKENS.css: overwrite tokens.json modes.light.color with the cascade-merged tandem-light block (tandem is normative for light, research/41).
Only rgb()/#hex values for names unify already has; anything else is printed and left alone. Then run `node tokens/build.mjs`."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from token_drift import block
TJ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tokens", "tokens.json")


def parse(v):
    m = re.fullmatch(r"rgb\((\d+) (\d+) (\d+)(?: / (\.?\d*\.?\d+))?\)", v)
    if m: return {"colorSpace": "srgb", "components": [round(int(x) / 255, 3) for x in m.groups()[:3]], "alpha": float(m[4] or 1)}
    m = re.fullmatch(r"#([0-9a-f]{6})", v)
    if m: return {"colorSpace": "srgb", "components": [round(int(m[1][i:i + 2], 16) / 255, 3) for i in (0, 2, 4)], "alpha": 1, "hex": "#" + m[1].upper()}


if __name__ == "__main__":
    T = json.load(open(TJ)); L = T["modes"]["light"]["color"]
    n = 0
    for k, v in block(open(sys.argv[1]).read(), "tandem-light").items():
        if not k.startswith("--") or k[2:] not in L: continue
        p = parse(v)
        if p and L[k[2:]]["$value"] != p: L[k[2:]]["$value"] = p; n += 1
        elif not p: print(f"skip {k}: {v}")
    json.dump(T, open(TJ, "w"), indent=2); open(TJ, "a").write("\n")
    print(f"{n} light tokens updated")
