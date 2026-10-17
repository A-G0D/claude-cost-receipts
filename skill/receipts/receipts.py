"""Cost receipts: per-session/subagent cost tree from Claude Code transcripts. Read-only, no enforcement.
Units are input-token equivalents (ITE): input 1, cache write 1.25, cache read 0.1, output 5 (Anthropic ratios; not $).
--usd: USD per turn from PRICES (list prices, see comment there); unpriced models counted separately.
--since 3h|24h|7d: keep only assistant turns whose transcript timestamp (UTC) is inside the window; lines without timestamp are skipped.
--agents [--by-type]: per-subagent ranking, or per agentType count/total/median/max.
usage: python3 -I tools/receipts.py [projects_dir] [--top N] [--usd] [--since W] [--agents [--by-type]]    selftest: python3 -I tools/receipts.py --selftest
"""
import json, sys, glob, os, re, statistics
from datetime import datetime, timedelta, timezone

W = (("input_tokens", 1.0), ("cache_creation_input_tokens", 1.25), ("cache_read_input_tokens", 0.1), ("output_tokens", 5.0))

# USD per MTok: (input, 5m cache write, cache read, output). Source: https://platform.claude.com/docs/en/about-claude/pricing
# (research/16-pricing.md, VERIFIED rows). Footnotes on cache-read for 5.5 not captured, UNVERIFIED.
PRICES = {"opus-5": (5, 6.25, 0.50, 25), "opus-5-5": (4, 5, 0.20, 20), "sonnet-5-5": (2, 2.5, 0.10, 10), "sonnet-5": (2, 2.5, 0.20, 10),
          "haiku-5-5": (0.10, 0.125, 0.01, 0.50), "haiku-5-5-long": (0.50, 0.625, 0.05, 2.50), "haiku-4-5": (1, 1.25, 0.10, 5)}
# first substring match wins; order matters ('sonnet-5-5' before 'sonnet-5' before alias 'sonnet'; alias mappings INFERRED)
MATCH = (("opus-5-5", "opus-5-5"), ("opus-5", "opus-5"), ("opus", "opus-5-5"), ("sonnet-5-5", "sonnet-5-5"), ("sonnet-5", "sonnet-5"), ("sonnet", "sonnet-5-5"),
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
    # 1h cache writes cost 1.6x the 5m write for every priced model (LiteLLM: sonnet 4/2.5, opus 8/5, haiku .2/.125)
    h = min((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0)
    return ((u.get("input_tokens") or 0) * i + (u.get("cache_creation_input_tokens") or 0) * cw + h * cw * .6
            + (u.get("cache_read_input_tokens") or 0) * cr + (u.get("output_tokens") or 0) * o) / 1e6

def parse_since(spec):
    """'3h' / '24h' / '7d' -> cutoff datetime (now minus span, UTC)."""
    m = re.fullmatch(r"(\d+)([hd])", spec)
    if not m: sys.exit(f"--since expects like 3h, 24h or 7d, got {spec!r}")
    return datetime.now(timezone.utc) - timedelta(**{"hours" if m[2] == "h" else "days": int(m[1])})

def in_window(ts, since):
    """True if ISO-8601 timestamp `ts` (naive means UTC) is >= `since`. Missing or unparseable -> False."""
    try: t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError: return False
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)) >= since

def turns(path, since=None):
    """message id -> ITE; streamed duplicates share an id, keep the max (final usage). since: see in_window."""
    d = {}
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict): continue  # valid JSON but not an object, e.g. '[1]'
        m = o.get("message")
        if o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict) \
                and (since is None or in_window(o.get("timestamp"), since)):
            k = m.get("id") or o.get("uuid")
            d[k] = max(d.get(k, 0), ite(m["usage"]))
    return list(d.values())

def turns_usd(path, since=None):
    """(USD per turn, unpriced turn count). Same id dedupe as turns(); unpriced turns are excluded from the list and counted."""
    d, unpriced = {}, set()
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict): continue  # valid JSON but not an object, e.g. '[1]'
        m = o.get("message")
        if o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict) \
                and (since is None or in_window(o.get("timestamp"), since)):
            k = m.get("id") or o.get("uuid")
            c = usd_of(str(m.get("model") or ""), m["usage"])
            if c is None: unpriced.add(k)
            else: d[k] = max(d.get(k, 0), c)
    return list(d.values()), len(unpriced)

