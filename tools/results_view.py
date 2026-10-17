#!/usr/bin/env python3
"""results_view.py RUN.log [RUN.log ...] > view.html — paired per-item pass/fail grid for eval runs, in the Monoglass language.

Second consumer of unify/tokens/dist/tokens.css (inlined, theme tandem-dark). Input: JSONL lines {id, ok, ...} (cad-agent eval logs;
other lines ignored). A *.json file of {id: cd} (pose-invariant CD) is also accepted. Pass = the `ok` field, or with --cd T pass = `cd` < T (cad-agent scores CD<0.05; its `ok` is only the self-check gate). Rows = runs, columns = union of ids, so the same item lines up across runs. Pass = solid, fail = outline,
not run = empty. Per run: n, pass rate + 95% Wilson interval, and pairs vs the first run (only-this / only-first). Monochrome, no accent.
shortcut: ids sorted as strings, no pagination; fine for a few hundred items per run."""
import html, json, math, os, sys

CSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tokens", "dist", "tokens.css")


def load(path, cd=None):
    out = {}
    if path.endswith(".json"):  # {id: cd} map (cad-agent results/*poseinv*.json); pass = value < cd (default .05)
        return {str(k): v < (0.05 if cd is None else cd) for k, v in json.load(open(path)).items() if isinstance(v, (int, float))}
    for ln in open(path, errors="replace"):
        if ln.startswith("{"):
            try: r = json.loads(ln)
            except ValueError: continue
            if not isinstance(r, dict) or "id" not in r: continue
            if cd is None and "ok" in r: out[str(r["id"])] = bool(r["ok"])
            elif cd is not None and isinstance(r.get("cd"), (int, float)): out[str(r["id"])] = r["cd"] < cd
    return out


def wilson(k, n, z=1.96):
    if not n: return (0.0, 0.0)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def render(runs):
    ids = sorted({i for r in runs.values() for i in r})
    first = next(iter(runs.values()))
    rows = []
    for name, r in runs.items():
        k, n = sum(r.values()), len(r)
        lo, hi = wilson(k, n)
        pair = ""
        if r is not first:
            both = [i for i in r if i in first]
            pair = f' · paired n={len(both)}: only this {sum(r[i] and not first[i] for i in both)}, only first {sum(first[i] and not r[i] for i in both)}'
        cells = "".join(
            f'<i class="{"p" if r[i] else "f"}" title="{html.escape(i)} {"pass" if r[i] else "fail"}"></i>' if i in r else "<i></i>" for i in ids)
        rows.append(f'<section><h2>{html.escape(name)}</h2><p><b>{k}/{n} = {k / n * 100:.1f}%</b> <span>[{lo * 100:.1f}, {hi * 100:.1f}]{pair}</span></p><div class="g">{cells}</div></section>' if n else
                    f'<section><h2>{html.escape(name)}</h2><p><span>no result lines</span></p></section>')
    return f"""<!doctype html><html data-theme="tandem-dark"><meta charset=utf-8><title>Eval runs</title>
<style>{html.unescape(open(CSS).read())}
body{{margin:0;background:var(--wallpaper-fallback);color:var(--fg-1);font:13px/16px Inter,system-ui,sans-serif}}
header{{padding:12px 24px;background:var(--pane-panel);border-bottom:1px solid var(--line-strong)}} header b{{font-size:14px;font-weight:600}} header span{{color:var(--fg-3);margin-left:16px}}
section{{margin:16px 24px;padding:12px 16px;background:var(--pane-main);border:1px solid var(--line);border-radius:10px}}
h2{{margin:0 0 4px;font-size:13px;font-weight:600}} p{{margin:0 0 10px}} p span{{color:var(--fg-3)}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,10px);gap:2px}}
.g i{{width:10px;height:10px;border-radius:2px;box-sizing:border-box}} .g i.p{{background:var(--fg-1)}} .g i.f{{border:1px solid var(--fg-4)}}
</style>
<header><b>Eval runs</b><span>{len(runs)} runs · {len(ids)} items · solid = pass, outline = fail, empty = not run</span></header>
{"".join(rows)}"""


if __name__ == "__main__":
    a = sys.argv[1:]
    cd = float(a.pop(a.index("--cd") + 1)) if "--cd" in a else None
    if cd is not None: a.remove("--cd")
    runs = {os.path.basename(p): load(p, cd) for p in a}
    if not runs: sys.exit(__doc__)
    sys.stdout.write(render(runs))
