"""Small multi-tenant FastAPI service used by the deployment manifests."""
from __future__ import annotations

import os
import fakeredis
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.rate_limiter import TenantRateLimiter

app = FastAPI(title="saas-infra-reference", version="1.0.0")

# Default in-memory Redis-compatible client keeps local tests hermetic; in Docker/k8s set REDIS_URL.
_redis_client = None


def get_redis():
    global _redis_client
    if _redis_client is None:
        url = os.getenv("REDIS_URL", "")
        if url:
            import redis
            _redis_client = redis.Redis.from_url(url, decode_responses=False)
        else:
            _redis_client = fakeredis.FakeRedis()
    return _redis_client


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": os.getenv("APP_SERVICE_NAME", "saas-app")}


@app.get("/readyz")
def readyz() -> dict[str, bool]:
    # Readiness checks that Redis responds before receiving traffic
    client = get_redis()
    client.ping()
    return {"ready": True}


@app.post("/api/jobs")
def submit_job(request: Request, x_tenant_id: str = Header(default="demo-tenant"), x_user_id: str = Header(default="demo-user")) -> JSONResponse:
    limiter = TenantRateLimiter(get_redis(), limit=int(os.getenv("RATE_LIMIT_PER_MIN", "20")), window_ms=60_000)
    allowed, remaining, retry_after = limiter.allow(x_tenant_id, x_user_id)
    if not allowed:
        raise HTTPException(status_code=429, detail="rate limit exceeded", headers={"Retry-After": str(max(retry_after // 1000, 1))})
    return JSONResponse(status_code=202, content={"queued": True, "tenant": x_tenant_id, "quota_remaining": remaining}, headers={"X-Quota-Remaining": str(remaining)})
