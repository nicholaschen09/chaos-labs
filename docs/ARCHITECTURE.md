# Architecture Diagram

Place your architecture diagram image here as `architecture.png`.

## Text-based Architecture Overview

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

## Request Flow

1. Request enters through middleware stack (logging → rate limiting)
2. Route handler validates input with Pydantic models
3. For reads: Check cache first, return if HIT
4. Query storage layer with thread-safe access
5. Cache the result with appropriate TTL
6. Return response with cache status header

## Data Flow for Writes

1. Validate input data
2. Check for duplicates in storage
3. Insert into sorted list (by timestamp)
4. Trigger callbacks: cache invalidation + WebSocket broadcast
5. Return success response
