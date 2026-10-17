#!/usr/bin/env python3
"""PreToolUse hook: detect repeated Read calls of the same file+range within a session.

Verified from https://code.claude.com/docs/en/hooks (fetched 2026-10-16):
- PreToolUse receives JSON on stdin with tool_name, tool_input, session_id.
- Decision goes in stdout JSON: {"hookSpecificOutput": {"hookEventName": "PreToolUse",
  "permissionDecision": "deny", "permissionDecisionReason": "..."}}; exit 0.
- Exit 0 with no output = no decision (normal permission flow).
- The docs' examples match Bash only. They do NOT explicitly document Read denial;
  the generic PreToolUse deny is documented for any tool, so Read is expected to work,
  but this is unverified until run in a live session.

Mode: log-only by default. UNIFY_ENFORCE=1 makes repeats (same file+range, mtime
unchanged since the previous read) deny. Fails open on any internal error.
State: $TMPDIR/unify_repeat_read/<session_id>.json
"""
import json
import os
import sys
import tempfile


def state_path(session_id):
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_") or "default"
    d = os.path.join(tempfile.gettempdir(), "unify_repeat_read")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, safe + ".json")


def decide(data, state_file, enforce):
    """Return (deny_reason or None). Updates state_file. Pure enough to test."""
    if data.get("tool_name") != "Read":
        return None
    tin = data.get("tool_input") or {}
    path = tin.get("file_path")
    if not path:
        return None
    try:
        mtime = os.stat(path).st_mtime_ns
    except OSError:
        return None  # missing file: let Read report the error
    key = f"{path}|{tin.get('offset')}|{tin.get('limit')}"
    try:
        with open(state_file) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    prev = state.get(key)
    state[key] = mtime
    with open(state_file, "w") as f:
        json.dump(state, f)
    if prev is not None and prev == mtime:
        msg = (f"Repeated Read of {path} (offset={tin.get('offset')}, "
               f"limit={tin.get('limit')}) with unchanged mtime; reuse the earlier result.")
        if enforce:
            return msg
        print(f"[repeat_read log-only] {msg}", file=sys.stderr)
    return None


def main():
    try:
        data = json.load(sys.stdin)
        session = str(data.get("session_id") or "default")
        enforce = os.environ.get("UNIFY_ENFORCE") == "1"
        reason = decide(data, state_path(session), enforce)
    except Exception as e:  # fail open: never block a Read on hook bugs
        print(f"[repeat_read] error, failing open: {e}", file=sys.stderr)
        return 0
    if reason:
        json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                          "permissionDecision": "deny",
                                          "permissionDecisionReason": reason}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
