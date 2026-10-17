"""Replay sampled spawns on haiku, blind-judge vs original with sonnet. Spends API money (claude -p).
usage: python3 -I tools/replay_run.py sample.json > results.json"""
import json, sys, subprocess, random, hashlib

def claude(args, prompt, cwd, timeout=300):
    r = subprocess.run(["claude", "-p", *args, "--output-format", "json"], input=prompt, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return json.loads(r.stdout)

def judge(prompt, orig, new, key):
    flip = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2  # deterministic blind order
    a, b = (new, orig) if flip else (orig, new)
    q = f"""Task given to an assistant:\n<task>\n{prompt}\n</task>\n\n<answer_A>\n{a}\n</answer_A>\n\n<answer_B>\n{b}\n</answer_B>\n
Compare on same facts, files and conclusion. Reply with ONLY a JSON object: {{"better": "A"|"B"|"tie", "acceptable_B_as_A_substitute": ...}} -- precisely:
{{"better":"A"|"B"|"tie","answer_{'A' if flip else 'B'}_acceptable_substitute_for_the_other":true|false}}"""
    j = claude(["--model", "sonnet", "--max-turns", "1"], q, None)
    t = j["result"]; t = t[t.index("{"):t.rindex("}") + 1]
    v = json.loads(t); acc = [x for k, x in v.items() if k.endswith("substitute_for_the_other")][0]
    better = v["better"]
    better = "tie" if better == "tie" else ("haiku" if (better == "A") == bool(flip) else "orig")
    return better, bool(acc), j.get("total_cost_usd", 0)

out = []
for s in json.load(open(sys.argv[1])):
    tools = "Read,Grep,Glob" + (",WebSearch,WebFetch" if s["tier"] == "web" else "") + (",Bash(ls:*),Bash(cat:*),Bash(git log:*),Bash(git diff:*),Bash(git status:*),Bash(wc:*),Bash(find:*),Bash(head:*)" if s["tier"] == "bash" else "")
    row = dict(id=s["toolUseId"], tier=s["tier"], orig_usd=s["usd"])
    try:
        j = claude(["--model", "haiku", "--allowedTools", tools, "--max-turns", "20"], s["prompt"], s["cwd"])
        row.update(haiku_usd=j.get("total_cost_usd"), turns=j.get("num_turns"), haiku_text=j["result"])
        row["better"], row["acceptable"], row["judge_usd"] = judge(s["prompt"], s["text"], j["result"], s["toolUseId"])
    except Exception as e:
        row["error"] = repr(e)[:200]
    print(row["id"][-8:], {k: v for k, v in row.items() if k != "haiku_text"}, file=sys.stderr)
    out.append(row)
json.dump(out, sys.stdout, indent=1)
