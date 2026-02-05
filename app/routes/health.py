import time

from fastapi import APIRouter

from app.cache import cache
from app.middleware import request_metrics
from app.models import HealthResponse
from app.storage import storage

router = APIRouter(tags=["health"])

start_time = time.time()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Get service health status and metrics.

    Returns:
    - status: Service status ("healthy")
    - uptime_seconds: Time since service started
    - total_requests: Total requests served
    - cache_hit_rate: Cache hit ratio (0.0-1.0)
    - assets_tracked: Number of unique assets with data
    """
    uptime = time.time() - start_time
    cache_metrics = cache.get_metrics()
    assets = storage.get_all_assets()

    return HealthResponse(
        status="healthy",
        uptime_seconds=round(uptime, 2),
        total_requests=request_metrics.total_requests,
        cache_hit_rate=round(cache_metrics.hit_rate, 4),
        assets_tracked=len(assets),
    )
