"""Phase 2 HTTP reliability and privacy regression tests."""

import time

import httpx
import pytest
from structlog.testing import capture_logs

from esg_lens.collectors.http import (
    AsyncHttpClient,
    TokenBucketTransport,
    _get_rate_for_host,
    _load_rates,
)
from esg_lens.config import settings


@pytest.mark.asyncio
async def test_initialization_does_not_log_contact_email(tmp_path):
    """Contact details must not appear in initialization logs."""

    with capture_logs() as logs:
        client = AsyncHttpClient(
            cache_dir=tmp_path / "privacy.sqlite"
        )

    try:
        events = [
            entry for entry in logs
            if entry.get("event") == "http_client_init"
        ]

        assert len(events) == 1

        event = events[0]

        assert event.get("contact_configured") is True
        assert "user_agent" not in event
        assert settings.USER_AGENT not in str(event)
        assert "@" not in str(event)

        # Privacy must not remove the actual request header.
        assert (
            client._cached_client.headers["User-Agent"]
            == settings.USER_AGENT
        )

    finally:
        await client.aclose()


def test_gdelt_uses_configured_conservative_rate():
    """GDELT must use the configured 0.2 requests/sec rate."""

    rates = _load_rates()

    assert _get_rate_for_host(
        "api.gdeltproject.org",
        rates,
    ) == pytest.approx(0.2)


def test_sec_uses_configured_rate():
    """SEC subdomains must resolve to the configured rate."""

    rates = _load_rates()

    for host in (
        "www.sec.gov",
        "data.sec.gov",
    ):
        assert _get_rate_for_host(
            host,
            rates,
        ) == pytest.approx(10.0)


@pytest.mark.asyncio
async def test_gdelt_actual_request_spacing():
    """Two GDELT requests at 0.2/s must be spaced by ~5s."""

    timestamps = []

    async def handler(request):
        timestamps.append(time.monotonic())
        return httpx.Response(
            200,
            json={"ok": True},
        )

    transport = TokenBucketTransport(
        transport=httpx.MockTransport(handler),
        rates={"api.gdeltproject.org": 0.2},
    )

    url = "https://api.gdeltproject.org/test"

    try:
        await transport.handle_async_request(
            httpx.Request("GET", url)
        )

        await transport.handle_async_request(
            httpx.Request("GET", url)
        )

        assert len(timestamps) == 2
        assert timestamps[1] - timestamps[0] >= 4.9

    finally:
        await transport.aclose()


@pytest.mark.asyncio
async def test_refresh_shares_rate_limiter(tmp_path):
    """Cached and refresh clients must share a request budget."""

    client = AsyncHttpClient(
        cache_dir=tmp_path / "shared.sqlite"
    )

    try:
        assert (
            client._bypass_client._transport
            is client._token_transport
        )

        assert (
            client._cached_client._transport
            is client._cache_transport
        )

    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_transient_failure_is_retried(tmp_path):
    """A temporary HTTP 503 must be retried successfully."""

    calls = []

    async def handler(request):
        calls.append(request)

        if len(calls) == 1:
            return httpx.Response(
                503,
                json={"error": "temporary failure"},
            )

        return httpx.Response(
            200,
            json={"ok": True},
        )

    client = AsyncHttpClient(
        cache_dir=tmp_path / "retry.sqlite",
        transport=httpx.MockTransport(handler),
    )

    try:
        response = await client.get(
            "https://data.sec.gov/test",
            force_refresh=True,
        )

        assert response.status_code == 200
        assert response.json() == {"ok": True}
        assert len(calls) == 2

    finally:
        await client.aclose()
