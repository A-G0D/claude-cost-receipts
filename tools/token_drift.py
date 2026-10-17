#!/usr/bin/env python3
"""token_drift.py CONSUMER.css [THEME [REF_THEME]]: compare a consumer's :root[data-theme=THEME] custom properties with tokens/dist/tokens.css (REF_THEME defaults to THEME, e.g. tandem-light vs light).
Prints missing / changed / extra names (values compared after whitespace+case normalisation). Exit 1 on any drift.
shortcut: regex block parse, no nested braces or var() resolution; fine for flat theme blocks."""
import os, re, sys

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tokens", "dist", "tokens.css")


def block(css, theme):
    """Cascade-merge every `[data-theme=THEME] {}` block in source order (later wins); {} if none. @media blocks are stripped (a11y overrides not compared), :is() lists not seen."""
    out, css = {}, re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)  # base blocks only
    for m in re.finditer(r'\[data-theme="?%s"?\]\s*\{(.*?)\}' % re.escape(theme), css, re.S):
        out.update({k: re.sub(r"(\.\d*?)0+\b", r"\1", re.sub(r"\s+", " ", v.strip()).lower()) for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", m.group(1))})
    return out


def drift(a, b):
    return ([k for k in a if k not in b], [(k, a[k], b[k]) for k in a if k in b and a[k] != b[k]], [k for k in b if k not in a])


if __name__ == "__main__":
    theme = sys.argv[2] if len(sys.argv) > 2 else "tandem-dark"
    ref, got = block(open(DIST).read(), sys.argv[3] if len(sys.argv) > 3 else theme), block(open(sys.argv[1]).read(), theme)
    if not ref or not got: sys.exit(f"theme {theme} not found in {'dist' if not ref else sys.argv[1]}")
    miss, chg, extra = drift(ref, got)
    print(f"{len(ref)} ref tokens; missing in consumer {len(miss)}, changed {len(chg)}, extra {len(extra)}")
    for k, x, y in chg[:15]: print(f"  changed {k}: ref {x} | consumer {y}")
    for k in miss[:10]: print(f"  missing {k}")
    sys.exit(bool(miss or chg))
