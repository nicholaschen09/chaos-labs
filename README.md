# Chaos AI Market Data API

A REST API service for managing cryptocurrency price data with caching, efficient querying, and robust error handling.

## Features

- **Price Ingestion**: Single and batch price data submission with validation
- **Price Queries**: Latest price and time-range queries with efficient lookups
- **Statistics**: Aggregated stats (high, low, average, change %) over configurable windows
- **Caching**: TTL-based caching with automatic invalidation on new data
- **WebSocket**: Real-time price streaming for subscribed assets
- **Rate Limiting**: 100 requests/minute per IP with sliding window
- **Health Monitoring**: Service health, uptime, and cache metrics

## Quick Start

### Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the server
uvicorn app.main:app --reload

# Run tests
pytest tests/ -v
```

### Docker

```bash
# Build the image
docker build -t chaos-market-api .

# Run the container
docker run -p 8000:8000 chaos-market-api
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

---

## API Documentation

### Data Ingestion

#### POST /api/prices
Ingest a single price data point.

```bash
curl -X POST http://localhost:8000/api/prices \
  -H "Content-Type: application/json" \
  -d '{
    "asset": "bitcoin",
    "price": 67432.50,
    "timestamp": "2024-01-15T10:30:00Z",
    "source": "exchange_a"
  }'
```

**Response (201 Created):**
```json
{
  "asset": "bitcoin",
  "price": 67432.5,
  "timestamp": "2024-01-15T10:30:00Z",
  "source": "exchange_a"
}
```

**Duplicate Handling**: Returns `200 OK` with the existing record if the same (asset, timestamp, source) combination exists.

#### POST /api/prices/batch
Ingest multiple price data points (up to 1000).

```bash
curl -X POST http://localhost:8000/api/prices/batch \
  -H "Content-Type: application/json" \
  -d '{
    "prices": [
      {"asset": "bitcoin", "price": 67000, "timestamp": "2024-01-15T10:00:00Z", "source": "exchange_a"},
      {"asset": "bitcoin", "price": 67100, "timestamp": "2024-01-15T10:01:00Z", "source": "exchange_a"},
      {"asset": "ethereum", "price": 2500, "timestamp": "2024-01-15T10:00:00Z", "source": "exchange_b"}
    ]
  }'
```

**Response:**
```json
{
  "accepted": 3,
  "duplicates": 0,
  "total": 3
}
```

---

### Price Queries

#### GET /api/prices/{asset}
Get the latest price for an asset.

```bash
curl http://localhost:8000/api/prices/bitcoin
```

**Response:**
```json
{
  "asset": "bitcoin",
  "price": 67432.5,
  "timestamp": "2024-01-15T10:30:00Z",
  "source": "exchange_a"
}
```

#### GET /api/prices/{asset}?from=&to=
Get prices within a time range.

```bash
curl "http://localhost:8000/api/prices/bitcoin?from=2024-01-15T10:00:00Z&to=2024-01-15T12:00:00Z"
```

**Response:**
```json
{
  "asset": "bitcoin",
  "count": 5,
  "prices": [
    {"asset": "bitcoin", "price": 67000, "timestamp": "2024-01-15T10:00:00Z", "source": "exchange_a"},
    {"asset": "bitcoin", "price": 67100, "timestamp": "2024-01-15T10:30:00Z", "source": "exchange_a"}
  ]
}
```

---

### Statistics

#### GET /api/prices/{asset}/stats
Get aggregated statistics for an asset.

```bash
curl "http://localhost:8000/api/prices/bitcoin/stats?window=24h"
```

**Query Parameters:**
- `window`: Time window - `1h`, `6h`, `24h` (default), or `7d`

**Response:**
```json
{
  "asset": "bitcoin",
  "window": "24h",
  "high": 68100.00,
  "low": 66200.00,
  "average": 67150.25,
  "change_percent": 2.1,
  "data_points": 1440
}
```

---

### Health

#### GET /health
Get service health status and metrics.

```bash
curl http://localhost:8000/health
```

**Response:**
```json
{
  "status": "healthy",
  "uptime_seconds": 3600.5,
  "total_requests": 15420,
  "cache_hit_rate": 0.7532,
  "assets_tracked": 12
}
```

---

### WebSocket

#### WS /ws/prices/{asset}
Real-time price streaming via WebSocket.

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/prices/bitcoin');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Price update:', data);
};

