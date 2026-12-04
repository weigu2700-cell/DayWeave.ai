import logging
from uuid import UUID

from app.modules.planning.application.create_tasks_models import (
    CreateTaskCommand,
    CreateTasksAndScheduleRequest,
    CreateTasksAndScheduleResult,
    TaskCreationOutcome,
    TaskCreationState,
)
from app.core.exceptions import (
    InvalidTaskTimeError,
    ScheduleConflictError,
    TaskNotFoundError,
    TaskCreateIdempotencyConflictError,
)
from app.modules.planning.application.scheduling_protocol import SchedulingOperations
from app.modules.tasks.application.task_protocol import TaskOperations

logger = logging.getLogger(__name__)


class CreateTasksAndSchedule:
    """逐个提交任务创建，全部成功后统一排程。

    创建与排程各用 Service 自己的短事务。已知业务失败才记为确定失败；
    其他异常（包括提交后响应丢失）一律记为 unknown，并保留原始命令，
    以便确认原操作结果后重放，而不是标记为失败或重复创建。
    """

    def __init__(
        self,
        *,
        tasks: TaskOperations,
        scheduling: SchedulingOperations,
    ) -> None:
        self.tasks = tasks
        self.scheduling = scheduling

    async def __call__(
        self, request: CreateTasksAndScheduleRequest
    ) -> CreateTasksAndScheduleResult:
        creations: list[TaskCreationOutcome] = []
        created_ids: list[UUID] = []

        for command in request.commands:
            try:
                snapshot = await self.tasks.create_task_idempotently(
                    data=command.data,
                    user_id=request.user_id,
                    idempotency_key=command.idempotency_key,
                    request_hash=command.request_hash,
                )
                task_id = UUID(str(snapshot["id"]))
            except TaskCreateIdempotencyConflictError as exc:
                return self._stopped(
                    request, creations, command, "failed", str(exc), "idempotency_conflict",
                )
            except InvalidTaskTimeError as exc:
                return self._stopped(
                    request, creations, command, "failed", str(exc), "invalid_task_time",
                )
            except Exception as exc:
                logger.warning("任务创建结果待确认，异常类型 %s", type(exc).__name__)
                # 写入结果未知：保留原始参数与幂等键。
                return self._stopped(
                    request, creations, command, "unknown", str(exc)
                )

            creations.append(
                TaskCreationOutcome(command, task_id, "created")
            )
            created_ids.append(task_id)

        if not created_ids or request.planning_request is None:
            return CreateTasksAndScheduleResult(
                status="completed",
                creations=tuple(creations),
                scheduling_reason="no_planning_window" if created_ids else None,
            )

        try:
            result = await self.scheduling.auto_schedule_tasks(
                user_id=request.user_id,
                task_ids=tuple(created_ids),
                planning_request=request.planning_request,
            )
        except (ScheduleConflictError, TaskNotFoundError) as exc:
            logger.info("任务已创建，排程已拒绝，异常类型 %s", type(exc).__name__)
            return CreateTasksAndScheduleResult(
                status="stopped_on_failure",
                creations=tuple(creations),
                scheduling_state="failed",
                scheduling_reason="scheduling_conflict" if isinstance(exc, ScheduleConflictError) else "task_unavailable",
            )
        except Exception as exc:
            logger.warning("任务已创建，排程结果待确认，异常类型 %s", type(exc).__name__)
            return CreateTasksAndScheduleResult(
                status="unknown",
                creations=tuple(creations),
                scheduling_state="unknown",
                scheduling_reason="scheduling_result_unknown",
                detail=str(exc),
            )

        return CreateTasksAndScheduleResult(
            status="completed",
            creations=tuple(creations),
            scheduling=result,
            scheduling_state="succeeded",
        )

    def _stopped(
        self,
        request: CreateTasksAndScheduleRequest,
        creations: list[TaskCreationOutcome],
        command: CreateTaskCommand,
        state: TaskCreationState,
        error: str,
        reason: str | None = None,
    ) -> CreateTasksAndScheduleResult:
        creations.append(TaskCreationOutcome(command, None, state, error, reason))
        index = len(creations)
        creations.extend(
            TaskCreationOutcome(pending, None, "not_attempted")
            for pending in request.commands[index:]
        )
        return CreateTasksAndScheduleResult(
            status="stopped_on_failure" if state == "failed" else "unknown",
            creations=tuple(creations),
            detail=error,
        )
