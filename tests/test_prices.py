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


class TestPriceIngestion:
    def test_ingest_single_price(self, client):
        """Test successful single price ingestion."""
        data = {
            "asset": "bitcoin",
            "price": 67432.50,
            "timestamp": "2024-01-15T10:30:00Z",
            "source": "exchange_a",
        }
        response = client.post("/api/prices", json=data)

        assert response.status_code == 201
        result = response.json()
        assert result["asset"] == "bitcoin"
        assert result["price"] == 67432.5
        assert result["source"] == "exchange_a"

    def test_ingest_duplicate_returns_existing(self, client):
        """Test that duplicate submissions return 200 with existing data."""
        data = {
            "asset": "ethereum",
            "price": 2500.00,
            "timestamp": "2024-01-15T10:30:00Z",
            "source": "exchange_a",
        }

        response1 = client.post("/api/prices", json=data)
        assert response1.status_code == 201

        response2 = client.post("/api/prices", json=data)
        assert response2.status_code == 200
        assert response2.json() == response1.json()

    def test_ingest_validation_error_missing_field(self, client):
        """Test validation error for missing required field."""
        data = {
            "asset": "bitcoin",
            "price": 67432.50,
        }
        response = client.post("/api/prices", json=data)

        assert response.status_code == 422
        assert "timestamp" in response.text.lower()

    def test_ingest_validation_error_negative_price(self, client):
        """Test validation error for negative price."""
        data = {
            "asset": "bitcoin",
            "price": -100,
            "timestamp": "2024-01-15T10:30:00Z",
            "source": "exchange_a",
        }
        response = client.post("/api/prices", json=data)

        assert response.status_code == 422

    def test_ingest_batch_prices(self, client):
        """Test batch price ingestion."""
        data = {
            "prices": [
                {
                    "asset": "bitcoin",
                    "price": 67000,
                    "timestamp": "2024-01-15T10:00:00Z",
                    "source": "exchange_a",
                },
                {
                    "asset": "bitcoin",
                    "price": 67100,
                    "timestamp": "2024-01-15T10:01:00Z",
                    "source": "exchange_a",
                },
                {
                    "asset": "ethereum",
                    "price": 2500,
                    "timestamp": "2024-01-15T10:00:00Z",
                    "source": "exchange_b",
                },
            ]
        }
        response = client.post("/api/prices/batch", json=data)

        assert response.status_code == 200
        result = response.json()
        assert result["accepted"] == 3
        assert result["duplicates"] == 0
        assert result["total"] == 3


class TestPriceQueries:
    def test_get_latest_price(self, client):
        """Test getting the latest price for an asset."""
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67000,
            "timestamp": "2024-01-15T10:00:00Z",
            "source": "exchange_a",
        })
        client.post("/api/prices", json={
            "asset": "bitcoin",
            "price": 67500,
            "timestamp": "2024-01-15T11:00:00Z",
            "source": "exchange_a",
        })

        response = client.get("/api/prices/bitcoin")

        assert response.status_code == 200
        result = response.json()
        assert result["price"] == 67500

    def test_get_price_not_found(self, client):
        """Test 404 for non-existent asset."""
        response = client.get("/api/prices/nonexistent")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_get_price_range(self, client):
        """Test getting prices within a time range."""
        client.post("/api/prices/batch", json={
            "prices": [
                {"asset": "bitcoin", "price": 67000, "timestamp": "2024-01-15T10:00:00Z", "source": "a"},
                {"asset": "bitcoin", "price": 67100, "timestamp": "2024-01-15T11:00:00Z", "source": "a"},
                {"asset": "bitcoin", "price": 67200, "timestamp": "2024-01-15T12:00:00Z", "source": "a"},
            ]
        })

        response = client.get(
            "/api/prices/bitcoin",
            params={"from": "2024-01-15T10:30:00Z", "to": "2024-01-15T12:30:00Z"}
        )

        assert response.status_code == 200
        result = response.json()
        assert result["count"] == 2
        assert len(result["prices"]) == 2
