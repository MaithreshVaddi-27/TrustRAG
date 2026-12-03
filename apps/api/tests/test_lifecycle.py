"""
Unit tests for index lifecycle: snapshots, rollback, delete purge .

RED: snapshot/rollback routes do not exist; rollback has no empty-snapshot
guard; snapshot chunk copies drop OCR provenance.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app

client = TestClient(app)

USER_ID = "64ee39d09c6292376e191981"
KB_ID = "64ee39d09c6292376e191982"
SNAP_ID = "64ee39d09c6292376e191983"


@pytest.fixture
def mock_user_doc():
    return {
        "_id": ObjectId(USER_ID),
        "email": "test@example.com",
        "hashed_password": "hashed-stuff",
        "full_name": "Test User",
        "is_active": True,
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture(autouse=True)
def setup_dependency_override(mock_user_doc):
    app.dependency_overrides[get_current_user] = lambda: mock_user_doc
    yield
    app.dependency_overrides.clear()


def _kb_doc(kb_id: str, **overrides):
    doc = {
        "_id": ObjectId(kb_id),
        "name": "API Limits",
        "description": "API limit schedules",
        "user_id": ObjectId(USER_ID),
        "created_at": "2026-08-27T10:00:00Z",
        "version": "1.0",
        "parent_kb_id": None,
        "is_snapshot": False,
    }
    doc.update(overrides)
    return doc


# ── Routes ───────────────────────────────────────────────────────────────────


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_snapshot_route_end_to_end_shape(mock_create_indexes, mock_connect, mock_user_doc):
    """POST /knowledge-bases/{id}/snapshots → 201 with the snapshot KB payload."""
    snap_doc = _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID))
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(
        side_effect=[
            _kb_doc(KB_ID),  # get_kb ownership check
            _kb_doc(KB_ID),  # current_kb fetch
            snap_doc,  # (unused by create path, guards ordering)
        ]
    )
    mock_collection.insert_one = AsyncMock(return_value=MagicMock(inserted_id=ObjectId(SNAP_ID)))
    mock_collection.update_one = AsyncMock()
    mock_collection.count_documents = AsyncMock(return_value=0)

    mock_collection.find = MagicMock(side_effect=lambda *a, **k: _FakeCursor([]))
    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=False)

    with (
        patch("app.services.kb_service.get_collection", return_value=mock_collection),
        patch("app.services.kb_service.get_qdrant_client", return_value=mock_qdrant),
        patch("app.persistence.qdrant.get_qdrant_client", return_value=mock_qdrant),
    ):
        response = client.post(f"/api/v1/knowledge-bases/{KB_ID}/snapshots")
        assert response.status_code == 201
        data = response.json()
        assert data["id"] == SNAP_ID
        assert data["is_snapshot"] is True


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    async def to_list(self, n):
        return self._rows


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_rollback_route_returns_new_live_id(mock_create_indexes, mock_connect):
    """POST /knowledge-bases/{id}/rollback/{snap} → 200; id CHANGES to the snapshot's."""
    live_doc = _kb_doc(KB_ID)
    snap_doc = _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID))
    promoted_doc = _kb_doc(SNAP_ID, is_snapshot=False, parent_kb_id=None)

    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(side_effect=[live_doc, snap_doc, promoted_doc])
    mock_collection.count_documents = AsyncMock(return_value=0)
    mock_collection.delete_many = AsyncMock()
    mock_collection.delete_one = AsyncMock()
    mock_collection.update_one = AsyncMock(return_value=MagicMock(matched_count=1))

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.delete_collection = AsyncMock()
    mock_qdrant.count = AsyncMock(return_value=MagicMock(count=5))

    with (
        patch("app.services.kb_service.get_collection", return_value=mock_collection),
        patch("app.services.kb_service.get_qdrant_client", return_value=mock_qdrant),
        # delete_kb_collection() resolves the client from the qdrant module's
        # own namespace — patch it too or the test hits real Qdrant.
        patch("app.persistence.qdrant.get_qdrant_client", return_value=mock_qdrant),
    ):
        response = client.post(f"/api/v1/knowledge-bases/{KB_ID}/rollback/{SNAP_ID}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == SNAP_ID
        assert data["is_snapshot"] is False


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_rollback_route_rejects_foreign_snapshot_with_409(mock_create_indexes, mock_connect):
    live_doc = _kb_doc(KB_ID)
    foreign_snap = _kb_doc(
        "64ee39d09c6292376e191990",
        is_snapshot=True,
        parent_kb_id=ObjectId("64ee39d09c6292376e191900"),
    )
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(side_effect=[live_doc, foreign_snap])
    mock_collection.count_documents = AsyncMock(return_value=0)

    with patch("app.services.kb_service.get_collection", return_value=mock_collection):
        response = client.post(
            "/api/v1/knowledge-bases/64ee39d09c6292376e191982/rollback/64ee39d09c6292376e191990"
        )
        assert response.status_code == 409


# ── Service: empty-snapshot guard ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_rollback_refuses_snapshot_without_vectors():
    """Pre-vector-copy snapshots roll back to an empty KB → 409, not silent loss."""
    from app.services import kb_service

    live_doc = _kb_doc(KB_ID)
    snap_doc = _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID))
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(side_effect=[live_doc, snap_doc])
    # Snapshot holds Mongo chunks (2) but ZERO Qdrant points.
    mock_collection.count_documents = AsyncMock(return_value=2)
    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.count = AsyncMock(return_value=MagicMock(count=0))

    with (
        patch.object(kb_service, "get_collection", return_value=mock_collection),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
    ):
        from app.security.exceptions import ConflictError

        with pytest.raises(ConflictError, match="no searchable vectors"):
            await kb_service.rollback_kb_to_snapshot(KB_ID, SNAP_ID, USER_ID)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", ["vector_exists", "vector_count", "mongo_write", "snapshot_changed"]
)
async def test_rollback_does_not_delete_live_data_until_snapshot_is_promoted(failure):
    from app.security.exceptions import ConflictError, VectorStoreError
    from app.services import kb_service

    coll = MagicMock()
    coll.find_one = AsyncMock(
        side_effect=[
            _kb_doc(KB_ID),
            _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID)),
            _kb_doc(SNAP_ID),
        ]
    )
    coll.count_documents = AsyncMock(return_value=1)
    coll.delete_many = AsyncMock()
    coll.delete_one = AsyncMock()
    coll.update_one = AsyncMock(return_value=MagicMock(matched_count=0))
    qdrant = MagicMock()
    qdrant.collection_exists = AsyncMock(return_value=True)
    qdrant.count = AsyncMock(return_value=MagicMock(count=1))

    if failure == "vector_exists":
        qdrant.collection_exists.side_effect = TimeoutError("vector existence check timed out")
        expected = VectorStoreError
    elif failure == "vector_count":
        qdrant.count.side_effect = TimeoutError("vector count timed out")
        expected = VectorStoreError
    elif failure == "mongo_write":
        coll.update_one.side_effect = TimeoutError("promotion timed out")
        expected = TimeoutError
    else:
        expected = ConflictError

    with (
        patch.object(kb_service, "get_collection", return_value=coll),
        patch.object(kb_service, "get_qdrant_client", return_value=qdrant),
        patch.object(kb_service, "delete_kb_collection", AsyncMock()) as drop_vectors,
        patch.object(kb_service.page_images_mod, "delete_kb_page_images") as purge_images,
    ):
        with pytest.raises(expected):
            await kb_service.rollback_kb_to_snapshot(KB_ID, SNAP_ID, USER_ID)

    coll.delete_many.assert_not_awaited()
    coll.delete_one.assert_not_awaited()
    drop_vectors.assert_not_awaited()
    purge_images.assert_not_called()
    if failure.startswith("vector_"):
        coll.update_one.assert_not_awaited()
    if failure == "snapshot_changed":
        assert coll.update_one.await_args.args[0] == {
            "_id": ObjectId(SNAP_ID),
            "user_id": ObjectId(USER_ID),
            "is_snapshot": True,
            "parent_kb_id": ObjectId(KB_ID),
        }


