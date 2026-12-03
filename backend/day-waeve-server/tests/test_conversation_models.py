"""会话与消息实体的元数据约束（不依赖数据库）。"""

from sqlalchemy import CheckConstraint, Text, inspect
from sqlalchemy.dialects.postgresql import JSONB

from app.domain.models import Conversation, Message


def test_conversation_table_shape():
    table = Conversation.__table__
    assert table.name == "conversations"
    assert list(table.columns.keys()) == [
        "id",
        "user_id",
        "title",
        "created_at",
        "updated_at",
    ]

    assert table.c.id.primary_key
    assert table.c.id.default is not None
    assert table.c.id.default.is_callable
    assert [fk.target_fullname for fk in table.c.user_id.foreign_keys] == ["users.id"]
    assert not table.c.user_id.nullable
    assert not table.c.title.nullable

    assert any(index.name == "ix_conversation_user_updated" for index in table.indexes)


def test_message_table_shape():
    table = Message.__table__
    assert table.name == "messages"
    assert list(table.columns.keys()) == [
        "id",
        "conversation_id",
        "role",
        "content",
        "business_result",
        "created_at",
    ]

    assert table.c.id.primary_key
    assert table.c.id.default is not None
    assert table.c.id.default.is_callable
    assert [fk.target_fullname for fk in table.c.conversation_id.foreign_keys] == ["conversations.id"]
    assert not table.c.conversation_id.nullable
    assert isinstance(table.c.content.type, Text)
    assert isinstance(table.c.business_result.type, JSONB)
    assert table.c.business_result.nullable

    assert any(
        isinstance(item, CheckConstraint) and item.name == "ck_message_role"
        for item in table.constraints
    )
    assert any(index.name == "ix_message_conversation_created" for index in table.indexes)


def test_conversation_message_relationship():
    conversation = inspect(Conversation).relationships["messages"]
    message = inspect(Message).relationships["conversation"]

    assert conversation.back_populates == "conversation"
    assert message.back_populates == "messages"
