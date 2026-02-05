from fastapi import FastAPI

from app.cache import cache
from app.middleware import LoggingMiddleware, RateLimitMiddleware
from app.routes import health, prices, stats, websocket
from app.storage import storage

storage.register_callback(cache.invalidate_asset)

app = FastAPI(
    title="Chaos AI Market Data API",
    description="REST API service for cryptocurrency price data management",
    version="1.0.0",
)

app.add_middleware(LoggingMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=100)

app.include_router(prices.router)
app.include_router(stats.router)
app.include_router(health.router)
app.include_router(websocket.router)


@app.get("/", include_in_schema=False)
async def root():
    """Root endpoint with API information."""
    return {
        "service": "Chaos AI Market Data API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
