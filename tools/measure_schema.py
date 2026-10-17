#!/usr/bin/env python3
"""Static estimate of MCP tool-schema share of a fresh session's first-turn cache creation.

No model calls. Reads existing Claude Code transcripts under ~/.claude/projects.
Per session (30 most recent by mtime, top-level only):
  - first assistant turn's usage.cache_creation_input_tokens
  - MCP heuristic: mcp_instructions_delta / deferred_tools_delta attachment in the first
    HEAD_LINES lines, or an mcp__ tool_use in the first assistant turns
  - distinct mcp__ tool names seen in those lines (proxy for schema count)
Only aggregates are printed; transcript text is never echoed.
Usage: python3 -I measure_schema.py [projects_dir] [n_sessions]
"""
import glob
import json
import os
import re
import statistics
import sys

HEAD_LINES = 300      # lines scanned per session (attachments precede first turn)
ASSIST_TURNS = 5      # assistant usage records read per session
MCP_RE = re.compile(r"mcp__[A-Za-z0-9_\-]+")
MCP_ATTACHMENTS = {"mcp_instructions_delta", "deferred_tools_delta"}


def scan(path):
    first_cc = None
    turns = 0
    mcp_names = set()
    mcp_flag = False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i >= HEAD_LINES and turns >= ASSIST_TURNS:
                    break
                if i < HEAD_LINES and '"attachment"' in line:
                    try:
                        att = (json.loads(line).get("attachment") or {})
                    except ValueError:
                        att = {}
                    if att.get("type") in MCP_ATTACHMENTS:
                        mcp_flag = True
                        mcp_names.update(MCP_RE.findall(json.dumps(att)))
                if turns >= ASSIST_TURNS:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("type") != "assistant":
                    continue
                msg = d.get("message") or {}
                usage = msg.get("usage")
                if not isinstance(usage, dict):
                    continue
                turns += 1
                if first_cc is None:
                    first_cc = usage.get("cache_creation_input_tokens") or 0
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and str(block.get("name", "")).startswith("mcp__"):
                        mcp_flag = True
    except OSError:
        return None
    if first_cc is None:
        return None
    return {"cc": first_cc, "mcp": mcp_flag, "names": len(mcp_names)}


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.claude/projects")
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    files = glob.glob(os.path.join(root, "*", "*.jsonl"))
    files.sort(key=os.path.getmtime, reverse=True)
    rows = []
    for f in files:
        if len(rows) >= n:
            break
        r = scan(f)
        if r is not None:
            rows.append(r)
    print(f"sessions scanned: {len(rows)} (of {len(files)} top-level transcripts)")
    for label, flag in (("with MCP", True), ("without MCP", False)):
        vals = sorted(r["cc"] for r in rows if r["mcp"] == flag)
        if not vals:
            print(f"{label}: n=0")
            continue
        print(f"{label}: n={len(vals)} min={vals[0]} median={int(statistics.median(vals))} max={vals[-1]}")
    names = sorted(r["names"] for r in rows if r["mcp"])
    if names:
        print(f"distinct mcp__ names per MCP session: min={names[0]} median={int(statistics.median(names))} max={names[-1]}")
    print(f"first-turn cache_creation==0 sessions: {sum(1 for r in rows if r['cc'] == 0)}")
    if rows:
        allv = sorted(r["cc"] for r in rows)
        print(f"all sessions: min={allv[0]} median={int(statistics.median(allv))} max={allv[-1]}")


if __name__ == "__main__":
    main()