def _when(o):
    """Line timestamp as aware datetime; missing or unparseable sorts last (datetime.max)."""
    try: t = datetime.fromisoformat(str(o.get("timestamp")).replace("Z", "+00:00"))
    except ValueError: return datetime.max.replace(tzinfo=timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

def turns_by_id(path, usd=False, since=None):
    """message id -> (ITE or USD, earliest line timestamp) for one file; value None if unpriced (usd only).
    Same id dedupe as turns() (max value). Used by charged() so replayed ids are charged once globally."""
    d = {}
    for line in open(path, errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict): continue  # valid JSON but not an object, e.g. '[1]'
        m = o.get("message")
        if o.get("type") == "assistant" and isinstance(m, dict) and isinstance(m.get("usage"), dict) \
                and (since is None or in_window(o.get("timestamp"), since)):
            k = m.get("id") or o.get("uuid")
            v = usd_of(str(m.get("model") or ""), m["usage"]) if usd else ite(m["usage"])
            t = _when(o)
            if k not in d: d[k] = (v, t)
            else:
                ov, ot = d[k]
                nv = ov if v is None else v if ov is None else max(ov, v)
                d[k] = (nv, min(ot, t))
    return d

def charged(root, usd=False, since=None):
    """{transcript path: (per-turn values, unpriced count)} over main and subagent transcripts under root.
    Each message id is charged once globally: to the file whose earliest line for it is earliest (ties: sorted path)."""
    paths = sorted(set(glob.glob(os.path.join(root, "*", "*.jsonl")))
                   | set(glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True)))
    per = {p: turns_by_id(p, usd, since) for p in paths}
    best = {}
    for p in paths:
        for k, (_, t) in per[p].items():
            if k not in best or t < best[k][0]: best[k] = (t, p)
    out = {}
    for p in paths:
        vals = [v for k, (v, _) in per[p].items() if best[k][1] == p]
        out[p] = ([v for v in vals if v is not None], sum(v is None for v in vals))
    return out

def num(x, usd, w=8):
    return f"${x:{w}.2f}" if usd else f"{x/1e6:{w}.2f}M"

def tail_share(ts, frac=0.1):
    """share of cost in the top `frac` of turns (>=1 turn)."""
    if not ts: return 0.0
    s = sorted(ts, reverse=True); n = max(1, int(len(s) * frac))
    return sum(s[:n]) / (sum(s) or 1)

def receipts(root, usd=False, since=None):
    out, ch = [], charged(root, usd, since)
    for p in glob.glob(os.path.join(root, "*", "*.jsonl")):
        sid = p[:-6]
        if p not in ch: continue  # appeared after charged() globbed (live session): undercounts by that file; rerun
        main, mu = ch[p]
        subs = {os.path.basename(a)[6:-6]: ch[a] for a in glob.glob(sid + "/subagents/**/agent-*.jsonl", recursive=True) if a in ch}
        out.append({"session": os.path.basename(sid), "project": os.path.basename(os.path.dirname(p)),
                    "main": sum(main), "subs": {k: sum(v[0]) for k, v in subs.items()},
                    "turns": main + [x for v in subs.values() for x in v[0]], "unpriced": mu + sum(v[1] for v in subs.values())})
    return out

def agent_rows(root, usd=False, since=None):
    """(cost, session, agent id, agentType, description) per subagent. With since, agents with no in-window turns are dropped."""
    rows, ch = [], charged(root, usd, since)
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True):
        try: m = json.load(open(p[:-6] + ".meta.json"))
        except (OSError, ValueError): m = {}
        if p not in ch: continue  # appeared after charged() globbed (live session)
        ts = ch[p][0]
        if since and not ts: continue
        rows.append((sum(ts), os.path.relpath(p, root).split(os.sep)[1][:8], os.path.basename(p)[6:-6][:8],
                     str(m.get("agentType", "?")), str(m.get("description", ""))[:60]))
    return rows

def agents(root, top, usd=False, since=None):
    """Flat ranking of the costliest subagent runs: (ITE or USD, session, agent id, type/description from .meta.json)."""
    return sorted(agent_rows(root, usd, since), reverse=True)[:top]

def by_type(rows):
    """(total, count, median, max, agentType) per type from agent_rows output, sorted by total desc."""
    g = {}
    for r in rows: g.setdefault(r[3], []).append(r[0])
    return sorted(((sum(v), len(v), statistics.median(v), max(v), ty) for ty, v in g.items()), reverse=True)

def main(argv):
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 10
    usd = "--usd" in argv
    since = parse_since(argv[argv.index("--since") + 1]) if "--since" in argv else None
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i-1] not in ("--top", "--since"))]
    root = os.path.expanduser(args[0] if args else "~/.claude/projects")
    if "--agents" in argv:
        if "--by-type" in argv:
            for tot, n, med, mx, ty in by_type(agent_rows(root, usd, since)):
                print(f"{num(tot, usd)} n={n} median={num(med, usd, 0)} max={num(mx, usd, 0)} {ty}")
        else:
            for c, sid, aid, ty, d in agents(root, top, usd, since):
                print(f"{num(c, usd)} {sid} agent-{aid} {ty} {d}")
        return
    rs = receipts(root, usd, since)
    for r in rs: r["total"] = r["main"] + sum(r["subs"].values())
    rs.sort(key=lambda r: -r["total"])
    if "--json" in argv:
        return print(json.dumps([{k: v for k, v in r.items() if k not in ("turns", "unpriced")} for r in rs[:top]]))
    allt = [t for r in rs for t in r["turns"]]
    tot = sum(r["total"] for r in rs)
    sub = sum(sum(r["subs"].values()) for r in rs)
    tot_s = f"total=${tot:.2f} unpriced_turns={sum(r['unpriced'] for r in rs)}" if usd else f"total={tot/1e6:.1f}M ITE"
    print(f"sessions={len(rs)} turns={len(allt)} {tot_s}  subagent share={sub/(tot or 1):.1%}  top-10%-turns share={tail_share(allt):.1%}")
    for r in rs[:top]:
        print(f"{num(r['total'], usd)} {r['session'][:8]} {r['project'][-40:]}  main={num(r['main'], usd, 0)} subs={len(r['subs'])}x={num(sum(r['subs'].values()), usd, 0)}  tail10%={tail_share(r['turns']):.0%}")
        for k, v in sorted(r["subs"].items(), key=lambda x: -x[1])[:3]:
            print(f"           └ agent-{k[:8]} {num(v, usd, 0)}")

