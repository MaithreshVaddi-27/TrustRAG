"""
CiteLatch API — Knowledge Base routes.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    UploadFile,
    status,
)

from app.api.deps import get_current_user
from app.api.v1.schemas.kb import DocResponse, KBCreate, KBResponse, KBRollbackResponse
from app.config import get_model_config
from app.observability.logging import get_logger
from app.rag.ingestion.chunking_strategies import get_chunking_strategy
from app.rag.ingestion.parser import parse_document
from app.rag.ingestion.pipeline import index_parsed_chunks
from app.security.exceptions import FileTooLargeError, UnsupportedFormatError
from app.services import kb_service

logger = get_logger(__name__)

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


@router.post(
    "",
    response_model=KBResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new knowledge base",
)
async def create_kb_endpoint(
    schema: KBCreate, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> KBResponse:
    """Create a new collection of documents under user ownership."""
    return await kb_service.create_kb(schema, str(current_user["_id"]))


@router.get("", response_model=list[KBResponse], summary="List all user knowledge bases")
async def list_kbs_endpoint(
    current_user: Mapping[str, Any] = Depends(get_current_user),
    limit: int = Query(200, ge=1, le=500, description="Max records to return"),
    skip: int = Query(0, ge=0, description="Records to skip for pagination"),
) -> list[KBResponse]:
    """List all knowledge bases owned by the authenticated user."""
    return await kb_service.list_kbs(str(current_user["_id"]), limit=limit, skip=skip)


@router.get("/{kb_id}", response_model=KBResponse, summary="Retrieve knowledge base metadata")
async def get_kb_endpoint(
    kb_id: str, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> KBResponse:
    """Retrieve detailed knowledge base configuration and verify ownership."""
    return await kb_service.get_kb(kb_id, str(current_user["_id"]))


@router.delete(
    "/{kb_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a knowledge base"
)
async def delete_kb_endpoint(
    kb_id: str, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> None:
    """Delete knowledge base and all registered documents from DB and vector storage."""
    await kb_service.delete_kb(kb_id, str(current_user["_id"]))


@router.post(
    "/{kb_id}/snapshots",
    response_model=KBResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Snapshot a knowledge base for rollback",
)
async def create_snapshot_endpoint(
    kb_id: str,
    version: str = Query("1.0", min_length=1, max_length=32),
    current_user: Mapping[str, Any] = Depends(get_current_user),
) -> KBResponse:
    """Copy documents, chunks, vectors, and referenced OCR images.

    The source may have at most 10,000 documents and 10,000 chunks, and
    must have no pending or processing uploads.
    """
    return await kb_service.create_kb_snapshot(kb_id, str(current_user["_id"]), version=version)


@router.post(
    "/{kb_id}/rollback/{snapshot_id}",
    response_model=KBRollbackResponse,
    summary="Roll back a knowledge base to a snapshot",
)
async def rollback_kb_endpoint(
    kb_id: str,
    snapshot_id: str,
    current_user: Mapping[str, Any] = Depends(get_current_user),
) -> KBRollbackResponse:
    """Restore the snapshot's state as the live KB.

    Use the returned ID even if cleanup_incomplete is true. In that case the
    original needs separate cleanup; do not repeat the rollback.
    An unverified or inconsistent snapshot returns 409 without removing the
    live KB. Legacy snapshots without a completion record cannot be promoted.
    """
    return await kb_service.rollback_kb_to_snapshot(kb_id, snapshot_id, str(current_user["_id"]))


@router.get(
    "/{kb_id}/documents",
    response_model=list[DocResponse],
    summary="List documents in knowledge base",
)
async def list_documents_endpoint(
    kb_id: str,
    current_user: Mapping[str, Any] = Depends(get_current_user),
    limit: int = Query(200, ge=1, le=500, description="Max records to return"),
    skip: int = Query(0, ge=0, description="Records to skip for pagination"),
) -> list[DocResponse]:
    """List all documents registered in this knowledge base."""
    return await kb_service.list_kb_documents(
        kb_id, str(current_user["_id"]), limit=limit, skip=skip
    )


async def _ingest_content(
    *,
    content: bytes,
    filename: str,
    file_size: int,
    content_hash: str,
    kb_id: str,
    current_user: Mapping[str, Any],
    cfg: Any,
    background_tasks: BackgroundTasks,
) -> DocResponse:
    """Parse, chunk, register and schedule indexing for one document's bytes.

    Shared by the upload and URL-ingest routes, which used to carry separate
    copies of this pipeline. Only the leading filename/extension validation
    differs between them, and each route still owns that. Parsing and chunking
    run in a worker thread so neither route blocks the event loop on CPU-heavy
    work.
    """
    await kb_service.get_kb(kb_id, str(current_user["_id"]))
    stream = io.BytesIO(content)
    pages, eff_from, eff_until = await asyncio.to_thread(parse_document, filename, stream)

    chunks = await asyncio.to_thread(
        get_chunking_strategy().chunk,
        pages,
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
    )

    doc = await kb_service.add_document(
        kb_id_str=kb_id,
        filename=filename,
        file_size=file_size,
        content_hash=content_hash,
        user_id_str=str(current_user["_id"]),
        effective_from=eff_from,
        effective_until=eff_until,
    )

    try:
        from bson import ObjectId as _ObjectId

        from app.persistence.mongodb import Collections as _Collections
        from app.persistence.mongodb import get_collection as _get_collection

        ocr_attempted = sum(1 for p in pages if p.get("ocr_attempted"))
        ocr_failed = sum(1 for p in pages if p.get("ocr_failed"))
        if ocr_attempted or ocr_failed:
            await _get_collection(_Collections.DOCUMENTS).update_one(
                {"_id": _ObjectId(doc.id)},
                {
                    "$set": {
                        "ocr_pages_attempted": ocr_attempted,
                        "ocr_pages_failed": ocr_failed,
                    }
                },
            )
    except Exception as exc:
        logger.debug("OCR stats persist skipped", error=str(exc))

    # Indexing runs in the background: the client gets a document record back
    # immediately and the knowledge base becomes searchable shortly after.
    background_tasks.add_task(
        index_parsed_chunks,
        doc_id_str=doc.id,
        kb_id_str=kb_id,
        chunks=chunks,
    )
    return doc


@router.post(
    "/{kb_id}/documents",
    response_model=DocResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and register document",
)
async def upload_document_endpoint(
    kb_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: Mapping[str, Any] = Depends(get_current_user),
) -> DocResponse:
    """
    Upload and parse a document.

    Accepts PDF, TXT, or MD files up to 20MB.
    Enforces format validation, parses content immediately,
    and runs dense/sparse embedding indexing in background.
    """
    # Verify file extension
    cfg = get_model_config()
    allowed_extensions = {
        ext if ext.startswith(".") else f".{ext}" for ext in cfg.supported_formats
    }
    raw_filename = file.filename or "document.txt"
    filename = Path(raw_filename[:255]).name.replace("\x00", "").strip() or "document.txt"
    filename = filename[:255]
    ext = "." + filename.split(".")[-1].lower() if "." in filename else ""
    if ext not in allowed_extensions:
        raise UnsupportedFormatError(
            f"Unsupported file format '{ext}'",
            detail=f"Only the following formats are accepted: {sorted(allowed_extensions)}",
        )

    # Read content in 1MB chunks with streaming size guard to prevent OOM
    max_file_size = cfg.max_file_size_mb * 1024 * 1024
    chunk_size = 1024 * 1024
    content_chunks = []
    total_bytes = 0

    while chunk := await file.read(chunk_size):
        total_bytes += len(chunk)
        if total_bytes > max_file_size:
            raise FileTooLargeError(
                "Document upload failed",
                detail=(
                    f"File exceeds maximum limit of {cfg.max_file_size_mb}MB "
                    f"(stream halted after reading {total_bytes / (1024 * 1024):.2f}MB)"
                ),
            )
        content_chunks.append(chunk)

    content = b"".join(content_chunks)
    file_size = len(content)

    # Compute content hash
    content_hash = hashlib.sha256(content).hexdigest()

    return await _ingest_content(
        content=content,
        filename=filename,
        file_size=file_size,
        content_hash=content_hash,
        kb_id=kb_id,
        current_user=current_user,
        cfg=cfg,
        background_tasks=background_tasks,
    )
