import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from conversations import ConversationStore
from documents import DocumentRegistry
from document_store import DevAssistVectorStore
from main import app, restore_document_index


class FakeEmbeddingService:
    dimension = 2

    def encode(self, texts, normalize_embeddings=False):
        return np.asarray(
            [[float((len(text) + i) % 97) for i in range(8)] for text in texts],
            dtype=np.float32,
        )


def test_conversation_json_migration_and_sqlite_restart(tmp_path):
    legacy_path = tmp_path / "conversations.json"
    legacy_path.write_text(
        json.dumps(
            [
                {
                    "id": "existing-conversation",
                    "title": "Original title",
                    "pinned": False,
                    "created_at": 100.0,
                    "updated_at": 110.0,
                    "messages": [
                        {"role": "user", "content": "first", "created_at": 101.0},
                        {"role": "assistant", "content": "second", "created_at": 102.0},
                    ],
                },
                {
                    "id": "conversation-to-delete",
                    "title": "Delete me",
                    "pinned": False,
                    "created_at": 120.0,
                    "updated_at": 120.0,
                    "messages": [],
                },
            ]
        ),
        encoding="utf-8",
    )
    database_path = tmp_path / "devassist.sqlite3"

    store = ConversationStore(legacy_path, db_path=database_path)
    conversation = store.get("existing-conversation")
    assert [message["content"] for message in conversation["messages"]] == ["first", "second"]
    assert [message["created_at"] for message in conversation["messages"]] == [101.0, 102.0]
    assert all(message["id"] for message in conversation["messages"])

    store.update("existing-conversation", title="Renamed", pinned=True)
    store.add_message("existing-conversation", "user", "third", created_at=130.0)
    store.delete("conversation-to-delete")
    store.create("New independent conversation")

    legacy_data = json.loads(legacy_path.read_text(encoding="utf-8"))
    legacy_data[0]["messages"].append(
        {"role": "assistant", "content": "late legacy response", "created_at": 140.0}
    )
    legacy_data[0]["updated_at"] = 140.0
    legacy_data.append(
        {
            "id": "late-legacy-conversation",
            "title": "Saved by the previous backend",
            "pinned": False,
            "created_at": 150.0,
            "updated_at": 150.0,
            "messages": [],
        }
    )
    legacy_path.write_text(json.dumps(legacy_data), encoding="utf-8")

    reopened = ConversationStore(legacy_path, db_path=database_path)
    restored = reopened.get("existing-conversation")
    assert restored["title"] == "Renamed"
    assert restored["pinned"] is True
    assert [message["content"] for message in restored["messages"]] == [
        "first",
        "second",
        "third",
        "late legacy response",
    ]
    assert restored["messages"][2]["created_at"] == 130.0
    assert reopened.get("conversation-to-delete") is None
    assert reopened.get("late-legacy-conversation") is not None
    assert len(reopened.list()) == 3
    assert legacy_path.exists()


