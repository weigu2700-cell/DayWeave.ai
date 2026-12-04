import asyncio
import base64
import re
import threading
import time

import pytest

from app.core import security as security_module
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_password_async,
    hash_session_token,
    verify_password,
    verify_password_async,
)


PASSWORD = "DayWeave-Test-Password-2026"


# 1. 哈希结果不等于原始密码，且不含明文
def test_hash_does_not_contain_plain_password():
    hashed = hash_password(PASSWORD)

    assert hashed != PASSWORD
    assert PASSWORD not in hashed


def test_no_plaintext_stored_for_common_passwords():
    for plain in ["123456", "password", "admin", PASSWORD]:
        hashed = hash_password(plain)
        assert plain not in hashed


# 2. 使用 Argon2id，编码格式前缀正确
def test_hash_uses_argon2id_phc_format():
    hashed = hash_password(PASSWORD)

    assert hashed.startswith("$argon2id$")
    assert re.match(
        r"^\$argon2id\$v=19\$m=\d+,t=\d+,p=\d+\$[\w+/]+\$[\w+/]+$",
        hashed,
    )


def test_hash_salt_and_digest_are_base64_encoded():
    hashed = hash_password(PASSWORD)
    parts = hashed.split("$")

    # ["", "argon2id", "v=19", "参数", "salt", "digest"]
    assert len(parts) == 6
    salt, digest = parts[4], parts[5]

    base64.b64decode(salt + "=" * (-len(salt) % 4))
    base64.b64decode(digest + "=" * (-len(digest) % 4))


# 3. 相同密码生成不同哈希（随机盐值）
def test_same_password_produces_different_hashes():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)

    assert first != second


def test_same_password_produces_different_salts():
    first = hash_password(PASSWORD)
    second = hash_password(PASSWORD)

    assert first.split("$")[4] != second.split("$")[4]


# 4. 正确密码验证返回 True
def test_verify_correct_password_returns_true():
    hashed = hash_password(PASSWORD)

    assert verify_password(PASSWORD, hashed) is True


# 5. 错误密码验证返回 False
@pytest.mark.parametrize("wrong", ["", "wrong-password", PASSWORD + "x"])
def test_verify_wrong_password_returns_false(wrong):
    hashed = hash_password(PASSWORD)

    assert verify_password(wrong, hashed) is False


# 6. 同一密码能验证两份不同盐值的哈希
def test_one_password_verifies_two_independently_salted_hashes():
    first_hash = hash_password(PASSWORD)
    second_hash = hash_password(PASSWORD)

    assert first_hash != second_hash
    assert verify_password(PASSWORD, first_hash) is True
    assert verify_password(PASSWORD, second_hash) is True


# 会话令牌：随机性
def test_generated_session_tokens_differ():
    tokens = {generate_session_token() for _ in range(50)}

    assert len(tokens) == 50
    assert all(token for token in tokens)


# 会话令牌摘要：确定性
def test_same_token_produces_same_digest():
    token = generate_session_token()

    assert hash_session_token(token) == hash_session_token(token)


# 会话令牌摘要：格式与不可逆性
def test_session_token_digest_is_64_hex_chars_and_not_plaintext():
    token = generate_session_token()
    digest = hash_session_token(token)

    assert len(digest) == 64
    assert digest != token
    assert re.fullmatch(r"[0-9a-f]{64}", digest)


@pytest.mark.asyncio
async def test_hash_password_async_roundtrip():
    hashed = await hash_password_async(PASSWORD)

    assert hashed != PASSWORD
    assert verify_password(PASSWORD, hashed) is True


@pytest.mark.asyncio
async def test_verify_password_async_results():
    hashed = hash_password(PASSWORD)

    assert await verify_password_async(PASSWORD, hashed) is True
    assert await verify_password_async("wrong-password", hashed) is False


@pytest.mark.asyncio
async def test_async_helpers_use_dedicated_password_limiter(monkeypatch):
    seen: list[object] = []
    real_run_sync = security_module.to_thread.run_sync

    def spy_run_sync(func, *args, limiter=None, **kwargs):
        seen.append(limiter)
        return real_run_sync(func, *args, limiter=limiter, **kwargs)

    monkeypatch.setattr(
        security_module.to_thread, "run_sync", spy_run_sync
    )

    hashed = await hash_password_async(PASSWORD)
    await verify_password_async(PASSWORD, hashed)

    assert seen == [
        security_module.password_limiter,
        security_module.password_limiter,
    ]
    assert security_module.password_limiter.total_tokens == 4


@pytest.mark.asyncio
async def test_password_limiter_caps_concurrent_hashes(monkeypatch):
    lock = threading.Lock()
    state = {"active": 0, "max": 0}

    def blocking_hash(password):
        with lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.02)
        with lock:
            state["active"] -= 1
        return "hashed"

    monkeypatch.setattr(security_module, "hash_password", blocking_hash)

    await asyncio.gather(
        *(hash_password_async(f"pw-{i}") for i in range(8))
    )

    assert 1 <= state["max"] <= 4
