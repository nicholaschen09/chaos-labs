import pytest
from datetime import datetime, timedelta, timezone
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


class TestStats:
    def test_get_stats_basic(self, client):
        """Test getting stats returns correct aggregations."""
        now = datetime.now(timezone.utc)
        prices = [
            {"asset": "bitcoin", "price": 66000, "timestamp": (now - timedelta(hours=2)).isoformat(), "source": "a"},
            {"asset": "bitcoin", "price": 67000, "timestamp": (now - timedelta(hours=1)).isoformat(), "source": "a"},
            {"asset": "bitcoin", "price": 68000, "timestamp": now.isoformat(), "source": "a"},
        ]
        client.post("/api/prices/batch", json={"prices": prices})

        response = client.get("/api/prices/bitcoin/stats", params={"window": "24h"})

        assert response.status_code == 200
        result = response.json()
        assert result["asset"] == "bitcoin"
        assert result["window"] == "24h"
        assert result["high"] == 68000
        assert result["low"] == 66000
        assert result["data_points"] == 3
        assert 67000 <= result["average"] <= 67001

    def test_get_stats_invalid_window(self, client):
        """Test error for invalid window parameter."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "a",
        })

        response = client.get("/api/prices/bitcoin/stats", params={"window": "invalid"})

        assert response.status_code == 400
        assert "invalid" in response.json()["detail"].lower()

    def test_get_stats_asset_not_found(self, client):
        """Test 404 for non-existent asset stats."""
        response = client.get("/api/prices/nonexistent/stats")

        assert response.status_code == 404

    def test_stats_change_percent(self, client):
        """Test that change percent is calculated correctly."""
        now = datetime.now(timezone.utc)
        prices = [
            {"asset": "bitcoin", "price": 50000, "timestamp": (now - timedelta(hours=1)).isoformat(), "source": "a"},
            {"asset": "bitcoin", "price": 55000, "timestamp": now.isoformat(), "source": "a"},
        ]
        client.post("/api/prices/batch", json={"prices": prices})

        response = client.get("/api/prices/bitcoin/stats", params={"window": "24h"})

        assert response.status_code == 200
        result = response.json()
        assert result["change_percent"] == 10.0
