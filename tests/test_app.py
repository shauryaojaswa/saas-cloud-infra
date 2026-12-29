import fakeredis
import pytest
from fastapi.testclient import TestClient

from app.main import app, get_redis
from app.rate_limiter import TenantRateLimiter


@pytest.fixture()
def fake_redis(monkeypatch):
    client = fakeredis.FakeRedis()
    monkeypatch.setattr("app.main._redis_client", client)
    return client


def test_healthz_and_readyz(fake_redis):
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").json() == {"ready": True}


def test_rate_limiter_blocks_over_quota_and_isolates_tenants():
    r = fakeredis.FakeRedis()
    clock_val = [1000.0]
    limiter = TenantRateLimiter(r, limit=3, window_ms=60_000, clock=lambda: clock_val[0])

    results = [limiter.allow("tenant-a", "u1")[0] for _ in range(5)]
    assert results == [True, True, True, False, False]

    # Another tenant has independent quota under the same hash slot family
    assert limiter.allow("tenant-b", "u1")[0] is True
    # Window rollover resets quota
    clock_val[0] += 61.0
    assert limiter.allow("tenant-a", "u1")[0] is True


def test_endpoint_returns_429_with_retry_after(fake_redis, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "2")
    with TestClient(app) as client:
        r1 = client.post("/api/jobs", headers={"x-tenant-id": "t1"})
        r2 = client.post("/api/jobs", headers={"x-tenant-id": "t1"})
        r3 = client.post("/api/jobs", headers={"x-tenant-id": "t1"})
        assert r1.status_code == 202 and r1.headers["x-quota-remaining"] == "1"
        assert r2.status_code == 202 and r2.headers["x-quota-remaining"] == "0"
        assert r3.status_code == 429 and "retry-after" in r3.headers
        # Different tenant unaffected
        assert client.post("/api/jobs", headers={"x-tenant-id": "t2"}).status_code == 202
