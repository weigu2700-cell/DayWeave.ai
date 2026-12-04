import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from pydantic import RootModel
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.bootstrap.composition import build_task_service
from app.core.config import settings
from app.core.exceptions import InvalidTaskTimeError, TaskCreateIdempotencyConflictError
from app.core.idempotency import build_request_hash
from app.infrastructure.database.models import Task, TaskCreateRequest, User
from app.modules.tasks.infrastructure.task_create_request_repository import TaskCreateRequestRepository
from app.modules.tasks.schema.task_schemas import TaskCreate
from app.modules.tasks.application.service.task_create_request_service import TaskCreateRequestService

REQUEST_HASH = build_request_hash(TaskCreate(title="写周报", estimated_minutes=30))
OTHER_HASH = build_request_hash(TaskCreate(title="写周报", estimated_minutes=45))


def test_request_hash_ignores_json_key_order_and_uses_validated_defaults():
    first = TaskCreate.model_validate_json('{"title":"写周报","estimated_minutes":30}')
    reordered = TaskCreate.model_validate_json(
        '{"allow_split":false,"priority":2,"estimated_minutes":30,"title":"写周报"}'
    )

    assert build_request_hash(first) == build_request_hash(reordered) == REQUEST_HASH
    assert len(REQUEST_HASH) == 64
    assert int(REQUEST_HASH, 16) >= 0


def test_request_hash_sorts_keys_in_nested_request_objects():
    request_model = RootModel[dict[str, dict[str, int]]]
    first = request_model.model_validate_json('{"window":{"start":9,"end":18}}')
    reordered = request_model.model_validate_json('{"window":{"end":18,"start":9}}')

    assert build_request_hash(first) == build_request_hash(reordered)


def test_request_hash_changes_when_business_data_changes():
    assert REQUEST_HASH != OTHER_HASH


async def create_users(session: AsyncSession, *user_ids: UUID) -> None:
    async with session.begin():
        session.add_all([
            User(
                id=user_id,
                display_name="操作记录测试用户",
                email=f"test-{user_id.hex}@example.com",
                password_hash="test-only",
                timezone="UTC",
            )
            for user_id in user_ids
        ])


@pytest.mark.asyncio
async def test_claim_and_lookup_are_scoped_by_user_and_key(session_factory):
    owner_id, other_id = uuid4(), uuid4()
    key, another_key = uuid4(), uuid4()
    async with session_factory() as session:
        await create_users(session, owner_id, other_id)

        async with session.begin():
            repo = TaskCreateRequestRepository(session)
            scope = {"user_id": owner_id, "idempotency_key": key}
            assert await repo.try_claim(**scope, request_hash=REQUEST_HASH) is True
            assert await repo.try_claim(**scope, request_hash=OTHER_HASH) is False

            owner_record = await repo.get_by_key(**scope)
            assert owner_record is not None
            assert owner_record.user_id == owner_id
            assert owner_record.idempotency_key == key
            assert owner_record.request_hash == REQUEST_HASH
            assert owner_record.result is None
            assert owner_record.created_at.tzinfo is not None

            assert await repo.get_by_key(user_id=other_id, idempotency_key=key) is None
            assert await repo.try_claim(user_id=other_id, idempotency_key=key, request_hash=OTHER_HASH) is True
            assert await repo.try_claim(user_id=owner_id, idempotency_key=another_key, request_hash=OTHER_HASH) is True

            other_record = await repo.get_by_key(user_id=other_id, idempotency_key=key)
            assert other_record is not None
            assert other_record.id != owner_record.id
            assert other_record.request_hash == OTHER_HASH
            assert await repo.get_by_key(user_id=other_id, idempotency_key=another_key) is None


@pytest.mark.asyncio
async def test_rolled_back_claim_leaves_no_operation_record(session_factory):
    user_id, key = uuid4(), uuid4()
    scope = {"user_id": user_id, "idempotency_key": key}
    async with session_factory() as session:
        await create_users(session, user_id)
        repo = TaskCreateRequestRepository(session)
        assert await repo.try_claim(**scope, request_hash=REQUEST_HASH) is True
        await session.rollback()

    async with session_factory() as session:
        assert await TaskCreateRequestRepository(session).get_by_key(**scope) is None


