# unify

Cost receipts for Claude Code: per-session / per-subagent token cost tree from `~/.claude/projects` transcripts.

    python3 -I tools/receipts.py [dir] [--top N] [--json]
    python3 -I tools/receipts.py --agents --usd --top 10      # costliest individual subagent runs, model-aware $
    python3 -I tools/receipts.py --agents --by-type --usd --since 7d
    python3 -I tools/receipts.py --selftest

Default unit = ITE (input-equivalent tokens): in 1, cache write 1.25, cache read 0.1, out 5; model-blind. `--usd` is model-aware (Anthropic list prices, research/16-pricing.md; deepseek etc. unpriced = 0; on Max/OAuth $ is a relative yardstick, not a bill). Cross-check vs ccusage (research/19): TOKENS match exactly for 5 of 6 Claude models (sonnet-5-5 within 0.6%); ccusage over-counts deepseek-flash ~2.2-2.6x by field (repeated message ids without requestId). USD: after pricing 1h cache writes at 1.6x the 5m write (the earlier 5-10% gap), total receipts $1906 vs ccusage-excluding-deepseek $1910 (0.998, fresh run, research/24); per-session USD differs a lot because ccusage lists workflow subagents as separate wf_* sessions (the earlier -6%/+1% two-session check was luck).
Dedupes by message id; joins subagent transcripts to parent session.

## Real run (owner's machine, 1454 sessions, 104,414 turns, 2298M ITE; corrected iter8 (also cross-session dedupe) — earlier runs missed `subagents/workflows/wf_*` transcripts and under-reported by ~22%)
- Subagents = 51.8% of ITE cost over all turns (56.0% of priced USD; unpriced deepseek turns excluded). Top-10% of turns = 32.8% (mild on all turns; 47% on priced USD turns).
- Subagent runs (~2300): top 1% = 18.5% of cost, top 10% = 53.4%; median 0.20M, p90 1.23M ITE.
- Largest single subagent: 69M ITE = $34.51 vs next-biggest $13.33 (`--agents --usd`). `/usage` shows only percentage shares; ccusage has no subagent split (v20.0.34, run locally).
- `--usd` priced total excludes non-Anthropic models (unpriced turns shown in header), so ITE and $ headlines differ. Replayed message ids across resumed/forked files are charged once (ties: sorted path, so per-session attribution of forks is arbitrary).

## Recipes (from the numbers)
1. Look at the top subagent per session first; one runaway outweighs hundreds of normal ones.
2. Tell subagents exact file paths and a <300-word return; median run is 0.20M, so p90+ means it explored blindly.
3. Cache reads are 0.1x: keep prompts stable, avoid reshuffling early context.

## Not done (tested, killed)
Per-subagent cap enforcement: held-out replay saved 0 (iter5 data: -27% net; re-run on corrected data: no over-cap test runs, gate still fails) (`tools/budget_replay.py`). Visibility only.

Caveats: ITE ratios unverified for non-Anthropic models; 5m vs 1h cache write not split.


Niche: retroactive per-instance ranking over old transcripts. Anthropic OTel already has `query_source=subagent` and beta `agent_id` spans going forward (research/17), so expect this to be absorbed. Use as a Claude Code skill: `skill/receipts/SKILL.md`.

## Other tools (iter12)
- `tools/graph_view.py topics.json [state.json] > graph.html` — Monoglass DAG view (compprog topics).
- `tools/hooks/route_model.py` — opt-in PreToolUse(Agent) hook that fills a cheap `model` on spawns naming none (log-only unless `UNIFY_ROUTE=1`); `tools/route_replay.py` prices it on your transcripts (upper bound, quality unmeasured).
- `tools/token_drift.py consumer.css [theme [ref_theme]]` — diff a consumer's theme block vs `tokens/dist/tokens.css`.
- `tools/results_view.py [--cd T] [--diff] RUN.json|log ... > runs.html` — paired pass/fail grid for eval runs (cad-agent poseinv json), Wilson CI + sign test.
- `tools/glass_floor.py [--theme light] [--alpha A] IMG...` — min pane alpha per wallpaper dim, and min dim for a given alpha (dark: dimming helps; light: it doesn't).
- `tools/sync_light.py tandem/tokens.css` — regenerate `modes.light` from tandem-light (tandem is normative), then `node tokens/build.mjs`.
- `tools/pr_cost.py` — spend by branch outcome (local git only).
