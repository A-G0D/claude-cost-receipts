# unify

Cost receipts for Claude Code: per-session / per-subagent token cost tree from `~/.claude/projects` transcripts.

    python3 -I tools/receipts.py [dir] [--top N] [--json]
    python3 -I tools/receipts.py --selftest

Unit = ITE (input-equivalent tokens): in 1, cache write 1.25, cache read 0.1, out 5. Not dollars (Max/OAuth makes $ fiction).
Dedupes by message id; joins subagent transcripts to parent session.

## Real run (owner's machine, 1428 sessions, 79,971 turns, 1810M ITE)
- Subagents = 36.4% of cost. Top-10% of turns = 32.4% (turn tail is mild).
- Subagent runs (824): top 1% = 20.8% of cost, top 10% = 53.9%; median 0.26M, p90 1.88M ITE.
- Largest single subagent: 69M ITE, 19% of its session. Invisible without receipts.

## Recipes (from the numbers)
1. Look at the top subagent per session first; one runaway outweighs hundreds of normal ones.
2. Tell subagents exact file paths and a <300-word return; median run is 0.26M, so p90+ means it explored blindly.
3. Cache reads are 0.1x: keep prompts stable, avoid reshuffling early context.

## Not done (tested, killed)
Per-subagent cap enforcement: held-out replay at p90 cap saved 0 and cost -27% net (`tools/budget_replay.py`). Visibility only.

Caveats: ITE ratios unverified for non-Anthropic models; 5m vs 1h cache write not split.
