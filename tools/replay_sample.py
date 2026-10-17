"""Pick read-only general-purpose subagent spawns to replay on a cheaper model. Streams transcripts; read-only.
Source of prompt/cwd/output/usd is the subagent transcript itself (first user msg, last assistant text), joined by meta.json toolUseId
(parent Agent tool_use not opened: meta already carries agentType/model/toolUseId).
usage: python3 -I tools/replay_sample.py [N=10] > sample.json"""
import json, sys, glob, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from receipts import usd_of

OK_TOOLS = {"Read", "Grep", "Glob"}
RO_BASH = {"ls", "cat", "head", "tail", "wc", "grep", "rg", "find", "git", "pwd", "stat", "file", "sort", "uniq", "du", "echo", "tree", "cd", "test", "[", "sed", "awk", "sleep"}
GIT_RO = {"log", "diff", "status", "show", "ls-files", "branch", "rev-parse", "blame", "grep"}

def ro_bash(cmd):
    """True if every pipeline segment starts with a read-only command and nothing redirects/substitutes (heuristic)."""
    cmd = re.sub(r"\d?>&\d|\d>\s*/dev/null", "", cmd)
    if re.search(r"[>`]|\$\(|\bsed\s+-i|-delete|-exec", cmd): return False
    for seg in re.split(r"\|\||&&|;|\||\n", cmd):
        w = seg.split()
        while w and re.fullmatch(r"\w+=\S*", w[0]): w = w[1:]  # VAR=x prefix
        if not w or w[0] not in RO_BASH or (w[0] == "git" and (len(w) < 2 or w[1] not in GIT_RO)): return False
    return True

def ok_block(b, relaxed):
    return b.get("name") in OK_TOOLS or (relaxed == 2 and b.get("name") in ("WebSearch", "WebFetch")) or (relaxed and (b.get("name") == "ToolSearch" or (b.get("name") == "Bash" and ro_bash((b.get("input") or {}).get("command", "")))))

def scan(path, relaxed=False):
    """-> dict(prompt, cwd, text, usd) or None if the transcript fails the filters."""
    prompt = cwd = text = omodel = None; use, bad = {}, False
    for line in open(path, errors="replace"):
        try: o = json.loads(line)
        except ValueError: continue
        m = o.get("message") if isinstance(o, dict) else None
        if not isinstance(m, dict): continue
        c = m.get("content")
        if o.get("type") == "user" and prompt is None:
            prompt = c if isinstance(c, str) else "".join(b.get("text", "") for b in c if isinstance(b, dict))
            cwd = o.get("cwd")
        elif o.get("type") == "assistant":
            blocks = c if isinstance(c, list) else []
            if any(b.get("type") == "tool_use" and not ok_block(b, relaxed) for b in blocks if isinstance(b, dict)): return None
            t = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
            if t.strip(): text = t
            omodel = m.get("model") or omodel
            u = m.get("usage")
            if isinstance(u, dict):
                v = usd_of(m.get("model") or "", u)
                if v is None: return None
                use[m.get("id") or o.get("uuid")] = max(use.get(m.get("id") or o.get("uuid"), 0), v)  # dedupe streamed dups
    if not (prompt and text and cwd) or "haiku" in (omodel or "haiku"): return None  # haiku originals: replay on haiku is meaningless
    return dict(orig_model=omodel, prompt=prompt, cwd=cwd, text=text, usd=sum(use.values()))

def sample(n=10):
    """strict tier (Read/Grep/Glob only) first, then relaxed tier (+ read-only Bash) to fill up to n."""
    out = []
    for relaxed in (0, 1, 2):  # 0 strict, 1 + read-only Bash/ToolSearch, 2 + WebSearch/WebFetch (replay must then allow Web)
        out += _sample(n - len(out), relaxed, {x["toolUseId"] for x in out})
    return out

def _sample(n, relaxed, seen):
    out = []
    if n <= 0: return out
    for mp in sorted(glob.glob(os.path.expanduser("~/.claude/projects/*/*/subagents/agent-*.meta.json")), key=lambda p: json.load(open(p)).get("toolUseId", "")):
        m = json.load(open(mp))
        if m.get("agentType") != "general-purpose" or m.get("model") not in ("sonnet", "opus", None) or m.get("worktreePath") or m.get("toolUseId") in seen: continue
        tp = mp[:-len(".meta.json")] + ".jsonl"
        if not os.path.exists(tp) or os.path.getsize(tp) > 30e6: continue
        r = scan(tp, relaxed)
        if r and len(r["prompt"]) < 20000 and 200 <= len(r["text"]) <= 30000 and os.path.isdir(r["cwd"]):
            out.append(dict(toolUseId=m["toolUseId"], model=m.get("model"), tier=("strict", "bash", "web")[relaxed], **r))
            if len(out) == n: break
    return out

if __name__ == "__main__":
    json.dump(sample(int(sys.argv[1]) if len(sys.argv) > 1 else 10), sys.stdout, indent=1)
