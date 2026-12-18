"""Regression checks for requirements missed by the initial prototype."""
import httpx
import pytest
from esg_lens.nlp.clean import clean_text, near_duplicate, normalized
from esg_lens.nlp.entity import matches_organization
from esg_lens.collectors.http import AsyncHttpClient, EnvironmentTransport


def test_entity_gate_fuzzy_and_short_alias_safety():
    assert matches_organization('Microsoft Corporation', 'Microsoft Corp.', .9, 6)
    assert not matches_organization('IBM', 'IBN', .9, 6)
    assert not matches_organization('Apple', 'Pineapple', .9, 6)
    assert matches_organization('ACME, INC.', 'acme inc', .9, 6)


def test_cleaning_and_conservative_near_duplicate():
    assert clean_text('Company\n reports. Read more at example.com') == 'Company reports.'
    title = 'Apple reports major reduction in global carbon emissions this year'
    assert near_duplicate(title + '!', [normalized(title)], .95, 8)
    assert not near_duplicate('Apple pays fine 2', [normalized('Apple pays fine 1')], .95, 8)


@pytest.mark.asyncio
async def test_proxy_routing_inside_shared_cache_and_limiter(tmp_path, monkeypatch):
    """Use HTTPX's real environment route selection, with stub network transports."""
    monkeypatch.setenv('HTTPS_PROXY', 'http://proxy.invalid:3128')
    monkeypatch.setenv('NO_PROXY', 'direct.example')
    monkeypatch.setenv('no_proxy', 'direct.example')
    monkeypatch.setenv('https_proxy', 'http://proxy.invalid:3128')
    calls = []
    class Stub(httpx.AsyncBaseTransport):
        def __init__(self, route): self.route = route
        async def handle_async_request(self, request):
            calls.append((self.route, request.url.host))
            return httpx.Response(200, content=b'ok')
    transport = EnvironmentTransport()
    transport.client._transport = Stub('direct')
    transport.client._mounts = {pattern: Stub('proxy') if mounted else None
                                for pattern, mounted in transport.client._mounts.items()}
    client = AsyncHttpClient(cache_dir=tmp_path / 'http.db', transport=transport)
    try:
        assert client._bypass_client._transport is client._token_transport
        await client.get('https://proxied.example/data')
        await client.get('https://proxied.example/data')
        await client.get('https://proxied.example/data', force_refresh=True)
        await client.get('https://direct.example/data')
        assert calls == [('proxy', 'proxied.example'), ('proxy', 'proxied.example'),
                         ('direct', 'direct.example')]
    finally:
        await client.aclose()


def test_benchmark_rejects_mixed_scales_and_nonfinite(tmp_path):
    from scripts.benchmark import load_ratings
    path = tmp_path / 'ratings.csv'
    header = 'ticker,score,provider,as_of,higher_is_better,source_url\n'
    path.write_text(header + 'AAPL,nan,test,2026-12-01,false,https://example.com\n')
    with pytest.raises(ValueError): load_ratings(path)
    path.write_text(header + 'AAPL,5,one,2026-12-01,false,https://example.com\n'
                    + 'XOM,6,two,2026-12-01,false,https://example.com\n')
    with pytest.raises(ValueError): load_ratings(path)


def test_benchmark_requires_real_pairs_and_preserves_scale_direction(db_conn):
    from scripts.benchmark import benchmark
    from datetime import datetime, timezone
    ratings = []
    for index, ticker in enumerate(('AAPL', 'XOM', 'MSFT')):
        db_conn.execute('INSERT INTO companies(ticker,name,fetched_at) VALUES(?,?,?)',
                        (ticker, ticker, datetime.now(timezone.utc).isoformat()))
        db_conn.execute("""INSERT INTO esg_scores(ticker,composite_score,status,confidence,
            methodology_version,config_hash,window_start,window_end)
            VALUES(?,?,'ok',.5,'test','same','2026-01-01','2026-12-01')""", (ticker, index * 10))
        ratings.append({'ticker': ticker, 'score': 100 - index * 10, 'provider': 'test',
                        'as_of': '2026-12-01', 'higher_is_better': False,
                        'source_url': 'https://example.com'})
    result = benchmark(db_conn, ratings)
    assert result['spearman_higher_is_better'] == pytest.approx(1)
    assert result['paired_count'] == 3
    assert result['complete'] is False


