import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage import storage
from app.cache import cache
from app.middleware import request_metrics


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


class TestHealth:
    def test_health_endpoint_returns_status(self, client):
        """Test that health endpoint returns healthy status."""
        response = client.get("/health")

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "healthy"
        assert "uptime_seconds" in result
        assert "total_requests" in result
        assert "cache_hit_rate" in result
        assert "assets_tracked" in result

    def test_health_tracks_assets(self, client):
        """Test that health endpoint reports correct asset count."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })
        client.post("/api/prices", json={
            "asset": "ethereum",
            "price": 2500,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        response = client.get("/health")

        assert response.status_code == 200
        result = response.json()
        assert result["assets_tracked"] == 2

    def test_health_reports_cache_hit_rate(self, client):
        """Test that health endpoint reports cache metrics."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "a",
        })

        client.get("/api/prices/bitcoin")
        client.get("/api/prices/bitcoin")

        response = client.get("/health")
        result = response.json()

        assert result["cache_hit_rate"] > 0
