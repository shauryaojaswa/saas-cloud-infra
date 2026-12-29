"""Tenant-aware fixed-window rate limiter backed by Redis.

Uses a Redis MULTI/EXEC pipeline (INCR + EXPIRE NX + PTTL) with Redis Cluster
hash tags on the tenant key so keys land in one slot and every supported Redis
proxy (including Valkey/ElastiCache and fakeredis in tests) works without Lua.
"""
from __future__ import annotations

import time
from typing import Callable


class TenantRateLimiter:
    def __init__(self, redis_client, limit: int = 20, window_ms: int = 60_000, clock: Callable[[], float] | None = None):
        if limit < 1:
            raise ValueError("limit must be >= 1")
        if window_ms < 100:
            raise ValueError("window_ms must be >= 100")
        self.redis = redis_client
        self.limit = limit
        self.window_ms = window_ms
        self._clock = clock or time.time

    def _key(self, tenant_id: str, user_id: str, window_id: int) -> str:
        # Hash tag {tenant_id} keeps keys for one tenant in the same Redis cluster slot
        return f"rl:{{{tenant_id}}}:u:{user_id}:w:{window_id}"

    def allow(self, tenant_id: str, user_id: str) -> tuple[bool, int, int]:
        """Return (allowed, remaining_quota, retry_after_ms) atomically per window."""
        now_ms = int(self._clock() * 1000)
        window_id = now_ms // self.window_ms
        key = self._key(tenant_id, user_id, window_id)
        pipe = self.redis.pipeline(transaction=True)
        pipe.incr(key)
        # EXPIRE with NX sets the TTL only on the first increment of this window
        pipe.expire(key, self.window_ms // 1000, nx=True)
        pipe.pttl(key)
        current, _expired, ttl = pipe.execute()
        count = int(current)
        retry_after = max(int(ttl), 1)
        if count > self.limit:
            return False, 0, retry_after
        return True, max(self.limit - count, 0), retry_after
