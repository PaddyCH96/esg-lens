"""Shared HTTP client — token bucket, tenacity, hishel forced caching.

Replaces the hand-rolled JSON file cache and per-host lock.

- User-Agent read from settings.USER_AGENT.
- Per-host token bucket reading limits from config/sources.yaml.
- Tenacity retries on 429, 500, 502, 503, 504 and network errors.
- Hishel AsyncCacheTransport with persistent SQLite storage.
- Default cache TTL of 24 hours for successful responses.
- Force-refresh requests bypass the local HTTP cache.
- Contact information is not exposed in initialization logs.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import httpx
import structlog
import yaml
from hishel import AsyncSqliteStorage, BaseFilter, FilterPolicy, Response
from hishel.httpx import AsyncCacheTransport
from tenacity import (
    AsyncRetrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from esg_lens.config import CONFIG_DIR, settings


log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Rate limits from config/sources.yaml
# ---------------------------------------------------------------------------

_DEFAULT_RATES: dict[str, float] = {
    "sec.gov": 10,
    "www.sec.gov": 10,
    "data.sec.gov": 10,
    "api.gdeltproject.org": 1,
    "gdelt": 1,
}


def _load_rates() -> dict[str, float]:
    """Load rate limits from sources.yaml, falling back to defaults."""

    sources_path = CONFIG_DIR / "sources.yaml"

    if sources_path.exists():
        try:
            raw = yaml.safe_load(sources_path.read_text()) or {}
            rl = raw.get("rate_limits", {})

            if isinstance(rl, dict) and rl:
                return {
                    str(k): float(v)
                    for k, v in rl.items()
                }

        except Exception as e:
            log.warning(
                "sources_yaml_load_failed",
                error=str(e),
            )

    return dict(_DEFAULT_RATES)


DEFAULT_UNMAPPED_RATE = 1.0


def _get_rate_for_host(
    host: str,
    rates: dict[str, float],
) -> float:
    """Resolve a per-host request rate deterministically.

    Exact matches take priority, followed by the longest
    matching domain suffix and then substring matches.

    Unknown hosts receive a conservative default rate.
    """

    host = (host or "").lower()

    if host in rates:
        return float(rates[host])

    matches = [
        (len(key), float(val))
        for key, val in rates.items()
        if host == key.lower()
        or host.endswith("." + key.lower())
    ]

    if matches:
        return max(matches)[1]

    # Support configuration aliases such as "gdelt".
    loose = [
        (len(key), float(val))
        for key, val in rates.items()
        if key.lower() in host
    ]

    if loose:
        return max(loose)[1]

    log.warning(
        "rate_limit_host_unmapped",
        host=host,
        applied_rate=DEFAULT_UNMAPPED_RATE,
    )

    return DEFAULT_UNMAPPED_RATE


# ---------------------------------------------------------------------------
# Token bucket transport
# ---------------------------------------------------------------------------


class TokenBucketTransport(httpx.AsyncBaseTransport):
    """Asynchronous per-host token bucket rate limiter.

    Tokens replenish at the configured rate per second.
    Requests wait asynchronously when insufficient tokens
    are available.
    """

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport,
        rates: dict[str, float],
        enabled: bool = True,
    ) -> None:

        self.transport = transport
        self.rates = rates
        self.enabled = enabled

        self._buckets: dict[str, dict[str, float]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def handle_async_request(
        self,
        request: httpx.Request,
    ) -> httpx.Response:

        if not self.enabled:
            return await self.transport.handle_async_request(
                request
            )

        host = request.url.host or ""

        async with self._locks.setdefault(
            host,
            asyncio.Lock(),
        ):

            rate = _get_rate_for_host(host, self.rates)

            # Allow at least one immediate request, even
            # when the configured rate is below 1 request/s.
            capacity = max(1.0, rate)

            bucket = self._buckets.setdefault(
                host,
                {
                    "tokens": capacity,
                    "updated": time.monotonic(),
                },
            )

            now = time.monotonic()
            elapsed = now - bucket["updated"]

            bucket["tokens"] = min(
                capacity,
                bucket["tokens"] + elapsed * rate,
            )

            bucket["updated"] = now

            if bucket["tokens"] < 1:

                wait = (1 - bucket["tokens"]) / rate

                if wait > 0:
                    await asyncio.sleep(wait)

                bucket["tokens"] = 0
                bucket["updated"] = time.monotonic()

            else:
                bucket["tokens"] -= 1

        return await self.transport.handle_async_request(
            request
        )

    async def aclose(self) -> None:
        await self.transport.aclose()


# ---------------------------------------------------------------------------
# Hishel caching policy
# ---------------------------------------------------------------------------


class _Only200Filter(BaseFilter[Response]):
    """Allow caching only for successful HTTP 200 responses."""

    def needs_body(self) -> bool:
        return False

    def apply(
        self,
        item: Response,
        body: bytes | None,
    ) -> bool:

        return item.status_code == 200


# ---------------------------------------------------------------------------
# Tenacity retry predicate
# ---------------------------------------------------------------------------

_RETRY_STATUS = {
    429,
    500,
    502,
    503,
    504,
}


def _is_retryable(exc: BaseException) -> bool:
    """Determine whether a failed HTTP request should be retried."""

    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _RETRY_STATUS

    return isinstance(
        exc,
        (
            httpx.RequestError,
            httpx.ConnectError,
            httpx.ReadTimeout,
        ),
    )


# ---------------------------------------------------------------------------
# Environment-aware HTTP transport
# ---------------------------------------------------------------------------


class EnvironmentTransport(httpx.AsyncBaseTransport):
    """Preserve HTTPX environment-based network configuration.

    Supports environment proxy settings, NO_PROXY and
    certificate configuration inside the shared transport
    wrappers.
    """

    def __init__(self):

        self.client = httpx.AsyncClient(
            trust_env=True,
        )

    async def handle_async_request(self, request):

        return await self.client.send(
            request,
            stream=True,
        )

    async def aclose(self):

        await self.client.aclose()


# ---------------------------------------------------------------------------
# Shared asynchronous HTTP client
# ---------------------------------------------------------------------------


class AsyncHttpClient:
    """Shared HTTP client with rate limiting, retries and caching."""

    def __init__(
        self,
        *,
        cache_dir: str | Path | None = None,
        storage: AsyncSqliteStorage | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:

        # SEC EDGAR requires a contact email in the
        # User-Agent header.
        self.user_agent: str = settings.USER_AGENT

        if "@" not in self.user_agent:
            raise ValueError(
                "USER_AGENT must contain a contact email "
                "(SEC EDGAR requirement)"
            )

        # Privacy: confirm configuration without exposing
        # the actual contact email or User-Agent value.
        log.info(
            "http_client_init",
            contact_configured=True,
        )

        # Load provider-specific request limits.
        self._rates = _load_rates()

        # Initialise persistent HTTP cache storage.
        cache_path = (
            Path(cache_dir)
            if cache_dir
            else Path(settings.CACHE_DIR) / "http.sqlite"
        )

        cache_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Cache successful responses for a default
        # duration of 24 hours.
        self._storage: AsyncSqliteStorage = (
            storage
            or AsyncSqliteStorage(
                database_path=cache_path,
                default_ttl=24 * 3600,
            )
        )

        self._policy = FilterPolicy(
            response_filters=[_Only200Filter()],
        )

        # Transport chain:
        #
        # Cache -> Rate limiter -> Network
        #
        # Cache hits do not consume network request tokens.
        inner = transport or EnvironmentTransport()

        self._token_transport = TokenBucketTransport(
            transport=inner,
            rates=self._rates,
            enabled=settings.RATE_LIMIT_ENABLED,
        )

        self._cache_transport = AsyncCacheTransport(
            next_transport=self._token_transport,
            storage=self._storage,
            policy=self._policy,
        )

        # The actual User-Agent is still sent to the
        # external provider. It is simply not logged.
        headers = {
            "User-Agent": settings.USER_AGENT,
            "Accept-Encoding": "gzip, deflate",
        }

        timeout = httpx.Timeout(30.0)

        # Standard client with caching enabled.
        self._cached_client = httpx.AsyncClient(
            transport=self._cache_transport,
            headers=headers,
            timeout=timeout,
            trust_env=False,
        )

        # Force-refresh client bypasses the cache but
        # shares the same rate limiter.
        #
        # Creating a separate rate limiter here would
        # incorrectly give refresh requests an independent
        # request budget.
        self._bypass_client = httpx.AsyncClient(
            transport=self._token_transport,
            headers=headers,
            timeout=timeout,
            trust_env=False,
        )

    async def _request_with_retry(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute an HTTP request with exponential backoff."""

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(5),
            wait=wait_exponential(
                multiplier=1,
                min=2,
                max=10,
            ),
            retry=retry_if_exception(_is_retryable),
            before_sleep=before_sleep_log(
                log,
                log_level=20,
            ),
            reraise=True,
        ):

            with attempt:

                resp = await client.request(
                    method,
                    url,
                    **kwargs,
                )

                resp.raise_for_status()

                return resp

        raise RuntimeError("unreachable")

    async def request(
        self,
        method: str,
        url: str,
        *,
        force_refresh: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute a cached or force-refresh HTTP request."""

        merged: dict[str, str] = {}

        if headers:
            merged.update(headers)

        if force_refresh:

            merged["Cache-Control"] = "no-cache"

            # Bypass the local Hishel cache entirely.
            # Existing cached entries remain unchanged.
            return await self._request_with_retry(
                self._bypass_client,
                method,
                url,
                headers=merged,
                **kwargs,
            )

        return await self._request_with_retry(
            self._cached_client,
            method,
            url,
            headers=merged if merged else None,
            **kwargs,
        )

    async def get(
        self,
        url: str,
        *,
        force_refresh: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute an HTTP GET request."""

        return await self.request(
            "GET",
            url,
            force_refresh=force_refresh,
            headers=headers,
            **kwargs,
        )

    async def post(
        self,
        url: str,
        *,
        force_refresh: bool = False,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute an HTTP POST request."""

        return await self.request(
            "POST",
            url,
            force_refresh=force_refresh,
            headers=headers,
            **kwargs,
        )

    async def aclose(self) -> None:
        """Close HTTP clients and associated resources."""

        await self._cached_client.aclose()
        await self._bypass_client.aclose()

    async def close(self) -> None:
        """Backward-compatible asynchronous close method."""

        await self.aclose()


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_client: AsyncHttpClient | None = None


def get_http_client(**kwargs: Any) -> AsyncHttpClient:
    """Return the shared HTTP client for the current process."""

    global _client

    if _client is None:
        _client = AsyncHttpClient(**kwargs)

    return _client


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------

HttpClient = AsyncHttpClient

# Avoid eager initialization.
# New code should use get_http_client().
http_client = None
