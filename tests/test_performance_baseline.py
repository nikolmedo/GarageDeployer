"""Performance baseline (Phase 8, Part H).

This is a LIGHT synthetic-load sanity check, NOT a real load-testing framework: it
just confirms the /health path has no gross per-request regression. No new
dependency is added -- it uses the stdlib timer and the FastAPI TestClient.
"""

import time

from fastapi.testclient import TestClient

from garagedeployer.api.main import app

_REQUESTS = 50
_MAX_AVG_MS = 100.0


def test_health_average_latency_under_bound() -> None:
    client = TestClient(app)
    start = time.perf_counter()
    for _ in range(_REQUESTS):
        response = client.get("/health")
        assert response.status_code == 200
    avg_ms = (time.perf_counter() - start) / _REQUESTS * 1000
    assert avg_ms < _MAX_AVG_MS, f"average /health latency {avg_ms:.1f}ms exceeds {_MAX_AVG_MS}ms"
