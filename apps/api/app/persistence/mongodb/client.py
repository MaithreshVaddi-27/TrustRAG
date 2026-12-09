"""MongoDB connection lifecycle: the client singleton, retry policy and database handle."""

from __future__ import annotations

import asyncio
from typing import Any

import certifi
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import PyMongoError

from app.config.settings import get_settings
from app.observability.logging import get_logger
from app.security.exceptions import DatabaseError

logger = get_logger(__name__)

# Retry policy for the initial connection. Atlas M0 (free tier) clusters
# auto-pause when idle and take 30-90s to resume on the first request —
# while resuming, in-flight TLS handshakes get reset/aborted, which is
# indistinguishable on the wire from a network problem. A single 5s
# attempt (the old behavior) can never survive that; retrying with
# backoff for a couple of minutes does, with no user action needed.
_CONNECT_MAX_ATTEMPTS = 12
_CONNECT_INITIAL_BACKOFF_SECONDS = 3.0
_CONNECT_MAX_BACKOFF_SECONDS = 20.0


def _validate_mongodb_uri(uri: str) -> None:
    """Reject a permanently unusable MONGODB_URI before entering the retry loop.

    Two distinct failures live here, and neither is worth retrying:

    * `pymongo` raises ``InvalidURI`` (a PyMongoError) straight from the client
      constructor for a syntactically broken address.
    * An out-of-range port raises a plain ``ValueError`` — notably NOT a
      PyMongoError, so without this check it escapes the retry handler entirely
      and bypasses the DatabaseError translation.

    Both surface as a config typo, so the error says so and names the variable.
    """
    from pymongo.uri_parser import parse_uri

    try:
        parse_uri(uri)
    except ValueError as exc:
        raise DatabaseError(
            f"MONGODB_URI is not a valid MongoDB connection string: {exc}",
            detail="Fix the MONGODB_URI value in .env (for example mongodb://localhost:27017).",
        ) from exc
    except Exception as exc:  # InvalidURI and friends
        raise DatabaseError(
            f"MONGODB_URI is not a valid MongoDB connection string: {exc}",
            detail="Fix the MONGODB_URI value in .env (for example mongodb://localhost:27017).",
        ) from exc


# ─── Client singleton ─────────────────────────────────────────────────────────

_client: AsyncIOMotorClient | None = None
_database: AsyncIOMotorDatabase | None = None


async def connect_db() -> None:
    """
    Establish MongoDB connection.
    Called once during FastAPI lifespan startup.

    Retries with exponential backoff instead of failing on the first
    attempt — Atlas M0 clusters resuming from auto-pause, or a flaky
    first handshake, both look like a hard failure to a single attempt
    but succeed within a few retries.
    """
    global _client, _database
    settings = get_settings()

    logger.info(
        "Connecting to MongoDB",
        database=settings.mongodb_database,
    )

    backoff = _CONNECT_INITIAL_BACKOFF_SECONDS
    last_exc: Exception | None = None

    # Fail fast on a permanently invalid URI. A malformed address is not a
    # transient outage: retrying it 12 times with exponential backoff just delays
    # the same fatal error by minutes and buries it under retry warnings. Doing
    # this before the loop also means the actionable message below names the
    # actual problem (a typo in MONGODB_URI) rather than "check your config".
    _validate_mongodb_uri(settings.mongodb_uri)

    for attempt in range(1, _CONNECT_MAX_ATTEMPTS + 1):
        # Bound before the try: AsyncIOMotorClient itself can raise (a malformed
        # but syntactically parseable URI raises InvalidURI from the constructor),
        # in which case the except handler must not reference an unbound name.
        candidate_client: AsyncIOMotorClient | None = None
        try:
            uri_lower = settings.mongodb_uri.lower()
            is_local = (
                "localhost" in uri_lower or "127.0.0.1" in uri_lower
            ) and "replicaset=" not in uri_lower

            client_kwargs: dict[str, Any] = {
                "serverSelectionTimeoutMS": 3000 if is_local else 10000,
                "connectTimeoutMS": 5000 if is_local else 10000,
                "socketTimeoutMS": 30000,
                "maxPoolSize": 50,
                "minPoolSize": 2,
                "maxIdleTimeMS": 45000,
                "tz_aware": True,
            }
            if not is_local:
                client_kwargs["retryWrites"] = True
                client_kwargs["w"] = "majority"

            if "mongodb+srv" in uri_lower or "tls=true" in uri_lower or "ssl=true" in uri_lower:
                client_kwargs["tlsCAFile"] = certifi.where()

            candidate_client = AsyncIOMotorClient(
                settings.mongodb_uri,
                **client_kwargs,
            )
            candidate_db = candidate_client[settings.mongodb_database]
            # Ping to verify connection before startup completes
            await candidate_db.command("ping")

            _client = candidate_client
            _database = candidate_db
            logger.info(
                "MongoDB connection established",
                database=settings.mongodb_database,
                attempt=attempt,
            )
            return
        except (PyMongoError, ValueError) as exc:
            # ValueError is included deliberately: pymongo raises it for an
            # out-of-range port ("Port must be an integer between 0 and 65535")
            # and that is NOT a PyMongoError, so without it a typo'd URI escapes
            # this handler entirely — skipping the retry/backoff policy and the
            # DatabaseError translation below.
            last_exc = exc
            if candidate_client is not None:
                try:
                    candidate_client.close()
                except Exception as close_exc:  # pragma: no cover - best effort
                    logger.debug("MongoDB client close failed", error=str(close_exc))
            if attempt == _CONNECT_MAX_ATTEMPTS:
                break
            logger.warning(
                "MongoDB connection attempt failed, retrying",
                attempt=attempt,
                max_attempts=_CONNECT_MAX_ATTEMPTS,
                retry_in_seconds=backoff,
                error=str(exc),
            )
            await asyncio.sleep(backoff)
            backoff = min(backoff * 1.5, _CONNECT_MAX_BACKOFF_SECONDS)

    from urllib.parse import urlsplit

    try:
        _uri = settings.mongodb_uri
        _host_hint = urlsplit(_uri).hostname or _uri.split("@")[-1].split("/")[0][:60]
    except Exception:
        _host_hint = "unknown host"
    logger.error(
        "MongoDB connection failed after all retries",
        attempts=_CONNECT_MAX_ATTEMPTS,
        error=str(last_exc),
    )
    raise DatabaseError(
        f"Failed to connect to MongoDB at {_host_hint} after repeated retries. "
        "Check MONGODB_URI and ensure mongod is running "
        "(macOS: brew services start mongodb-community; "
        "Linux: sudo systemctl enable --now mongod; Windows: net start MongoDB).",
        detail=str(last_exc),
    ) from last_exc


async def disconnect_db() -> None:
    """Close MongoDB connection. Called during FastAPI lifespan shutdown."""
    global _client, _database
    if _client is not None:
        logger.info("Closing MongoDB connection")
        _client.close()
        _client = None
        _database = None


def is_connected() -> bool:
    """True when a database handle is active (lifespan completed)."""
    return _database is not None


def get_database() -> AsyncIOMotorDatabase:
    """Return the active database instance."""
    if _database is None:
        raise DatabaseError(
            "Database not initialized. Did startup fail?",
            detail="Call connect_db() during application lifespan.",
        )
    return _database
