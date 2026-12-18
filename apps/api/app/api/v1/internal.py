"""
CiteLatch API — Internal service-to-service endpoints.

These endpoints are protected by service token authentication and are
intended for communication between CiteLatch microservices (workers, gateways, etc.).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, field_validator

from app.api.deps import enforce_service_tenant, require_service_permission
from app.llm.model_registry import registry_status
from app.rag.retrieval.retriever import retrieve_hybrid_chunks
from app.rag.verification.verifier import batch_verify_claims_nli
from app.security.exceptions import AuthorizationError, NotFoundError, RetrievalOutageError
from app.security.security import create_service_token
from app.services.kb_service import add_document, get_kb

# Cost-DoS backstop for service-to-service routes (generous: functionality is
# already gated by service-token permissions, this only bounds LLM fan-out).

router = APIRouter(prefix="/internal", tags=["internal"])


class InternalDocumentIngest(BaseModel):
    """Strict body for service-triggered ingestion (422, never 500, on bad input)."""

    filename: str
    file_size: int
    content_hash: str
    user_id: str
    effective_from: datetime | None = None
    effective_until: datetime | None = None

    @field_validator("user_id")
    @classmethod
    def _valid_user_id(cls, value: str) -> str:
        if not ObjectId.is_valid(value):
            raise ValueError("user_id must be a valid ObjectId")
        return value

    @field_validator("file_size")
    @classmethod
    def _non_negative_size(cls, value: int) -> int:
        if value < 0:
            raise ValueError("file_size must be non-negative")
        return value


# ─── Service Token Management ─────────────────────────────────────────────────


@router.post(
    "/tokens",
    status_code=status.HTTP_201_CREATED,
    summary="Generate service token (admin only)",
)
async def generate_service_token_endpoint(
    service_name: str,
    permissions: list[str],
    bound_kb_id: str | None = None,
    bound_user_id: str | None = None,
    current_service: Mapping[str, Any] = Depends(require_service_permission("admin:token:create")),
) -> dict[str, Any]:
    """
    Generate a new service token for a microservice.

    Requires admin:token:create permission.
    """
    token = create_service_token(
        service_name=service_name,
        permissions=permissions,
        bound_kb_id=bound_kb_id,
        bound_user_id=bound_user_id,
    )
    return {
        "service_name": service_name,
        "token": token,
        "permissions": permissions,
    }


# ─── Internal Ingestion Endpoints ────────────────────────────────────────────


@router.post(
    "/ingest/document",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Internal document ingestion trigger",
)
async def internal_ingest_document(
    kb_id: str,
    document_data: InternalDocumentIngest,
    current_service: Mapping[str, Any] = Depends(require_service_permission("ingest:write")),
) -> dict[str, Any]:
    """
    Trigger document ingestion from an internal service (e.g., worker, scheduler).

    Requires ingest:write permission. Malformed bodies are rejected with 422
    (the strict schema above); tenant binding of service tokens remains a
    tracked hardening item (M-2) — the KB-ownership check inside add_document
    is the current cross-tenant backstop.
    """
    service_name = current_service.get("sub")

    enforce_service_tenant(current_service, kb_id, document_data.user_id)

    # Add document metadata
    doc = await add_document(
        kb_id_str=kb_id,
        filename=document_data.filename,
        file_size=document_data.file_size,
        content_hash=document_data.content_hash,
        user_id_str=document_data.user_id,
        effective_from=document_data.effective_from,
        effective_until=document_data.effective_until,
    )

    return {
        "document_id": doc.id,
        "status": "queued",
        "triggered_by": service_name,
    }


# ─── Internal Search/Retrieval ────────────────────────────────────────────────


@router.post(
    "/search",
    summary="Internal hybrid search",
)
async def internal_search(
    kb_id: str,
    query: str = Query(..., min_length=1, max_length=2000, description="Search query"),
    top_k: int = Query(10, ge=1, le=50, description="Number of chunks to retrieve"),
    current_service: Mapping[str, Any] = Depends(require_service_permission("search:read")),
) -> dict[str, Any]:
    """
    Perform hybrid search from an internal service.

    Requires search:read permission.
    """
    enforce_service_tenant(current_service, kb_id)
    # A user-bound token without a KB binding must still be confined to that
    # user's KBs — enforce_service_tenant only checks bound_kb_id here.
    bound_user = current_service.get("bound_user_id")
    if bound_user and not current_service.get("bound_kb_id"):
        try:
            await get_kb(kb_id, str(bound_user))
        except (NotFoundError, AuthorizationError) as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Service token not authorized for this knowledge base",
            ) from exc
    try:
        top_k = max(1, min(int(top_k), 50))
    except (TypeError, ValueError):
        top_k = 10
    try:
        results = await retrieve_hybrid_chunks(query=query, kb_id=kb_id, top_k_override=top_k)
    except RetrievalOutageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retrieval service temporarily unavailable",
        ) from exc

    return {
        "results": results,
        "count": len(results),
    }


# ─── Internal Verification ───────────────────────────────────────────────────


@router.post(
    "/verify/claims",
    summary="Internal claim verification",
)
async def internal_verify_claims(
    claims: list[str],
    evidence_texts: list[str],
    current_service: Mapping[str, Any] = Depends(require_service_permission("verify:execute")),
) -> dict[str, Any]:
    """
    Verify claims against evidence from an internal service.

    Requires verify:execute permission.
    """
    # Cost-DoS guard: unbounded lists or multi-MB claims fan out to LLM calls.
    claims = [str(c)[:2000] for c in claims[:20]]
    evidence_texts = [t[:4000] for t in evidence_texts[:20]]
    fake_chunks = [
        {"chunk_id": f"ev_{idx}", "text": text} for idx, text in enumerate(evidence_texts)
    ]
    verdicts = await batch_verify_claims_nli(claims=claims, chunks=fake_chunks)

    return {
        "verdicts": verdicts,
    }


# ─── Health & Status ──────────────────────────────────────────────────────────


# Liveness/readiness live at /api/v1/health and /api/v1/health/ready (which
# actually probes Mongo + Qdrant). A hardcoded "healthy" here would report
# success during an outage.


@router.get(
    "/status",
    summary="Detailed internal service status",
)
async def internal_status(
    current_service: Mapping[str, Any] = Depends(require_service_permission("admin:status:read")),
) -> dict[str, Any]:
    """
    Detailed status for internal monitoring.

    Requires admin:status:read permission.
    """
    return {
        "service": "trustrag-api",
        "status": "operational",
        "models": registry_status(),
    }
