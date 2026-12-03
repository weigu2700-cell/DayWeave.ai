"""从 test_runtime.py 拆分的测试：共享夹具见 _test_runtime_harness.py。"""

from tests.agent._test_runtime_harness import *  # noqa: F401,F403


def test_merge_usage_is_staticmethod():
    raw = inspect.getattr_static(AgentRuntime, "merge_usage")

    assert isinstance(raw, staticmethod)

def test_merge_usage_returns_none_when_both_missing():
    assert AgentRuntime.merge_usage(None, None) is None

def test_merge_usage_takes_single_side_when_other_missing():
    accumulated = make_usage(10, 2, 12)
    current = make_usage(7, 3, 10)

    left = AgentRuntime.merge_usage(accumulated, None)
    right = AgentRuntime.merge_usage(None, current)

    assert left == accumulated
    assert right == current
    # 返回副本，避免后续统计与某一轮响应共享同一对象。
    assert left is not accumulated
    assert right is not current
    assert left is not right

def test_merge_usage_sums_all_token_fields():
    accumulated = make_usage(10, 2, 12)
    current = make_usage(7, 3, 10)

    merged = AgentRuntime.merge_usage(accumulated, current)

    assert merged == make_usage(17, 5, 22)
    # 不应修改入参。
    assert accumulated == make_usage(10, 2, 12)
    assert current == make_usage(7, 3, 10)

def test_merge_usage_is_associative():
    a = make_usage(1, 1, 2)
    b = make_usage(2, 3, 5)
    c = make_usage(4, 4, 8)

    left = AgentRuntime.merge_usage(AgentRuntime.merge_usage(a, b), c)
    right = AgentRuntime.merge_usage(a, AgentRuntime.merge_usage(b, c))

    assert left == right == make_usage(7, 8, 15)
