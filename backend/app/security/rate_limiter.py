"""Sliding-window API rate limiter backed by Redis with in-memory fallback."""

import time
from collections import defaultdict, deque
from fastapi import HTTPException, Request, status

from app.core.config import get_settings

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None


class RateLimiter:
    """Rate limiter enforcing per-client request budgets."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client = None
        if redis is not None and self._settings.REDIS_URL:
            try:
                client = redis.from_url(self._settings.REDIS_URL, socket_connect_timeout=0.5)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None

    def check(self, key: str, limit: int | None = None, window_seconds: int = 60) -> None:
        """Raise HTTP 429 if request count exceeds limit within window_seconds."""
        max_req = limit or self._settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        now = time.time()

        if self._redis_client is not None:
            try:
                redis_key = f"rl:{key}"
                pipe = self._redis_client.pipeline()
                pipe.zremrangebyscore(redis_key, 0, now - window_seconds)
                pipe.zadd(redis_key, {str(now): now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds)
                _, _, count, _ = pipe.execute()
                if count > max_req:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please retry later.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        dq = self._memory_windows[key]
        cutoff = now - window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_req:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry later.",
            )
        dq.append(now)


rate_limiter = RateLimiter()


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limit per client IP."""
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"ip:{client_ip}")
