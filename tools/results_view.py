#!/usr/bin/env python3
"""results_view.py RUN.log [RUN.log ...] > view.html — paired per-item pass/fail grid for eval runs, in the Monoglass language.

Second consumer of unify/tokens/dist/tokens.css (inlined, theme tandem-dark). Input: JSONL lines {id, ok, ...} (cad-agent eval logs;
other lines ignored). A *.json file of {id: cd} (pose-invariant CD) is also accepted. Pass = the `ok` field, or with --cd T pass = `cd` < T (cad-agent scores CD<0.05; its `ok` is only the self-check gate); the rule used is printed per run. --diff lists discordant ids vs the first run. Rows = runs, columns = union of ids, so the same item lines up across runs. Pass = solid, fail = outline,
not run = empty. Per run: n, pass rate + 95% Wilson interval, and pairs vs the first run (only-this / only-first). Monochrome, no accent.
shortcut: ids sorted as strings, no pagination; fine for a few hundred items per run."""
import html, json, math, os, sys

CSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tokens", "dist", "tokens.css")


def num(v):
    return type(v) in (int, float) and v == v  # not bool, not NaN


def load(path, cd=None):
    """-> (pass map, note). Missing/NaN cd counts as FAIL (cad-agent scores all items); duplicate ids keep the first and are counted."""
    out, dup = {}, 0
    def put(i, v):
        nonlocal dup
        dup += i in out
        out.setdefault(i, v)
    T = 0.05 if cd is None else cd
    if path.endswith(".json"):  # {id: cd} map (cad-agent results/*poseinv*.json)
        d = json.load(open(path))
        for k, v in (d.items() if isinstance(d, dict) else ()): put(str(k), num(v) and v < T)
        return out, f"pass = cd < {T}" + (f"; {dup} dup" if dup else "")
    for ln in open(path, errors="replace"):
        if not ln.startswith("{"): continue
        try: r = json.loads(ln)
        except ValueError: continue
        if not isinstance(r, dict) or "id" not in r: continue
        if cd is not None: put(str(r["id"]), num(r.get("cd")) and r["cd"] < cd)
        elif r.get("ok") in (True, False): put(str(r["id"]), r["ok"])
    return out, (f"pass = cd < {cd}" if cd is not None else "pass = ok (self-check gate, not correctness)") + (f"; {dup} dup ids kept first" if dup else "")


def binom_p(b, c):
    """exact two-sided sign-test p for b vs c discordant pairs"""
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def wilson(k, n, z=1.96):
    if not n: return (0.0, 0.0)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def diff(runs):
    """ids where a later run disagrees with the first -> [(run, id, first_pass, run_pass)]"""
    first = next(iter(runs.values()))
    return [(n, i, first[i], v) for n, r in list(runs.items())[1:] for i, v in sorted(r.items()) if i in first and first[i] != v]


def render(runs, notes=None):
    notes, ids = notes or {}, sorted({i for r in runs.values() for i in r})
    first = next(iter(runs.values()))
    rows = []
    for name, r in runs.items():
        k, n = sum(r.values()), len(r)
        lo, hi = wilson(k, n)
        pair, rule = "", f' · {html.escape(notes[name])}' if name in notes else ""
        if r is not first:
            both = [i for i in r if i in first]
            b, c = sum(r[i] and not first[i] for i in both), sum(first[i] and not r[i] for i in both)
            pair = f' · paired n={len(both)}: only this {b}, only first {c}, sign-test p={binom_p(b, c):.3g}'
        cells = "".join(
            f'<i class="{"p" if r[i] else "f"}" title="{html.escape(i)} {"pass" if r[i] else "fail"}"></i>' if i in r else "<i></i>" for i in ids)
        rows.append(f'<section><h2>{html.escape(name)}</h2><p><b>{k}/{n} = {k / n * 100:.1f}%</b> <span>[{lo * 100:.1f}, {hi * 100:.1f}]{rule}{pair}</span></p><div class="g" role="img" aria-label="{html.escape(name)}: {k} of {n} pass">{cells}</div></section>' if n else
                    f'<section><h2>{html.escape(name)}</h2><p><span>no result lines{rule}</span></p></section>')
    return f"""<!doctype html><html data-theme="tandem-dark"><meta charset=utf-8><title>Eval runs</title>
<style>{html.unescape(open(CSS).read())}
body{{margin:0;background:var(--wallpaper-fallback);color:var(--fg-1);font:13px/16px Inter,system-ui,sans-serif}}
header{{padding:12px 24px;background:var(--pane-panel);border-bottom:1px solid var(--line-strong)}} header b{{font-size:14px;font-weight:600}} header span{{color:var(--fg-3);margin-left:16px}}
section{{margin:16px 24px;padding:12px 16px;background:var(--pane-main);border:1px solid var(--line);border-radius:10px}}
h2{{margin:0 0 4px;font-size:13px;font-weight:600}} p{{margin:0 0 10px}} p span{{color:var(--fg-3)}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,10px);gap:2px}}
.g i{{width:10px;height:10px;border-radius:2px;box-sizing:border-box;border:1px solid transparent}} .g i.p{{background:var(--fg-1);border-color:var(--fg-1)}} .g i.f{{border-color:var(--fg-4)}}
@media (forced-colors:active){{.g i.p{{background:CanvasText}} .g i.f{{border-color:GrayText}} .g i:empty:not(.p):not(.f){{border-color:transparent}}}}
</style>
<header><b>Eval runs</b><span>{len(runs)} runs · {len(ids)} items · solid = pass, outline = fail, empty = not run</span></header>
{"".join(rows)}"""


if __name__ == "__main__":
    a = sys.argv[1:]
    show = "--diff" in a
    if show: a.remove("--diff")
    cd = None
    if "--cd" in a:
        j = a.index("--cd")
        try: cd = float(a[j + 1]); assert cd == cd
        except (IndexError, ValueError, AssertionError): sys.exit("--cd needs a number")
        del a[j:j + 2]
    L = {os.path.basename(p): load(p, cd) for p in a}
    if not L: sys.exit(__doc__)
    runs, notes = {k: v[0] for k, v in L.items()}, {k: v[1] for k, v in L.items()}
    if show:
        for n, i, x, y in diff(runs): print(f"{n}\t{i}\tfirst={'pass' if x else 'fail'}\tthis={'pass' if y else 'fail'}")
    else: sys.stdout.write(render(runs, notes))
