import inspect

import pytest
from pydantic import ValidationError

from app.agent.budget.policy import BudgetPolicy
from app.agent.runtime.runtime import AgentRuntime


def test_policy_defaults_match_the_public_runtime_signature():
    defaults = {
        "max_round_count": 8,
        "max_history_items": 128,
        "max_call_count": 16,
        "max_total_tokens": None,
        "max_run_seconds": None,
        "max_tool_seconds": None,
    }
    assert BudgetPolicy().model_dump() == defaults

    parameters = inspect.signature(AgentRuntime.run).parameters
    runtime_defaults = {
        "max_round_count": parameters["max_rounds"].default,
        "max_history_items": parameters["max_history_items"].default,
        "max_call_count": parameters["max_tool_calls"].default,
        **{name: parameters[name].default for name in ("max_total_tokens", "max_run_seconds", "max_tool_seconds")},
    }
    assert runtime_defaults == defaults
    assert all(parameter.kind == inspect.Parameter.KEYWORD_ONLY for parameter in list(parameters.values())[2:])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_round_count", 0),
        ("max_round_count", True),
        ("max_history_items", -1),
        ("max_history_items", 1.5),
        ("max_call_count", -1),
        ("max_call_count", False),
        ("max_total_tokens", 0),
        ("max_total_tokens", "5"),
        ("max_run_seconds", 0),
        ("max_run_seconds", float("nan")),
        ("max_run_seconds", True),
        ("max_tool_seconds", -1),
        ("max_tool_seconds", float("inf")),
        ("max_tool_seconds", False),
    ],
)
def test_policy_rejects_invalid_limits(field, value):
    with pytest.raises(ValidationError) as error:
        BudgetPolicy(**{field: value})

    assert error.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("max_round_count", 2),
        ("max_history_items", 2),
        ("max_call_count", 1),
        ("max_total_tokens", 2),
        ("max_run_seconds", 2.0),
        ("max_tool_seconds", 2.0),
    ],
)
def test_policy_accepts_valid_boundaries_and_freezes_all_limits(field, replacement):
    configured = {
        "max_round_count": 1,
        "max_history_items": 1,
        "max_call_count": 0,
        "max_total_tokens": 1,
        "max_run_seconds": 1,
        "max_tool_seconds": 0.25,
    }
    policy = BudgetPolicy(**configured)

    with pytest.raises(ValidationError) as error:
        setattr(policy, field, replacement)

    assert error.value.errors()[0]["type"] == "frozen_instance"
    assert policy.model_dump() == configured
