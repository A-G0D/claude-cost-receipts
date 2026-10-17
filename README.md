# unify

Cost receipts for Claude Code: per-session / per-subagent token cost tree from `~/.claude/projects` transcripts.

    python3 -I tools/receipts.py [dir] [--top N] [--json]
    python3 -I tools/receipts.py --agents --usd --top 10      # costliest individual subagent runs, model-aware $
    python3 -I tools/receipts.py --agents --by-type --usd --since 7d
    python3 -I tools/receipts.py --selftest

Default unit = ITE (input-equivalent tokens): in 1, cache write 1.25, cache read 0.1, out 5; model-blind. `--usd` is model-aware (Anthropic list prices, research/16-pricing.md; deepseek etc. unpriced = 0; on Max/OAuth $ is a relative yardstick, not a bill). Cross-check vs ccusage: -6.1% / +0.9% on the two biggest sessions, no other sessions validated.
Dedupes by message id; joins subagent transcripts to parent session.

## Real run (owner's machine, 1428 sessions, 79,971 turns, 1810M ITE)
- Subagents = 36.4% of cost. Top-10% of turns = 32.4% (turn tail is mild).
- Subagent runs (824): top 1% = 20.8% of cost, top 10% = 53.9%; median 0.26M, p90 1.88M ITE.
- Largest single subagent: 69M ITE (19% of its session) = $34.51 vs next-biggest run $9.51. `/usage` shows only percentage shares; ccusage has no subagent split (v20.0.34, run locally).
- `--usd` totals: $1334 priced, 43,682 of ~80k turns unpriced (non-Anthropic models), so ITE and $ headline numbers differ.

## Recipes (from the numbers)
1. Look at the top subagent per session first; one runaway outweighs hundreds of normal ones.
2. Tell subagents exact file paths and a <300-word return; median run is 0.26M, so p90+ means it explored blindly.
3. Cache reads are 0.1x: keep prompts stable, avoid reshuffling early context.

## Not done (tested, killed)
Per-subagent cap enforcement: held-out replay at p90 cap saved 0 and cost -27% net (`tools/budget_replay.py`). Visibility only.

Caveats: ITE ratios unverified for non-Anthropic models; 5m vs 1h cache write not split.


Niche: retroactive per-instance ranking over old transcripts. Anthropic OTel already has `query_source=subagent` and beta `agent_id` spans going forward (research/17), so expect this to be absorbed. Use as a Claude Code skill: `skill/receipts/SKILL.md`.
