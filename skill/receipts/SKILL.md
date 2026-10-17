---
name: receipts
description: Rank the costliest Claude Code subagent runs from local transcripts (model-aware USD, by type, by time window). Use when asked where tokens/usage went, which subagent ate the budget, or for a cost breakdown.
---
The script is bundled next to this file (copy of tools/receipts.py; keep in sync). Run it by absolute path:

`python3 -I <this skill dir>/receipts.py --agents --usd --top 10 [--since 7d] [--by-type]`

Read-only; parses `~/.claude/projects`. USD uses Anthropic list prices; non-Anthropic models count as 0 (header shows unpriced turns). Report the top rows, and the share of total for the top 1-3 runs. Do not suggest per-subagent caps: held-out replay showed no net saving (tools/budget_replay.py).
