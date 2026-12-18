"""
CiteLatch API — FastAPI application factory.

Responsibilities:
  - Application lifecycle (startup/shutdown)
  - Middleware registration (CORS, request ID, rate limiting)
  - Exception handler registration (domain errors → HTTP responses)
  - Router mounting

Security notes:
  - CORS is locked to configured origins only
  - Raw exception details are NEVER sent to clients
  - Request IDs are bound to structured log context per request
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from slowapi.errors import RateLimitExceeded

from app.api.csrf import CsrfMiddleware
from app.api.rate_limiting import install_rate_limiting
from app.api.router import api_router
from app.config.model_config import get_model_config
from app.config.settings import get_settings
from app.core.system.hardware import get_cached_hardware_profile
from app.core.system.memory import get_memory_usage_mb
from app.llm.local_llm import (
    check_llamacpp_status,
    close_local_llm_clients,
    load_discovery_snapshot,
    seed_local_model_discovery,
)
from app.llm.model_registry import (
    get_embedding_model,
    onnx_model_status,
)
from app.llm.onnx_runtime import resolve_intra_op_threads
from app.observability.logging import configure_logging, get_logger
from app.observability.tracing import init_tracing, tracing_middleware
from app.persistence.mongodb import connect_db, create_indexes, disconnect_db
from app.persistence.qdrant import close_qdrant_client
from app.security.exceptions import (
    AnalysisNotFoundError,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    ConflictError,
    DatabaseError,
    FileTooLargeError,
    IngestionError,
    InputValidationError,
    LLMUnavailableError,
    NotFoundError,
    TrustRAGError,
    UnsupportedFormatError,
    VectorStoreError,
)

logger = get_logger(__name__)


def _embedding_stack_is_cached(cfg) -> bool:
    """Only go offline when weights and tokenizer files are both on disk.

    ONNX weights live in the app cache; the tokenizer lives in the HF hub cache.
    Forcing offline with only the weights makes AutoTokenizer's
    local_files_only lookup fail, so the first query becomes a retrieval outage.
    """
    from pathlib import Path

    try:
        hub_snapshot = (
            Path.home()
            / ".cache"
            / "huggingface"
            / "hub"
            / ("models--" + cfg.embedding_model.replace("/", "--"))
        )
        tokenizer_cached = any(
            next(hub_snapshot.rglob(name), None) is not None
            for name in ("tokenizer.json", "tokenizer_config.json", "vocab.txt")
        )
        if not tokenizer_cached:
            return False

        cache_dir = Path(cfg.embedding_cache_dir)
        if not cache_dir.is_absolute():
            cache_dir = Path(__file__).resolve().parent.parent / cache_dir
        return cache_dir.exists() and any(
            next(cache_dir.rglob(pattern), None) is not None
            for pattern in ("*.safetensors", "*.bin", "*.pt", "*.onnx")
        )
    except Exception:
        return False


# ─── Lifespan ────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application startup and shutdown.

    Startup:
      1. Configure structured logging
      2. Connect to MongoDB
      3. Create/verify all indexes
      4. Start non-blocking model and hardware warmup

    Shutdown:
      1. Close local-LLM HTTP connection pools
      2. Close MongoDB connection
    """
    # ── Startup ──────────────────────────────────────────────────────────
    configure_logging()
    try:
        settings = get_settings()
    except Exception as exc:
        # First-run trap: no .env (JWT_SECRET/MONGODB_URI missing) surfaces
        # as a bare pydantic ValidationError. Point at the fix before re-raise.
        logger.error(
            "Settings validation failed — fresh clone? Copy '.env.example' to "
            "'.env' and set JWT_SECRET (64 hex chars) and MONGODB_URI",
            error=str(exc)[:500],
        )
        raise

    # Enforce strict offline operation for all auxiliary tools & telemetry.
    # Offline loading is only forced when weights and tokenizer are both cached —
    # a fresh machine must be allowed to download the tokenizer once.
    # Default OFF, but never clobber an operator's explicit opt-in:
    # init_tracing() also requires TRUSTRAG_TRACING + a LangSmith key, and
    # an unconditional overwrite here made tracing impossible to enable.
    os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
    # Low-RAM / inference-speed guards (production default, all platforms):
    # - TOKENIZERS_PARALLELISM=false prevents Rust tokenizer thread-pool
    #   fork-bloat next to asyncio.to_thread + torch (saves ~100-300 MB RSS).
    # - OMP_NUM_THREADS caps ONNX intra-op pools (embeddings + reranker each
    #   cap at 4 internally; this bounds any other native lib sharing the pool).
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("OMP_NUM_THREADS", str(resolve_intra_op_threads(0)))
    try:
        _model_cached = _embedding_stack_is_cached(get_model_config())
    except Exception:
        _model_cached = False
    if _model_cached:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    else:
        logger.info("Embedding weights not cached — allowing one-time model download")

    if settings.hf_token:
        os.environ["HF_TOKEN"] = settings.hf_token
        os.environ["HUGGING_FACE_HUB_TOKEN"] = settings.hf_token

    logger.info("CiteLatch API starting (Local Offline Mode)", env=settings.app_env)

    # BE-H3: Log the EFFECTIVE model configuration at startup.
    # Env vars take precedence over models.yaml, so this log line removes any
    # ambiguity about which provider/model is actually running.
    cfg = get_model_config()
    logger.info(
        "Effective model configuration (env overrides models.yaml)",
        llm_provider=cfg.llm_provider,
        llm_model=cfg.llm_model,
        embedding_model=cfg.embedding_model,
        verification_provider=cfg.verification_provider,
        verification_model=cfg.verification_model,
    )

    # Fail loudly on a missing ONNX bake: without embedding weights every
    # query 500s, and without reranker weights reranking silently degrades to
    # RRF order. Both are deploy-time problems (run scripts/setup/bootstrap.py and
    # bake .model_cache into the image) — never per-request surprises.
    onnx_status = onnx_model_status()
    if not onnx_status["embedding_onnx_present"]:
        logger.error(
            "ONNX embedding weights missing — every query will fail. "
            "Run 'python scripts/setup/bootstrap.py' (or "
            "'python scripts/setup/ensure_onnx_models.py') then bake "
            "apps/api/.model_cache into the image",
            path=onnx_status["embedding_onnx_path"],
        )
    if cfg.reranker_enabled and cfg.reranker_use_onnx and not onnx_status["reranker_onnx_present"]:
        logger.warning(
            "ONNX reranker weights missing — reranking degrades to RRF order. "
            "Run 'python scripts/setup/ensure_onnx_models.py' to enable it",
            path=onnx_status["reranker_onnx_path"],
        )

    # The model registry owns one cached embedding instance. A separate startup
    # manager used to load a second copy that no serving path consumed.
    await connect_db()
    await create_indexes()

    # P1-18: reap analyses orphaned by restart/--reload/OOM. In-flight runs
    # stay "processing" forever without this; mark them failed with a message.
    # Multi-worker startups or operators opting out disable the reaper so a
    # booting worker never kills an analysis running inside another worker.
    try:
        _web_concurrency = int(os.environ.get("WEB_CONCURRENCY", "1") or "1")
    except ValueError:
        _web_concurrency = 1
    _disable_reaper = os.environ.get("DISABLE_STARTUP_REAPER", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    if _web_concurrency == 1 and not _disable_reaper:
        try:
            from datetime import UTC as _UTC
            from datetime import datetime as _dt

            from app.persistence.mongodb import Collections as _Colls
            from app.persistence.mongodb import get_collection as _get_coll

            _analyses = _get_coll(_Colls.ANALYSES)
            _reaped = await _analyses.update_many(
                {"status": {"$in": ["pending", "processing"]}},
                {
                    "$set": {
                        "status": "failed",
                        "error_message": "Server restarted during analysis; please retry.",
                        "updated_at": _dt.now(_UTC),
                    }
                },
            )
            if getattr(_reaped, "modified_count", 0):
                logger.warning(
                    "Reaped orphaned in-flight analyses",
                    count=_reaped.modified_count,
                )
        except Exception as _reap_exc:
            logger.debug("Analysis reaper skipped", error=str(_reap_exc))
    else:
        logger.debug(
            "Analysis reaper skipped",
            web_concurrency=_web_concurrency,
            disable_reaper=_disable_reaper,
        )

    # Seed the local-model discovery cache from the persisted snapshot so a
    # pre-run `scripts/setup/bootstrap.py` (or any earlier process) is
    # honored before the server answers its first request.
    load_discovery_snapshot()

    # Llama App can serve IDs absent from the llama-server CLI cache. Populate
    # the validator before the first POST, even when no UI has visited /models.
    served_llamacpp = None
    if cfg.llm_provider == "llama_cpp":
        try:
            status_info = await asyncio.wait_for(
                check_llamacpp_status(settings.llamacpp_base_url, include_cache=False), timeout=3
            )
            served_llamacpp = status_info["models"]
        except TimeoutError:
            logger.warning("Llama model discovery timed out, continuing with cached models")

    logger.info("CiteLatch API ready")

    # Initialize tracing (LangSmith, OpenTelemetry, etc.)
    init_tracing()

    # Schedule non-blocking model warmup in background task so Uvicorn binds port INSTANTLY.
    # Embedding warmup (model load + first encode) and the hardware probe run
    # concurrently — they are independent and the probe shells out to subprocesses.
    async def _warmup_embeddings() -> None:
        try:
            embed_model = get_embedding_model()
            await asyncio.to_thread(embed_model.embed_query, "warmup")
            logger.info("Embedding model pre-warmed and resident in memory")
        except Exception as warm_err:
            logger.warning(
                "Embedding model warmup deferred to first query",
                error=str(warm_err),
            )

    async def _warmup_hardware() -> None:
        # OPT-H9: Run the expensive hardware probe once at startup so the first
        # /models/* request never pays the subprocess cost.
        try:
            await asyncio.to_thread(get_cached_hardware_profile)
        except Exception as hw_err:
            logger.warning("Hardware profile warmup deferred", error=str(hw_err))

    async def _async_warmup() -> None:
        # Sequenced, not gathered: fast CLI discovery → hardware probe →
        # embedding load (heaviest, ~1 GB torch). The old gather() let three
        # heavy startups contend on first boot; RSS around each step turns the
        # next OOM report into a breakdown instead of a guess. Discovery still
        # re-persists the snapshot so already-running processes stay in sync.
        logger.info("Startup warmup: discovery", rss_mb=get_memory_usage_mb())
        await seed_local_model_discovery(served_llamacpp=served_llamacpp)
        logger.info("Startup warmup: hardware", rss_mb=get_memory_usage_mb())
        await _warmup_hardware()
        logger.info("Startup warmup: embeddings", rss_mb=get_memory_usage_mb())
        await _warmup_embeddings()
        logger.info("Startup warmup complete", rss_mb=get_memory_usage_mb())

    warmup_task = asyncio.create_task(_async_warmup())

    yield

    # ── Shutdown ─────────────────────────────────────────────────────────
    if not warmup_task.done():
        warmup_task.cancel()
    logger.info("CiteLatch API shutting down")
    await close_local_llm_clients()
    await close_qdrant_client()
    await disconnect_db()


# ─── Exception handlers ───────────────────────────────────────────────────────
def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Produce a consistent error response. Never includes internal detail."""
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthenticationError)
    async def authentication_error_handler(
        request: Request, exc: AuthenticationError
    ) -> JSONResponse:
        return _error_response(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", exc.message)

    @app.exception_handler(AuthorizationError)
    async def authorization_error_handler(
        request: Request, exc: AuthorizationError
    ) -> JSONResponse:
        return _error_response(status.HTTP_403_FORBIDDEN, "FORBIDDEN", exc.message)

    @app.exception_handler(NotFoundError)
    async def not_found_error_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return _error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", exc.message)

    @app.exception_handler(AnalysisNotFoundError)
    async def analysis_not_found_handler(
        request: Request, exc: AnalysisNotFoundError
    ) -> JSONResponse:
        return _error_response(status.HTTP_404_NOT_FOUND, "NOT_FOUND", exc.message)

    @app.exception_handler(ConflictError)
    async def conflict_error_handler(request: Request, exc: ConflictError) -> JSONResponse:
        return _error_response(status.HTTP_409_CONFLICT, "CONFLICT", exc.message)

    @app.exception_handler(UnsupportedFormatError)
    async def unsupported_format_handler(
        request: Request, exc: UnsupportedFormatError
    ) -> JSONResponse:
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "UNSUPPORTED_FORMAT", exc.message
        )

    @app.exception_handler(FileTooLargeError)
    async def file_too_large_handler(request: Request, exc: FileTooLargeError) -> JSONResponse:
        return _error_response(status.HTTP_413_CONTENT_TOO_LARGE, "FILE_TOO_LARGE", exc.message)

    @app.exception_handler(IngestionError)
    async def ingestion_error_handler(request: Request, exc: IngestionError) -> JSONResponse:
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "INGESTION_ERROR", exc.message
        )

    @app.exception_handler(InputValidationError)
    async def input_validation_handler(request: Request, exc: InputValidationError) -> JSONResponse:
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", exc.message
        )

    @app.exception_handler(LLMUnavailableError)
    async def llm_unavailable_handler(request: Request, exc: LLMUnavailableError) -> JSONResponse:
        # Actionable by design: the message names only the configured base URL
        # plus the start command (no secrets) so the UI can alert the user to
        # start their local inference server instead of timing out silently.
        logger.warning("LLM provider unavailable", error=exc.message)
        return _error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "LLM_UNAVAILABLE", exc.message)

    @app.exception_handler(ConfigurationError)
    async def configuration_error_handler(
        request: Request, exc: ConfigurationError
    ) -> JSONResponse:
        # Actionable by design: our ConfigurationError messages are written
        # for operators (missing ONNX bake, missing API key, retired provider)
        # and carry no secrets — surfacing them saves a log round-trip on
        # first-run misconfigurations. Only the optional detail is redacted
        # when it looks like a connection string or path.
        logger.error("Configuration error", error=exc.message)
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "CONFIGURATION_ERROR",
            exc.message,
        )

    @app.exception_handler(DatabaseError)
    async def database_error_handler(request: Request, exc: DatabaseError) -> JSONResponse:
        logger.error("Database error", error=exc.message)
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "SERVICE_UNAVAILABLE",
            "Database unavailable. Please try again.",
        )

    @app.exception_handler(PyMongoError)
    async def pymongo_error_handler(request: Request, exc: PyMongoError) -> JSONResponse:
        """A driver-level MongoDB failure is a database outage, not a bug.

        Without this, an unreachable database reached the catch-all handler and
        answered 500 "An unexpected error occurred." — which tells an operator
        nothing and tells a client to retry a request that cannot succeed.
        The driver raises its own exceptions (ServerSelectionTimeoutError,
        ConnectionFailure) long before the application's DatabaseError wrapper
        is reached, so the driver exception has to be handled here.
        """
        logger.error("Database driver error", path=request.url.path, error=str(exc))
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "SERVICE_UNAVAILABLE",
            "Database unavailable. Please try again.",
        )

    @app.exception_handler(VectorStoreError)
    async def vector_store_error_handler(request: Request, exc: VectorStoreError) -> JSONResponse:
        logger.error("Vector store error", error=exc.message)
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "SERVICE_UNAVAILABLE",
            "Vector store unavailable. Please try again.",
        )

    @app.exception_handler(TrustRAGError)
    async def trustrag_error_handler(request: Request, exc: TrustRAGError) -> JSONResponse:
        logger.error("Unhandled domain error", error=exc.message, exc_info=True)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning("Request validation failed", path=request.url.path)
        try:
            msgs = []
            for err in exc.errors():
                msg = str(err.get("msg", "invalid"))
                loc = ".".join(str(p) for p in err.get("loc", []) if str(p) != "body")
                msgs.append(f"{loc}: {msg}" if loc else msg)
            message = "; ".join(msgs[:3]) if msgs else "Request validation failed."
        except Exception:
            message = "Request validation failed."
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            message,
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """
        Catch-all: never expose raw stack traces to clients.
        Log the full error server-side for debugging.
        """
        logger.error(
            "Unhandled exception",
            path=request.url.path,
            method=request.method,
            exc_info=True,
        )
        response = _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "An unexpected error occurred.",
        )
        # FastAPI wires this handler to ServerErrorMiddleware, the OUTERMOST
        # layer, so an unhandled error never re-enters request_id_middleware and
        # the response would otherwise carry no X-Request-ID. The id is still
        # recoverable here: request_id_middleware bound it into structlog
        # contextvars before dispatch. Echoing it keeps 500s correlatable from
        # the client side, which is the whole point of the header.
        try:
            from structlog.contextvars import get_contextvars

            request_id = get_contextvars().get("request_id")
            if request_id:
                response.headers["X-Request-ID"] = str(request_id)
        except Exception:  # pragma: no cover - never let telemetry break a 500
            # Header is best-effort: the 500 itself must still be delivered.
            logger.debug("Could not attach X-Request-ID to error response", exc_info=True)
        return response


# ─── Request ID middleware ─────────────────────────────────────────────────────
# SEC: validate/truncate client-supplied X-Request-ID to prevent log forgery/trace confusion
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]{1,64}$")


def _rate_limit_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return the API's standard error envelope for a rate-limited request."""
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"error": {"code": "RATE_LIMITED", "message": "Too many requests. Slow down."}},
    )