@pytest.mark.parametrize("chunk_count", [0, 1])
def test_rollback_distinguishes_empty_snapshot_from_missing_vectors(chunk_count):
    coll = MagicMock()
    coll.find_one = AsyncMock(
        side_effect=[
            _kb_doc(KB_ID),
            _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID)),
            _kb_doc(SNAP_ID),
        ]
    )
    coll.count_documents = AsyncMock(side_effect=[1, 0, chunk_count, 0])
    coll.update_one = AsyncMock(return_value=MagicMock(matched_count=1))
    coll.delete_many = AsyncMock()
    coll.delete_one = AsyncMock()
    qdrant = MagicMock()
    qdrant.collection_exists = AsyncMock(return_value=False)
    qdrant.count = AsyncMock(side_effect=ValueError("collection does not exist"))

    with (
        patch("app.services.kb_service.get_collection", return_value=coll),
        patch("app.services.kb_service.get_qdrant_client", return_value=qdrant),
        patch("app.services.kb_service.delete_kb_collection", AsyncMock()) as drop_vectors,
        patch("app.services.kb_service.page_images_mod.delete_kb_page_images"),
    ):
        response = client.post(f"/api/v1/knowledge-bases/{KB_ID}/rollback/{SNAP_ID}")

    qdrant.count.assert_not_awaited()
    if chunk_count:
        assert response.status_code == 409
        coll.update_one.assert_not_awaited()
        drop_vectors.assert_not_awaited()
    else:
        assert response.status_code == 200
        assert response.json()["id"] == SNAP_ID
        assert response.json()["cleanup_incomplete"] is False
        drop_vectors.assert_awaited_once_with(KB_ID)


