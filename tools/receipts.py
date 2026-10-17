"""Cost receipts: per-session/subagent cost tree from Claude Code transcripts. Read-only, no enforcement.
Units are input-token equivalents (ITE): input 1, cache write 1.25, cache read 0.1, output 5 (Anthropic ratios; not $).
--usd: USD per turn from PRICES (list prices, see comment there); unpriced models counted separately.
usage: python3 -I tools/receipts.py [projects_dir] [--top N] [--usd] [--agents]    selftest: python3 -I tools/receipts.py --selftest
"""
import json, sys, glob, os

W = (("input_tokens", 1.0), ("cache_creation_input_tokens", 1.25), ("cache_read_input_tokens", 0.1), ("output_tokens", 5.0))

# USD per MTok: (input, 5m cache write, cache read, output). Source: https://platform.claude.com/docs/en/about-claude/pricing
# (research/16-pricing.md, VERIFIED rows). Footnotes on cache-read for 5.5 not captured, UNVERIFIED.
# shortcut: 1h cache writes priced at the 5m rate, upgrade if transcripts split ephemeral_1h usage.
PRICES = {"opus-5-5": (4, 5, 0.20, 20), "sonnet-5-5": (2, 2.5, 0.10, 10), "sonnet-5": (2, 2.5, 0.20, 10),
          "haiku-5-5": (0.10, 0.125, 0.01, 0.50), "haiku-5-5-long": (0.50, 0.625, 0.05, 2.50), "haiku-4-5": (1, 1.25, 0.10, 5)}
# first substring match wins; order matters ('sonnet-5-5' before 'sonnet-5' before alias 'sonnet'; alias mappings INFERRED)
MATCH = (("opus", "opus-5-5"), ("sonnet-5-5", "sonnet-5-5"), ("sonnet-5", "sonnet-5"), ("sonnet", "sonnet-5-5"),
         ("haiku-4-5", "haiku-4-5"), ("haiku", "haiku-5-5"))

def ite(u):
    return sum((u.get(k) or 0) * w for k, w in W)

def usd_of(model, u):
    """USD for one usage dict, or None if the model is unpriced (deepseek, <synthetic>, ...)."""
    key = next((v for s, v in MATCH if s in model), None)
    if key is None: return None
    if key == "haiku-5-5" and sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")) > 100_000:
        key = "haiku-5-5-long"
    i, cw, cr, o = PRICES[key]
    return ((u.get("input_tokens") or 0) * i + (u.get("cache_creation_input_tokens") or 0) * cw
            + (u.get("cache_read_input_tokens") or 0) * cr + (u.get("output_tokens") or 0) * o) / 1e6

def turns(path):
    """message id -> ITE; streamed duplicates share an id, keep the max (final usage)."""
    d = {}
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        m = o.get("message")
        if o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict):
            k = m.get("id") or o.get("uuid")
            d[k] = max(d.get(k, 0), ite(m["usage"]))
    return list(d.values())

def turns_usd(path):
    """(USD per turn, unpriced turn count). Same id dedupe as turns(); unpriced turns are excluded from the list and counted."""
    d, unpriced = {}, set()
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        m = o.get("message")
        if o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict):
            k = m.get("id") or o.get("uuid")
            c = usd_of(str(m.get("model") or ""), m["usage"])
            if c is None: unpriced.add(k)
            else: d[k] = max(d.get(k, 0), c)
    return list(d.values()), len(unpriced)

def load(path, usd):
    """(per-turn list, unpriced count): ITE list with 0 unpriced, or USD via turns_usd."""
    return turns_usd(path) if usd else (turns(path), 0)

def num(x, usd, w=8):
    return f"${x:{w}.2f}" if usd else f"{x/1e6:{w}.2f}M"

def tail_share(ts, frac=0.1):
    """share of cost in the top `frac` of turns (>=1 turn)."""
    if not ts: return 0.0
    s = sorted(ts, reverse=True); n = max(1, int(len(s) * frac))
    return sum(s[:n]) / (sum(s) or 1)

def receipts(root, usd=False):
    out = []
    for p in glob.glob(os.path.join(root, "*", "*.jsonl")):
        sid = p[:-6]
        main, mu = load(p, usd)
        subs = {os.path.basename(a)[6:-6]: load(a, usd) for a in glob.glob(sid + "/subagents/agent-*.jsonl")}
        out.append({"session": os.path.basename(sid), "project": os.path.basename(os.path.dirname(p)),
                    "main": sum(main), "subs": {k: sum(v[0]) for k, v in subs.items()},
                    "turns": main + [x for v in subs.values() for x in v[0]], "unpriced": mu + sum(v[1] for v in subs.values())})
    return out

