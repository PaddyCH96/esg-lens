"""Test fixtures — temporary SQLite + config overrides."""


import pytest
from hishel import AsyncSqliteStorage

from esg_lens.config import settings

# Every network-touching test mocks httpx with respx, so real token-bucket waits buy nothing and
# cost the suite roughly two minutes (0.2 req/s x 3 GDELT pillar queries per test). Disable the
# limiter process-wide for tests. tests/unit/test_rate_limit_behaviour.py constructs
# TokenBucketTransport directly with enabled defaulting to True, so the limiter is still tested.
settings.RATE_LIMIT_ENABLED = False


@pytest.fixture()
def hishel_temp_storage(tmp_path):
    """Temporary hishel AsyncSqliteStorage with 24h TTL for unit tests."""
    storage = AsyncSqliteStorage(database_path=tmp_path / "http.sqlite", default_ttl=24 * 3600)
    return storage


@pytest.fixture()
def db_conn(tmp_path):
    """Use the same schema and connection pragmas as the application."""
    from contextlib import closing

    from esg_lens.db.engine import get_connection, init_db

    with closing(get_connection(init_db(tmp_path / "test.db"))) as conn:
        yield conn


@pytest.fixture(autouse=True)
async def isolated_cache(tmp_path, monkeypatch):
    from esg_lens.collectors import http

    monkeypatch.setattr(settings, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(http, "_client", None)
    yield
    if http._client is not None:
        await http._client.aclose()


@pytest.fixture(autouse=True)
def prevent_live_network(monkeypatch):
    """Fail closed if an offline test accidentally opens an Internet socket."""
    import socket
    original = socket.socket.connect

    def connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError(f'Live network is forbidden in tests: {address}')
        return original(sock, address)

    monkeypatch.setattr(socket.socket, 'connect', connect)
