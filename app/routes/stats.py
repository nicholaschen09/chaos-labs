from fastapi import APIRouter, HTTPException, Query, Response

from app.cache import Cache, cache
from app.models import StatsResponse
from app.storage import storage

router = APIRouter(prefix="/api/prices", tags=["stats"])

VALID_WINDOWS = ["1h", "6h", "24h", "7d"]


@router.get("/{asset}/stats", response_model=StatsResponse)
async def get_stats(
    asset: str,
    response: Response,
    window: str = Query("24h", description="Time window for stats (1h, 6h, 24h, 7d)"),
):
    """
    Get aggregated statistics for an asset over a time window.

    Returns:
    - high: Highest price in window
    - low: Lowest price in window
    - average: Mean price in window
    - change_percent: Price change percentage from start to end
    - data_points: Number of data points in window
    """
    asset = asset.lower().strip()

    if window not in VALID_WINDOWS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid window '{window}'. Valid options: {', '.join(VALID_WINDOWS)}",
        )

    if not storage.asset_exists(asset):
        raise HTTPException(status_code=404, detail=f"Asset '{asset}' not found")

    cache_params = {"window": window}
    hit, cached = cache.get("stats", asset, cache_params)

    if hit:
        response.headers["X-Cache"] = "HIT"
        return cached

    stats = storage.get_stats(asset, window)

    if stats is None:
        raise HTTPException(
            status_code=404,
            detail=f"No data available for asset '{asset}' in the specified window",
        )

    result = StatsResponse(**stats)

    cache.set("stats", asset, result, ttl=Cache.DEFAULT_TTL_STATS, params=cache_params)
    response.headers["X-Cache"] = "MISS"

    return result
