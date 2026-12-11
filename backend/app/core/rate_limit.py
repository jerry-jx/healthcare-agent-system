"""限流：登录与敏感接口的滑动窗口限流。Redis 不可用时降级为进程内存窗口。"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from app.core.errors import RateLimitError

# key -> 时间戳队列
_memory_windows: dict[str, deque[float]] = defaultdict(deque)


def _check_memory(key: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    window = _memory_windows[key]
    while window and now - window[0] > window_seconds:
        window.popleft()
    if len(window) >= limit:
        raise RateLimitError("请求过于频繁，请稍后再试")
    window.append(now)


def _check_redis(redis_client, key: str, limit: int, window_seconds: int) -> None:
    import redis as redis_lib

    full_key = f"ratelimit:{key}"
    try:
        pipe = redis_client.pipeline()
        pipe.incr(full_key)
        pipe.expire(full_key, window_seconds, nx=True)
        count = pipe.execute()[0]
        if int(count) > limit:
            raise RateLimitError("请求过于频繁，请稍后再试")
    except redis_lib.RedisError:
        # Redis 故障时降级内存限流，不因缓存层失败阻塞业务
        _check_memory(key, limit, window_seconds)


def check_rate_limit(key: str, limit: int, window_seconds: int = 60, redis_client=None) -> None:
    if redis_client is not None:
        _check_redis(redis_client, key, limit, window_seconds)
    else:
        _check_memory(key, limit, window_seconds)