def test_pipeline_audits_fuzzy_entity_and_duplicate_gates(monkeypatch, db_conn):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from esg_lens.config import get_scoring_config
    from esg_lens.nlp import pipeline
    class Classifier:
        tokenizer = SimpleNamespace(model_max_length=512, num_special_tokens_to_add=lambda: 2,
                                    encode=lambda text, **kw: text.split())
        def __call__(self, texts, **kw):
            return [{'label': 'Climate Change', 'score': .95} for _ in texts]
    class NoControversies:
        def __init__(self, *args): pass
        def match(self, doc): return 0, []
    monkeypatch.setattr(pipeline, 'Controversies', NoControversies)
    models = SimpleNamespace(classifier=Classifier(),
        language=SimpleNamespace(pipe=lambda texts, **kw: (
            SimpleNamespace(sents=[SimpleNamespace(text=t)],
                            ents=[SimpleNamespace(text='Microsoft Corporation', label_='ORG')]) for t in texts)),
        sentiment=lambda texts, **kw: [[{'label':'positive','score':.9},
            {'label':'negative','score':.05},{'label':'neutral','score':.05}] for _ in texts])
    now = datetime.now(timezone.utc)
    text = 'The company reports a major reduction in carbon emissions this year'
    base = dict(ticker='MSFT', source='google_rss', doc_type='news', language='en',
                published_at=now.isoformat(), title=text, body=None, domain='reuters.com')
    engine = pipeline.SignalPipeline(models, get_scoring_config())
    seen = []
    first = engine.analyze([{**base, 'id': 1}], ['Microsoft Corp.'], now, seen)
    second = engine.analyze([{**base, 'id': 2}], ['Microsoft Corp.'], now, seen)
    assert first[0]['included'] == 1
    assert second[0]['included'] == 0
    assert second[0]['exclusion_reason'] == 'duplicate'
    mismatch = engine.analyze([{**base, 'id': 3}], ['Apple'], now)
    assert mismatch[0]['exclusion_reason'] == 'entity_mismatch'
    db_conn.execute("INSERT INTO companies(ticker,name,fetched_at) VALUES('MSFT','Microsoft',?)", (now.isoformat(),))
    for index in range(18):
        db_conn.execute("""INSERT INTO raw_documents(ticker,source,doc_type,title,domain,published_at,content_hash)
            VALUES('MSFT','google_rss','news',?,'reuters.com',?,?)""", (text,now.isoformat(),str(index)))
    db_conn.commit()
    rows = db_conn.execute("SELECT * FROM raw_documents ORDER BY id").fetchall()
    engine.persist(db_conn, rows, ['Microsoft Corp.'], now)
    assert db_conn.execute("SELECT count(*) FROM esg_signals WHERE included=1").fetchone()[0] == 1
    assert db_conn.execute("SELECT count(*) FROM esg_signals WHERE exclusion_reason='duplicate'").fetchone()[0] == 17
    engine.persist(db_conn, rows, ['Microsoft Corp.'], now)
    assert db_conn.execute("SELECT count(*) FROM esg_signals").fetchone()[0] == 18


