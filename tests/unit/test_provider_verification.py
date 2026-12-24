"""Exercise the same live-result policy used by GitHub Actions without network access."""

import pytest

from scripts.probe_sources import verify_observations


def attempt(source, **changes):
    return {
        "ticker": "AAPL",
        "mode": "repeat",
        "source": source,
        "status": "ok",
        "n_fetched": 0,
        "n_new": 0,
        **changes,
    }


def test_doc_outage_with_usable_fallback_and_empty_litigation_feed():
    verify_observations(
        [
            attempt("gdelt", status="failed"),
            attempt("gdelt_bulk", usable_headlines=684),
            attempt("google_rss", n_fetched=70),
            attempt("sec_litigation"),
            attempt("yfinance", status="cached"),
            attempt("yfinance", mode="refresh"),
        ]
    )


@pytest.mark.parametrize(
    "record",
    [
        attempt("gdelt_bulk", usable_headlines=0),
        attempt("google_rss"),
        attempt("google_rss", n_fetched=70, n_new=1),
        attempt("sec_litigation", status="failed"),
        attempt("edgar", status="partial"),
        attempt("yfinance", mode="refresh", status="cached"),
        attempt("yfinance", status="failed"),
    ],
)
def test_broken_provider_cannot_hide_behind_successful_process_exit(record):
    with pytest.raises(RuntimeError, match=record["source"]):
        verify_observations([record])