def test_rollback_route_reports_cleanup_failure_after_promotion():
    from app.security.exceptions import VectorStoreError

    coll = MagicMock()
    coll.find_one = AsyncMock(
        side_effect=[
            _kb_doc(KB_ID),
            _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID)),
        ]
    )
    coll.count_documents = AsyncMock(return_value=1)
    coll.update_one = AsyncMock(return_value=MagicMock(matched_count=1))
    coll.delete_many = AsyncMock()
    coll.delete_one = AsyncMock()
    qdrant = MagicMock()
    qdrant.collection_exists = AsyncMock(return_value=True)
    qdrant.count = AsyncMock(return_value=MagicMock(count=1))

    async def fail_drop(kb_id):
        assert kb_id == KB_ID
        coll.update_one.assert_awaited_once()
        raise VectorStoreError("vector drop failed")

    with (
        patch("app.services.kb_service.get_collection", return_value=coll),
        patch("app.services.kb_service.get_qdrant_client", return_value=qdrant),
        patch("app.services.kb_service.delete_kb_collection", side_effect=fail_drop),
        patch("app.services.kb_service.page_images_mod.delete_kb_page_images") as purge_images,
    ):
        response = client.post(f"/api/v1/knowledge-bases/{KB_ID}/rollback/{SNAP_ID}")

    assert response.status_code == 200
    assert response.json()["id"] == SNAP_ID
    assert response.json()["is_snapshot"] is False
    assert response.json()["cleanup_incomplete"] is True
    coll.delete_many.assert_not_awaited()
    coll.delete_one.assert_not_awaited()
    purge_images.assert_not_called()


@pytest.mark.asyncio
async def test_snapshot_of_restored_kb_copies_documents_and_chunks():
    from app.services import kb_service

    restored_doc = {
        "_id": ObjectId(),
        "knowledge_base_id": ObjectId(KB_ID),
        "filename": "restored.txt",
        "file_size": 10,
        "content_hash": "restored-hash",
        "ingestion_status": "completed",
        "is_snapshot": True,
    }
    restored_chunk = {
        "knowledge_base_id": ObjectId(KB_ID),
        "document_id": restored_doc["_id"],
        "chunk_index": 0,
        "text": "restored text",
        "page": 1,
        "character_offset": 0,
        "is_snapshot": True,
    }

    def find_rows(row, query):
        if query["knowledge_base_id"] != row["knowledge_base_id"]:
            return _FakeCursor([])
        if query.get("is_snapshot") == {"$ne": True} and row["is_snapshot"]:
            return _FakeCursor([])
        return _FakeCursor([row])

    kb = MagicMock()
    kb.find_one = AsyncMock(return_value=_kb_doc(KB_ID))
    kb.insert_one = AsyncMock(return_value=MagicMock(inserted_id=ObjectId(SNAP_ID)))
    docs = MagicMock()
    docs.count_documents = AsyncMock(return_value=1)
    docs.find.side_effect = lambda query: find_rows(restored_doc, query)
    docs.insert_many = AsyncMock()
    chunks = MagicMock()
    chunks.find.side_effect = lambda query: find_rows(restored_chunk, query)
    chunks.insert_many = AsyncMock()
    collections = {
        kb_service.Collections.KNOWLEDGE_BASES: kb,
        kb_service.Collections.DOCUMENTS: docs,
        kb_service.Collections.DOCUMENT_CHUNKS: chunks,
    }

    with (
        patch.object(kb_service, "get_collection", side_effect=collections.__getitem__),
        patch.object(kb_service, "_copy_kb_vectors", AsyncMock()) as copy_vectors,
    ):
        await kb_service.create_kb_snapshot(KB_ID, USER_ID)

    docs.insert_many.assert_awaited_once()
    chunks.insert_many.assert_awaited_once()
    copied_doc = docs.insert_many.await_args.args[0][0]
    copied_chunk = chunks.insert_many.await_args.args[0][0]
    assert copied_doc["_id"] != restored_doc["_id"]
    assert copied_chunk["document_id"] == copied_doc["_id"]
    assert copied_doc["knowledge_base_id"] == copied_chunk["knowledge_base_id"] == ObjectId(SNAP_ID)
    copy_vectors.assert_awaited_once_with(
        KB_ID, SNAP_ID, {str(restored_doc["_id"]): str(copied_doc["_id"])}
    )


