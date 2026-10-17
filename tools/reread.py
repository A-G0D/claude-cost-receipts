"""E1: exact-duplicate tool_result share + carry cost in subagent transcripts. Read-only.
usage: python3 -I tools/reread.py [projects_dir]    selftest: python3 -I tools/reread.py --selftest
dup carry ITE = dup_tokens(chars/4) x remaining assistant turns x 0.1 (cache-read weight); shown as fraction of transcript ITE.
"""
import json, sys, glob, os, hashlib, statistics as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from receipts import ite

def text(c):
    if isinstance(c, str): return c
    if isinstance(c, list): return "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""

def analyze(path):
    """-> (total_ite, tr_tokens, dup_tokens, dup_carry_ite, reread_tokens, reread_carry_ite)"""
    seen, turn_ite, order, dups = set(), {}, [], []  # dups: (tokens, turns_so_far)
    tr = 0
    seen_ids, cr = set(), {}
    pend, edits, lastread, rr = {}, {}, {}, []  # rr: redundant same-path unedited Read results (tokens, turns_so_far)
    for line in open(path, errors="replace"):
        try: o = json.loads(line)
        except ValueError: continue
        m = o.get("message")
        if not isinstance(m, dict): continue
        if o.get("type") == "assistant" and isinstance(m.get("usage"), dict):
            k = m.get("id") or o.get("uuid")
            if k not in turn_ite: order.append(k)
            turn_ite[k] = max(turn_ite.get(k, 0), ite(m["usage"]))
            cr[k] = max(cr.get(k, 0), m["usage"].get("cache_read_input_tokens") or 0)
            for b in m.get("content") if isinstance(m.get("content"), list) else []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("input"), dict)): continue
                i = b["input"]; pth = i.get("file_path") or i.get("notebook_path")
                if b.get("name") in ("Edit", "Write", "MultiEdit", "NotebookEdit"): edits[pth] = edits.get(pth, 0) + 1
                elif b.get("name") == "Read" and pth: pend[b.get("id")] = (pth, i.get("offset"), i.get("limit"))
        elif o.get("type") == "user" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    t = text(b.get("content"))
                    tid = b.get("tool_use_id")
                    if not t or (tid and tid in seen_ids): continue  # resumed/forked sessions replay old lines
                    seen_ids.add(tid)
                    n = len(t) / 4; tr += n
                    h = hashlib.sha256(t.encode("utf-8", "replace")).hexdigest()
                    if h in seen: dups.append((n, len(order)))
                    seen.add(h)
                    k = pend.get(b.get("tool_use_id"))
                    if k:
                        if lastread.get(k) == edits.get(k[0], 0): rr.append((n, len(order)))
                        lastread[k] = edits.get(k[0], 0)
    T = len(order)
    # compaction = cache-read drops below half of previous turn; redundant tokens stop being carried there
    cuts = [i for i in range(1, T) if cr[order[i]] < 0.5 * cr[order[i - 1]]] + [T]
    rem = lambda s: next(c for c in cuts if c > s) - s if s < T else 0
    return (sum(turn_ite.values()), tr, sum(n for n, _ in dups), sum(n * rem(s) * 0.1 for n, s in dups),
            sum(n for n, _ in rr), sum(n * rem(s) * 0.1 for n, s in rr))

def summarize(rows):
    """rows of analyze(); -> dict of medians + aggregate"""
    rows = [r for r in rows if r[0] > 0]
    if not rows: return {}
    dsh = [r[2] / r[1] for r in rows if r[1]]
    csh = [r[3] / r[0] for r in rows]
    return dict(n=len(rows), med_dup_token_share=st.median(dsh) if dsh else 0, med_carry_share=st.median(csh),
                agg_dup_token_share=sum(r[2] for r in rows) / (sum(r[1] for r in rows) or 1),
                agg_carry_share=sum(r[3] for r in rows) / sum(r[0] for r in rows),
                agg_reread_carry_share=sum(r[5] for r in rows) / sum(r[0] for r in rows))

def main(root, main_sessions=False):
    pat = ("*", "*.jsonl") if main_sessions else ("*", "*", "subagents", "**", "agent-*.jsonl")
    rows = [analyze(p) for p in glob.glob(os.path.join(root, *pat), recursive=True)]
    rows = [r for r in rows if r[0] > 0]
    rows.sort(key=lambda r: -r[0])
    f = 10 if main_sessions else 100
    top = rows[:max(1, len(rows) // f)]
    for name, rs in (("all", rows), ("top10pct" if main_sessions else "top1pct", top)):
        print(name, json.dumps(summarize(rs)))

def selftest():
    import tempfile
    d = tempfile.mkdtemp(); p = d + "/a.jsonl"
    A = lambda i: {"type": "assistant", "message": {"id": i, "usage": {"input_tokens": 100}}}
    U = lambda s: {"type": "user", "message": {"content": [{"type": "tool_result", "content": s}]}}
    ev = [A("1"), U("x" * 400), A("2"), U([{"type": "text", "text": "x" * 400}]), A("3"), A("4")]
    R = lambda i, f, o=None: {"type": "assistant", "message": {"id": i, "usage": {"input_tokens": 100}, "content": [{"type": "tool_use", "id": "t" + i, "name": f, "input": {"file_path": "/a", "offset": o} if f != "Read" or o != "x" else {}}]}}
    V = lambda i, s: {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t" + i, "content": s}]}}
    q = d + "/b.jsonl"  # read, reread (redundant), edit, read (ok), read other offset (ok), read again (redundant)
    ev2 = [R("1", "Read"), V("1", "a" * 40), R("2", "Read"), V("2", "b" * 40), R("3", "Edit"), R("4", "Read"), V("4", "c" * 40),
           R("5", "Read", 5), V("5", "d" * 40), R("6", "Read", 5), V("6", "e" * 80)]
    open(q, "w").write("\n".join(json.dumps(e) for e in ev2))
    t2, _, _, _, rt, rc = analyze(q)
    assert rt == 10 + 20 and abs(rc - 10 * 4 * 0.1) < 1e-9, (rt, rc)
    open(p, "w").write("\n".join(json.dumps(e) for e in ev))
    t, tr, dup, carry = analyze(p)[:4]
    assert t == 400 and tr == 200 and dup == 100, (t, tr, dup)
    assert abs(carry - 100 * 2 * 0.1) < 1e-9, carry  # dup seen after 2 turns, 2 remain
    os.makedirs(f"{d}/p/s1/subagents/workflows/wf_1"); w = d + "/p/s1/subagents/workflows/wf_1/agent-w.jsonl"
    open(w, "w").write("\n".join(json.dumps(e) for e in ev))
    assert glob.glob(os.path.join(d, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True) == [w]  # nested workflow transcript matched by main()'s pattern
    print("ok")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]: selftest()
    else:
        mn = "--main" in a; a = [x for x in a if x != "--main"]
        main(a[0] if a else os.path.expanduser("~/.claude/projects"), mn)
