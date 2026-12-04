import time
from dataclasses import dataclass


@dataclass
class RateLimiter:
    window_start: float
    count: int


class FixedWindowRateLimiter:

    def __init__(
            self,
            max_requests: int,
            window_seconds: int,
            max_keys: int = 10_000,
            cleanup_interval: float = 60.0,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self.cleanup_interval = cleanup_interval
        self._windows: dict[str, RateLimiter] = {}
        self._last_cleanup_at = 0.0

    def _cleanup_expired(self, now: float) -> None:
        expired_keys = [
            key
            for key, window in self._windows.items()
            if now - window.window_start >= self.window_seconds
        ]
        for key in expired_keys:
            del self._windows[key]

    def allow(self, key: str) -> bool:
        now = time.monotonic()

        if now - self._last_cleanup_at >= self.cleanup_interval:
            self._cleanup_expired(now)
            self._last_cleanup_at = now

        window = self._windows.get(key)

        if (
                window is None
                or now - window.window_start >= self.window_seconds
        ):
            if (
                    key not in self._windows
                    and len(self._windows) >= self.max_keys
            ):
                # 先清理过期窗口腾出槽位，仍满时淘汰最早插入的窗口。
                self._cleanup_expired(now)
                if len(self._windows) >= self.max_keys and self._windows:
                    del self._windows[next(iter(self._windows))]

            self._windows[key] = RateLimiter(
                window_start=now,
                count=1,
            )
            return True

        if window.count >= self.max_requests:
            return False

        window.count += 1
        return True
