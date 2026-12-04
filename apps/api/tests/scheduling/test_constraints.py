from datetime import datetime, timezone

from app.modules.planning.domain.engine.intervals import clip_interval


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 23,
        hour, minute,
        tzinfo=timezone.utc,
    )


def test_clip_interval_left_boundary():
    result = clip_interval(
        window_start=dt(9),
        window_end=dt(18),
        busy_start=dt(8),
        busy_end=dt(10),
    )

    assert result == (dt(9), dt(10))
