import hashlib
import secrets

from anyio import CapacityLimiter, to_thread
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()

# Argon2id 是 CPU/内存密集型计算，使用独立的并发额度，
# 避免占用 AnyIO 默认线程池额度影响其他阻塞操作。
password_limiter = CapacityLimiter(4)

SESSION_TOKEN_BYTES = 32

def hash_password(password: str) -> str:
    return password_hasher.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hasher.verify(
        plain_password,
        hashed_password,
    )


async def hash_password_async(password: str) -> str:
    return await to_thread.run_sync(
        hash_password,
        password,
        limiter=password_limiter,
    )


async def verify_password_async(
        password: str,
        hashed_password: str,
) -> bool:
    return await to_thread.run_sync(
        verify_password,
        password,
        hashed_password,
        limiter=password_limiter,
    )


def generate_session_token() -> str:
    return secrets.token_urlsafe(SESSION_TOKEN_BYTES)

def hash_session_token(session_token: str) -> str:
    return hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()

DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(SESSION_TOKEN_BYTES)
)