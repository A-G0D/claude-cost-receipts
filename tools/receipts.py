"""Cost receipts: per-session/subagent cost tree from Claude Code transcripts. Read-only, no enforcement.
Units are input-token equivalents (ITE): input 1, cache write 1.25, cache read 0.1, output 5 (Anthropic ratios; not $).
usage: python3 -I tools/receipts.py [projects_dir] [--top N]    selftest: python3 -I tools/receipts.py --selftest
"""
import json, sys, glob, os

W = (("input_tokens", 1.0), ("cache_creation_input_tokens", 1.25), ("cache_read_input_tokens", 0.1), ("output_tokens", 5.0))

def ite(u):
    return sum((u.get(k) or 0) * w for k, w in W)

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

def tail_share(ts, frac=0.1):
    """share of cost in the top `frac` of turns (>=1 turn)."""
    if not ts: return 0.0
    s = sorted(ts, reverse=True); n = max(1, int(len(s) * frac))
    return sum(s[:n]) / (sum(s) or 1)

def receipts(root):
    out = []
    for p in glob.glob(os.path.join(root, "*", "*.jsonl")):
        sid = p[:-6]
        main = turns(p)
        subs = {os.path.basename(a)[6:-6]: turns(a) for a in glob.glob(sid + "/subagents/agent-*.jsonl")}
        out.append({"session": os.path.basename(sid), "project": os.path.basename(os.path.dirname(p)),
                    "main": sum(main), "subs": {k: sum(v) for k, v in subs.items()},
                    "turns": main + [x for v in subs.values() for x in v]})
    return out

def main(argv):
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 10
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i-1] != "--top")]
    rs = receipts(os.path.expanduser(args[0] if args else "~/.claude/projects"))
    for r in rs: r["total"] = r["main"] + sum(r["subs"].values())
    rs.sort(key=lambda r: -r["total"])
    if "--json" in argv:
        return print(json.dumps([{k: v for k, v in r.items() if k != "turns"} for r in rs[:top]]))
    allt = [t for r in rs for t in r["turns"]]
    tot = sum(r["total"] for r in rs) or 1
    sub = sum(sum(r["subs"].values()) for r in rs)
    print(f"sessions={len(rs)} turns={len(allt)} total={tot/1e6:.1f}M ITE  subagent share={sub/tot:.1%}  top-10%-turns share={tail_share(allt):.1%}")
    for r in rs[:top]:
        print(f"{r['total']/1e6:8.2f}M {r['session'][:8]} {r['project'][-40:]}  main={r['main']/1e6:.2f}M subs={len(r['subs'])}x={sum(r['subs'].values())/1e6:.2f}M  tail10%={tail_share(r['turns']):.0%}")
        for k, v in sorted(r["subs"].items(), key=lambda x: -x[1])[:3]:
            print(f"           └ agent-{k[:8]} {v/1e6:.2f}M")

def selftest():
    import tempfile
    d = tempfile.mkdtemp(); os.makedirs(f"{d}/p/s1/subagents")
    a = lambda i, **u: json.dumps({"type": "assistant", "message": {"id": i, "usage": u}})
    open(f"{d}/p/s1.jsonl", "w").write(a("m1", input_tokens=10, output_tokens=1) + "\n" + a("m1", input_tokens=10, output_tokens=2) + "\nnot json\n")
    open(f"{d}/p/s1/subagents/agent-x.jsonl", "w").write(a("m2", cache_read_input_tokens=1000, cache_creation_input_tokens=8) + "\n")
    (r,) = receipts(d)
    assert r["main"] == 20 and r["subs"] == {"x": 110}, r  # dup id deduped to max usage: 10+2*5; 1000*.1+8*1.25
    assert tail_share([1, 1, 8]) == 0.8
    print("ok")

if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
