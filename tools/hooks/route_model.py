#!/usr/bin/env python3
"""PreToolUse hook (matcher: Agent): fill in a cheap `model` when a subagent spawn names none (it would inherit the parent's).

Opt-in. Log-only unless UNIFY_ROUTE=1. Only touches spawns whose `model` is absent, never overrides an explicit choice.
Types routed by default: Explore, claude-code-guide, haiku-lean. UNIFY_ROUTE_GP=1 also routes general-purpose.
UNIFY_ROUTE_MODEL (default "haiku") is the model written. Fails open on any error.
Output shape (updatedInput directly under hookSpecificOutput): code.claude.com/docs/en/hooks. UNVERIFIED in a live session:
the docs fetched this iter did not show whether updatedInput needs permissionDecision "allow"; we send "allow" only when rewriting.
Replay of what this saves on real transcripts: tools/route_replay.py. Quality of the cheaper model is NOT measured.
"""
import json
import os
import sys

DEFAULT_TYPES = {"Explore", "claude-code-guide", "haiku-lean"}


def decide(data, env):
    """Return the hook JSON dict to print, or None for no decision."""
    if data.get("tool_name") != "Agent":
        return None
    tin = data.get("tool_input") or {}
    types = DEFAULT_TYPES | ({"general-purpose"} if env.get("UNIFY_ROUTE_GP") == "1" else set())
    if tin.get("model") or tin.get("subagent_type", "general-purpose") not in types:
        return None
    model = env.get("UNIFY_ROUTE_MODEL", "haiku")
    if env.get("UNIFY_ROUTE") != "1":
        print(f"[route_model log-only] would set model={model} for {tin.get('subagent_type')}: {tin.get('description')}", file=sys.stderr)
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "updatedInput": dict(tin, model=model)}}


if __name__ == "__main__":
    try:
        out = decide(json.load(sys.stdin), os.environ)
        if out: print(json.dumps(out))
    except Exception:  # fail open
        pass
