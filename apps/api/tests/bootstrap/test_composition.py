from contextlib import AbstractAsyncContextManager

import pytest

from app.bootstrap.composition import open_conversation_service
from app.modules.conversations.application.service.conversation_service import (
    ConversationService,
)


class RecordingSessionFactory:
    """记录 Session 开启与关闭的假工厂，不依赖真实数据库。"""

    def __init__(self) -> None:
        self.opened: list[object] = []
        self.closed: list[object] = []

    def __call__(self) -> AbstractAsyncContextManager[object]:
        return _RecordedSessionContext(self)


class _RecordedSessionContext:
    def __init__(self, recorder: RecordingSessionFactory) -> None:
        self._recorder = recorder
        self._session = object()

    async def __aenter__(self) -> object:
        self._recorder.opened.append(self._session)
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        self._recorder.closed.append(self._session)
        # 返回 False 表示不吞掉异常，交由上下文外的代码处理。
        return False


@pytest.mark.asyncio
async def test_opens_and_closes_session_on_normal_exit() -> None:
    """正常进入与退出：Session 被创建并在退出时关闭。"""
    factory = RecordingSessionFactory()

    async with open_conversation_service(factory) as service:
        assert isinstance(service, ConversationService)
        assert service.session is factory.opened[0]
        assert len(factory.opened) == 1
        assert factory.closed == []

    assert len(factory.opened) == 1
    assert factory.closed == factory.opened


@pytest.mark.asyncio
async def test_closes_session_and_propagates_error() -> None:
    """上下文内部抛出异常：Session 仍被关闭，异常正常传播。"""
    factory = RecordingSessionFactory()
    error = RuntimeError("上下文内部异常")

    with pytest.raises(RuntimeError, match="上下文内部异常") as raised:
        async with open_conversation_service(factory):
            raise error

    assert raised.value is error
    assert len(factory.opened) == 1
    assert factory.closed == factory.opened


@pytest.mark.asyncio
async def test_each_factory_call_uses_distinct_session() -> None:
    """连续调用两次工厂：每次使用不同的 Session 实例。"""
    factory = RecordingSessionFactory()

    async with open_conversation_service(factory) as first:
        assert isinstance(first, ConversationService)
    async with open_conversation_service(factory) as second:
        assert isinstance(second, ConversationService)

    assert first is not second
    assert first.session is not second.session
    assert len(factory.opened) == 2
    assert factory.opened[0] is not factory.opened[1]
    assert factory.closed == factory.opened
