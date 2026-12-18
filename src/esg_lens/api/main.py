"""Local FastAPI entry point for ESG Lens."""

import asyncio
import logging
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from esg_lens.api import schemas, reads
from esg_lens.errors import DomainError
from esg_lens.config import get_scoring_config, settings
from esg_lens.db.engine import get_connection, get_db, init_db
from esg_lens.logging import configure_logging
from esg_lens.jobs.runner import AVAILABLE_SOURCES, DEFAULT_SOURCES, enqueue, run_job, sweep
from esg_lens.nlp.pipeline import SignalPipeline
from esg_lens.nlp.registry import model_registry

log = logging.getLogger(__name__)
PREFIX = "/api/v1"
DB = Annotated[object, Depends(get_db)]


normalize_ticker = reads.normalize_ticker

class AnalyzeRequest(BaseModel):
    tickers: list[str] = Field(min_length=1, max_length=25)
    force_refresh: bool = False
    lookback_days: int = Field(default=365, ge=30, le=730)
    sources: list[str] = Field(default_factory=lambda: list(DEFAULT_SOURCES), min_length=1)

    @field_validator("tickers")
    @classmethod
    def validate_tickers(cls, values):
        return list(dict.fromkeys(normalize_ticker(value) for value in values))

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, values):
        if any(value not in AVAILABLE_SOURCES for value in values):
            raise ValueError("Enabled sources: " + ", ".join(AVAILABLE_SOURCES))
        return list(dict.fromkeys(values))


def problem(request, status, detail, headers=None):
    titles = {400: "Malformed request", 404: "Resource not found", 409: "Job limit reached",
              422: "Validation failed", 500: "Internal error", 503: "Models unavailable"}
    payload = {"type": "about:blank", "title": titles.get(status, "Request failed"),
               "status": status, "instance": request.url.path}
    if isinstance(detail, dict):
        payload.update(detail)
    else:
        payload["detail"] = detail
    return JSONResponse(payload, status_code=status, media_type="application/problem+json", headers=headers)




def create_app(models=model_registry, pipeline_factory=SignalPipeline):
    @asynccontextmanager
    async def lifespan(app):
        configure_logging(settings.LOG_LEVEL)
        init_db()
        with closing(get_connection()) as conn:
            sweep(conn)
        app.state.pipeline = None
        app.state.job_lock = asyncio.Lock()

        def warm():
            models.warm()
            return pipeline_factory(models, get_scoring_config())

        async def load_models():
            try:
                app.state.pipeline = await asyncio.to_thread(warm)
            except Exception:
                log.exception("Could not load NLP models")

        loading = asyncio.create_task(load_models())
        try:
            yield
        finally:
            await loading

    app = FastAPI(title="ESG Lens", version="0.1.0", lifespan=lifespan,
                  responses={code: {"model": schemas.Problem,
                                    "content": {"application/problem+json": {
                                        "schema": {"$ref": "#/components/schemas/Problem"}}}}
                             for code in (400, 404, 409, 422, 429, 500, 503)})

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        log.error("Domain failure", exc_info=exc)
        return problem(request, exc.status_code, exc.detail)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return problem(request, exc.status_code, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        errors = exc.errors()
        status = 400 if any(error["type"] == "json_invalid" for error in errors) else 422
        return problem(request, status, "; ".join(error["msg"] for error in errors))

    @app.exception_handler(Exception)
    async def server_error(request, exc):
        log.error("Unhandled request error", exc_info=exc)
        return problem(request, 500, "See server logs.")

    @app.get(PREFIX + "/healthz", response_model=schemas.Health, response_model_exclude_unset=True)
    def health(request: Request, conn: DB):
        conn.execute("SELECT 1").fetchone()
        loaded = request.app.state.pipeline is not None
        if not loaded:
            raise HTTPException(503, {"detail": "NLP models are not ready.", "db": "ok",
                                      "models_loaded": False, "version": app.version})
        return {"status": "ok", "db": "ok", "models_loaded": True, "version": app.version}

    @app.post(PREFIX + "/portfolio/analyze", status_code=202, response_model=schemas.Queued)
    def analyze(body: AnalyzeRequest, request: Request, tasks: BackgroundTasks, conn: DB):
        pipeline = request.app.state.pipeline
        if pipeline is None:
            raise HTTPException(503, "NLP models are not ready.")
        if len(body.tickers) > settings.MAX_TICKERS_PER_JOB:
            raise HTTPException(422, f"At most {settings.MAX_TICKERS_PER_JOB} tickers are allowed.")
        queued = enqueue(conn, body.tickers, body.force_refresh)
        if not queued:
            raise HTTPException(409, {"detail": "An analysis is already active.", "retry_after_seconds": 5},
                                headers={"Retry-After": "5"})
        job_id, created = queued
        tasks.add_task(run_job, pipeline, request.app.state.job_lock, job_id, body.tickers,
                       body.lookback_days, body.sources, body.force_refresh)
        return {"job_id": job_id, "status": "queued", "tickers": body.tickers,
                "n_total": len(body.tickers), "created_at": created,
                "estimated_seconds": len(body.tickers) * 15,
                "links": {"status": f"{PREFIX}/portfolio/{job_id}"}}

    @app.get(PREFIX + "/portfolio/{job_id}", response_model=schemas.Job, response_model_exclude_unset=True)
    def job_status(job_id: str, conn: DB):
        return reads.job_status(job_id, conn)

    @app.get(PREFIX + "/company/{ticker}/score", response_model=schemas.CompanyScore, response_model_exclude_unset=True)
    def company_score(ticker: str, conn: DB, include_evidence: bool = True,
                      evidence_limit: Annotated[int, Query(ge=0, le=20)] = 5, as_of: date | None = None):
        return reads.company_score(ticker, conn, include_evidence, evidence_limit, as_of)

    @app.get(PREFIX + "/company/{ticker}/history", response_model=schemas.History, response_model_exclude_unset=True)
    def company_history(ticker: str, conn: DB, limit: Annotated[int, Query(ge=1, le=100)] = 30):
        return reads.company_history(ticker, conn, limit)

    @app.get(PREFIX + "/company/{ticker}/documents", response_model=schemas.Documents, response_model_exclude_unset=True)
    def company_documents(ticker: str, conn: DB, pillar: Annotated[str | None, Query(pattern="^[ESG]$")] = None,
                          included: bool | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50,
                          offset: Annotated[int, Query(ge=0)] = 0):
        return reads.company_documents(ticker, conn, pillar, included, limit, offset)

    @app.get(PREFIX + "/sources/health", response_model=schemas.Sources, response_model_exclude_unset=True)
    def source_health(conn: DB):
        return reads.source_health(conn)

    @app.get(PREFIX + "/methodology", response_model=schemas.MethodologyConfig, response_model_exclude_unset=True)
    def methodology():
        return reads.methodology()

    @app.get(PREFIX + "/methodology/notes", response_class=PlainTextResponse)
    def methodology_notes():
        return reads.methodology_notes()

    web = Path(__file__).resolve().parents[1] / "web"
    app.mount("/assets", StaticFiles(directory=web), name="assets")

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(web / "index.html")

    return app


app = create_app()

