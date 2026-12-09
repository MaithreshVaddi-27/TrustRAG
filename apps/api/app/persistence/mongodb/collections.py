"""Collection name constants and the active-database accessor."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .client import get_database

if TYPE_CHECKING:
    from motor.motor_asyncio import AsyncIOMotorCollection

# ─── Collection name constants ────────────────────────────────────────────────
# These names must never be scattered as string literals through the codebase.


class Collections:
    USERS = "users"
    KNOWLEDGE_BASES = "knowledge_bases"
    DOCUMENTS = "documents"
    DOCUMENT_CHUNKS = "document_chunks"
    ANALYSES = "analyses"
    CLAIMS = "claims"
    EVIDENCE = "evidence"
    RECOVERY_RUNS = "recovery_runs"
    TRACE_EVENTS = "trace_events"
    REVOKED_TOKENS = "revoked_tokens"
    STREAM_TICKETS = "stream_tickets"
    FAILED_LOGINS = "failed_logins"


def get_collection(name: str) -> AsyncIOMotorCollection:
    """Return a named collection from the active database."""
    return get_database()[name]
