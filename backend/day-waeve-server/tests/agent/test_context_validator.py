import copy

import pytest

from app.agent.context.errors import ContextIntegrityError
from app.agent.context.validator import validate_history
from app.agent.protocol import (
    LLMContextItem,
    LLMFunctionCall,
    LLMReplayItem,
    LLMToolResult,
)


def call(call_id: str) -> LLMFunctionCall:
    return LLMFunctionCall(call_id=call_id, name="f", arguments="{}")


def result(call_id: str) -> LLMToolResult:
    return LLMToolResult(call_id=call_id, output="ok")


def replay() -> LLMReplayItem:
    return LLMReplayItem(payload={"type": "message"})


def test_empty_history_passes():
    validate_history([])


def test_pure_replay_history_passes():
    history: list[LLMContextItem] = [replay(), replay(), replay()]
    validate_history(history)


def test_valid_pairing_with_multiple_distinct_call_ids():
    history: list[LLMContextItem] = [
        replay(),
        call("c1"),
        result("c1"),
        replay(),
        call("c2"),
        result("c2"),
        call("c3"),
        result("c3"),
    ]
    validate_history(history)


def test_missing_tool_result_at_end_of_history():
    with pytest.raises(ContextIntegrityError):
        validate_history([call("c1"), result("c1"), call("c2")])


def test_call_id_mismatch_is_rejected():
    with pytest.raises(ContextIntegrityError):
        validate_history([call("c1"), result("c2")])


def test_orphan_tool_result_is_rejected():
    with pytest.raises(ContextIntegrityError):
        validate_history([replay(), result("c1")])


def test_duplicate_call_id_is_rejected():
    with pytest.raises(ContextIntegrityError):
        validate_history([call("c1"), result("c1"), call("c1"), result("c1")])


@pytest.mark.parametrize(
    "history",
    [
        [call("c1"), replay(), result("c1")],
        [call("c1"), call("c2"), result("c1"), result("c2")],
    ],
    ids=["replay_between_pair", "second_call_before_result"],
)
def test_interrupted_pairing_is_rejected(history: list[LLMContextItem]):
    with pytest.raises(ContextIntegrityError):
        validate_history(history)


def test_history_is_not_mutated():
    history: list[LLMContextItem] = [
        replay(),
        call("c1"),
        result("c1"),
        call("c2"),
        result("c2"),
    ]
    snapshot = copy.deepcopy(history)

    validate_history(history)

    assert history == snapshot