# ── Service: snapshot preserves OCR provenance ───────────────────────────────


@pytest.mark.asyncio
async def test_snapshot_chunk_copies_keep_ocr_provenance():
    """Chunk copies must carry ocr_used/ocr_confidence or snapshots lose the chain."""
    from app.services import kb_service

    live_doc = _kb_doc(KB_ID)
    ocr_chunk = {
        "_id": ObjectId(),
        "document_id": ObjectId("64ee39d09c6292376e191999"),
        "knowledge_base_id": ObjectId(KB_ID),
        "user_id": ObjectId(USER_ID),
        "chunk_index": 0,
        "text": "scanned record text",
        "page": 2,
        "character_offset": 0,
        "zone": "body",
        "text_hash": "abc",
        "ocr_used": True,
        "ocr_confidence": 0.87,
    }
    live_text_doc = {
        "_id": ocr_chunk["document_id"],
        "user_id": ObjectId(USER_ID),
        "knowledge_base_id": ObjectId(KB_ID),
        "filename": "scan.pdf",
        "file_size": 10,
        "content_hash": "def",
        "ingestion_status": "completed",
    }
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(return_value=live_doc)
    mock_collection.find = MagicMock(
        side_effect=[_FakeCursor([live_text_doc]), _FakeCursor([ocr_chunk])]
    )
    mock_collection.count_documents = AsyncMock(return_value=1)
    inserted: list[dict] = []

    async def capture_insert(doc):
        inserted.append(doc)
        return MagicMock(inserted_id=ObjectId())

    async def capture_insert_many(docs):
        inserted.extend(docs)
        return MagicMock(inserted_ids=[d.get("_id", ObjectId()) for d in docs])

    mock_collection.insert_one = AsyncMock(side_effect=capture_insert)
    mock_collection.insert_many = AsyncMock(side_effect=capture_insert_many)
    mock_collection.update_one = AsyncMock()
    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=False)

    with (
        patch.object(kb_service, "get_collection", return_value=mock_collection),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
    ):
        await kb_service.create_kb_snapshot(KB_ID, USER_ID, version="1.1")

    chunk_copies = [d for d in inserted if d.get("text") == "scanned record text"]
    assert len(chunk_copies) == 1
    assert chunk_copies[0]["ocr_used"] is True
    assert chunk_copies[0]["ocr_confidence"] == 0.87


# ── Delete purges vectors (no-orphan proof) ──────────────────────────────────


@pytest.mark.asyncio
async def test_delete_document_purges_qdrant_points_by_document_id():
    """Document delete must remove its Qdrant points or stale evidence is served."""
    from app.services import kb_service

    doc_id = "64ee39d09c6292376e191999"
    mock_doc = {
        "_id": ObjectId(doc_id),
        "knowledge_base_id": ObjectId(KB_ID),
        "filename": "service-api.md",
    }
    mock_kb = _kb_doc(KB_ID)
    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(side_effect=[mock_doc, mock_kb])
    mock_coll.count_documents = AsyncMock(return_value=1)
    mock_coll.delete_many = AsyncMock()
    mock_coll.delete_one = AsyncMock()

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.delete = AsyncMock()

    with (
        patch.object(kb_service, "get_collection", return_value=mock_coll),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
    ):
        await kb_service.delete_document(doc_id, USER_ID)

    mock_qdrant.delete.assert_awaited_once()
    selector = mock_qdrant.delete.call_args.kwargs["points_selector"]
    matched_values = [
        cond.match.value for cond in selector.filter.must if cond.key == "document_id"
    ]
    assert matched_values == [doc_id]
    mock_coll.delete_many.assert_awaited_once()
    mock_coll.delete_one.assert_awaited_once()


# ── Page-image lifecycle (historical note) ──────────────────────────────────