def test_document_and_vector_store_add_search_clear():
    service = FakeEmbeddingService()
    store = DevAssistVectorStore(service, dim=8, bit_width=4)
    assert store.total_chunks == 0
    assert store.get_file_list() == []
    assert store.search(np.asarray([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32), k=3) == []

    chunks = ["persisted document content", "retrieval from stored vectors"]
    embeddings = service.encode(chunks)
    assert store.add_document("notes.txt", chunks, embeddings, document_id="doc-1") == 2
    assert store.total_chunks == 2
    assert store.get_file_list() == ["notes.txt"]

    results = store.search(service.encode(["persisted document"]), k=3)
    assert len(results) == 2
    assert all("text" in r and "filename" in r and "score" in r and "chunk_index" in r for r in results)
    assert all(r["filename"] == "notes.txt" for r in results)

    filtered = store.search(service.encode(["persisted document"]), k=3, filename_filter="notes.txt")
    assert len(filtered) == 2
    assert store.search(service.encode(["persisted document"]), k=3, filename_filter="other.txt") == []

    rebuilt = store.rebuild([("doc-2", "notes2.txt", ["Reindexed content about retrieval."])])
    assert rebuilt == 1
    assert store.total_chunks == 1
    assert store.get_file_list() == ["notes2.txt"]

    store.clear()
    assert store.total_chunks == 0
    assert store.get_file_list() == []
    assert store.search(service.encode(["persisted document"]), k=3) == []


def test_upload_endpoint_supports_formats_and_duplicate_uploads(tmp_path):
    from fastapi.testclient import TestClient
    import pymupdf

    from documents import DocumentRegistry
    from document_store import DevAssistVectorStore

    database_path = tmp_path / "devassist.sqlite3"
    registry = DocumentRegistry(tmp_path, db_path=database_path)
    store = DevAssistVectorStore(FakeEmbeddingService(), dim=8, bit_width=4)

    with TestClient(app) as client:
        app.state.embedding_service = FakeEmbeddingService()
        app.state.document_registry = registry
        app.state.document_store = store
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((72, 72), "A persisted PDF about document indexing and retrieval.")
        pdf_bytes = pdf.tobytes()
        pdf.close()
        uploads = [
            ("guide.txt", ("Durable indexing and retrieval from TXT. " * 12).encode(), "text/plain"),
            ("guide.md", ("# Durable retrieval\n\n" + "Stored Markdown content. " * 12).encode(), "text/markdown"),
            ("guide.pdf", pdf_bytes, "application/pdf"),
        ]
        document_ids = []
        for filename, content, media_type in uploads:
            response = client.post(
                "/upload", files={"file": (filename, content, media_type)}
            )
            assert response.status_code == 200
            document_ids.append(response.json()["document_id"])

        listed = client.get("/documents").json()["documents"]
        assert {document["id"] for document in listed} == set(document_ids)
        assert {document["name"] for document in listed} == {
            "guide.txt",
            "guide.md",
            "guide.pdf",
        }
        assert all(document["status"] == "ready" for document in listed)
        assert all(document["chunks"] > 0 for document in listed)
        assert all(Path(registry.get(document_id)["path"]).is_file() for document_id in document_ids)
        duplicate = client.post(
            "/upload",
            files={"file": (uploads[0][0], uploads[0][1], uploads[0][2])},
        )
        assert duplicate.json()["document_id"] == document_ids[0]
        assert len(client.get("/documents").json()["documents"]) == 3

        fresh_store = DevAssistVectorStore(FakeEmbeddingService(), dim=8, bit_width=4)
        assert fresh_store.total_chunks == 0


def test_restore_document_index_recovers_saved_files_by_id_and_reports_failures(
    tmp_path,
):
    registry = DocumentRegistry(tmp_path, db_path=tmp_path / "restore.sqlite3")
    first = registry.create(
        "duplicate.txt", b"First saved document discusses Python lists."
    )
    second = registry.create(
        "duplicate.txt", b"Second saved document discusses immutable tuples."
    )
    unreadable = registry.create("unreadable.pdf", b"not a valid PDF")
    missing = registry.create("missing.txt", b"Saved data whose file is missing.")
    Path(missing["path"]).unlink()

    service = FakeEmbeddingService()
    store = DevAssistVectorStore(service, dim=8, bit_width=4)
    restored = restore_document_index(registry, store, service)

    assert restored == {"documents": 2, "chunks": 2, "failed": 2}
    indexed = store.list_documents()
    assert {document["document_id"] for document in indexed} == {
        first["id"],
        second["id"],
    }
    assert all(document["filename"] == "duplicate.txt" for document in indexed)
    assert registry.get(first["id"])["status"] == "ready"
    assert registry.get(second["id"])["status"] == "ready"
    assert registry.get(unreadable["id"])["status"] == "failed"
    assert "Index restoration failed" in registry.get(unreadable["id"])["error"]
    assert registry.get(missing["id"])["status"] == "missing"
    assert registry.get(missing["id"])["error"] == "Stored file is missing"
    assert Path(first["path"]).is_file()
    assert Path(second["path"]).is_file()
    assert Path(unreadable["path"]).is_file()
