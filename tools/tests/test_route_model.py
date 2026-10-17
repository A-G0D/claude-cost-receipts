import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hooks"))
from route_model import decide

A = lambda **t: {"tool_name": "Agent", "tool_input": t}
ON = {"UNIFY_ROUTE": "1"}


def test_log_only_default():
    assert decide(A(subagent_type="Explore"), {}) is None


def test_routes_missing_model():
    o = decide(A(subagent_type="Explore", description="d"), ON)["hookSpecificOutput"]
    assert o["updatedInput"] == {"subagent_type": "Explore", "description": "d", "model": "haiku"}


def test_no_permission_decision():
    assert "permissionDecision" not in decide(A(subagent_type="Explore"), ON)["hookSpecificOutput"]


def test_explicit_model_untouched():
    assert decide(A(subagent_type="Explore", model="opus"), ON) is None


def test_general_purpose_needs_flag():
    assert decide(A(description="x"), ON) is None  # missing subagent_type == general-purpose
    assert decide(A(description="x"), dict(ON, UNIFY_ROUTE_GP="1", UNIFY_ROUTE_MODEL="sonnet"))["hookSpecificOutput"]["updatedInput"]["model"] == "sonnet"


def test_other_tools_ignored():
    assert decide({"tool_name": "Read", "tool_input": {}}, ON) is None
