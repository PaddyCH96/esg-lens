"""Compare stored composites with attributable external ratings, never scoring inputs.

CSV columns: ticker,score,provider,as_of,higher_is_better,source_url.
One provider and scale direction per run; at least 50 pairs close the v1 gate.
"""
import argparse
import csv
import json
import math
from contextlib import closing
from datetime import date
from pathlib import Path

from esg_lens.db.engine import get_connection
from scripts.sensitivity import spearman


def load_ratings(path):
    ratings = []
    seen = set()
    with Path(path).open(newline='', encoding='utf-8') as source:
        for row in csv.DictReader(source):
            ticker = row['ticker'].strip().upper()
            score = float(row['score'])
            direction = row['higher_is_better'].strip().lower()
            if not ticker or not math.isfinite(score) or direction not in ('true', 'false'):
                raise ValueError('Ratings require ticker, finite score and true/false direction')
            date.fromisoformat(row['as_of'])
            if not row['provider'].strip() or not row['source_url'].startswith(('https://', 'http://')):
                raise ValueError('Ratings require provider and source URL')
            if ticker in seen:
                raise ValueError(f'Duplicate rating for {ticker}')
            seen.add(ticker)
            ratings.append({**row, 'ticker': ticker, 'score': score,
                            'higher_is_better': direction == 'true'})
    cohorts = {(r['provider'], r['higher_is_better']) for r in ratings}
    if len(cohorts) != 1:
        raise ValueError('Use one provider and scale direction per report')
    return ratings


def benchmark(conn, ratings):
    rows = conn.execute('''SELECT s.* FROM esg_scores s WHERE s.status='ok'
        AND s.id=(SELECT max(id) FROM esg_scores WHERE ticker=s.ticker)
        ORDER BY s.computed_at DESC,s.id DESC''').fetchall()
    config_hash = rows[0]['config_hash'] if rows else None
    scores = {r['ticker']: dict(r) for r in rows if r['config_hash'] == config_hash}
    pairs = [{**rating, 'composite': scores[rating['ticker']]['composite_score'],
              'confidence': scores[rating['ticker']]['confidence'],
              'computed_at': scores[rating['ticker']]['computed_at']}
             for rating in ratings if rating['ticker'] in scores]
    agreement = spearman([r['composite'] for r in pairs],
                         [r['score'] if r['higher_is_better'] else -r['score'] for r in pairs])
    return {'required_pairs': 50, 'paired_count': len(pairs), 'config_hash': config_hash,
            'spearman_higher_is_better': agreement,
            'complete': len(pairs) >= 50 and agreement is not None,
            'missing_tickers': [r['ticker'] for r in ratings if r['ticker'] not in scores],
            'pairs': pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ratings', type=Path, required=True)
    parser.add_argument('--db-path')
    parser.add_argument('--output', type=Path, default=Path('benchmark.json'))
    args = parser.parse_args()
    with closing(get_connection(args.db_path)) as conn:
        result = benchmark(conn, load_ratings(args.ratings))
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != 'pairs'}, indent=2))
    return 0 if result['complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