def selftest():
    import tempfile
    u = {"cache_creation_input_tokens": 1_000_000, "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000}}
    assert abs(usd_of("claude-sonnet-5-5", u) - 4.0) < 1e-9 and abs(usd_of("claude-opus-5-5", u) - 8.0) < 1e-9  # 1h write = 1.6x 5m (LiteLLM)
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
    # --since / --by-type: s3 subagents have an old turn (10d), new turns (1h) and a turn with no timestamp (skipped)
    now = datetime.now(timezone.utc)
    stamp = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    def at(i, ts, **u):
        o = {"type": "assistant", "message": {"id": i, "usage": u}}
        if ts: o["timestamp"] = ts
        return json.dumps(o)
    old, new, cut = stamp(now - timedelta(days=10)), stamp(now - timedelta(hours=1)), now - timedelta(days=7)
    os.makedirs(f"{d}/q/s3/subagents")
    open(f"{d}/q/s3/subagents/agent-old.jsonl", "w").write(at("a1", old, output_tokens=100) + "\n")                    # 500 ITE, outside 7d
    open(f"{d}/q/s3/subagents/agent-new.jsonl", "w").write(at("b1", new, output_tokens=10) + "\n" + at("b2", None, output_tokens=1000) + "\n" + at("b3", new, output_tokens=20) + "\n")  # 50+100 in window, 5000 no ts
    open(f"{d}/q/s3/subagents/agent-old.meta.json", "w").write('{"agentType":"t"}')
    open(f"{d}/q/s3/subagents/agent-new.meta.json", "w").write('{"agentType":"u"}')
    assert abs(parse_since("7d") - (datetime.now(timezone.utc) - timedelta(days=7))) < timedelta(seconds=5)
    assert turns(f"{d}/q/s3/subagents/agent-new.jsonl", cut) == [50, 100] and turns(f"{d}/q/s3/subagents/agent-new.jsonl") == [50, 5000, 100]
    assert agents(d, 5, False, cut) == [(150.0, "s3", "new", "u", "")], agents(d, 5, False, cut)
    assert by_type(agent_rows(d, False, cut)) == [(150.0, 1, 150.0, 150.0, "u")], by_type(agent_rows(d, False, cut))
    assert by_type(agent_rows(d)) == [(5150.0, 1, 5150.0, 5150.0, "u"), (610.0, 2, 305.0, 500.0, "t")], by_type(agent_rows(d))
    # workflow subagents live one level deeper (subagents/workflows/wf_*/); non-object JSON lines are skipped
    os.makedirs(f"{d}/q/s3/subagents/workflows/wf_1")
    open(f"{d}/q/s3/subagents/workflows/wf_1/agent-w.jsonl", "w").write("[1]\n" + at("w1", new, output_tokens=2) + "\n")
    assert (10.0, "s3", "w", "?", "") in agent_rows(d), agent_rows(d)
    assert [r["subs"].get("w") for r in receipts(d) if r["session"] == "s3"] == []  # s3 has no main .jsonl
    open(f"{d}/q/s3.jsonl", "w").write("123\n")
    assert [r["subs"]["w"] for r in receipts(d) if r["session"] == "s3"] == [10.0]
    # replayed id: m1 in main s4 (later) and in subagent y (earlier) -> charged once, to the earlier file
    z = tempfile.mkdtemp(); os.makedirs(f"{z}/r/s5/subagents"); os.makedirs(f"{z}/r/s4")
    open(f"{z}/r/s4.jsonl", "w").write(at("m1", stamp(now), output_tokens=1) + "\n")
    open(f"{z}/r/s5/subagents/agent-y.jsonl", "w").write(at("m1", stamp(now - timedelta(hours=1)), output_tokens=2) + "\n")
    open(f"{z}/r/s5.jsonl", "w").write("\n")
    open(f"{z}/r/s5/subagents/agent-y.meta.json", "w").write('{"agentType":"t"}')
    got = {r["session"]: (r["main"], r["subs"]) for r in receipts(z)}
    assert got == {"s4": (0, {}), "s5": (0, {"y": 10.0})}, got
    assert agent_rows(z) == [(10.0, "s5", "y", "t", "")], agent_rows(z)
    print("ok")

if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
