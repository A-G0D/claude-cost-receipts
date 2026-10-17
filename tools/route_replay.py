#!/usr/bin/env python3
"""route_replay.py [projects_dir]: what would routing subagents to haiku have cost? Read-only.
Per agentType: actual USD, USD of the same tokens repriced at haiku, and the share already on haiku.
Upper bound on savings: assumes haiku produces the same tokens (it may not; quality NOT measured here).
usage: python3 -I tools/route_replay.py [projects_dir]"""
import glob, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from receipts import usd_of

HAIKU = os.environ.get("ROUTE_HAIKU", "haiku")  # "haiku" -> haiku-5-5 row; ROUTE_HAIKU=haiku-4-5 gives the 10x pricier sensitivity (refuter 34 #2)


def run_cost(path):
    """(actual USD, haiku USD, usd on non-haiku) for one subagent transcript; dedupes turns by message id."""
    d = {}
    for line in open(path, errors="replace"):
        try: o = json.loads(line)
        except ValueError: continue
        m = o.get("message") if isinstance(o, dict) else None
        if isinstance(m, dict) and o.get("type") == "assistant" and isinstance(m.get("usage"), dict):
            model, u = str(m.get("model") or ""), m["usage"]
            a, h = usd_of(model, u), usd_of(HAIKU, u)
            if a is not None: d[m.get("id") or o.get("uuid")] = (a, h, model)
    return d.values()


def replay(root):
    g = {}
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True):
        try: ty = str(json.load(open(p[:-6] + ".meta.json")).get("agentType", "?"))
        except (OSError, ValueError): ty = "?"
        r = g.setdefault(ty, [0, 0, 0, 0])
        r[3] += 1
        for a, h, model in run_cost(p):
            r[0] += a; r[1] += h
            if "haiku" not in model: r[2] += a
    return g


def spawn_models(root):
    """{toolUseId: model or None} for every Agent tool call (explicit `model` input; None = inherits the parent)."""
    out = subprocess.run(["grep", "-rhoE", "--include=*.jsonl", '"id":"toolu_[A-Za-z0-9_]+","name":"Agent","input":\\{"[^}]{0,250}', root],
                         capture_output=True, text=True).stdout
    return {re.match(r'"id":"(toolu_\w+)"', l)[1]: (re.search(r'"model":"([^"]+)"', l) or [None, None])[1] for l in out.splitlines()}


def general_purpose_split(root):
    """general-purpose runs bucketed by what the spawn asked for: 'inherit' (no model) vs explicit model. [actual$, @haiku$, runs]"""
    sp, c = spawn_models(root), {}
    for p in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "agent-*.jsonl"), recursive=True):
        try: m = json.load(open(p[:-6] + ".meta.json"))
        except (OSError, ValueError): continue
        if m.get("agentType") != "general-purpose": continue
        t = m.get("toolUseId")
        k = "workflow/unmatched" if t not in sp else "inherit" if sp[t] is None else sp[t]
        r = c.setdefault(k, [0, 0, 0]); r[2] += 1
        for a, h, _ in run_cost(p): r[0] += a; r[1] += h
    return c


if __name__ == "__main__":
    g = replay(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.claude/projects"))
    print(f"{'agentType':20} {'runs':>5} {'actual$':>9} {'@haiku$':>9} {'nonhaiku$':>10}")
    for ty, (a, h, nh, n) in sorted(g.items(), key=lambda x: -x[1][0]):
        print(f"{ty:20} {n:5} {a:9.2f} {h:9.2f} {nh:10.2f}")
    print(f"{'TOTAL':20} {sum(v[3] for v in g.values()):5} {sum(v[0] for v in g.values()):9.2f} {sum(v[1] for v in g.values()):9.2f} {sum(v[2] for v in g.values()):10.2f}")
    print("\ngeneral-purpose by spawn model (actual$, @haiku$, runs):")
    for k, v in general_purpose_split(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.claude/projects")).items():
        print(f"  {k:20} {v[0]:9.2f} {v[1]:9.2f} {v[2]:5}")
