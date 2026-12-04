from dataclasses import dataclass
from uuid import UUID

from app.modules.planning.domain.engine.models import SchedulingPlan, SchedulingPolicy, TimeRange


@dataclass(frozen=True, slots=True)
class AutoSchedulingRequest:
    """调用方提供排程范围，执行时刻由 Service 获取。"""

    window: TimeRange
    availability: tuple[TimeRange, ...]
    policy: SchedulingPolicy = SchedulingPolicy()

    def __post_init__(self) -> None:
        object.__setattr__(self, "availability", tuple(self.availability))


@dataclass(frozen=True, slots=True)
class AutoSchedulingResult:
    """直接复用规划器结果；partial / unscheduled 是正常业务结果。"""

    plan: SchedulingPlan
    persisted_block_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "persisted_block_ids", tuple(self.persisted_block_ids)
        )