// Send ping to keep connection alive
ws.send(JSON.stringify({type: 'ping'}));
```

**Message Types:**
- `initial`: Sent on connection with latest price
- `price_update`: Sent when new price data is ingested
- `pong`: Response to ping
- `error`: Error message

---

## Response Headers

| Header | Description |
|--------|-------------|
| `X-Cache` | `HIT` or `MISS` - indicates cache status |
| `X-Response-Time` | Request processing time in ms |
| `X-RateLimit-Limit` | Maximum requests per minute |
| `X-RateLimit-Remaining` | Remaining requests in window |

---

## Error Responses

| Status | Description |
|--------|-------------|
| `400` | Bad request (invalid parameters) |
| `404` | Asset not found |
| `422` | Validation error (invalid input data) |
| `429` | Rate limit exceeded |
| `500` | Internal server error |

**Error Response Format:**
```json
{
  "detail": "Asset 'nonexistent' not found"
}
```

---

## Design Decisions

### Storage
- **In-memory storage** using Python dictionaries with thread-safe access via `threading.RLock`
- Prices stored sorted by timestamp for efficient range queries using binary search (`bisect`)
- Duplicate detection via `(asset, timestamp, source)` tuple stored in a set for O(1) lookups

### Caching Strategy
- **TTL-based caching**: Latest price (5s), Stats (30s)
- **Automatic invalidation**: Cache entries for an asset are cleared when new data is ingested
- **Cache key generation**: MD5 hash of endpoint, asset, and query parameters
- Metrics tracking for hit rate monitoring

### Concurrency
- Thread-safe storage and cache using reentrant locks (`RLock`)
- Async handlers throughout for non-blocking I/O
- WebSocket connection manager handles concurrent subscriptions

### Rate Limiting
- Sliding window algorithm (100 requests/minute per IP)
- Automatic cleanup of expired request timestamps
- Standard rate limit headers in responses

### Validation
- Pydantic models with strict validation
- Asset names normalized to lowercase
- Price validation: positive, max 1 billion, rounded to 8 decimal places

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         FastAPI App                              │
├─────────────────────────────────────────────────────────────────┤
│  Middleware: Logging → Rate Limiting                             │
├─────────────────────────────────────────────────────────────────┤
│                          Routes                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────┐│
│  │   Prices    │  │    Stats    │  │   Health    │  │WebSocket││
│  │  /api/prices│  │/api/../stats│  │   /health   │  │/ws/..   ││
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └────┬────┘│
├─────────┼────────────────┼────────────────┼──────────────┼──────┤
│         │                │                │              │      │
│    ┌────▼────┐      ┌────▼────┐      ┌────▼────┐        │      │
│    │  Cache  │◄─────┤  Cache  │      │ Metrics │        │      │
│    │  Layer  │      │  Layer  │      │         │        │      │
│    └────┬────┘      └────┬────┘      └─────────┘        │      │
│         │                │                              │      │
│    ┌────▼────────────────▼──────────────────────────────▼────┐ │
│    │                   Price Storage                          │ │
│    │  Dict[asset, List[PriceRecord]] sorted by timestamp      │ │
│    │  - Binary search for range queries                       │ │
│    │  - Callback system for cache invalidation & WebSocket    │ │
│    └──────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Request Flow

1. Request enters through middleware stack (logging → rate limiting)
2. Route handler validates input with Pydantic models
3. For reads: Check cache first, return if HIT
4. Query storage layer with thread-safe access
5. Cache the result with appropriate TTL
6. Return response with cache status header

### Data Flow for Writes

1. Validate input data
2. Check for duplicates in storage
3. Insert into sorted list (by timestamp)
4. Trigger callbacks: cache invalidation + WebSocket broadcast
5. Return success response

---

## Improvements with More Time

1. **Persistence**: Add optional SQLite or PostgreSQL backend for data durability
2. **Distributed Cache**: Redis integration for multi-instance deployments
3. **Data Expiration**: Automatic cleanup of old price data (TTL on storage)
4. **Metrics Export**: Prometheus metrics endpoint for monitoring
5. **API Versioning**: `/v1/api/prices` for backwards compatibility
6. **Compression**: Gzip middleware for large responses
7. **Pagination**: Cursor-based pagination for large result sets
8. **Alerting**: WebSocket notifications for price threshold breaches
9. **Testing**: Load testing suite, integration tests with test containers
10. **Documentation**: OpenAPI schema customization, example responses

---

## Project Structure

```
chaos-labs/
├── app/
│   ├── __init__.py
│   ├── main.py           # FastAPI app, middleware setup
│   ├── models.py         # Pydantic models
│   ├── storage.py        # In-memory storage
│   ├── cache.py          # Caching layer
│   ├── middleware.py     # Logging, rate limiting
│   └── routes/
│       ├── prices.py     # Price ingestion & queries
│       ├── stats.py      # Statistics endpoint
│       ├── health.py     # Health check
│       └── websocket.py  # Real-time streaming
├── tests/
│   ├── test_prices.py
│   ├── test_stats.py
│   ├── test_cache.py
│   └── test_health.py
├── docs/
│   └── architecture.png
├── Dockerfile
├── requirements.txt
└── README.md
```
