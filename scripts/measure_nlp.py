"""Measure warmed real-model processing of 50 stored headlines (no collection)."""
import argparse
import json
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from esg_lens.config import get_scoring_config
from esg_lens.db.engine import get_connection
from esg_lens.nlp.pipeline import SignalPipeline
from esg_lens.nlp.registry import model_registry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('nlp-performance.json'))
    args = parser.parse_args()
    with closing(get_connection()) as conn:
        documents = conn.execute("SELECT * FROM raw_documents WHERE ticker='AAPL' AND doc_type='news' ORDER BY id LIMIT 50").fetchall()
        aliases = [r[0] for r in conn.execute("SELECT alias FROM company_aliases WHERE ticker='AAPL'")]
        aliases += ['AAPL', 'Apple']
    if len(documents) != 50:
        raise RuntimeError('Collect at least 50 AAPL headlines before measuring')
    model_registry.warm()
    pipeline = SignalPipeline(model_registry, get_scoring_config())
    pipeline.analyze(documents[:1], aliases, datetime.now(timezone.utc))
    start = time.perf_counter()
    signals = pipeline.analyze(documents, aliases, datetime.now(timezone.utc))
    elapsed = time.perf_counter() - start
    result = {'documents': len(signals), 'elapsed_seconds': elapsed,
              'target_seconds': 10, 'passed': elapsed < 10,
              'included': sum(s['included'] for s in signals),
              'config_hash': get_scoring_config().config_hash,
              'note': 'Real collected headlines, warmed CPU models; no network or DB writes in timing.'}
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
