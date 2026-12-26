# claude-cost-receipts

Reads the transcripts Claude Code leaves in `~/.claude/projects` and prints a cost tree: session, then subagent. Standard library only.

    python3 -I tools/receipts.py --top 10
    python3 -I tools/receipts.py --agents --usd --top 10
    python3 -I tools/receipts.py --selftest

On my own machine (1,454 sessions), subagents were 51.8% of token cost, and the most expensive 10% of subagent runs were 53.4% of all subagent cost.

I also tested a per-subagent spending cap. On held-out data it saved nothing, so it is not included.

The rest of the repo is experiments from the same work: a small event protocol (`PROTOCOL.md`, `packages/`), design tokens (`tokens/`) and measurement scripts (`tools/`).
