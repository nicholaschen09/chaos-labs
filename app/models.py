from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class PriceData(BaseModel):
    """Input model for price data submission."""
    asset: str = Field(..., min_length=1, max_length=50, description="Asset identifier (e.g., bitcoin)")
    price: float = Field(..., gt=0, description="Price value, must be positive")
    timestamp: datetime = Field(..., description="Price timestamp in ISO 8601 format")
    source: str = Field(..., min_length=1, max_length=100, description="Data source identifier")

    @field_validator("asset")
    @classmethod
    def validate_asset(cls, v: str) -> str:
        v = v.lower().strip()
        if not v.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Asset must be alphanumeric (hyphens and underscores allowed)")
        return v

    @field_validator("source")
    @classmethod
    def validate_source(cls, v: str) -> str:
        return v.strip()

    @field_validator("price")
    @classmethod
    def validate_price(cls, v: float) -> float:
        if v > 1_000_000_000:
            raise ValueError("Price exceeds maximum allowed value")
        return round(v, 8)


class BatchPriceRequest(BaseModel):
    """Request model for batch price ingestion."""
    prices: list[PriceData] = Field(..., min_length=1, max_length=1000)


class PriceResponse(BaseModel):
    """Response model for a single price record."""
    asset: str
    price: float
    timestamp: datetime
    source: str


class PriceListResponse(BaseModel):
    """Response model for multiple price records."""
    asset: str
    count: int
    prices: list[PriceResponse]


class StatsResponse(BaseModel):
    """Response model for price statistics."""
    asset: str
    window: str
    high: float
    low: float
    average: float
    change_percent: float
    data_points: int


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str
    uptime_seconds: float
    total_requests: int
    cache_hit_rate: float
    assets_tracked: int


class BatchIngestionResponse(BaseModel):
    """Response model for batch ingestion results."""
    accepted: int
    duplicates: int
    total: int


class ErrorResponse(BaseModel):
    """Standard error response."""
    error: str
    detail: Optional[str] = None
