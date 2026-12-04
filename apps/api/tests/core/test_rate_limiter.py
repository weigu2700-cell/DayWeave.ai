import pytest

from app.infrastructure.rate_limit import fixed_window as rate_limiter_module
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter


class FakeTime:
    def __init__(self, start: float) -> None:
        self.now = start

    def monotonic(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = FakeTime(1000.0)
    monkeypatch.setattr(rate_limiter_module, "time", fake)
    return fake


def test_new_key_starts_window_with_count_one(clock):
    limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=10)

    assert limiter.allow("a") is True
    window = limiter._windows["a"]
    assert window.window_start == 1000.0
    assert window.count == 1


def test_allows_up_to_limit_then_rejects(clock):
    limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=10)

    assert [limiter.allow("a") for _ in range(3)] == [
        True,
        True,
        False,
    ]


def test_keys_have_independent_windows(clock):
    limiter = FixedWindowRateLimiter(max_requests=1, window_seconds=10)

    assert limiter.allow("a") is True
    assert limiter.allow("a") is False
    assert limiter.allow("b") is True
    assert limiter.allow("b") is False


def test_window_not_expired_keeps_counting(clock):
    limiter = FixedWindowRateLimiter(max_requests=3, window_seconds=10)

    assert limiter.allow("a") is True
    assert limiter.allow("a") is True
    clock.advance(9)
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False


def test_expired_window_is_replaced_and_allows_again(clock):
    limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=10)

    assert limiter.allow("a") is True
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False

    clock.advance(10)

    assert limiter.allow("a") is True
    window = limiter._windows["a"]
    assert window.window_start == 1010.0
    assert window.count == 1
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False


def test_expired_window_does_not_affect_other_keys(clock):
    limiter = FixedWindowRateLimiter(max_requests=1, window_seconds=10)

    assert limiter.allow("a") is True
    clock.advance(10)
    assert limiter.allow("b") is True

    assert limiter.allow("a") is True
    assert limiter.allow("b") is False


def test_cleanup_expired_removes_only_expired_windows(clock):
    limiter = FixedWindowRateLimiter(
        max_requests=2,
        window_seconds=10,
        cleanup_interval=1000,
    )

    assert limiter.allow("a") is True
    clock.advance(5)
    assert limiter.allow("b") is True
    clock.advance(6)

    limiter._cleanup_expired(1011.0)

    assert "a" not in limiter._windows
    assert "b" in limiter._windows


def test_cleanup_runs_at_configured_interval(clock):
    limiter = FixedWindowRateLimiter(
        max_requests=1,
        window_seconds=10,
        cleanup_interval=20,
    )
    calls: list[float] = []
    original_cleanup = limiter._cleanup_expired

    def spy(now):
        calls.append(now)
        original_cleanup(now)

    limiter._cleanup_expired = spy

    limiter.allow("a")
    assert calls == [1000.0]

    clock.advance(5)
    limiter.allow("b")
    assert calls == [1000.0]

    clock.advance(15)
    limiter.allow("c")
    assert calls == [1000.0, 1020.0]
    assert limiter._last_cleanup_at == 1020.0


def test_max_keys_caps_window_count(clock):
    limiter = FixedWindowRateLimiter(
        max_requests=1,
        window_seconds=100,
        max_keys=2,
        cleanup_interval=1000,
    )

    assert limiter.allow("a") is True
    assert limiter.allow("b") is True
    assert limiter.allow("c") is True

    assert len(limiter._windows) == 2
    assert "c" in limiter._windows


def test_max_keys_frees_expired_slots(clock):
    limiter = FixedWindowRateLimiter(
        max_requests=1,
        window_seconds=10,
        max_keys=2,
        cleanup_interval=1000,
    )

    assert limiter.allow("a") is True
    clock.advance(20)
    assert limiter.allow("b") is True
    assert limiter.allow("c") is True

    assert set(limiter._windows) == {"b", "c"}
