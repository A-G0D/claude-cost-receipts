#!/usr/bin/env python3
"""pr_cost.py [projects_dir]: USD per session grouped by git branch outcome (merged / unmerged / trunk / unknown). Read-only.
Experiment from research/35 (optimist): does 'cost per merged branch' say something receipts alone doesn't?
Branch = first gitBranch in the session's main transcript; subagent spend rolls into its parent session.
Merged = branch is an ancestor of origin/main|main|master in the session's cwd repo (local git only, no gh).
shortcut: local ancestry check misses squash-merged PRs (they show 'unmerged'); upgrade to `gh pr list --state merged`."""
import glob, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from receipts import charged

TRUNK = {"main", "master", "HEAD", ""}


def branch_of(path):
    for line in open(path, errors="replace"):
        if '"gitBranch"' in line:
            try: o = json.loads(line)
            except ValueError: continue
            return o.get("gitBranch") or "", o.get("cwd") or ""
    return None, ""


def merged(cwd, br, _c={}):
    if (cwd, br) in _c: return _c[cwd, br]
    r = "unknown"
    if os.path.isdir(cwd):
        for t in ("origin/main", "main", "master"):
            p = subprocess.run(["git", "-C", cwd, "merge-base", "--is-ancestor", br, t], capture_output=True)
            if p.returncode == 0: r = "merged"; break
            if p.returncode == 1: r = "unmerged"
    _c[cwd, br] = r
    return r


def classify(root):
    ch, out = charged(root, usd=True), {}
    for p, (vals, _) in ch.items():
        if "subagents" in p: continue
        sess = p[:-6]
        cost = sum(vals) + sum(sum(v[0]) for q, v in ch.items() if q.startswith(sess + os.sep))
        br, cwd = branch_of(p)
        k = "no-branch" if br is None else "trunk" if br in TRUNK else merged(cwd, br)
        r = out.setdefault(k, [0, 0]); r[0] += cost; r[1] += 1
    return out


if __name__ == "__main__":
    g = classify(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.claude/projects"))
    tot = sum(v[0] for v in g.values())
    for k, (c, n) in sorted(g.items(), key=lambda x: -x[1][0]):
        print(f"{k:10} {n:5} sessions  ${c:9.2f}  {100*c/tot:5.1f}%")