@pytest.mark.asyncio
async def test_snapshot_copies_page_images_with_remapped_refs():
    """Snapshot chunk copies carry page_image_ref pointing at COPIED files."""
    import os

    from app.services import kb_service

    live_doc_id = "64ee39d09c6292376e191999"
    live_doc = _kb_doc(KB_ID)
    img_chunk = {
        "_id": ObjectId(),
        "document_id": ObjectId(live_doc_id),
        "knowledge_base_id": ObjectId(KB_ID),
        "user_id": ObjectId(USER_ID),
        "chunk_index": 0,
        "text": "scanned record text",
        "page": 2,
        "character_offset": 0,
        "zone": "body",
        "text_hash": "abc",
        "ocr_used": True,
        "ocr_confidence": 0.87,
        "page_image_ref": os.path.join(KB_ID, live_doc_id, "p2.png"),
    }
    live_text_doc = {
        "_id": img_chunk["document_id"],
        "user_id": ObjectId(USER_ID),
        "knowledge_base_id": ObjectId(KB_ID),
        "filename": "scan.pdf",
        "file_size": 10,
        "content_hash": "def",
        "ingestion_status": "completed",
    }
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(return_value=live_doc)
    mock_collection.find = MagicMock(
        side_effect=[_FakeCursor([live_text_doc]), _FakeCursor([img_chunk])]
    )
    mock_collection.count_documents = AsyncMock(return_value=1)
    inserted: list[dict] = []

    async def capture_insert(doc):
        inserted.append(doc)
        return MagicMock(inserted_id=ObjectId())

    async def capture_insert_many(docs):
        inserted.extend(docs)
        return MagicMock(inserted_ids=[d.get("_id", ObjectId()) for d in docs])

    mock_collection.insert_one = AsyncMock(side_effect=capture_insert)
    mock_collection.insert_many = AsyncMock(side_effect=capture_insert_many)
    mock_collection.update_one = AsyncMock()
    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=False)

    with (
        patch.object(kb_service, "get_collection", return_value=mock_collection),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
        patch("app.rag.ingestion.page_images.copy_page_image", return_value="NEWREF") as mock_copy,
    ):
        await kb_service.create_kb_snapshot(KB_ID, USER_ID, version="1.1")

    mock_copy.assert_called_once()
    chunk_copies = [d for d in inserted if d.get("text") == "scanned record text"]
    assert len(chunk_copies) == 1
    assert chunk_copies[0]["page_image_ref"] == "NEWREF"


@pytest.mark.asyncio
async def test_delete_document_purges_page_images():
    """Document delete removes its page-image files (no orphan bytes on disk)."""
    from app.services import kb_service

    doc_id = "64ee39d09c6292376e191999"
    mock_doc = {
        "_id": ObjectId(doc_id),
        "knowledge_base_id": ObjectId(KB_ID),
        "filename": "scan.pdf",
    }
    mock_kb = _kb_doc(KB_ID)
    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(side_effect=[mock_doc, mock_kb])
    mock_coll.count_documents = AsyncMock(return_value=1)
    mock_coll.delete_many = AsyncMock()
    mock_coll.delete_one = AsyncMock()
    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.delete = AsyncMock()

    with (
        patch.object(kb_service, "get_collection", return_value=mock_coll),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
        patch("app.rag.ingestion.page_images.delete_doc_page_images", return_value=2) as mock_purge,
    ):
        await kb_service.delete_document(doc_id, USER_ID)

    mock_purge.assert_called_once_with(KB_ID, doc_id)


@pytest.mark.asyncio
async def test_rollback_purges_live_kb_page_images():
    """Rollback discards the live KB's OCR page images from disk too."""
    from app.services import kb_service

    live_doc = _kb_doc(KB_ID)
    snap_doc = _kb_doc(SNAP_ID, is_snapshot=True, parent_kb_id=ObjectId(KB_ID))
    restored_doc = _kb_doc(SNAP_ID, is_snapshot=False, parent_kb_id=None)

    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(side_effect=[live_doc, snap_doc, restored_doc])
    mock_coll.count_documents = AsyncMock(return_value=1)
    mock_coll.delete_many = AsyncMock()
    mock_coll.delete_one = AsyncMock()
    mock_coll.update_one = AsyncMock(return_value=MagicMock(matched_count=1))

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.count = AsyncMock(return_value=MagicMock(count=1))

    with (
        patch.object(kb_service, "get_collection", return_value=mock_coll),
        patch.object(kb_service, "get_qdrant_client", return_value=mock_qdrant),
        patch.object(kb_service, "delete_kb_collection", AsyncMock()),
        patch(
            "app.rag.ingestion.page_images.delete_kb_page_images", return_value=3
        ) as mock_purge_kb,
    ):
        res = await kb_service.rollback_kb_to_snapshot(KB_ID, SNAP_ID, USER_ID)

    assert res.id == SNAP_ID
    mock_purge_kb.assert_called_once_with(KB_ID)
