import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), "..", "hooks", "repeat_read.py")


def run(tmp_path, payload, enforce=False):
    env = dict(os.environ, TMPDIR=str(tmp_path))
    env.pop("UNIFY_ENFORCE", None)
    if enforce:
        env["UNIFY_ENFORCE"] = "1"
    p = subprocess.run([sys.executable, HOOK], input=json.dumps(payload),
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0
    return json.loads(p.stdout) if p.stdout.strip() else None


def read_payload(path, offset=None, limit=None, session="s1"):
    return {"session_id": session, "tool_name": "Read",
            "tool_input": {"file_path": str(path), "offset": offset, "limit": limit}}


@pytest.fixture
def f(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello\n")
    os.utime(p, ns=(1_000_000_000, 1_000_000_000))
    return p


def test_first_read_allowed(tmp_path, f):
    assert run(tmp_path, read_payload(f), enforce=True) is None


def test_repeat_log_only_does_not_deny(tmp_path, f):
    run(tmp_path, read_payload(f))
    assert run(tmp_path, read_payload(f)) is None


def test_repeat_enforced_denies(tmp_path, f):
    run(tmp_path, read_payload(f), enforce=True)
    out = run(tmp_path, read_payload(f), enforce=True)
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse"
    assert hso["permissionDecision"] == "deny"
    assert "Repeated Read" in hso["permissionDecisionReason"]


def test_mtime_change_allows(tmp_path, f):
    run(tmp_path, read_payload(f), enforce=True)
    os.utime(f, ns=(2_000_000_000, 2_000_000_000))
    assert run(tmp_path, read_payload(f), enforce=True) is None


def test_different_range_allows(tmp_path, f):
    run(tmp_path, read_payload(f, offset=1, limit=10), enforce=True)
    assert run(tmp_path, read_payload(f, offset=11, limit=10), enforce=True) is None
    assert run(tmp_path, read_payload(f), enforce=True) is None


def test_other_tool_ignored(tmp_path, f):
    run(tmp_path, read_payload(f), enforce=True)
    payload = {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "ls"}}
    assert run(tmp_path, payload, enforce=True) is None


def test_sessions_isolated(tmp_path, f):
    run(tmp_path, read_payload(f, session="s1"), enforce=True)
    assert run(tmp_path, read_payload(f, session="s2"), enforce=True) is None
