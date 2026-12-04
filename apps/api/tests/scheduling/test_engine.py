from datetime import datetime, timezone

from app.modules.planning.domain.engine.constraints import find_earliest_slot


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 23,
        hour, minute,
        tzinfo=timezone.utc,
    )


def test_find_earliest_slot_with_constraints():
    free_slots = [
        (dt(9), dt(10)),
        (dt(11), dt(13)),
        (dt(14), dt(16)),
    ]

    result = find_earliest_slot(
        free_slots=free_slots,
        estimated_minutes=90,
        earliest_start_at=dt(11, 30),
        deadline_at=dt(16),
    )

    assert result == (dt(11, 30), dt(13))