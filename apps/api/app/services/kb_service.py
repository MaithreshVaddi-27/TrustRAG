"""
CiteLatch — Knowledge Base and Document management business logic.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha256
from json import dumps
from typing import Any, cast

import pymongo.errors
from bson import ObjectId
from qdrant_client.http import models

from app.api.v1.schemas.kb import DocResponse, KBCreate, KBResponse, KBRollbackResponse
from app.observability.logging import get_logger
from app.persistence.mongodb import Collections, get_collection
from app.persistence.qdrant import delete_kb_collection, get_collection_name, get_qdrant_client
from app.rag.ingestion import page_images as page_images_mod
from app.security.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    VectorStoreError,
)

logger = get_logger(__name__)


def serialize_kb(kb_doc: Mapping[str, Any], doc_count: int = 0) -> KBResponse:
    """Helper to convert MongoDB KB document to Pydantic KBResponse."""
    # Extract version info
    version = kb_doc.get("version", "1.0")
    parent_kb_id = kb_doc.get("parent_kb_id")
    is_snapshot = kb_doc.get("is_snapshot", False)

    return KBResponse(
        id=str(kb_doc["_id"]),
        name=kb_doc["name"],
        description=kb_doc.get("description", ""),
        user_id=str(kb_doc["user_id"]),
        document_count=doc_count,
        created_at=kb_doc["created_at"],
        version=version,
        parent_kb_id=str(parent_kb_id) if parent_kb_id else None,
        is_snapshot=is_snapshot,
        embedding_model=kb_doc.get("embedding_model"),
        embedding_dim=kb_doc.get("embedding_dim"),
    )


def serialize_doc(doc_doc: Mapping[str, Any]) -> DocResponse:
    """Helper to convert MongoDB Document document to Pydantic DocResponse."""
    return DocResponse(
        id=str(doc_doc["_id"]),
        knowledge_base_id=str(doc_doc["knowledge_base_id"]),
        filename=doc_doc["filename"],
        file_size=doc_doc["file_size"],
        content_hash=doc_doc["content_hash"],
        version=doc_doc.get("version"),
        ingestion_status=doc_doc.get("ingestion_status", "pending"),
        chunk_count=doc_doc.get("chunk_count"),
        error_message=doc_doc.get("error_message"),
        effective_from=doc_doc.get("effective_from"),
        effective_until=doc_doc.get("effective_until"),
        created_at=doc_doc["created_at"],
    )


async def create_kb(schema: KBCreate, user_id: str) -> KBResponse:
    """Create a new knowledge base linked to user."""
    kb_coll = get_collection(Collections.KNOWLEDGE_BASES)
    kb_doc = {
        "name": schema.name.strip(),
        "description": schema.description.strip(),
        "user_id": ObjectId(user_id),
        "created_at": datetime.now(UTC),
        "version": "1.0",
        "parent_kb_id": None,
        "is_snapshot": False,
    }
    result = await kb_coll.insert_one(kb_doc)
    kb_doc["_id"] = result.inserted_id
    return serialize_kb(kb_doc, 0)


async def get_kb(kb_id_str: str, user_id_str: str) -> KBResponse:
    """
    Retrieve knowledge base by ID and verify ownership.

    Raises NotFoundError or AuthorizationError on security check failure.
    """
    kb = await _get_owned_kb_doc(kb_id_str, user_id_str)
    doc_count = await get_collection(Collections.DOCUMENTS).count_documents(
        {"knowledge_base_id": kb["_id"]}
    )
    return serialize_kb(kb, doc_count)


async def _get_owned_kb_doc(kb_id_str: str, user_id_str: str) -> Mapping[str, Any]:
    try:
        kb_id = ObjectId(kb_id_str)
    except Exception as exc:
        raise NotFoundError("Knowledge Base not found") from exc

    kb = await get_collection(Collections.KNOWLEDGE_BASES).find_one({"_id": kb_id})
    if not kb:
        raise NotFoundError("Knowledge Base not found")
    if str(kb["user_id"]) != user_id_str:
        raise AuthorizationError("Access denied", detail="You do not own this knowledge base")
    return cast(Mapping[str, Any], kb)


async def list_kbs(user_id_str: str, limit: int = 200, skip: int = 0) -> list[KBResponse]:
    """List all knowledge bases owned by user with document counts in a single aggregation."""
    kb_coll = get_collection(Collections.KNOWLEDGE_BASES)
    doc_coll = get_collection(Collections.DOCUMENTS)

    # Fetch all KBs owned by user in one query
    user_obj_id = ObjectId(user_id_str)
    capped = min(max(limit, 1), 500)
    kbs_raw = (
        await kb_coll.find({"user_id": user_obj_id})
        .sort("created_at", -1)
        .skip(skip)
        .limit(capped)
        .to_list(capped)
    )
    if len(kbs_raw) == 500 and skip == 0:
        from app.observability.logging import get_logger as _get_logger

        _get_logger(__name__).warning("KB list truncated at 500; use skip/limit pagination")

    if not kbs_raw:
        return []

    # Batch-fetch document counts using a single aggregation (avoids N+1 per-KB count queries)
    kb_ids = [kb["_id"] for kb in kbs_raw]
    count_pipeline: list[dict[str, Any]] = [
        {"$match": {"knowledge_base_id": {"$in": kb_ids}}},
        {"$group": {"_id": "$knowledge_base_id", "count": {"$sum": 1}}},
    ]
    count_map: dict = {}
    async for row in doc_coll.aggregate(count_pipeline):
        count_map[row["_id"]] = row["count"]

    return [serialize_kb(kb, count_map.get(kb["_id"], 0)) for kb in kbs_raw]


async def delete_kb(kb_id_str: str, user_id_str: str) -> None:
    """
    Delete a knowledge base and all associated documents.

    Verifies ownership before deleting.
    This is an irreversible hard delete: Mongo documents/chunks, the Qdrant
    vector collection, and the KB record are all removed. Snapshots follow the
    same path via their own ids.
    """
    # Ensure KB exists and belongs to the user
    kb = await get_kb(kb_id_str, user_id_str)
    kb_id = ObjectId(kb_id_str)

    # Vectors FIRST: a failed drop must leave all metadata intact for retry.
    # Mongo-first ordering would delete records and then fail on vectors,
    # leaving a live KB whose collection still serves "deleted" evidence.
    # (Snapshots follow the same path via their own ids.)
    await delete_kb_collection(kb_id_str)

    # 1. Delete associated documents in MongoDB
    await get_collection(Collections.DOCUMENTS).delete_many({"knowledge_base_id": kb_id})

    # 2. Delete associated document chunks in MongoDB
    await get_collection(Collections.DOCUMENT_CHUNKS).delete_many({"knowledge_base_id": kb_id})

    # 3. Delete the KB record itself
    await get_collection(Collections.KNOWLEDGE_BASES).delete_one({"_id": kb_id})

    # 4. Purge OCR page-image files (page-image chain). Best-effort, never raises.
    page_images_mod.delete_kb_page_images(kb_id_str)

    logger.info(
        "KB permanently deleted with all associated data",
        kb_id=kb_id_str,
        was_snapshot=kb.is_snapshot,
    )


async def add_document(
    kb_id_str: str,
    filename: str,
    file_size: int,
    content_hash: str,
    user_id_str: str,
    effective_from: datetime | None = None,
    effective_until: datetime | None = None,
    version: str = "1.0",
    is_snapshot: bool = False,
) -> DocResponse:
    """
    Add a document metadata record. Verifies KB ownership first.
    Returns 409 Conflict if a document with the same content_hash already exists in the KB,
    unless that document failed ingestion — in which case its record is reset so the
    caller can retry the same bytes instead of being locked out permanently.
    """
    # Verify owner
    await get_kb(kb_id_str, user_id_str)

    doc_coll = get_collection(Collections.DOCUMENTS)
    doc_doc = {
        "user_id": ObjectId(user_id_str),
        "knowledge_base_id": ObjectId(kb_id_str),
        "filename": filename,
        "file_size": file_size,
        "content_hash": content_hash,
        "ingestion_status": "pending",
        "error_message": None,
        "effective_from": effective_from,
        "effective_until": effective_until,
        "created_at": datetime.now(UTC),
        "version": version,
        "is_snapshot": is_snapshot,
    }

    try:
        result = await doc_coll.insert_one(doc_doc)
        doc_doc["_id"] = result.inserted_id

        return serialize_doc(doc_doc)
    except pymongo.errors.DuplicateKeyError as exc:
        if "doc_kb_content_hash_unique" in str(exc):
            existing = await doc_coll.find_one(
                {
                    "user_id": ObjectId(user_id_str),
                    "knowledge_base_id": ObjectId(kb_id_str),
                    "content_hash": content_hash,
                }
            )
            if existing is not None and existing.get("ingestion_status") == "failed":
                # A failed ingest must not poison its content hash forever. Reset
                # the same record so the caller's background indexing task retries
                # under a stable document ID. Chunk cleanup is owned by the
                # indexing pipeline, which clears prior chunks for this document.
                reset = {
                    "filename": filename,
                    "file_size": file_size,
                    "effective_from": effective_from,
                    "effective_until": effective_until,
                    "ingestion_status": "pending",
                    "chunk_count": None,
                    "error_message": None,
                    "created_at": datetime.now(UTC),
                    "version": version,
                    "is_snapshot": is_snapshot,
                }
                await doc_coll.update_one({"_id": existing["_id"]}, {"$set": reset})
                existing.update(reset)
                logger.info(
                    "Failed document reset for re-ingest",
                    doc_id=str(existing["_id"]),
                    kb_id=kb_id_str,
                )
                return serialize_doc(existing)
            raise ConflictError(
                "Document with identical content already exists in this knowledge base",
                detail=f"content_hash: {content_hash}",
            ) from exc
        raise


async def list_kb_documents(
    kb_id_str: str, user_id_str: str, limit: int = 200, skip: int = 0
) -> list[DocResponse]:
    """List all documents registered in a knowledge base."""
    # Verify owner
    await get_kb(kb_id_str, user_id_str)

    doc_coll = get_collection(Collections.DOCUMENTS)
    raw_docs: list[dict[str, Any]] = []
    capped = min(max(limit, 1), 500)
    cursor = (
        doc_coll.find({"knowledge_base_id": ObjectId(kb_id_str)})
        .sort("created_at", -1)
        .skip(skip)
        .limit(capped)
    )
    async for d in cursor:
        raw_docs.append(d)

    missing_ids = [
        d["_id"]
        for d in raw_docs
        if d.get("chunk_count") is None and d.get("ingestion_status") in ("completed", "degraded")
    ]
    chunk_counts: dict[Any, int] = {}
    if missing_ids:
        chunks_coll = get_collection(Collections.DOCUMENT_CHUNKS)
        agg = chunks_coll.aggregate(
            [
                {"$match": {"document_id": {"$in": missing_ids}}},
                {"$group": {"_id": "$document_id", "count": {"$sum": 1}}},
            ]
        )
        async for row in agg:
            chunk_counts[row["_id"]] = int(row.get("count", 0))

    return [
        serialize_doc({**d, "chunk_count": chunk_counts.get(d["_id"], d.get("chunk_count"))})
        for d in raw_docs
    ]


async def create_kb_snapshot(kb_id_str: str, user_id_str: str, version: str = "1.0") -> KBResponse:
    """Create a snapshot/version of a knowledge base for rollback capability.

    Creates a new KB that is a copy of the current state, with version tracking.
    The original KB remains unchanged, and the snapshot can be used for rollback.
    """
    current_kb = await _get_owned_kb_doc(kb_id_str, user_id_str)
    kb_coll = get_collection(Collections.KNOWLEDGE_BASES)
    source_rows = {"knowledge_base_id": current_kb["_id"]}
    doc_coll = get_collection(Collections.DOCUMENTS)
    chunks_coll = get_collection(Collections.DOCUMENT_CHUNKS)
    # Keep the existing memory bound, but reject instead of truncating.
    existing_docs = await doc_coll.find(source_rows).to_list(10_001)
    existing_chunks = await chunks_coll.find(source_rows).to_list(10_001)
    if len(existing_docs) > 10_000 or len(existing_chunks) > 10_000:
        raise ConflictError("Snapshot exceeds the 10,000 document or chunk copy limit")
    if any(
        d.get("ingestion_status", "pending") in {"pending", "processing"} for d in existing_docs
    ):
        raise ConflictError("Wait for document ingestion to finish before taking a snapshot")

    # Create snapshot KB with incremented version
    snapshot_name = f"{current_kb['name']} - Snapshot {version}"
    snapshot_desc = f"{current_kb.get('description', '')} (Snapshot: {version})"

    snapshot_doc = {
        "name": snapshot_name,
        "description": snapshot_desc,
        "user_id": current_kb["user_id"],
        "created_at": datetime.now(UTC),
        "version": version,
        "parent_kb_id": ObjectId(kb_id_str),
        "is_snapshot": True,
    }

    result = await kb_coll.insert_one(snapshot_doc)
    snapshot_doc["_id"] = result.inserted_id
    snapshot_id_str = str(result.inserted_id)

    # Live doc id -> snapshot doc id, so chunk/vector references stay valid
    # after rollback (snapshot docs are re-inserted with fresh ObjectIds).
    doc_id_map: dict[str, str] = {}

    now_snap = datetime.now(UTC)
    doc_copies: list[dict[str, Any]] = []
    for existing_doc in existing_docs:
        new_doc_id = ObjectId()
        doc_id_map[str(existing_doc["_id"])] = str(new_doc_id)
        doc_copies.append(
            {
                "_id": new_doc_id,
                "user_id": current_kb["user_id"],
                "knowledge_base_id": ObjectId(result.inserted_id),
                "filename": existing_doc["filename"],
                "file_size": existing_doc["file_size"],
                "content_hash": existing_doc["content_hash"],
                "ingestion_status": existing_doc.get("ingestion_status", "pending"),
                "error_message": existing_doc.get("error_message"),
                "effective_from": existing_doc.get("effective_from"),
                "effective_until": existing_doc.get("effective_until"),
                "created_at": now_snap,
                "version": version,
                "is_snapshot": True,
            }
        )
    try:
        if doc_copies:
            await doc_coll.insert_many(doc_copies)

        doc_version_map = {str(d["_id"]): d.get("version", "1.0") for d in existing_docs}
        chunk_copies: list[dict[str, Any]] = []
        image_refs: dict[tuple[str, int], str | None] = {}
        copied_images: dict[tuple[str, str], str] = {}
        for chunk in existing_chunks:
            source_doc_id = str(chunk["document_id"])
            remapped_doc_id = doc_id_map.get(source_doc_id)
            chunk_key = (source_doc_id, chunk["chunk_index"])
            if remapped_doc_id is None or chunk_key in image_refs:
                raise ConflictError(
                    "Source has orphaned or duplicate chunks; snapshot not completed"
                )
            new_image_ref = None
            if source_ref := chunk.get("page_image_ref"):
                image_key = (remapped_doc_id, source_ref)
                new_image_ref = copied_images.get(image_key)
                if new_image_ref is None:
                    new_image_ref = page_images_mod.copy_page_image(
                        source_ref, snapshot_id_str, remapped_doc_id
                    )
                    if new_image_ref is None:
                        raise ConflictError("Could not copy OCR page image; snapshot not completed")
                    copied_images[image_key] = new_image_ref
            image_refs[chunk_key] = new_image_ref
            chunk_copies.append(
                {
                    "document_id": ObjectId(remapped_doc_id),
                    "knowledge_base_id": ObjectId(result.inserted_id),
                    "user_id": current_kb["user_id"],
                    "chunk_index": chunk["chunk_index"],
                    "text": chunk["text"],
                    "page": chunk["page"],
                    "character_offset": chunk["character_offset"],
                    "zone": chunk.get("zone", "body"),
                    "text_hash": chunk.get("text_hash"),
                    "ocr_used": bool(chunk.get("ocr_used", False)),
                    "ocr_confidence": chunk.get("ocr_confidence"),
                    "page_image_ref": new_image_ref,
                    "document_version": doc_version_map.get(str(chunk["document_id"]), version),
                    "is_snapshot": True,
                }
            )
        for idx in range(0, len(chunk_copies), 1000):
            await chunks_coll.insert_many(chunk_copies[idx : idx + 1000])

        # Copy Qdrant vectors into the snapshot collection so a later rollback
        # restores searchable state (Mongo copies alone would leave retrieval empty).
        await _copy_kb_vectors(str(current_kb["_id"]), snapshot_id_str, doc_id_map, image_refs)

        # Write completion last. An interrupted copy cannot be promoted, even if empty.
        complete_fields: dict[str, Any] = {
            "snapshot_manifest": _snapshot_manifest(
                list(doc_id_map.values()), _chunk_refs(chunk_copies)
            ),
        }
        if current_kb.get("embedding_model"):
            complete_fields.update(
                embedding_model=current_kb["embedding_model"],
                embedding_dim=current_kb.get("embedding_dim"),
            )
        completed = await kb_coll.update_one(
            {"_id": result.inserted_id, "is_snapshot": True}, {"$set": complete_fields}
        )
        if completed.matched_count != 1:
            raise ConflictError("Snapshot changed before the copy completed")

        return serialize_kb(snapshot_doc, len(doc_copies))
    except Exception:
        # Remove the partial snapshot (KB row, copied docs/chunks, copied
        # vectors, copied page images) so repeated failures cannot
        # accumulate orphan snapshot KBs. Best-effort per step; the
        # original exception always propagates.
        logger.warning(
            "Snapshot copy failed; cleaning partial snapshot", snapshot_id=snapshot_id_str
        )
        try:
            await doc_coll.delete_many({"knowledge_base_id": result.inserted_id})
        except Exception as cleanup_exc:
            logger.warning("Snapshot cleanup: doc delete failed", error=str(cleanup_exc))
        try:
            await chunks_coll.delete_many({"knowledge_base_id": result.inserted_id})
        except Exception as cleanup_exc:
            logger.warning("Snapshot cleanup: chunk delete failed", error=str(cleanup_exc))
        try:
            await kb_coll.delete_one({"_id": result.inserted_id})
        except Exception as cleanup_exc:
            logger.warning("Snapshot cleanup: KB delete failed", error=str(cleanup_exc))
        try:
            await delete_kb_collection(snapshot_id_str)
        except Exception as cleanup_exc:
            logger.warning("Snapshot cleanup: vector delete failed", error=str(cleanup_exc))
        try:
            page_images_mod.delete_kb_page_images(snapshot_id_str)
        except Exception as cleanup_exc:
            logger.warning("Snapshot cleanup: page-image delete failed", error=str(cleanup_exc))
        raise


def _chunk_refs(chunks: list[dict[str, Any]]) -> dict[tuple[str, int], str | None]:
    return {
        (str(row["document_id"]), row["chunk_index"]): row.get("page_image_ref") for row in chunks
    }


def _snapshot_manifest(
    docs: list[str], refs: dict[tuple[str, int], str | None]
) -> dict[str, int | str]:
    identities = [sorted(docs), [(key, refs[key]) for key in sorted(refs)]]
    return {
        "documents": len(docs),
        "chunks": len(refs),
        "identity_sha256": sha256(dumps(identities, separators=(",", ":")).encode()).hexdigest(),
    }


async def _copy_kb_vectors(
    source_kb_id: str,
    dest_kb_id: str,
    doc_id_map: dict[str, str],
    image_refs: dict[tuple[str, int], str | None],
) -> None:
    """Duplicate all Qdrant points from one KB collection into another.

    Payloads are rewritten to the destination KB (and remapped snapshot doc
    ids); point ids are recomputed deterministically from the new doc ids so
    re-snapshotting stays idempotent.
    """
    # NOTE: function-level imports are INTENTIONAL here (not tech debt).
    # Tests patch these names at BOTH levels — module attrs on kb_service
    # (test_kb/test_lifecycle) and sources (test_delete_safety/test_agent) —
    # so the snapshot path re-reads source attributes per call while the rest
    # of this module uses top-level bindings. Do not hoist.
    from app.persistence.qdrant import get_collection_name, init_kb_collection
    from app.rag.ingestion.pipeline import hashlib_qdrant_id

    source_name = get_collection_name(source_kb_id)
    dest_name = get_collection_name(dest_kb_id)
    remaining = image_refs.copy()
    try:
        client = await get_qdrant_client()
        if await client.collection_exists(source_name):
            if remaining:
                await init_kb_collection(dest_kb_id)
            offset: Any = None
            while True:
                points, offset = await client.scroll(
                    collection_name=source_name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=True,
                )
                batch = []
                for pt in points:
                    payload = dict(pt.payload or {})
                    key = _vector_chunk_key(payload, source_kb_id)
                    if key not in remaining or pt.vector is None:
                        raise ConflictError("Source vectors do not match the stored chunks")
                    doc_id, index = key
                    new_doc_id = doc_id_map[doc_id]
                    payload.update(
                        document_id=new_doc_id,
                        knowledge_base_id=dest_kb_id,
                        page_image_ref=remaining.pop(key),
                    )
                    batch.append(
                        models.PointStruct(
                            id=hashlib_qdrant_id(new_doc_id, index),
                            vector=cast(Any, pt.vector),
                            payload=payload,
                        )
                    )
                if batch:
                    write = await client.upsert(collection_name=dest_name, points=batch, wait=True)
                    if write.status != models.UpdateStatus.COMPLETED:
                        raise VectorStoreError("Snapshot vector write did not complete")
                if offset is None or not points:
                    break
    except (ConflictError, VectorStoreError):
        raise
    except Exception as exc:
        raise VectorStoreError("Could not copy snapshot vectors", detail=str(exc)) from exc

    if remaining:
        raise ConflictError("Source has missing vectors; snapshot not completed")


def _vector_chunk_key(payload: Mapping[str, Any], kb_id: str) -> tuple[str, int]:
    doc_id = payload.get("document_id")
    index = payload.get("chunk_index")
    if (
        payload.get("knowledge_base_id") != kb_id
        or not isinstance(doc_id, str)
        or type(index) is not int
    ):
        raise ConflictError("Vector payload has an invalid KB, document, or chunk identity")
    return doc_id, index


async def _verify_snapshot_vectors(kb_id: str, refs: dict[tuple[str, int], str | None]) -> None:
    from app.rag.ingestion.pipeline import hashlib_qdrant_id

    remaining = refs.copy()
    name = get_collection_name(kb_id)
    offset: Any = None
    try:
        client = await get_qdrant_client()
        if await client.collection_exists(name):
            if (await client.count(name, exact=True)).count != len(refs):
                raise ConflictError("Snapshot vector count does not match the completed copy")
            while remaining:
                points, offset = await client.scroll(
                    collection_name=name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload or {}
                    key = _vector_chunk_key(payload, kb_id)
                    if (
                        key not in remaining
                        or str(point.id) != hashlib_qdrant_id(*key)
                        or payload.get("page_image_ref") != remaining.pop(key)
                    ):
                        raise ConflictError("Snapshot vectors do not match the completed copy")
                if offset is None or not points:
                    break
    except ConflictError:
        raise
    except Exception as exc:
        raise VectorStoreError("Could not verify snapshot vectors", detail=str(exc)) from exc
    if remaining or (refs and offset is not None):
        raise ConflictError("Snapshot vectors do not match the completed copy")


async def rollback_kb_to_snapshot(
    kb_id_str: str, snapshot_kb_id_str: str, user_id_str: str
) -> KBRollbackResponse:
    """Promote a verified snapshot under its own ID, then clean up the original KB."""
    current_kb = serialize_kb(await _get_owned_kb_doc(kb_id_str, user_id_str))
    target = await _get_owned_kb_doc(snapshot_kb_id_str, user_id_str)
    kb_id = ObjectId(current_kb.id)
    snapshot_kb_id = target["_id"]

    if not target.get("is_snapshot"):
        raise ConflictError("Rollback target is not a snapshot of this knowledge base")
    if target.get("parent_kb_id") != kb_id or snapshot_kb_id == kb_id:
        raise ConflictError("Snapshot does not belong to this knowledge base")

    manifest = target.get("snapshot_manifest")
    if not isinstance(manifest, dict) or not manifest.get("identity_sha256"):
        raise ConflictError("Snapshot copy was not verified; take a new snapshot")
    rows = {"knowledge_base_id": snapshot_kb_id}
    docs = (
        await get_collection(Collections.DOCUMENTS)
        .find(rows, {"_id": 1, "ingestion_status": 1})
        .to_list(10_001)
    )
    chunks = (
        await get_collection(Collections.DOCUMENT_CHUNKS)
        .find(rows, {"document_id": 1, "chunk_index": 1, "page_image_ref": 1})
        .to_list(10_001)
    )
    doc_ids = [str(doc["_id"]) for doc in docs]
    refs = _chunk_refs(chunks)
    known_docs = set(doc_ids)
    if (
        len(docs) > 10_000
        or len(chunks) > 10_000
        or len(refs) != len(chunks)
        or any(doc["ingestion_status"] in {"pending", "processing"} for doc in docs)
        or any(doc_id not in known_docs for doc_id, _ in refs)
        or manifest != _snapshot_manifest(doc_ids, refs)
    ):
        raise ConflictError("Snapshot documents or chunks no longer match the completed copy")
    for ref in set(refs.values()) - {None}:
        if ref is not None and page_images_mod.resolve_page_image_path(ref) is None:
            raise ConflictError("Snapshot is missing an OCR page image")
    await _verify_snapshot_vectors(str(snapshot_kb_id), refs)

    # Never roll back over in-flight work on the ORIGINAL KB: promotion +
    # cleanup below deletes its docs/chunks while ingestion or analysis
    # tasks may still be writing against them (orphaned writes, lost work).
    original_rows = {"knowledge_base_id": kb_id}
    pending_docs = await get_collection(Collections.DOCUMENTS).count_documents(
        {**original_rows, "ingestion_status": {"$in": ["pending", "processing"]}}
    )
    if pending_docs:
        raise ConflictError("Knowledge base has documents still ingesting; rollback refused")
    pending_analyses = await get_collection(Collections.ANALYSES).count_documents(
        {**original_rows, "status": {"$in": ["pending", "processing"]}}
    )
    if pending_analyses:
        raise ConflictError("Knowledge base has analyses in flight; rollback refused")

    snapshot_kb = serialize_kb(target, len(docs))

    # MongoDB, Qdrant and OCR files do not share a transaction. Never remove
    # the original before the promotion is acknowledged.
    promoted_fields = {
        "name": current_kb.name,
        "description": current_kb.description,
        "is_snapshot": False,
        "parent_kb_id": None,
        "version": current_kb.version,
    }
    kb_coll = get_collection(Collections.KNOWLEDGE_BASES)
    owner_id = ObjectId(user_id_str)
    promotion = await kb_coll.update_one(
        {
            "_id": snapshot_kb_id,
            "user_id": owner_id,
            "is_snapshot": True,
            "parent_kb_id": kb_id,
            "snapshot_manifest": manifest,
        },
        {"$set": promoted_fields, "$unset": {"snapshot_manifest": ""}},
    )
    if promotion.matched_count != 1:
        raise ConflictError("Snapshot changed before rollback; refresh the knowledge bases")

    cleanup_incomplete = False
    try:
        # If the vector drop fails, leave the old metadata available for cleanup.
        await delete_kb_collection(current_kb.id)
        await get_collection(Collections.DOCUMENTS).delete_many({"knowledge_base_id": kb_id})
        await get_collection(Collections.DOCUMENT_CHUNKS).delete_many({"knowledge_base_id": kb_id})
        await kb_coll.delete_one({"_id": kb_id, "user_id": owner_id})
        page_images_mod.delete_kb_page_images(current_kb.id)
    except (VectorStoreError, pymongo.errors.PyMongoError) as exc:
        cleanup_incomplete = True
        logger.error(
            "Snapshot promoted but original KB cleanup failed",
            kb_id=current_kb.id,
            restored_kb_id=snapshot_kb.id,
            error_type=type(exc).__name__,
        )

    return KBRollbackResponse(
        **(snapshot_kb.model_dump() | promoted_fields), cleanup_incomplete=cleanup_incomplete
    )


async def delete_document(doc_id_str: str, user_id_str: str) -> None:
    """
    Delete a document, all its chunks, and associated Qdrant vector points.

    Verifies ownership of the parent KB before deleting.
    """
    try:
        doc_id = ObjectId(doc_id_str)
    except Exception as exc:
        raise NotFoundError("Document not found") from exc

    doc_coll = get_collection(Collections.DOCUMENTS)
    doc = await doc_coll.find_one({"_id": doc_id})
    if not doc:
        raise NotFoundError("Document not found")

    # Verify ownership
    kb_id_str = str(doc["knowledge_base_id"])
    await get_kb(kb_id_str, user_id_str)

    # 1. Delete points from Qdrant FIRST. Fail CLOSED on vector-store
    # errors: swallowing them here would delete the metadata below while the
    # points keep serving evidence for a "deleted" document. Nothing has
    # been deleted yet at this point, so a failure stays retry-safe
    # (mirrors delete_kb's vectors-before-metadata ordering).
    client = await get_qdrant_client()
    collection_name = get_collection_name(kb_id_str)
    if await client.collection_exists(collection_name):
        try:
            await client.delete(
                collection_name=collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="document_id",
                                match=models.MatchValue(value=doc_id_str),
                            )
                        ]
                    )
                ),
            )
        except Exception as exc:
            logger.error(
                "Qdrant point delete failed; document record kept for retry",
                doc_id=doc_id_str,
                error=str(exc),
            )
            raise

    # 2. Delete chunks in MongoDB (vectors already gone).
    await get_collection(Collections.DOCUMENT_CHUNKS).delete_many({"document_id": doc_id})

    # 3. Delete document record itself
    await doc_coll.delete_one({"_id": doc_id})

    # 4. Purge OCR page-image files (page-image chain). Best-effort: the helper
    # never raises, and chunks/vectors are already gone so nothing can serve
    # a dangling ref.
    page_images_mod.delete_doc_page_images(kb_id_str, doc_id_str)

    logger.info("Document deleted successfully", doc_id=doc_id_str, kb_id=kb_id_str)
