"""动态 Agent Instructions 的确定性构造测试（不调用模型）。"""

from datetime import datetime, timedelta, timezone

from app.modules.assistant.prompts.system import build_agent_instructions
from app.modules.planning.application.planning_schemas import TimeRange
from app.modules.planning.application.task_scheduling_schemas import TaskPlanningWindow

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 3, 14, 30, tzinfo=TZ)


def _range(start_hour: int, end_hour: int) -> TimeRange:
    return TimeRange(
        start_at=datetime(2026, 12, 4, start_hour, tzinfo=TZ),
        end_at=datetime(2026, 12, 4, end_hour, tzinfo=TZ),
    )


def _planning(*slots: TimeRange) -> TaskPlanningWindow:
    return TaskPlanningWindow(window=_range(0, 23), availability=tuple(slots))


def test_instructions_include_server_time_window_and_availability():
    text = build_agent_instructions(_planning(_range(9, 12), _range(14, 18)), now=NOW)

    assert "当前服务端时间（用户时区）：2026-12-03T14:30:00+08:00" in text
    assert "2026-12-04T00:00:00+08:00 ~ 2026-12-04T23:00:00+08:00" in text
    assert "2026-12-04T09:00:00+08:00 ~ 2026-12-04T12:00:00+08:00" in text
    assert "2026-12-04T14:00:00+08:00 ~ 2026-12-04T18:00:00+08:00" in text


def test_instructions_do_not_ask_timezone_for_resolved_context():
    text = build_agent_instructions(_planning(_range(9, 12)), now=NOW)

    assert "不要反问用户使用哪个时区" in text
    assert "不要静默忽略用户的指定" in text
    assert "在用户确认前不要调用 create_tasks" in text
    assert "也不要自行修改工具参数里的窗口或可用时间" in text


def test_instructions_state_update_capability_boundary():
    text = build_agent_instructions(_planning(_range(9, 12)), now=NOW)

    assert "不支持修改、改期或取消已有任务" in text
    assert "引导用户到工作台的任务列表或日历中修改" in text
    assert "不要把「重新创建」当作修改的替代方案默认建议给用户" in text


def test_instructions_without_availability_fall_back_to_window():
    text = build_agent_instructions(_planning(), now=NOW)

    assert "未提供可用时间偏好，使用整个排程窗口" in text
