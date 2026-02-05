import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.storage import storage
from app.cache import cache


@pytest.fixture(autouse=True)
def reset_state():
    """Reset storage and cache before each test."""
    storage._data.clear()
    storage._keys.clear()
    cache.clear()
    cache._metrics.hits = 0
    cache._metrics.misses = 0
    yield


@pytest.fixture
def client():
    return TestClient(app)


class TestCaching:
    def test_cache_miss_on_first_request(self, client):
        """Test that first request results in cache miss."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        response = client.get("/api/prices/bitcoin")

        assert response.status_code == 200
        assert response.headers.get("X-Cache") == "MISS"

    def test_cache_hit_on_second_request(self, client):
        """Test that subsequent requests hit the cache."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        client.get("/api/prices/bitcoin")
        response = client.get("/api/prices/bitcoin")

        assert response.status_code == 200
        assert response.headers.get("X-Cache") == "HIT"

    def test_cache_invalidation_on_new_data(self, client):
        """Test that cache is invalidated when new data is added."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        client.get("/api/prices/bitcoin")
        response1 = client.get("/api/prices/bitcoin")
        assert response1.headers.get("X-Cache") == "HIT"

        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 68000,
            "timestamp": "2024-01-15T11:00:00Z",
            "source": "a",
        })

        response2 = client.get("/api/prices/bitcoin")
        assert response2.headers.get("X-Cache") == "MISS"
        assert response2.json()["price"] == 68000

    def test_cache_metrics_tracked(self, client):
        """Test that cache metrics are properly tracked."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        client.get("/api/prices/bitcoin")
        client.get("/api/prices/bitcoin")
        client.get("/api/prices/bitcoin")

        metrics = cache.get_metrics()
        assert metrics.misses == 1
        assert metrics.hits == 2
        assert metrics.hit_rate == pytest.approx(2 / 3, rel=0.01)
