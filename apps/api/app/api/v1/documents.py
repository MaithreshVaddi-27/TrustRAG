"""
CiteLatch API — Document metadata retrieval routes.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from app.api.deps import get_current_user
from app.api.v1.schemas.kb import DocChunkResponse, DocResponse
from app.persistence.mongodb import Collections, get_collection
from app.security.exceptions import NotFoundError
from app.services.kb_service import delete_document, get_kb, serialize_doc

router = APIRouter(prefix="/documents", tags=["documents"])


async def _get_owned_document(doc_id: str, user_id_str: str) -> tuple[ObjectId, Mapping[str, Any]]:
    """Resolve ObjectId, load the document, and verify parent KB ownership."""
    try:
        oid = ObjectId(doc_id)
    except Exception as exc:
        # Static detail: bson's message echoes the malformed input back.
        raise NotFoundError("Document not found", detail="malformed id") from exc

    doc = await get_collection(Collections.DOCUMENTS).find_one({"_id": oid})
    if not doc:
        raise NotFoundError("Document not found")

    await get_kb(str(doc["knowledge_base_id"]), user_id_str)
    return oid, doc


@router.get("/{doc_id}", response_model=DocResponse, summary="Get document details")
async def get_document_endpoint(
    doc_id: str, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> DocResponse:
    """Fetch details of a specific document, validating user ownership of the parent KB."""
    oid, doc = await _get_owned_document(doc_id, str(current_user["_id"]))

    if doc.get("chunk_count") is None and doc.get("ingestion_status") in ("completed", "degraded"):
        chunk_total = await get_collection(Collections.DOCUMENT_CHUNKS).count_documents(
            {"document_id": oid}
        )
        doc = {**doc, "chunk_count": int(chunk_total)}

    return serialize_doc(doc)


@router.get(
    "/{doc_id}/chunks",
    response_model=list[DocChunkResponse],
    summary="List indexed chunks for a document",
)
async def list_document_chunks_endpoint(
    doc_id: str,
    limit: int = 50,
    skip: int = 0,
    current_user: Mapping[str, Any] = Depends(get_current_user),
) -> list[DocChunkResponse]:
    """Return ordered indexed segments stored for a document after KB ownership check."""
    oid, _doc = await _get_owned_document(doc_id, str(current_user["_id"]))

    capped = min(max(limit, 1), 200)
    cursor = (
        get_collection(Collections.DOCUMENT_CHUNKS)
        .find({"document_id": oid})
        .sort("chunk_index", 1)
        .skip(max(skip, 0))
        .limit(capped)
    )
    chunks: list[DocChunkResponse] = []
    async for ch in cursor:
        txt = ch.get("text") or ""
        chunks.append(
            DocChunkResponse(
                chunk_index=int(ch.get("chunk_index", len(chunks))),
                page=int(ch.get("page", 1) or 1),
                text=txt,
                char_count=len(txt),
            )
        )
    return chunks


@router.delete("/{doc_id}", status_code=204, summary="Delete a document")
async def delete_document_endpoint(
    doc_id: str, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> None:
    """Delete a document, its chunks, and associated vectors, validating user ownership."""
    await delete_document(doc_id, str(current_user["_id"]))


@router.get(
    "/{doc_id}/pages/{page}/image",
    summary="Serve an OCR page render (Answer → chunk → page → image chain)",
    response_class=FileResponse,
)
async def get_document_page_image_endpoint(
    doc_id: str, page: int, current_user: Mapping[str, Any] = Depends(get_current_user)
) -> FileResponse:
    """Serve the exact page render the OCR engine read for one document page.

    Ownership is verified through the parent knowledge base (same rule as the
    document detail route). 404 when the document, the page chunk, the stored
    ref, or the file itself is missing — never leak which of those it was
    beyond the status code.
    """
    from app.rag.ingestion import page_images as page_images_mod

    if page < 1:
        raise NotFoundError("Page image not found")

    oid, _doc = await _get_owned_document(doc_id, str(current_user["_id"]))

    chunk = await get_collection(Collections.DOCUMENT_CHUNKS).find_one(
        {"document_id": oid, "page": page}
    )
    ref = (chunk or {}).get("page_image_ref")
    path = page_images_mod.resolve_page_image_path(ref) if ref else None
    if path is None:
        raise NotFoundError("Page image not found")
    return FileResponse(str(path), media_type="image/png")
