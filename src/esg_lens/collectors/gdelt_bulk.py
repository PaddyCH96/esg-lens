"""Recent English GDELT 2.1 GKG headlines, independent of the DOC API."""

import asyncio
import html
import io
import json
import re
import zipfile
from datetime import UTC, datetime
from time import monotonic
from urllib.parse import urlsplit

from httpx import HTTPError

from .base import RawDocument
from .rss import RSSCollector

ROOT = "https://data.gdeltproject.org/gdeltv2/"
MIRROR = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"
ARCHIVE = re.compile(r"(\d{14})\.gkg\.csv\.zip")
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.IGNORECASE)
MAX_ZIP = 32 * 1024**2
MAX_TEXT = 192 * 1024**2


def manifest(text):
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 3:
            continue
        name = fields[2].rsplit("/", 1)[-1]
        if ARCHIVE.fullmatch(name) and 0 < int(fields[0]) <= MAX_ZIP:
            # Reconstruct the URL on a fixed HTTPS origin. Never follow a manifest host.
            return name, int(fields[0])
    raise ValueError("Missing or oversized GKG archive")


def headlines(payload):
    """Read one bounded archive in memory. Keep no full articles or extracted files."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.infolist()
        if len(members) != 1 or members[0].file_size > MAX_TEXT:
            raise ValueError("Unexpected GKG archive layout or size")
        records = []
        with archive.open(members[0]) as stream:
            for raw in stream:
                fields = raw.rstrip(b"\r\n").split(b"\t")
                if len(fields) < 27 or fields[2] != b"1" or fields[25]:
                    continue
                match = TITLE.search(fields[26].decode("utf-8", "replace"))
                if not match:
                    continue
                title = html.unescape(match[1]).strip()
                url = fields[4].decode("utf-8", "replace")
                try:
                    parsed = urlsplit(url)
                    stamp = datetime.strptime(fields[1].decode("ascii"), "%Y%m%d%H%M%S").replace(
                        tzinfo=UTC
                    )
                except ValueError:
                    continue
                if title and parsed.scheme in ("http", "https") and parsed.hostname:
                    records.append((title, url, parsed.hostname.removeprefix("www."), stamp))
        if not records:
            raise ValueError("GKG contained no usable web headlines")
        return records


class GdeltBulkCollector(RSSCollector):
    source = "gdelt_bulk"

    async def snapshot(self, refresh):
        # One immutable 15-minute batch can serve every company in a portfolio.
        cached = getattr(self.http, "gkg_snapshot", None)
        if cached and not refresh and monotonic() - cached[0] < 900:
            return cached[1:]
        for root in (ROOT, MIRROR):
            try:
                async with asyncio.timeout(18):
                    index = await self.http.get(root + "lastupdate.txt", force_refresh=True)
                    name, size = manifest(index.text)
                    response = await self.http.get(root + name, force_refresh=refresh)
                    if len(response.content) != size:
                        raise ValueError("Incomplete GKG download")
                    records = await asyncio.to_thread(headlines, response.content)
                    self.http.gkg_snapshot = (monotonic(), name, records)
                    return name, records
            except (TimeoutError, ValueError, zipfile.BadZipFile, HTTPError) as exc:
                if root == MIRROR:
                    raise RuntimeError(
                        f"Bulk download failed ({type(exc).__name__}): {exc}"
                    ) from exc

    async def fetch(self, ticker, since=None, *, job_id=None, force_refresh=False):
        aliases = [a for a in self.aliases(ticker) if len(a) >= 4]
        terms = [re.escape(a) for a in aliases] + [re.escape(ticker)]
        issuer = re.compile(r"(?<!\w)(?:" + "|".join(terms) + r")(?!\w)", re.IGNORECASE)
        name, records = await self.snapshot(force_refresh)
        docs = []
        seen = set()
        for title, url, domain, stamp in records:
            if (
                url in seen
                or (since and stamp.date().isoformat() < since[:10])
                or not issuer.search(title)
            ):
                continue
            seen.add(url)
            docs.append(
                RawDocument(
                    ticker=ticker,
                    source=self.source,
                    doc_type="news",
                    title=title,
                    body=title,
                    content_hash="",
                    url=url,
                    domain=domain,
                    published_at=stamp.isoformat(),
                    raw_json=json.dumps({"archive": name, "timestamp_basis": "GDELT observation"}),
                )
            )
        return docs
