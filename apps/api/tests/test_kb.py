"""
Unit tests for Knowledge Bases and document attachment routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app

client = TestClient(app)


@pytest.fixture
def mock_user_doc():
    return {
        "_id": ObjectId("64ee39d09c6292376e191981"),
        "email": "test@example.com",
        "hashed_password": "hashed-stuff",
        "full_name": "Test User",
        "is_active": True,
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture
def mock_kb_doc():
    return {
        "_id": ObjectId("64ee39d09c6292376e191982"),
        "name": "API Limits",
        "description": "API limit schedules",
        "user_id": ObjectId("64ee39d09c6292376e191981"),
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture(autouse=True)
def setup_dependency_override(mock_user_doc):
    # Override current user dependency to bypass JWT extraction and DB fetch
    app.dependency_overrides[get_current_user] = lambda: mock_user_doc
    yield
    app.dependency_overrides.clear()


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_kb(mock_create_indexes, mock_connect):
    # Mock database call
    mock_collection = MagicMock()
    mock_collection.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191982"))
    )

    with patch("app.services.kb_service.get_collection", return_value=mock_collection):
        payload = {"name": "API Limits", "description": "API limit schedules"}
        response = client.post("/api/v1/knowledge-bases", json=payload)

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "API Limits"
        assert data["description"] == "API limit schedules"
        assert "id" in data


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_list_kbs(mock_create_indexes, mock_connect, mock_kb_doc):
    # Mock async cursor for find().sort().skip().limit().to_list()
    mock_cursor = MagicMock()
    mock_cursor.sort = MagicMock(return_value=mock_cursor)
    mock_cursor.skip = MagicMock(return_value=mock_cursor)
    mock_cursor.limit = MagicMock(return_value=mock_cursor)
    mock_cursor.to_list = AsyncMock(return_value=[mock_kb_doc])

    # Mock aggregation pipeline yielding per-KB document counts
    async def mock_aggregate(*args, **kwargs):
        yield {"_id": ObjectId("64ee39d09c6292376e191982"), "count": 2}

    mock_collection = MagicMock()
    mock_collection.find = MagicMock(return_value=mock_cursor)
    mock_collection.aggregate = mock_aggregate
    mock_collection.count_documents = AsyncMock(return_value=2)  # document_count

    with patch("app.services.kb_service.get_collection", return_value=mock_collection):
        response = client.get("/api/v1/knowledge-bases")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "API Limits"
        assert data[0]["document_count"] == 2


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_delete_document_success(mock_create_indexes, mock_connect):
    doc_id = "64ee39d09c6292376e191999"
    kb_id = "64ee39d09c6292376e191982"

    mock_doc = {
        "_id": ObjectId(doc_id),
        "knowledge_base_id": ObjectId(kb_id),
        "filename": "service-api.md",
    }
    mock_kb = {
        "_id": ObjectId(kb_id),
        "user_id": ObjectId("64ee39d09c6292376e191981"),
        "name": "API Limits",
        "created_at": "2026-08-27T10:00:00Z",
    }

    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(side_effect=[mock_doc, mock_kb])
    mock_coll.count_documents = AsyncMock(return_value=1)
    mock_coll.delete_many = AsyncMock()
    mock_coll.delete_one = AsyncMock()

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=False)

    with (
        patch("app.services.kb_service.get_collection", return_value=mock_coll),
        patch("app.services.kb_service.get_qdrant_client", return_value=mock_qdrant),
        patch("app.persistence.mongodb.get_collection", return_value=mock_coll),
    ):
        response = client.delete(f"/api/v1/documents/{doc_id}")
        assert response.status_code == 204


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_multi_tenant_cross_user_access_blocked(mock_create_indexes, mock_connect):
    # KB owned by a DIFFERENT user (User B)
    other_kb = {
        "_id": ObjectId("64ee39d09c6292376e191999"),
        "name": "User B Private Data",
        "user_id": ObjectId("64ee39d09c6292376e191900"),  # Different user
    }

    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(return_value=other_kb)

    with patch("app.services.kb_service.get_collection", return_value=mock_coll):
        # User A attempts to access User B's KB
        response = client.get("/api/v1/knowledge-bases/64ee39d09c6292376e191999")
        # Anti-IDOR: raises AuthorizationError -> 403 Forbidden
        assert response.status_code == 403


def test_get_document_backfills_chunk_count_and_lists_chunks():
    doc_id = ObjectId("64ee39d09c6292376e191998")
    kb_id = ObjectId("64ee39d09c6292376e191982")

    mock_doc = {
        "_id": doc_id,
        "knowledge_base_id": kb_id,
        "filename": "aurora_operations_manual.md",
        "file_size": 3479,
        "content_hash": "a" * 64,
        "ingestion_status": "completed",
        "error_message": None,
        "effective_from": None,
        "effective_until": None,
        "created_at": "2026-08-27T10:00:00Z",
    }
    mock_kb = {
        "_id": kb_id,
        "user_id": ObjectId("64ee39d09c6292376e191981"),
        "name": "Aurora Ops",
        "created_at": "2026-08-27T10:00:00Z",
    }

    docs_coll = MagicMock()
    docs_coll.find_one = AsyncMock(return_value=mock_doc)
    docs_coll.count_documents = AsyncMock(return_value=1)

    kb_coll = MagicMock()
    kb_coll.find_one = AsyncMock(return_value=mock_kb)
    kb_coll.count_documents = AsyncMock(return_value=1)

    chunk_rows = [
        {"chunk_index": 0, "page": 1, "text": "RelayNode listens on TCP 7443."},
        {"chunk_index": 1, "page": 1, "text": "Heartbeat interval is 15 seconds."},
    ]

    class _ChunkCursor:
        def sort(self, *_a, **_k):
            return self

        def skip(self, *_a, **_k):
            return self

        def limit(self, *_a, **_k):
            return self

        def __aiter__(self):
            self._idx = 0
            return self

        async def __anext__(self):
            if self._idx >= len(chunk_rows):
                raise StopAsyncIteration
            row = chunk_rows[self._idx]
            self._idx += 1
            return row

    chunks_coll = MagicMock()
    chunks_coll.count_documents = AsyncMock(return_value=2)
    chunks_coll.find = MagicMock(return_value=_ChunkCursor())

    def _coll(name):
        from app.persistence.mongodb import Collections

        if name == Collections.DOCUMENTS:
            return docs_coll
        if name == Collections.DOCUMENT_CHUNKS:
            return chunks_coll
        return kb_coll

    with (
        patch("app.api.v1.documents.get_collection", side_effect=_coll),
        patch("app.services.kb_service.get_collection", side_effect=_coll),
    ):
        res_doc = client.get(f"/api/v1/documents/{doc_id}")
        assert res_doc.status_code == 200
        assert res_doc.json()["chunk_count"] == 2

        res_chunks = client.get(f"/api/v1/documents/{doc_id}/chunks")
        assert res_chunks.status_code == 200
        payload = res_chunks.json()
        assert len(payload) == 2
        assert payload[0]["text"] == "RelayNode listens on TCP 7443."
        assert payload[1]["chunk_index"] == 1