@pytest_asyncio.fixture
async def concurrent_claim_setup() -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], UUID]]:
    # A committed user is required for both physical connections to see the foreign key.
    database_url = make_url(settings.database_url)
    if database_url.get_backend_name() != "postgresql" or database_url.database != "dayweave_test":
        raise RuntimeError("操作记录并发测试必须使用 PostgreSQL dayweave_test 数据库")
    engine = create_async_engine(database_url, isolation_level="READ COMMITTED")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    try:
        async with factory() as session:
            await create_users(session, user_id)
        yield factory, user_id
    finally:
        try:
            async with factory.begin() as session:
                await session.execute(delete(Task).where(Task.user_id == user_id))
                await session.execute(delete(User).where(User.id == user_id))
        finally:
            await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("commit_first", [True, False], ids=["first_commits", "first_rolls_back"])
async def test_two_postgres_connections_compete_for_same_claim(concurrent_claim_setup, commit_first):
    factory, user_id = concurrent_claim_setup
    scope = {"user_id": user_id, "idempotency_key": uuid4()}

    async with factory() as first, factory() as second:
        first_pid = await first.scalar(text("select pg_backend_pid()"))
        second_pid = await second.scalar(text("select pg_backend_pid()"))
        assert first_pid != second_pid

        assert await TaskCreateRequestRepository(first).try_claim(**scope, request_hash=REQUEST_HASH) is True
        contender = asyncio.create_task(
            TaskCreateRequestRepository(second).try_claim(**scope, request_hash=OTHER_HASH)
        )
        try:
            # Observe PostgreSQL waiting on A, so a sequential execution cannot pass.
            async with asyncio.timeout(5):
                while True:
                    blockers = await first.scalar(
                        text("select pg_blocking_pids(:pid)"), {"pid": second_pid},
                    )
                    if first_pid in blockers:
                        break
                    assert not contender.done(), "B finished before PostgreSQL observed the lock wait"
                    await asyncio.sleep(0.01)
            assert not contender.done()

            if commit_first:
                await first.commit()
            else:
                await first.rollback()

            assert await asyncio.wait_for(contender, timeout=5) is (not commit_first)
            await second.commit()
        finally:
            if not contender.done():
                contender.cancel()
            await asyncio.gather(contender, return_exceptions=True)

    async with factory() as session:
        record = await TaskCreateRequestRepository(session).get_by_key(**scope)
        assert record is not None
        assert record.request_hash == (REQUEST_HASH if commit_first else OTHER_HASH)


async def operation_counts(session: AsyncSession, *user_ids: UUID) -> tuple[int | None, int | None]:
    return (
        await session.scalar(select(func.count()).select_from(Task).where(Task.user_id.in_(user_ids))),
        await session.scalar(
            select(func.count()).select_from(TaskCreateRequest).where(TaskCreateRequest.user_id.in_(user_ids))
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "expected_counts"),
    [
        ("first", (1, 1)),
        ("same_key_retry", (1, 1)),
        ("same_key_conflict", (1, 1)),
        ("different_key", (2, 2)),
        ("different_user", (2, 2)),
    ],
)
async def test_idempotent_create_scope_and_replays(session_factory, scenario, expected_counts):
    owner_id, other_id, key = uuid4(), uuid4(), uuid4()
    data = TaskCreate(title="写周报", estimated_minutes=30)
    async with session_factory() as session:
        await create_users(session, owner_id, other_id)
        first = await build_task_service(session).create_task_idempotently(data, owner_id, key)
        assert first["title"] == data.title
        assert first["user_id"] == str(owner_id)

    async with session_factory() as session:
        service = build_task_service(session)
        if scenario == "same_key_retry":
            assert await service.create_task_idempotently(data, owner_id, key) == first
        elif scenario == "same_key_conflict":
            changed = data.model_copy(update={"estimated_minutes": 45})
            with pytest.raises(TaskCreateIdempotencyConflictError):
                await service.create_task_idempotently(changed, owner_id, key)
        elif scenario == "different_key":
            second = await service.create_task_idempotently(data, owner_id, uuid4())
            assert second["id"] != first["id"]
        elif scenario == "different_user":
            second = await service.create_task_idempotently(data, other_id, key)
            assert second["id"] != first["id"]
            assert second["user_id"] == str(other_id)

        assert await operation_counts(session, owner_id, other_id) == expected_counts
        operation = await TaskCreateRequestRepository(session).get_by_key(user_id=owner_id, idempotency_key=key)
        assert operation is not None
        assert operation.result == first


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["create_task", "save_result"])
async def test_idempotent_create_rolls_back_task_and_claim_on_failure(session_factory, monkeypatch, failure):
    user_id, key = uuid4(), uuid4()
    data = TaskCreate(title="写周报", estimated_minutes=30)
    async with session_factory() as session:
        await create_users(session, user_id)
        service = build_task_service(session)
        if failure == "create_task":
            insert_task = service._insert_task

            async def verify_claim_before_insert(**kwargs):
                assert await operation_counts(session, user_id) == (0, 1)
                return await insert_task(**kwargs)

            monkeypatch.setattr(service, "_insert_task", verify_claim_before_insert)
            time = datetime(2026, 11, 30, tzinfo=timezone.utc)
            invalid = data.model_copy(update={"earliest_start_at": time, "deadline_at": time})
            with pytest.raises(InvalidTaskTimeError):
                await service.create_task_idempotently(invalid, user_id, key)
        else:
            request_service = service.task_create_request_service
            assert isinstance(request_service, TaskCreateRequestService)
            repository = request_service.repository
            save_result = repository.save_result

            async def fail_after_result_write(**kwargs):
                await save_result(**kwargs)
                assert await operation_counts(session, user_id) == (1, 1)
                raise RuntimeError("result persistence failed")

            monkeypatch.setattr(repository, "save_result", fail_after_result_write)
            with pytest.raises(RuntimeError, match="result persistence failed"):
                await service.create_task_idempotently(data, user_id, key)

    async with session_factory() as session:
        assert await operation_counts(session, user_id) == (0, 0)

    async with session_factory() as session:
        result = await build_task_service(session).create_task_idempotently(data, user_id, key)
        assert result["title"] == data.title
        assert await operation_counts(session, user_id) == (1, 1)


