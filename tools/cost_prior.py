"""E2: predict a subagent's 'top-10% costly' label from spawn metadata (agentType, model, description, first prompt).
Session-grouped 5-fold (no session in both train and test; chrono split leaked, research/32); threshold = train p90 of ITE. Read-only.
Scorers: global rate, agentType median, bucket (first-3 desc words + prompt-len decile, backoff), kNN (Jaccard, k=5).
Metrics on test: precision@20 and recall@20 of costly class (ties in score -> expected value, no luck from order).
usage: python3 -I tools/cost_prior.py [projects_dir]    selftest: --selftest
"""
import json, sys, glob, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from receipts import turns

def load(root):
    rows = []
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True):
        try: m = json.load(open(p[:-6] + ".meta.json"))
        except (OSError, ValueError): m = {}
        ts, pr = "", None
        for line in open(p, errors="replace"):
            try: o = json.loads(line)
            except ValueError: continue
            msg = o.get("message")
            if o.get("type") == "user" and isinstance(msg, dict):
                c = msg.get("content")
                if isinstance(c, list): c = " ".join(b.get("text", "") for b in c if isinstance(b, dict))
                ts, pr = o.get("timestamp") or "", str(c); break
        if pr is None: continue
        rows.append(dict(sess=os.path.relpath(p, root).split(os.sep)[1], ts=ts, type=str(m.get("agentType", "?")), model=str(m.get("model", "?")),
                         desc=str(m.get("description", "")), prompt=pr, cost=sum(turns(p))))
    return sorted(rows, key=lambda r: r["ts"])

def pct(xs, q):
    s = sorted(xs); return s[min(len(s) - 1, int(q * len(s)))]
def words(s): return re.findall(r"[a-z0-9]+", s.lower())
def k3(r): return " ".join(words(r["desc"])[:3])
def toks(r): return set(words(r["desc"] + " " + r["prompt"])[:80])

def mean(xs): return sum(xs) / len(xs) if xs else 0.0

def fit(train, thr):
    y = lambda r: r["cost"] >= thr
    base = mean([y(r) for r in train])
    lens = sorted(len(r["prompt"]) for r in train)
    dec = lambda r: sum(len(r["prompt"]) > lens[int(i * len(lens) / 10)] for i in range(1, 10))
    grp = lambda f: {k: [y(r) for r in train if f(r) == k] for k in {f(r) for r in train}}
    ty, k3g, bk = grp(lambda r: r["type"]), grp(k3), grp(lambda r: (k3(r), dec(r)))
    med = {k: pct([r["cost"] for r in train if r["type"] == k], .5) for k in ty}
    sm = lambda g, k, prior: (sum(g[k]) + 2 * prior) / (len(g[k]) + 2) if k in g else prior  # shrink to prior
    tt = [(toks(r), y(r)) for r in train]
    def knn(r, k=5):
        t = toks(r); sc = sorted(((len(t & a) / (len(t | a) or 1), l) for a, l in tt), key=lambda x: -x[0])[:k]
        return mean([l for _, l in sc])
    def bucket(r):
        p = sm(ty, r["type"], base); p = sm(k3g, k3(r), p); return sm(bk, (k3(r), dec(r)), p)
    return {"global": lambda r: base, "agentType-median": lambda r: med.get(r["type"], pct([x["cost"] for x in train], .5)),
            "bucket": bucket, "knn5": knn}

def pk(test, score, thr, k=20):
    """expected precision/recall@k, spreading ties uniformly."""
    s = [(score(r), r["cost"] >= thr) for r in test]; pos = sum(l for _, l in s)
    hits, left = 0.0, k
    for v in sorted({v for v, _ in s}, reverse=True):
        g = [l for x, l in s if x == v]; take = min(left, len(g))
        hits += take * sum(g) / len(g); left -= take
        if left <= 0: break
    kk = min(k, len(s)); return hits / kk, hits / (pos or 1), pos

def run(rows, k=20, folds=5, min_pos_sessions=10):
    """session-grouped CV; mean P@k/R@k over folds that have test positives. P@k withheld if too few positive sessions."""
    ss = sorted({r["sess"] for r in rows}); fo = {s: i % folds for i, s in enumerate(ss)}
    acc, npos, n_te = {}, 0, 0
    for f in range(folds):
        tr = [r for r in rows if fo[r["sess"]] != f]; te = [r for r in rows if fo[r["sess"]] == f]
        if not tr or not te: continue
        thr = pct([r["cost"] for r in tr], .9); n_te += len(te)
        for name, m in fit(tr, thr).items():
            p, rc, pos = pk(te, m, thr, k); a = acc.setdefault(name, [0.0, 0.0, 0])  # pooled: hits, slots, positives
            a[0] += p * min(k, len(te)); a[1] += min(k, len(te)); a[2] += pos
            if name == "global": npos += pos
    cnt = {}
    for r in rows:
        if r["cost"] >= pct([x["cost"] for x in rows], .9): cnt[r["sess"]] = cnt.get(r["sess"], 0) + 1
    psess = len(cnt); top2 = sum(sorted(cnt.values())[-2:]) / (sum(cnt.values()) or 1)
    out = {"n": len(rows), "sessions": len(ss), "n_test": n_te, "pos": npos, "pos_sessions": psess, "top2": top2}
    for name, a in acc.items(): out[name] = (a[0] / (a[1] or 1), a[0] / (a[2] or 1))
    out["ok"] = psess >= min_pos_sessions and top2 < 0.5  # positives concentrated in 2 sessions = not estimable
    return out

def main(argv):
    rows = load(os.path.expanduser(argv[0] if argv else "~/.claude/projects")); o = run(rows)
    print(f"runs={o['n']} sessions={o['sessions']} test-positives={o['pos']} (top-decile runs span {o['pos_sessions']} sessions, top-2 hold {o['top2']:.0%})")
    if not o["ok"]: print("P@20 WITHHELD: positives too few/concentrated in sessions to estimate (research/32)"); return
    for k in ("global", "agentType-median", "bucket", "knn5"):
        p, r = o[k]; print(f"{k:18s} P@20={p:.2f} R@20={r:.2f}")

def selftest():
    import random; random.seed(1)
    rows = [dict(sess=f"s{i % 23}", ts=f"{i:04d}", type="t", model="m", desc=("big job x" if i % 5 == 0 else "tiny job y") + str(i % 3),
                 prompt="p" * (500 if i % 5 == 0 else 20), cost=1000.0 if i % 5 == 0 else 10.0 + i % 7) for i in range(200)]
    o = run(rows, k=5); assert o["ok"] and o["bucket"][0] == 1.0 and o["knn5"][0] == 1.0, o
    assert abs(o["global"][0] - 0.2) < 0.1 and o["agentType-median"][0] <= 0.25, o
    assert not run(rows[:50], k=10, min_pos_sessions=99)["ok"]
    import tempfile; d = tempfile.mkdtemp(); os.makedirs(f"{d}/p/s1/subagents/workflows/wf_1")
    open(f"{d}/p/s1/subagents/workflows/wf_1/agent-w.jsonl", "w").write(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
    assert len(load(d)) == 1, load(d)  # nested workflow transcript is found
    print("selftest ok")

if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
