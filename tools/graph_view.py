#!/usr/bin/env python3
"""graph_view.py TOPICS.json [STATE.json] > view.html — self-contained DAG view in the Monoglass language.

Consumer of unify/tokens/dist/tokens.css (inlined, theme tandem-dark). Reads coach topics.json
({id: {div,title,prereqs,problems}}) and optional coach progress/state.json. Mastery mirrors coach.py
(3 clean solves of distinct problems on 3 distinct days; empty topic = mastered). Monochrome: status is
carried by fill/outline weight; the one accent marks the next-available topic.
shortcut: layers by longest prereq path with no crossing minimisation, fine for ~100 nodes, upgrade if edges tangle.
"""
import html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CSS = os.path.join(HERE, "..", "tokens", "dist", "tokens.css")
W, H, GX, GY, PAD = 190, 30, 60, 8, 24


def mastered(G, S, t):
    n = G[t]
    if not n["problems"]:
        return True
    c = [(p["id"], s["day"]) for p in n["problems"] for s in S.get("p", {}).get(p["id"], {}).get("solves", []) if s["rung"] <= 1]
    return len({a for a, _ in c}) >= 3 and len({d for _, d in c}) >= 3


def status(G, S):
    placed = set(S.get("placed", []))
    m = {t: mastered(G, S, t) for t in G}
    unl = {t: m[t] or t in placed for t in G}
    st = {}
    for t, n in G.items():
        avail = all(unl.get(q, False) for q in n["prereqs"])
        st[t] = "info" if not n["problems"] else "mastered" if m[t] else "placed" if t in placed else "available" if avail else "locked"
    todo = lambda t: any(p.get("verified") and not S.get("p", {}).get(p["id"], {}).get("solves") for p in G[t]["problems"])
    nxt = next((t for t in sorted(G, key=lambda x: G[x]["div"]) if st[t] == "available" and todo(t)), None)  # coach.cmd_next: verified, unsolved
    if nxt:
        st[nxt] = "next"
    return st


def layout(G):
    depth = {}

    def d(t, seen=()):
        if t in depth:
            return depth[t]
        if t in seen:  # cycle guard: treat back edge as absent
            return 0
        depth[t] = 1 + max([d(q, seen + (t,)) for q in G[t]["prereqs"] if q in G] or [-1])
        return depth[t]

    for t in G:
        d(t)
    cols = {}
    for t in sorted(G, key=lambda x: (depth[x], G[x]["div"], x)):
        cols.setdefault(depth[t], []).append(t)
    # order each column by mean row of prereqs (one barycentre sweep)
    pos = {}
    for k in sorted(cols):
        ps = lambda t: [pos[q][1] for q in G[t]["prereqs"] if q in pos]
        cols[k].sort(key=lambda t: (sum(ps(t)) / len(ps(t)) if ps(t) else 1e9, t))
        for r, t in enumerate(cols[k]):
            pos[t] = (k, r)
    return {t: (PAD + k * (W + GX), PAD + r * (H + GY)) for t, (k, r) in pos.items()}


def render(G, S):
    st, xy = status(G, S), layout(G)
    width = max(x for x, _ in xy.values()) + W + PAD
    height = max(y for _, y in xy.values()) + H + PAD
    edges = []
    for t, n in G.items():
        for q in n["prereqs"]:
            if q in xy:
                (x1, y1), (x2, y2) = xy[q], xy[t]
                x1 += W; y1 += H / 2; y2 += H / 2
                mx = (x1 + x2) / 2
                edges.append(f'<path class="e" data-a="{html.escape(q)}" data-b="{html.escape(t)}" d="M{x1} {y1}C{mx} {y1} {mx} {y2} {x2} {y2}"/>')
    nodes = []
    for t, (x, y) in xy.items():
        n = G[t]
        tip = f'{n["title"]} · div {n["div"]} · {len(n["problems"])} problems · {st[t]}'
        nodes.append(
            f'<g class="n {st[t]}" data-id="{html.escape(t)}" transform="translate({x} {y})" tabindex="0">'
            f'<title>{html.escape(tip)}</title><rect width="{W}" height="{H}" rx="6"/>'
            f'<text x="10" y="{H / 2 + 4}">{html.escape(n["title"][:30])}</text></g>')
    css = open(CSS).read()
    return f"""<!doctype html><html data-theme="tandem-dark"><meta charset=utf-8><title>Topic graph</title>
<style>{css}
:root{{--ease:cubic-bezier(.16,1,.3,1)}}
body{{margin:0;background:var(--wallpaper-fallback);color:var(--fg-1);font:13px/16px Inter,system-ui,sans-serif}}
header{{padding:12px 24px;background:var(--pane-panel);border-bottom:1px solid var(--line-strong);display:flex;gap:16px;align-items:baseline}}
header b{{font-weight:600;font-size:14px}} header span{{color:var(--fg-3)}}
main{{overflow:auto;height:calc(100vh - 41px)}}
.n rect{{fill:var(--fill-2);stroke:var(--line-strong);transition:fill 160ms var(--ease)}}
.n text{{fill:var(--fg-2);font-size:12px;pointer-events:none}}
.n.mastered rect{{fill:var(--fg-1)}} .n.mastered text{{fill:var(--on-primary)}}
.n.info rect{{fill:none;stroke:var(--line)}} .n.info text{{fill:var(--fg-3)}}
.n.placed rect{{fill:var(--fill-4);stroke:var(--fg-2)}}
.n.available rect{{fill:var(--fill-3)}}
.n.locked text{{fill:var(--fg-4)}} .n.locked rect{{fill:var(--fill-1)}}
.n.next rect{{stroke:var(--accent);stroke-width:1.5;fill:var(--accent-tint)}} .n.next text{{fill:var(--fg-1)}}
.n:hover rect,.n:focus rect{{stroke:var(--line-focus)}} .n:focus{{outline:none}}
.e{{fill:none;stroke:var(--line-strong);stroke-width:1}} .e.hl{{stroke:var(--fg-2)}} svg.dim .e:not(.hl){{opacity:.25}}
</style>
<header><b>Topic graph</b><span>{sum(v == "mastered" for v in st.values())} mastered · {sum(v in ("available", "next") for v in st.values())} available · {len(st)} topics</span></header>
<main><svg width="{width}" height="{height}">{"".join(edges)}{"".join(nodes)}</svg></main>
<script>
const svg=document.querySelector('svg'),E=[...svg.querySelectorAll('.e')];
function lit(id){{const keep=new Set([id]);let ch=true;while(ch){{ch=false;for(const e of E)if(keep.has(e.dataset.b)&&!keep.has(e.dataset.a)){{keep.add(e.dataset.a);ch=true}}}}
E.forEach(e=>e.classList.toggle('hl',keep.has(e.dataset.a)&&keep.has(e.dataset.b)));svg.classList.add('dim')}}
function clr(){{E.forEach(e=>e.classList.remove('hl'));svg.classList.remove('dim')}}
svg.querySelectorAll('.n').forEach(n=>{{n.onmouseenter=n.onfocus=()=>lit(n.dataset.id);n.onmouseleave=n.onblur=clr}});
</script>"""


if __name__ == "__main__":
    G = json.load(open(sys.argv[1]))
    S = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {"p": {}}
    sys.stdout.write(render(G, S))