async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    """
    Attach a unique request ID to every request.
    Binds the ID to structlog context so all log lines include it.
    Validates and truncates client-supplied X-Request-ID.
    """
    from structlog.contextvars import bind_contextvars, clear_contextvars

    clear_contextvars()
    client_id = request.headers.get("X-Request-ID")
    if client_id and _REQUEST_ID_PATTERN.fullmatch(client_id):
        request_id = client_id
    else:
        request_id = str(uuid.uuid4())
    bind_contextvars(request_id=request_id)

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# ─── App factory ──────────────────────────────────────────────────────────────


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        description="AI Reliability Workbench — Retrieval, Verification, Diagnosis, Recovery",
        version=settings.app_version,
        lifespan=lifespan,
        # NOTE: no custom default_response_class — FastAPI ≥0.115 serializes
        # typed endpoints directly to JSON bytes via Pydantic (faster than a
        # custom ORJSONResponse, which is deprecated and warns per request).
        # Disable automatic /docs outside development to reduce attack surface
        docs_url="/docs" if settings.is_development() else None,
        redoc_url="/redoc" if settings.is_development() else None,
        openapi_url="/openapi.json" if settings.is_development() else None,
    )

    # ── Rate limiting (P1-19) ────────────────────────────────────────────
    # The global request budget is enforced by app/api/rate_limiting.py, not
    # by slowapi's middleware: this FastAPI version keeps the included router
    # as one `_IncludedRouter` entry, so slowapi cannot resolve a route
    # handler and exempts every API route from its own limit.
    install_rate_limiting(app, per_minute=settings.rate_limit_per_minute)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)

    # ── CORS ───────────────────────────────────────────────────────────────
    # SEC-H-A: In production, only explicit CORS_ORIGINS allowed.
    # Wildcard platform regex (vercel.app, netlify.app, pages.dev) only for dev/staging.
    cors_kwargs: dict[str, Any] = {
        "allow_origins": settings.cors_origins_list,
        "allow_credentials": True,
        "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": [
            "Authorization",
            "Content-Type",
            "Accept",
            "X-Request-ID",
            "X-Requested-With",
            "X-CSRF-Token",
        ],
        "expose_headers": ["X-Request-ID", "Content-Type", "Content-Disposition"],
    }
    if not settings.is_production():
        cors_kwargs["allow_origin_regex"] = (
            r"^https:\/\/([a-zA-Z0-9_\-]+\.)*(pages\.dev|vercel\.app|netlify\.app)$"
        )
    app.add_middleware(CORSMiddleware, **cors_kwargs)

    # CSRF double-submit check for cookie-authenticated mutations.
    app.add_middleware(CsrfMiddleware)

    # ── GZip compression (threshold 1KB, skips small responses) ──────────────
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # ── Request ID ────────────────────────────────────────────────────────
    app.middleware("http")(request_id_middleware)

    # ── Tracing ────────────────────────────────────────────────────────────
    app.middleware("http")(tracing_middleware)

    # ── Defensive Security Headers ────────────────────────────────────────
    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if settings.is_production():
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # ── Exception handlers ────────────────────────────────────────────────
    _register_exception_handlers(app)

    # ── Routers ───────────────────────────────────────────────────────────
    app.include_router(api_router)

    return app


# ─── Entry point ──────────────────────────────────────────────────────────────

app = create_app()
