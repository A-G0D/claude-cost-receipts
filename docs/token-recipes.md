# Token recipes (Claude Code)

Status: VERIFIED = page text read via WebFetch (summarizer-mediated, not raw). INFERRED = our reasoning or search snippet only. Researched 2026-10-17. Source: research/10-token-recipes.md.

Source keys: ENV = https://code.claude.com/docs/en/env-vars · COST = https://code.claude.com/docs/en/costs · CACHE = https://code.claude.com/docs/en/prompt-caching · SUB = https://code.claude.com/docs/en/sub-agents · MCP = https://code.claude.com/docs/en/mcp

## Recipes

| Setting | Effect | Src | Status |
|---|---|---|---|
| `ENABLE_TOOL_SEARCH` (unset/true/auto/auto:N/false) | MCP tools deferred; auto = upfront only if defs <10% of context | ENV, COST | VERIFIED |
| `/mcp` disable unused servers; prefer CLI (gh, aws) | per-tool listing cost; mid-session removal can bust cache | COST, CACHE | VERIFIED |
| `MAX_MCP_OUTPUT_TOKENS` | default 25000, warn at 10000; >50k chars saved to file | ENV, MCP | VERIFIED |
| `MAX_THINKING_TOKENS` | fixed budget (min 1024); 0 does not disable on Opus/Sonnet/Haiku 5.5 or Fable | ENV, COST | VERIFIED |
| `CLAUDE_CODE_EFFORT_LEVEL` (or `/effort`) | low..max/auto; mid-session change busts cache on most models | ENV, CACHE | VERIFIED |
| `CLAUDE_CODE_DISABLE_THINKING` | omits thinking param; no effect on 5.5/Fable | ENV | VERIFIED |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | 1-100; can only lower threshold; applies to subagents | ENV | VERIFIED |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | 100000-1000000; beats `/autocompact` | ENV | VERIFIED |
| `CLAUDE_CODE_DISABLE_1M_CONTEXT` | hold to 200K window | ENV | VERIFIED |
| `BASH_MAX_OUTPUT_LENGTH` | default 30000, max 150000 chars | ENV | VERIFIED (trim-only-downward note: INFERRED) |
| `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS` | default 25000 file-read limit | ENV | VERIFIED |
| `CLAUDE_CODE_PROMPT_CACHE_TTL` (5m/1h), `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL`, `ENABLE_PROMPT_CACHING_1H=1`, `FORCE_PROMPT_CACHING_5M=1` (wins) | 1h wins for idle gaps, loses for bursts; subagents/compaction default 5m (v2.1.242+) | CACHE | VERIFIED |
| `DISABLE_PROMPT_CACHING` (+ `_HAIKU/_SONNET/_OPUS/_FABLE`) | debug only; raises cost | CACHE | VERIFIED |
| `idleCompaction=false` (setting, v2.1.290+) | stops auto-compact before TTL expiry | CACHE | VERIFIED |
| `CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false`, `CLAUDE_CODE_ENABLE_AWAY_SUMMARY=0` | stops background requests (mostly cache reads) | ENV, COST | VERIFIED |
| `CLAUDE_CODE_GOAL_CHECKIN_MINUTES=0` | no idle goal check-ins (each sends full context) | COST | VERIFIED |
| `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`, `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, `CLAUDE_CODE_MAX_TURNS` | cap fan-out | ENV | VERIFIED |
| `CLAUDE_CODE_SUBAGENT_MODEL` (+ `_FORCE=1`, v2.1.257+) | subagent model; per-call > frontmatter > env > main unless `_FORCE=1` | SUB, ENV | VERIFIED |
| `CLAUDE_CODE_DISABLE_*` feature switches (CLAUDE_MDS, AUTO_MEMORY, GIT_INSTRUCTIONS, BUNDLED_SKILLS, EXPLORE_PLAN_AGENTS, FILE_MENTIONS, ATTACHMENTS, CRON, BACKGROUND_TASKS, WORKFLOWS, ADVISOR_TOOL, CFC_PROMPT, TERMINAL_TITLE) | the switch list is documented; token savings per switch are not measured | ENV | list VERIFIED; magnitude INFERRED |

## Habits (guidance)

- `/clear` between unrelated tasks; stale context is re-billed every message. (COST, VERIFIED)
- `/compact` is a large request: cheap with warm cache, costly after idle > TTL. Prefer natural breaks; `/compact <focus>` or `# Compact instructions` in CLAUDE.md. `/rewind` returns to cached prefix. (COST, CACHE, VERIFIED)
- Cache busters: `/model` switch, effort change (most models), fast mode, MCP/plugin add/remove (when not deferred), whole-tool deny, CC upgrade. Pick model and effort at session start. (CACHE, VERIFIED)
- Keep CLAUDE.md under 200 lines; move workflows into skills. (COST, VERIFIED)
- Subagent first request does not hit parent cache; each subagent pays its own overhead. Agent teams ~7x tokens in plan mode. (SUB, COST, VERIFIED)
- `/usage` shows "Prompt cache (main)" hit rate (main only); `/context` shows what occupies space. (COST, VERIFIED)

## What we measured and it did NOT help

- Per-subagent cap at p90 (1.86M ITE): held-out replay, 299 runs, net -27.2%. Retry cost (59M ITE) exceeded savings. p95 cap: net -11.3%. Gate (<10% net) failed; enforcement dropped. (STATUS.md, iter3 lines 17-18)
- Exact-duplicate `tool_result` re-read dedupe: 0.020% of ITE aggregate (n=850), 0.026% for top 1% (n=8). Exact-match only, so a lower bound. Killed. (research/13-e1-reread.md)

## Find the culprit

Run `python3 -I tools/receipts.py --agents --top 10` to rank the costliest subagent runs.
- Units are ITE, not dollars: input 1, cache write 1.25, cache read 0.1, output 5.
- Transcripts are deduped by message id; subagents are joined to their session.
