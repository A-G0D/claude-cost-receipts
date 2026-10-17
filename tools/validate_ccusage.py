"""Compare ccusage per-session USD vs tools/receipts.py --usd. usage: python3 -I tools/validate_ccusage.py [N=10]"""
import json, os, statistics, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import receipts  # imported at run time, so it sees the latest receipts.py

def usd_report():
    global n
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 10
    cc = json.loads(subprocess.run(["npx", "-y", "ccusage@latest", "session", "--json"], cwd="/tmp",
                                   capture_output=True, text=True, check=True).stdout)["session"]
    cc = {r["period"]: r["totalCost"] for r in cc if r.get("agent") == "claude"}
    rc = {r["session"]: (sum(r["turns"]), r["unpriced"]) for r in receipts.receipts(os.path.expanduser("~/.claude/projects"), usd=True)}
    rows, diffs = [], []
    for sid, c in sorted(cc.items(), key=lambda kv: -kv[1])[:n]:
        if sid not in rc: rows.append(f"{sid[:8]}  ${c:9.2f}  (not in receipts)"); continue
        r, u = rc[sid]; d = (r - c) / c * 100; diffs.append(abs(d))
        rows.append(f"{sid[:8]}  ${c:9.2f}  ${r:9.2f}  {d:+7.1f}%  {'UNPRICED=%d' % u if u else ''}")
    print("session   ccusage      receipts    diff   flag"); print("\n".join(rows))
    if diffs: print(f"median |diff| {statistics.median(diffs):.1f}%  max |diff| {max(diffs):.1f}%  (n={len(diffs)})")

# --- token-level reconciliation: python3 -I tools/validate_ccusage.py tokens [ccusage-claude-session-breakdown.json]
F = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
def tokens_by_model(root, mode):
    """{model: [in,out,cw,cr]}. mode: 'raw' every line | 'file' id-dedupe per file keep max-ITE (receipts.turns) |
    'global' charged-once globally (receipts.charged) | 'first' ccusage-style first (message.id,requestId) globally."""
    import glob
    paths = sorted(set(glob.glob(root + "/*/*.jsonl")) | set(glob.glob(root + "/*/*/subagents/**/agent-*.jsonl", recursive=True))
                   | (set(glob.glob(root + "/**/*.jsonl", recursive=True)) if mode == "first" else set()))
    out, seen, best = {}, set(), {}
    if mode == "global":
        for p in paths:
            for k, (_, t) in receipts.turns_by_id(p).items():
                if k not in best or t < best[k][0]: best[k] = (t, p)
    for p in paths:
        d = {}
        for line in open(p, errors="replace"):
            try: o = json.loads(line)
            except ValueError: continue
            if not isinstance(o, dict): continue
            m = o.get("message")
            if not (o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict)): continue
            u, k = m["usage"], m.get("id") or o.get("uuid")
            v = [u.get(f) or 0 for f in F]
            if mode == "raw": out.setdefault(m.get("model"), [0] * 4)[:] = [a + b for a, b in zip(out.get(m.get("model"), [0] * 4), v)]; continue
            if mode == "first":
                key = (m.get("id"), o.get("requestId"))
                if m.get("id") and o.get("requestId"):
                    if key in seen: continue
                    seen.add(key)
                d[len(d)] = (m.get("model"), v); continue
            if k not in d or receipts.ite(u) > receipts.ite(dict(zip(F, d[k][1]))): d[k] = (m.get("model"), v)
        for k, (mod, v) in d.items():
            if mode == "global" and best.get(k, (0, None))[1] != p: continue
            out.setdefault(mod, [0] * 4)[:] = [a + b for a, b in zip(out.get(mod, [0] * 4), v)]
    return out

if len(sys.argv) > 1 and sys.argv[1] == "tokens":
    root = os.path.expanduser("~/.claude/projects")
    cc = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "/tmp/cc_claude.json"))
    ccm = {}
    for s in cc["sessions"]:
        for b in s["modelBreakdowns"]:
            a = ccm.setdefault(b["modelName"], [0, 0, 0, 0, 0.0])
            for i, f in enumerate(("inputTokens", "outputTokens", "cacheCreationTokens", "cacheReadTokens", "cost")): a[i] += b[f]
    t = cc["totals"]; print("ccusage total", [t["inputTokens"], t["outputTokens"], t["cacheCreationTokens"], t["cacheReadTokens"]], "usd", round(t["totalCost"], 2))
    for mode in ("raw", "file", "global", "first"):
        r = tokens_by_model(root, mode); tot = [sum(v[i] for v in r.values()) for i in range(4)]
        print(f"\n[{mode}] total {tot}  ratio recv/cc " + " ".join(f"{a / b:.3f}" for a, b in zip(tot, [t["inputTokens"], t["outputTokens"], t["cacheCreationTokens"], t["cacheReadTokens"]])))
        for mod in sorted(set(r) | set(ccm), key=str):
            print(f"  {str(mod):28s} rc {r.get(mod)}  cc {ccm.get(mod)}")


if not (len(sys.argv) > 1 and sys.argv[1] == 'tokens'): usd_report()