@pytest.mark.asyncio
async def test_idempotent_create_replays_committed_snapshot_after_lost_response(concurrent_claim_setup):
    factory, user_id = concurrent_claim_setup
    key = uuid4()
    data = TaskCreate(title="写周报", estimated_minutes=30)
    async with factory() as session:
        with pytest.raises(ConnectionError, match="response lost"):
            await build_task_service(session).create_task_idempotently(data, user_id, key)
            raise ConnectionError("response lost after commit")

    async with factory.begin() as session:
        record = await TaskCreateRequestRepository(session).get_by_key(user_id=user_id, idempotency_key=key)
        assert record is not None and record.result is not None
        snapshot = record.result
        await session.execute(update(Task).where(Task.user_id == user_id).values(title="后来编辑的标题"))

    async with factory() as session:
        replay = await build_task_service(session).create_task_idempotently(data, user_id, key)
        assert replay == snapshot
        assert replay["title"] == data.title
        assert await operation_counts(session, user_id) == (1, 1)


@pytest.mark.asyncio
async def test_concurrent_idempotent_creates_commit_only_one_task(concurrent_claim_setup, monkeypatch):
    factory, user_id = concurrent_claim_setup
    key = uuid4()
    data = TaskCreate(title="写周报", estimated_minutes=30)
    first_holds_claim = asyncio.Event()
    release_first = asyncio.Event()
    second_entered_claim = asyncio.Event()
    pids: dict[str, int | None] = {}

    async with factory() as first, factory() as second, factory() as observer:
        first_service = build_task_service(first)
        second_service = build_task_service(second)
        first_insert = first_service._insert_task
        request_service = second_service.task_create_request_service
        assert isinstance(request_service, TaskCreateRequestService)
        second_repository = request_service.repository
        second_claim = second_repository.try_claim

        async def pause_first_insert(**kwargs):
            pids["first"] = await first.scalar(text("select pg_backend_pid()"))
            first_holds_claim.set()
            await release_first.wait()
            return await first_insert(**kwargs)

        async def observe_second_claim(**kwargs):
            pids["second"] = await second.scalar(text("select pg_backend_pid()"))
            second_entered_claim.set()
            return await second_claim(**kwargs)

        monkeypatch.setattr(first_service, "_insert_task", pause_first_insert)
        monkeypatch.setattr(second_repository, "try_claim", observe_second_claim)
        first_run = asyncio.create_task(first_service.create_task_idempotently(data, user_id, key))
        second_run: asyncio.Task[dict[str, object]] | None = None
        try:
            async with asyncio.timeout(5):
                await first_holds_claim.wait()
                second_run = asyncio.create_task(second_service.create_task_idempotently(data, user_id, key))
                await second_entered_claim.wait()
                assert pids["first"] != pids["second"]
                while True:
                    blockers = await observer.scalar(
                        text("select pg_blocking_pids(:pid)"), {"pid": pids["second"]},
                    )
                    if pids["first"] in blockers:
                        break
                    assert not second_run.done(), "第二个请求应等待第一个事务释放认领"
                    await asyncio.sleep(0.01)
                release_first.set()
                first_result, second_result = await asyncio.gather(first_run, second_run)
            assert first_result == second_result
            assert await operation_counts(observer, user_id) == (1, 1)
        finally:
            release_first.set()
            pending = [run for run in (first_run, second_run) if run is not None]
            for run in pending:
                if not run.done():
                    run.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