def test_sector_percentile_requires_five_comparable_peers(db_conn):
    from datetime import datetime, timezone, timedelta
    from esg_lens.config import get_scoring_config, load_yaml
    from esg_lens.db.scoring import store_score
    from esg_lens.nlp.pipeline import signal_version
    cfg = get_scoring_config()
    now = datetime.now(timezone.utc)
    for ticker in ('TARGET', 'P1', 'P2', 'P3', 'P4', 'P5'):
        db_conn.execute("INSERT INTO companies(ticker,name,sector,fetched_at) VALUES(?,?,'Energy',?)",
                        (ticker, ticker, now.isoformat()))
    for i in range(1, 5):
        db_conn.execute("""INSERT INTO esg_scores(ticker,composite_score,status,confidence,
            methodology_version,config_hash,window_start,window_end)
            VALUES(?,10,'ok',.5,?,?,?,?)""",
                        (f'P{i}', cfg.version, cfg.config_hash, now.isoformat(), now.isoformat()))
    for i in range(2):
        doc_id = db_conn.execute("""INSERT INTO raw_documents(ticker,source,doc_type,title,
            published_at,content_hash) VALUES('TARGET','gdelt','news',?,?,?)""",
            (f'TARGET emissions {i}', now.isoformat(), str(i))).lastrowid
        db_conn.execute("""INSERT INTO esg_signals(document_id,ticker,included,pillar,category,
            relevance,sentiment_score,polarity,weight_source,weight_recency,weight_category,
            weight_evidence,weight_total,model_version)
            VALUES(?,'TARGET',1,'E','Climate Change',1,0,0,1,1,.45,1,.45,?)""",
            (doc_id, signal_version(cfg)))
    docs = db_conn.execute("SELECT * FROM raw_documents WHERE ticker='TARGET'").fetchall()
    db_conn.commit()
    first = store_score(db_conn, 'TARGET', docs, now - timedelta(days=1), now, cfg, None, load_yaml('sources'))
    assert db_conn.execute('SELECT sector_percentile FROM esg_scores WHERE id=?', (first,)).fetchone()[0] is None
    db_conn.execute("""INSERT INTO esg_scores(ticker,composite_score,status,confidence,
        methodology_version,config_hash,window_start,window_end)
        VALUES('P5',10,'ok',.5,?,?,?,?)""", (cfg.version,cfg.config_hash,now.isoformat(),now.isoformat()))
    db_conn.commit()
    second = store_score(db_conn, 'TARGET', docs, now - timedelta(days=1), now, cfg, None, load_yaml('sources'))
    assert db_conn.execute('SELECT sector_percentile FROM esg_scores WHERE id=?', (second,)).fetchone()[0] == 100


def test_repository_rejects_unknown_identifiers_before_sql(db_conn):
    from esg_lens.db.repositories import CompanyRepo, DocumentRepo
    for action in (lambda: CompanyRepo(db_conn).upsert('AAPL', 'Apple', **{'name); DROP TABLE companies;--': 'bad'}),
                   lambda: DocumentRepo(db_conn).insert(**{'bogus': 'value'})):
        with pytest.raises(ValueError): action()
    assert db_conn.execute('SELECT count(*) FROM companies').fetchone()[0] == 0


@pytest.mark.asyncio
async def test_concurrent_requests_share_one_rate_budget():
    import asyncio
    import time
    from esg_lens.collectors.http import TokenBucketTransport
    arrivals = []
    async def handle(request):
        arrivals.append(time.monotonic())
        return httpx.Response(200)
    transport = TokenBucketTransport(httpx.MockTransport(handle), {'example.com': 2})
    async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
        await asyncio.gather(*(client.get('https://example.com/') for _ in range(5)))
    assert arrivals[-1] - arrivals[0] >= 1.4


def test_registry_loads_each_model_only_once(monkeypatch):
    import sys
    from types import SimpleNamespace
    from esg_lens.nlp.registry import ModelRegistry, ESG_MODEL, SENTIMENT_MODEL
    calls = []
    monkeypatch.setitem(sys.modules, 'spacy', SimpleNamespace(load=lambda name: calls.append(name) or object()))
    monkeypatch.setattr(ModelRegistry, '_pipeline', staticmethod(lambda name: calls.append(name) or object()))
    registry = ModelRegistry()
    registry.warm()
    registry.warm()
    assert calls == ['en_core_web_sm', ESG_MODEL, SENTIMENT_MODEL]