def agents(root, top, usd=False):
    """Flat ranking of the costliest subagent runs: (ITE or USD, session, agent id, type/description from .meta.json)."""
    rows = []
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "agent-*.jsonl")):
        try: m = json.load(open(p[:-6] + ".meta.json"))
        except (OSError, ValueError): m = {}
        rows.append((sum(load(p, usd)[0]), os.path.basename(os.path.dirname(os.path.dirname(p)))[:8], os.path.basename(p)[6:-6][:8],
                     str(m.get("agentType", "?")), str(m.get("description", ""))[:60]))
    return sorted(rows, reverse=True)[:top]

def main(argv):
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 10
    usd = "--usd" in argv
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i-1] != "--top")]
    root = os.path.expanduser(args[0] if args else "~/.claude/projects")
    if "--agents" in argv:
        for c, sid, aid, ty, d in agents(root, top, usd):
            print(f"{num(c, usd)} {sid} agent-{aid} {ty} {d}")
        return
    rs = receipts(root, usd)
    for r in rs: r["total"] = r["main"] + sum(r["subs"].values())
    rs.sort(key=lambda r: -r["total"])
    if "--json" in argv:
        return print(json.dumps([{k: v for k, v in r.items() if k not in ("turns", "unpriced")} for r in rs[:top]]))
    allt = [t for r in rs for t in r["turns"]]
    tot = sum(r["total"] for r in rs) or 1
    sub = sum(sum(r["subs"].values()) for r in rs)
    tot_s = f"total=${tot:.2f} unpriced_turns={sum(r['unpriced'] for r in rs)}" if usd else f"total={tot/1e6:.1f}M ITE"
    print(f"sessions={len(rs)} turns={len(allt)} {tot_s}  subagent share={sub/tot:.1%}  top-10%-turns share={tail_share(allt):.1%}")
    for r in rs[:top]:
        print(f"{num(r['total'], usd)} {r['session'][:8]} {r['project'][-40:]}  main={num(r['main'], usd, 0)} subs={len(r['subs'])}x={num(sum(r['subs'].values()), usd, 0)}  tail10%={tail_share(r['turns']):.0%}")
        for k, v in sorted(r["subs"].items(), key=lambda x: -x[1])[:3]:
            print(f"           └ agent-{k[:8]} {num(v, usd, 0)}")

def selftest():
    import tempfile
    d = tempfile.mkdtemp(); os.makedirs(f"{d}/p/s1/subagents")
    a = lambda i, **u: json.dumps({"type": "assistant", "message": {"id": i, "usage": u}})
    open(f"{d}/p/s1.jsonl", "w").write(a("m1", input_tokens=10, output_tokens=1) + "\n" + a("m1", input_tokens=10, output_tokens=2) + "\nnot json\n")
    open(f"{d}/p/s1/subagents/agent-x.jsonl", "w").write(a("m2", cache_read_input_tokens=1000, cache_creation_input_tokens=8) + "\n")
    (r,) = receipts(d)
    assert r["main"] == 20 and r["subs"] == {"x": 110}, r  # dup id deduped to max usage: 10+2*5; 1000*.1+8*1.25
    open(f"{d}/p/s1/subagents/agent-x.meta.json", "w").write('{"agentType":"t","description":"desc"}')
    assert agents(d, 5) == [(110.0, "s1", "x", "t", "desc")], agents(d, 5)
    assert tail_share([1, 1, 8]) == 0.8
    # USD: opus 5.5 = (1000*4 + 2000*5 + 10000*0.20 + 500*20)/1e6 = 0.026; deepseek turn unpriced
    m = lambda i, model, **u: json.dumps({"type": "assistant", "message": {"id": i, "model": model, "usage": u}})
    open(f"{d}/p/s2.jsonl", "w").write(m("o1", "claude-opus-5-5", input_tokens=1000, cache_creation_input_tokens=2000, cache_read_input_tokens=10000, output_tokens=500) + "\n"
                                       + m("d1", "deepseek-flash", input_tokens=5) + "\n")
    usd, unp = turns_usd(f"{d}/p/s2.jsonl")
    assert len(usd) == 1 and abs(usd[0] - 0.026) < 1e-12 and unp == 1, (usd, unp)
    print("ok")

if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
