import pytest
from sqlalchemy import select

from tests.api.test_task_schedule import create_task_with_block, block_statuses
from app.infrastructure.database.models import Task


@pytest.mark.asyncio
async def test_edit_combined_success(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, block_id = await create_task_with_block(factory, user_id)
    response = await client.patch(f"/api/v1/tasks/{task_id}/edit", json={"title": "原子保存", "description": "修改说明", "estimated_minutes": 120})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["task"]["title"] == "原子保存"
    assert body["task"]["description"] == "修改说明"
    assert body["task"]["estimated_minutes"] == 120
    assert body["schedule_invalidated"] is True
    assert body["cancelled_block_ids"] == [str(block_id)]
    assert await block_statuses(factory, task_id) == ["cancelled"]


@pytest.mark.asyncio
async def test_conflict_keeps_title_and_blocks(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id, completed_block=True)
    url = f"/api/v1/tasks/{task_id}"
    before = (await client.get(url)).json()
    response = await client.patch(url + "/edit", json={"title": "不应保存", "estimated_minutes": 120})
    assert response.status_code == 409, response.text
    after = (await client.get(url)).json()
    assert after["title"] == before["title"]
    assert after["estimated_minutes"] == before["estimated_minutes"]
    assert sorted(await block_statuses(factory, task_id)) == ["completed", "scheduled"]


@pytest.mark.asyncio
async def test_late_failure_rolls_back_everything(api_client_ctx, monkeypatch):
    from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id)
    before = (await client.get(f"/api/v1/tasks/{task_id}")).json()

    async def fail(*args, **kwargs):
        raise RuntimeError("模拟更新任务后，取消时间块失败")

    monkeypatch.setattr(TaskTimeBlockRepository, "patch_status", fail)
    with pytest.raises(RuntimeError, match="取消时间块失败"):
        await client.patch(f"/api/v1/tasks/{task_id}/edit", json={"title": "不应提交", "estimated_minutes": 120})
    async with factory() as session:
        task = await session.scalar(select(Task).where(Task.id == task_id))
        assert task.title == before["title"]
        assert task.estimated_minutes == before["estimated_minutes"]
    assert await block_statuses(factory, task_id) == ["scheduled"]


@pytest.mark.asyncio
async def test_basic_only_preserves_schedule_and_null(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id)
    url = f"/api/v1/tasks/{task_id}"
    before = (await client.get(url)).json()
    response = await client.patch(url + "/edit", json={"title": "仅标题", "description": None})
    assert response.status_code == 200, response.text
    assert response.json()["schedule_invalidated"] is False
    assert response.json()["cancelled_block_ids"] == []
    assert response.json()["task"]["deadline_at"] == before["deadline_at"]
    assert response.json()["task"]["description"] is None
    assert await block_statuses(factory, task_id) == ["scheduled"]


@pytest.mark.asyncio
async def test_clear_date_and_noop(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id)
    url = f"/api/v1/tasks/{task_id}/edit"
    response = await client.patch(url, json={"preferred_end_at": None, "deadline_at": None})
    assert response.status_code == 200, response.text
    assert response.json()["task"]["preferred_end_at"] is None
    assert response.json()["task"]["deadline_at"] is None
    response = await client.patch(url, json={"title": "接口时间更新任务"})
    assert response.status_code == 200
    assert response.json()["schedule_invalidated"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{}, {"priority": None}, {"status": "completed"}, {"estimated_minutes": 0}])
async def test_validation(api_client_ctx, payload):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id)
    response = await client.patch(f"/api/v1/tasks/{task_id}/edit", json=payload)
    assert response.status_code == 422, response.text
