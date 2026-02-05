from datetime import datetime
from typing import Optional, Union

from fastapi import APIRouter, HTTPException, Query, Response

from app.cache import Cache, cache
from app.models import (
    BatchIngestionResponse,
    BatchPriceRequest,
    PriceData,
    PriceListResponse,
    PriceResponse,
)
from app.storage import storage

router = APIRouter(prefix="/api/prices", tags=["prices"])


def set_cache_header(response: Response, hit: bool) -> None:
    """Set the X-Cache header on the response."""
    response.headers["X-Cache"] = "HIT" if hit else "MISS"


@router.post("", response_model=PriceResponse, status_code=201)
async def ingest_price(data: PriceData, response: Response):
    """
    Ingest a single price data point.

    - Validates input data
    - Handles duplicates gracefully (returns existing record with 200)
    - Invalidates cache for the asset
    """
    is_new, record = storage.add_price(
        asset=data.asset,
        price=data.price,
        timestamp=data.timestamp,
        source=data.source,
    )

    if not is_new:
        response.status_code = 200

    return PriceResponse(
        asset=record.asset,
        price=record.price,
        timestamp=record.timestamp,
        source=record.source,
    )


@router.post("/batch", response_model=BatchIngestionResponse)
async def ingest_prices_batch(data: BatchPriceRequest):
    """
    Ingest multiple price data points in a single request.

    - Accepts up to 1000 prices
    - Processes atomically
    - Returns count of accepted and duplicate records
    """
    records = [
        {
            "asset": p.asset,
            "price": p.price,
            "timestamp": p.timestamp,
            "source": p.source,
        }
        for p in data.prices
    ]

    accepted, duplicates = storage.add_prices_batch(records)

    return BatchIngestionResponse(
        accepted=accepted,
        duplicates=duplicates,
        total=len(data.prices),
    )


@router.get("/{asset}", response_model=Union[PriceResponse, PriceListResponse])
async def get_prices(
    asset: str,
    response: Response,
    from_ts: Optional[datetime] = Query(None, alias="from", description="Start timestamp (ISO 8601)"),
    to_ts: Optional[datetime] = Query(None, alias="to", description="End timestamp (ISO 8601)"),
):
    """
    Get price data for an asset.

    - Without time params: returns the latest price
    - With from/to params: returns all prices in the range
    """
    asset = asset.lower().strip()

    if not storage.asset_exists(asset):
        raise HTTPException(status_code=404, detail=f"Asset '{asset}' not found")

    if from_ts is None and to_ts is None:
        cache_params = None
        hit, cached = cache.get("latest", asset, cache_params)

        if hit:
            set_cache_header(response, True)
            return cached

        record = storage.get_latest(asset)
        if record is None:
            raise HTTPException(status_code=404, detail=f"No price data for asset '{asset}'")

        result = PriceResponse(
            asset=record.asset,
            price=record.price,
            timestamp=record.timestamp,
            source=record.source,
        )

        cache.set("latest", asset, result, ttl=Cache.DEFAULT_TTL_LATEST, params=cache_params)
        set_cache_header(response, False)
        return result

    if from_ts and to_ts and from_ts > to_ts:
        raise HTTPException(status_code=400, detail="'from' timestamp must be before 'to' timestamp")

    cache_params = {"from": str(from_ts), "to": str(to_ts)}
    hit, cached = cache.get("range", asset, cache_params)

    if hit:
        set_cache_header(response, True)
        return cached

    records = storage.get_range(asset, from_ts, to_ts)

    result = PriceListResponse(
        asset=asset,
        count=len(records),
        prices=[
            PriceResponse(
                asset=r.asset,
                price=r.price,
                timestamp=r.timestamp,
                source=r.source,
            )
            for r in records
        ],
    )

    cache.set("range", asset, result, ttl=Cache.DEFAULT_TTL_LATEST, params=cache_params)
    set_cache_header(response, False)
    return result
