"""R2: held-out replay of a per-subagent ITE cap. Failure label = a later subagent in the SAME session got the same prompt (parent re-spawn).
Train (older half of sessions) -> p90 cap; test (newer half): over-cap runs labeled failed => saves (cost-cap); unlabeled => cap kills a good run, rerun costs +cap.
usage: python3 -I tools/budget_replay.py [projects_dir]    selftest: --selftest
"""
import json, sys, glob, os
sys.path.insert(0, os.path.dirname(__file__))
from receipts import turns

def first(path):
    """(timestamp, normalized prompt prefix) of a subagent transcript."""
    for line in open(path, errors="replace"):
        try: o = json.loads(line)
        except ValueError: continue
        m = o.get("message")
        if o.get("type") == "user" and isinstance(m, dict):
            c = m.get("content")
            if isinstance(c, list): c = " ".join(b.get("text", "") for b in c if isinstance(b, dict))
            return o.get("timestamp") or "", " ".join(str(c).split())[:300]
    return "", ""

def sessions(root):
    out = []
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True):  # workflow subagents nest under subagents/workflows/wf_*/
        ts, pr = first(p)
        out.append((os.path.join(root, *os.path.relpath(p, root).split(os.sep)[:2]), ts, pr, sum(turns(p))))
    by = {}
    for sid, ts, pr, c in out: by.setdefault(sid, []).append((ts, pr, c))
    return by  # session -> [(ts, prompt, cost)]

def label(runs):
    """[(cost, failed)] ; failed = a later run in the session has the same non-empty prompt."""
    runs = sorted(runs); return [(c, bool(pr) and any(p2 == pr for _, p2, _ in runs[i+1:])) for i, (_, pr, c) in enumerate(runs)]

def pct(xs, q):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(len(xs) * q))] if xs else 0

def replay(by, q=0.9):
    ss = sorted(by, key=lambda s: min(t for t, _, _ in by[s]))
    half = len(ss) // 2
    tr = [c for s in ss[:half] for c, _ in label(by[s])]
    te = [x for s in ss[half:] for x in label(by[s])]
    cap = pct(tr, q); tot = sum(c for c, _ in te)
    over = [(c, f) for c, f in te if c > cap]
    saved = sum(c - cap for c, f in over if f); lost = sum(cap for c, f in over if not f)
    return {"cap": cap, "test_runs": len(te), "test_cost": tot, "over": len(over), "over_failed": sum(f for _, f in over),
            "saved": saved, "extra": lost, "net_pct": 100 * (saved - lost) / (tot or 1)}

def selftest():
    by = {"t1": [("1", "a", 1)], "t2": [("2", "a", 1)], "s2": [("3", "b", 1), ("4", "c", 100), ("5", "c", 100)], "s3": [("6", "d", 1), ("7", "e", 50)]}
    assert label(by["s2"]) == [(1, False), (100, True), (100, False)]
    r = replay(by, 0.5)
    assert r["cap"] == 1 and r["over"] == 3 and r["over_failed"] == 1 and r["saved"] == 99 and r["extra"] == 2, r
    import tempfile; d = tempfile.mkdtemp(); os.makedirs(f"{d}/p/s9/subagents/workflows/wf_1")
    open(f"{d}/p/s9/subagents/workflows/wf_1/agent-w.jsonl", "w").write(json.dumps({"type": "user", "message": {"content": "hi"}, "timestamp": "1"}) + "\n")
    assert list(sessions(d)) == [f"{d}/p/s9"], sessions(d)  # session id from the path before subagents/
    print("ok")

if __name__ == "__main__":
    if "--selftest" in sys.argv: selftest()
    else:
        by = sessions(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/.claude/projects"))
        for q in (0.9, 0.95, 0.99): print(q, {k: round(v, 1) if isinstance(v, float) else v for k, v in replay(by, q).items()})
