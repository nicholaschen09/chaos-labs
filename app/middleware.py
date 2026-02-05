import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from threading import RLock

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class RequestMetrics:
    """Global request metrics."""
    total_requests: int = 0
    _lock: RLock = field(default_factory=RLock)

    def increment(self) -> int:
        with self._lock:
            self.total_requests += 1
            return self.total_requests


request_metrics = RequestMetrics()


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for request/response logging with timing."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_metrics.increment()

        start_time = time.time()
        method = request.method
        path = request.url.path
        client_ip = request.client.host if request.client else "unknown"

        logger.info(f"Request: {method} {path} from {client_ip}")

        response = await call_next(request)

        duration_ms = (time.time() - start_time) * 1000
        logger.info(
            f"Response: {method} {path} -> {response.status_code} ({duration_ms:.2f}ms)"
        )

        response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding window rate limiting middleware."""

    def __init__(self, app, requests_per_minute: int = 100):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.window_size = 60
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._lock = RLock()

    def _cleanup_old_requests(self, ip: str, now: float) -> None:
        """Remove requests outside the sliding window."""
        cutoff = now - self.window_size
        self._requests[ip] = [ts for ts in self._requests[ip] if ts > cutoff]

    def _is_rate_limited(self, ip: str) -> tuple[bool, int]:
        """Check if IP is rate limited. Returns (is_limited, remaining)."""
        now = time.time()

        with self._lock:
            self._cleanup_old_requests(ip, now)
            request_count = len(self._requests[ip])

            if request_count >= self.requests_per_minute:
                return (True, 0)

            self._requests[ip].append(now)
            remaining = self.requests_per_minute - request_count - 1
            return (False, remaining)

    async def dispatch(self, request: Request, call_next) -> Response:
        client_ip = request.client.host if request.client else "unknown"

        is_limited, remaining = self._is_rate_limited(client_ip)

        if is_limited:
            return Response(
                content='{"error": "Rate limit exceeded", "detail": "Too many requests. Please try again later."}',
                status_code=429,
                media_type="application/json",
                headers={
                    "X-RateLimit-Limit": str(self.requests_per_minute),
                    "X-RateLimit-Remaining": "0",
                    "Retry-After": "60",
                },
            )

        response = await call_next(request)

        response.headers["X-RateLimit-Limit"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(remaining)

        return response
