from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Callable, Optional


@dataclass
class PriceRecord:
    """Internal storage record for price data."""
    asset: str
    price: float
    timestamp: datetime
    source: str

    @property
    def key(self) -> tuple:
        """Unique key for duplicate detection."""
        return (self.asset, self.timestamp, self.source)


class PriceStorage:
    """Thread-safe in-memory storage for price data."""

    def __init__(self):
        self._lock = RLock()
        self._data: dict[str, list[PriceRecord]] = {}
        self._keys: set[tuple] = set()
        self._on_data_added_callbacks: list[Callable] = []

    def register_callback(self, callback: Callable) -> None:
        """Register a callback to be called when new data is added."""
        if callback not in self._on_data_added_callbacks:
            self._on_data_added_callbacks.append(callback)

    def _notify_data_added(self, asset: str) -> None:
        """Notify all registered callbacks that data was added."""
        for callback in self._on_data_added_callbacks:
            callback(asset)

    def add_price(self, asset: str, price: float, timestamp: datetime, source: str) -> tuple[bool, PriceRecord]:
        """
        Add a price record.
        Returns (is_new, record) tuple. is_new is False if duplicate.
        """
        record = PriceRecord(asset=asset, price=price, timestamp=timestamp, source=source)

        with self._lock:
            if record.key in self._keys:
                existing = self._find_record(asset, timestamp, source)
                return (False, existing)

            self._keys.add(record.key)

            if asset not in self._data:
                self._data[asset] = []

            prices = self._data[asset]
            idx = bisect.bisect_left([p.timestamp for p in prices], timestamp)
            prices.insert(idx, record)

        self._notify_data_added(asset)
        return (True, record)

    def add_prices_batch(self, records: list[dict]) -> tuple[int, int]:
        """
        Add multiple price records atomically.
        Returns (accepted_count, duplicate_count).
        """
        accepted = 0
        duplicates = 0
        added_assets = set()

        with self._lock:
            for data in records:
                record = PriceRecord(
                    asset=data["asset"],
                    price=data["price"],
                    timestamp=data["timestamp"],
                    source=data["source"]
                )

                if record.key in self._keys:
                    duplicates += 1
                    continue

                self._keys.add(record.key)

                if record.asset not in self._data:
                    self._data[record.asset] = []

                prices = self._data[record.asset]
                idx = bisect.bisect_left([p.timestamp for p in prices], record.timestamp)
                prices.insert(idx, record)
                accepted += 1
                added_assets.add(record.asset)

        for asset in added_assets:
            self._notify_data_added(asset)

        return (accepted, duplicates)

    def _find_record(self, asset: str, timestamp: datetime, source: str) -> Optional[PriceRecord]:
        """Find a specific record by key."""
        if asset not in self._data:
            return None
        for record in self._data[asset]:
            if record.timestamp == timestamp and record.source == source:
                return record
        return None

    def get_latest(self, asset: str) -> Optional[PriceRecord]:
        """Get the most recent price for an asset."""
        with self._lock:
            if asset not in self._data or not self._data[asset]:
                return None
            return self._data[asset][-1]

    def get_range(
        self,
        asset: str,
        from_ts: Optional[datetime] = None,
        to_ts: Optional[datetime] = None
    ) -> list[PriceRecord]:
        """Get prices within a time range using binary search."""
        with self._lock:
            if asset not in self._data:
                return []

            prices = self._data[asset]
            if not prices:
                return []

            timestamps = [p.timestamp for p in prices]

            if from_ts is None:
                start_idx = 0
            else:
                start_idx = bisect.bisect_left(timestamps, from_ts)

            if to_ts is None:
                end_idx = len(prices)
            else:
                end_idx = bisect.bisect_right(timestamps, to_ts)

            return prices[start_idx:end_idx]

    def get_stats(self, asset: str, window: str) -> Optional[dict]:
        """Calculate statistics for an asset over a time window."""
        window_map = {
            "1h": timedelta(hours=1),
            "6h": timedelta(hours=6),
            "24h": timedelta(hours=24),
            "7d": timedelta(days=7),
        }

        if window not in window_map:
            return None

        delta = window_map[window]
        now = datetime.now(timezone.utc)
        from_ts = now - delta

        with self._lock:
            if asset not in self._data or not self._data[asset]:
                return None

            prices = self.get_range(asset, from_ts, now)
            if not prices:
                return None

            price_values = [p.price for p in prices]
            high = max(price_values)
            low = min(price_values)
            average = sum(price_values) / len(price_values)

            first_price = prices[0].price
            last_price = prices[-1].price
            if first_price != 0:
                change_percent = ((last_price - first_price) / first_price) * 100
            else:
                change_percent = 0.0

            return {
                "asset": asset,
                "window": window,
                "high": round(high, 2),
                "low": round(low, 2),
                "average": round(average, 2),
                "change_percent": round(change_percent, 2),
                "data_points": len(prices),
            }

    def get_all_assets(self) -> list[str]:
        """Get list of all tracked assets."""
        with self._lock:
            return list(self._data.keys())

    def asset_exists(self, asset: str) -> bool:
        """Check if an asset has any data."""
        with self._lock:
            return asset in self._data and len(self._data[asset]) > 0


storage = PriceStorage()
