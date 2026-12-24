"""Score the preselected supplemental cohort without access to external ratings."""

import asyncio
import csv
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from esg_lens.db.engine import get_connection, init_db
from scripts.coverage_study import study

ROOT = Path("data/benchmark-extension")
SAMPLE = Path("config/benchmark_extension.csv")


def extension():
    with SAMPLE.open() as source:
        return list(csv.DictReader(source))


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    cutoff = ROOT / "end"
    if not cutoff.exists():
        cutoff.write_text(datetime.now(UTC).isoformat())
    with closing(get_connection(init_db(ROOT / "study.db"))) as conn:
        asyncio.run(study(conn, datetime.fromisoformat(cutoff.read_text()), extension(), {}))
