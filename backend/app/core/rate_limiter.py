from collections import deque
from collections.abc import Callable
import ipaddress
import math
from threading import Lock
import time

from fastapi import HTTPException, Request, Response, status

from app.core.config import settings


def _is_valid_ip(value: str) -> bool:
    """Return True if value is a valid IPv4 or IPv6 address."""
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _is_trusted_proxy(peer_ip: str) -> bool:
    """Check whether the immediate peer IP belongs to TRUSTED_PROXY_IPS."""
    if not _is_valid_ip(peer_ip):
        return False
    peer_addr = ipaddress.ip_address(peer_ip)
    for entry in settings.trusted_proxy_ip_list:
        try:
            if "/" in entry:
                if peer_addr in ipaddress.ip_network(entry, strict=False):
                    return True
            elif peer_addr == ipaddress.ip_address(entry):
                return True
        except ValueError:
            continue
    return False


def get_client_ip(request: Request) -> str:
    """
    Determine the client IP safely.

    Forwarded headers are ignored unless TRUST_PROXY_HEADERS is enabled AND the
    direct socket peer is in TRUSTED_PROXY_IPS.
    """
    peer_ip = request.client.host if request.client and request.client.host else "unknown"

    if settings.trust_proxy_headers and _is_trusted_proxy(peer_ip):
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            candidate = forwarded_for.split(",")[0].strip()
            if _is_valid_ip(candidate):
                return candidate

        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip and _is_valid_ip(real_ip):
            return real_ip

    return peer_ip


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (bucket, client_ip)."""

    def __init__(self, max_tracked_keys: int = 10_000) -> None:
        self._buckets: dict[tuple[str, str], deque[float]] = {}
        self._lock = Lock()
        self._max_tracked_keys = max_tracked_keys

    def reset(self) -> None:
        """Clear all tracked request timestamps (used for test isolation)."""
        with self._lock:
            self._buckets.clear()

    def _prune_stale_buckets(self, cutoff: float) -> None:
        """Remove completely expired entries to bound memory under IP-spray traffic."""
        stale_keys = [
            key
            for key, timestamps in self._buckets.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._buckets[key]

    def check(
        self,
        bucket: str,
        client_ip: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[bool, int, int]:
        """
        Evaluate and record a request attempt.

        Returns (allowed, retry_after_seconds, remaining_requests).
        """
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)

        with self._lock:
            if len(self._buckets) >= self._max_tracked_keys and key not in self._buckets:
                self._prune_stale_buckets(cutoff)

            timestamps = self._buckets.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= max_requests:
                oldest = timestamps[0]
                retry_after = max(1, math.ceil(window_seconds - (now - oldest)))
                return False, retry_after, 0

            timestamps.append(now)
            remaining = max(0, max_requests - len(timestamps))
            return True, 0, remaining


rate_limiter = SlidingWindowRateLimiter()


def create_rate_limit_dependency(
    bucket: str,
    max_requests_getter: Callable[[], int],
) -> Callable[[Request, Response], None]:
    """Build a FastAPI dependency enforcing a configurable sliding-window rate limit."""

    def _enforce_rate_limit(request: Request, response: Response) -> None:
        if not settings.rate_limit_enabled:
            return

        limit = max(1, int(max_requests_getter()))
        window = max(1, int(settings.rate_limit_window_seconds))
        client_ip = get_client_ip(request)

        allowed, retry_after, remaining = rate_limiter.check(
            bucket=bucket,
            client_ip=client_ip,
            max_requests=limit,
            window_seconds=window,
        )

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Too many requests. Please retry after {retry_after} seconds."
                ),
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(retry_after),
                },
            )

        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)

    return _enforce_rate_limit


rate_limit_chat = create_rate_limit_dependency(
    bucket="chat",
    max_requests_getter=lambda: settings.rate_limit_chat_max_requests,
)

rate_limit_write = create_rate_limit_dependency(
    bucket="write",
    max_requests_getter=lambda: settings.rate_limit_write_max_requests,
)
