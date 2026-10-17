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
    """-> (total_ite, tr_tokens, dup_tokens, dup_carry_ite)"""
    seen, turn_ite, order, dups = set(), {}, [], []  # dups: (tokens, turns_so_far)
    tr = 0
    for line in open(path, errors="replace"):
        try: o = json.loads(line)
        except ValueError: continue
        m = o.get("message")
        if not isinstance(m, dict): continue
        if o.get("type") == "assistant" and isinstance(m.get("usage"), dict):
            k = m.get("id") or o.get("uuid")
            if k not in turn_ite: order.append(k)
            turn_ite[k] = max(turn_ite.get(k, 0), ite(m["usage"]))
        elif o.get("type") == "user" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    t = text(b.get("content"))
                    if not t: continue
                    n = len(t) / 4; tr += n
                    h = hashlib.sha256(t.encode("utf-8", "replace")).hexdigest()
                    if h in seen: dups.append((n, len(order)))
                    seen.add(h)
    T = len(order)
    return sum(turn_ite.values()), tr, sum(n for n, _ in dups), sum(n * (T - s) * 0.1 for n, s in dups)

def summarize(rows):
    """rows of analyze(); -> dict of medians + aggregate"""
    rows = [r for r in rows if r[0] > 0]
    if not rows: return {}
    dsh = [r[2] / r[1] for r in rows if r[1]]
    csh = [r[3] / r[0] for r in rows]
    return dict(n=len(rows), med_dup_token_share=st.median(dsh) if dsh else 0, med_carry_share=st.median(csh),
                agg_dup_token_share=sum(r[2] for r in rows) / (sum(r[1] for r in rows) or 1),
                agg_carry_share=sum(r[3] for r in rows) / sum(r[0] for r in rows))

def main(root):
    rows = [analyze(p) for p in glob.glob(os.path.join(root, "*", "*", "subagents", "agent-*.jsonl"))]
    rows = [r for r in rows if r[0] > 0]
    rows.sort(key=lambda r: -r[0])
    top = rows[:max(1, len(rows) // 100)]
    for name, rs in (("all", rows), ("top1pct", top)):
        print(name, json.dumps(summarize(rs)))

def selftest():
    import tempfile
    d = tempfile.mkdtemp(); p = d + "/a.jsonl"
    A = lambda i: {"type": "assistant", "message": {"id": i, "usage": {"input_tokens": 100}}}
    U = lambda s: {"type": "user", "message": {"content": [{"type": "tool_result", "content": s}]}}
    ev = [A("1"), U("x" * 400), A("2"), U([{"type": "text", "text": "x" * 400}]), A("3"), A("4")]
    open(p, "w").write("\n".join(json.dumps(e) for e in ev))
    t, tr, dup, carry = analyze(p)
    assert t == 400 and tr == 200 and dup == 100, (t, tr, dup)
    assert abs(carry - 100 * 2 * 0.1) < 1e-9, carry  # dup seen after 2 turns, 2 remain
    print("ok")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]: selftest()
    else: main(a[0] if a else os.path.expanduser("~/.claude/projects"))
