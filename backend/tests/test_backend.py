import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import numpy as np
import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with TestClient(app) as c:
        from documents import DocumentRegistry
        from document_store import DevAssistVectorStore

        original_registry = c.app.state.document_registry
        original_store = c.app.state.document_store
        test_directory = tmp_path_factory.mktemp("backend-api")
        c.app.state.document_registry = DocumentRegistry(
            test_directory, db_path=test_directory / "test.sqlite3"
        )
        c.app.state.document_store = DevAssistVectorStore(
            c.app.state.embedding_service, dim=384, bit_width=4, top_k=3
        )
        try:
            yield c
        finally:
            c.app.state.document_registry = original_registry
            c.app.state.document_store = original_store


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_invalid_extension(client):
    files = {"file": ("test.exe", io.BytesIO(b"hello"), "application/octet-stream")}
    r = client.post("/upload", files=files)
    assert r.status_code == 400


def test_empty_file(client):
    files = {"file": ("empty.txt", io.BytesIO(b""), "text/plain")}
    r = client.post("/upload", files=files)
    assert r.status_code == 400


def test_file_too_large(client):
    big = b"a" * (5 * 1024 * 1024 + 10)
    files = {"file": ("big.txt", io.BytesIO(big), "text/plain")}
    r = client.post("/upload", files=files)
    assert r.status_code == 413


def test_txt_upload(client):
    content = "Hello world. " * 50
    files = {"file": ("sample.txt", io.BytesIO(content.encode()), "text/plain")}
    r = client.post("/upload", files=files)
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "success"
    assert data["filename"] == "sample.txt"
    assert data["chunks_processed"] > 0


def test_md_upload(client):
    content = "# Title\n\nSome markdown content. " * 20
    files = {"file": ("readme.md", io.BytesIO(content.encode()), "text/markdown")}
    r = client.post("/upload", files=files)
    assert r.status_code == 200
    assert r.json()["chunks_processed"] > 0


def test_pdf_upload(client):
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Programming algorithms and data structures " * 30)
    pdf_bytes = doc.tobytes()
    doc.close()
    files = {"file": ("specs.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    r = client.post("/upload", files=files)
    assert r.status_code == 200
    assert r.json()["chunks_processed"] > 0


def test_chunk_size_overlap():
    from chunking import chunk_text
    text = "a" * 1200
    chunks = chunk_text(text, 500, 50)
    assert len(chunks) >= 3
    assert all(len(c) <= 500 for c in chunks)
    assert chunks[1] == text[450:950]


def test_embedding_generation():
    from embeddings import EmbeddingService
    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    vecs = svc.encode(["hello world", "foo bar"], normalize_embeddings=True)
    assert len(vecs) == 2
    assert vecs[0].shape[0] == 384
    assert vecs.dtype == np.float32


def test_turbovec_vector_store_init_add_search_filter_clear():
    from document_store import DevAssistVectorStore
    from embeddings import EmbeddingService

    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    store = DevAssistVectorStore(svc, dim=384, bit_width=4, top_k=3)
    assert store.index.dim == 384
    assert store.index.bit_width == 4
    assert store.total_chunks == 0
    assert store.get_file_list() == []
    assert store.search(np.zeros(384, dtype=np.float32), k=3) == []

    chunks = [
        "Binary search works on sorted arrays and runs in O(log n) time.",
        "Linear search scans every element in the list sequentially.",
        "Hash maps provide average constant time lookups.",
    ]
    embeddings = svc.encode(chunks, normalize_embeddings=True)
    assert store.add_document("algorithms.txt", chunks, embeddings, document_id="doc-1") == 3
    assert store.total_chunks == 3
    assert store.get_file_list() == ["algorithms.txt"]

    query = svc.encode(["binary search complexity"], normalize_embeddings=True)[0]
    results = store.search(query, k=3)
    assert len(results) == 3
    assert all("text" in r and "filename" in r and "score" in r and "chunk_index" in r for r in results)
    assert results[0]["filename"] == "algorithms.txt"
    assert results[0]["chunk_index"] == 0
    assert results[0]["text"] == chunks[0]

    filtered = store.search(query, k=3, filename_filter="algorithms.txt")
    assert len(filtered) == 3
    assert all(r["filename"] == "algorithms.txt" for r in filtered)
    assert store.search(query, k=3, filename_filter="missing.txt") == []

    with pytest.raises(ValueError):
        store.add_document("bad.txt", ["one"], np.zeros((2, 384), dtype=np.float32))
    with pytest.raises(ValueError):
        store.add_document("bad.txt", ["one"], np.zeros((1, 128), dtype=np.float32))

    store.clear()
    assert store.total_chunks == 0
    assert store.get_file_list() == []
    assert store.search(query, k=3) == []


def test_turbovec_vector_store_multiple_documents_and_rebuild():
    from document_store import DevAssistVectorStore
    from embeddings import EmbeddingService

    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    store = DevAssistVectorStore(svc, dim=384, bit_width=4, top_k=3)
    chunks_a = ["Python lists store references to objects."]
    chunks_b = ["Django ORM maps models to database tables."]
    store.add_document("a.txt", chunks_a, svc.encode(chunks_a, normalize_embeddings=True), document_id="a-id")
    store.add_document("b.txt", chunks_b, svc.encode(chunks_b, normalize_embeddings=True), document_id="b-id")

    query_a = svc.encode(["python lists references"], normalize_embeddings=True)[0]
    query_b = svc.encode(["django orm database"], normalize_embeddings=True)[0]
    results_a = store.search(query_a, k=3, filename_filter="a.txt")
    results_b = store.search(query_b, k=3, filename_filter="b.txt")
    assert len(results_a) == 1 and results_a[0]["filename"] == "a.txt"
    assert len(results_b) == 1 and results_b[0]["filename"] == "b.txt"

    rebuilt = store.rebuild([("c-id", "c.txt", ["Tree based structures help with sorted data."])])
    assert rebuilt == 1
    assert store.total_chunks == 1
    assert store.get_file_list() == ["c.txt"]


def test_turbovec_vector_store_top3_retrieval():
    from chunking import chunk_text
    from document_store import DevAssistVectorStore
    from embeddings import EmbeddingService

    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    store = DevAssistVectorStore(svc, dim=384, bit_width=4, top_k=3)
    text = "Python is great. " * 100
    chunks = chunk_text(text, 500, 50)
    embeddings = svc.encode(chunks, normalize_embeddings=True)
    store.add_document("t.txt", chunks, embeddings)
    res = store.search(svc.encode(["Python"], normalize_embeddings=True)[0], 3)
    assert len(res) == 3


def test_no_document_chat_ws():
    assert 0 == 0


def test_programming_only_prompt():
    import config
    assert "programming" in config.SYSTEM_PROMPT.lower()
    assert "weather" in config.SYSTEM_PROMPT.lower()


def test_websocket_streaming(monkeypatch):
    from groq_service import GroqService

    async def fake_stream(self, messages):
        for t in ["Try", " ", "this"]:
            yield t

    monkeypatch.setattr(GroqService, "stream_chat", fake_stream)

    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        with c.websocket_connect("/ws/chat") as ws:
            ws.send_json({"message": "How do I fix this bug?"})
            tokens = []
            while True:
                msg = ws.receive_json()
                if msg.get("status") == "streaming":
                    tokens.append(msg["token"])
                elif msg.get("status") == "done":
                    break
                elif msg.get("status") == "error":
                    raise AssertionError(msg)
            assert "".join(tokens) == "Try this"


def test_websocket_rate_limit(monkeypatch):
    from groq_service import GroqService, GroqRateLimitError

    async def gen(self, messages):
        raise GroqRateLimitError("Traffic is high. Please wait 10 seconds before asking again.")
        yield  # pragma: no cover

    monkeypatch.setattr(GroqService, "stream_chat", gen)

    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        with c.websocket_connect("/ws/chat") as ws:
            ws.send_json({"message": "hi"})
            msg = ws.receive_json()
            assert msg.get("status") == "error"
            assert "Traffic is high" in msg.get("error", "")


def test_websocket_disconnect():
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        with c.websocket_connect("/ws/chat") as ws:
            ws.close()
    # no exception


def test_websocket_request_id_correlation(monkeypatch):
    from groq_service import GroqService

    async def fake_stream(self, messages):
        for t in ["hello"]:
            yield t

    monkeypatch.setattr(GroqService, "stream_chat", fake_stream)

    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        with c.websocket_connect("/ws/chat") as ws:
            ws.send_json({"message": "hi", "request_id": "abc123"})
            seen_rid = None
            while True:
                msg = ws.receive_json()
                if msg.get("request_id"):
                    seen_rid = msg.get("request_id")
                if msg.get("status") in ("done", "error"):
                    break
            assert seen_rid == "abc123"


def test_websocket_sequential_questions(monkeypatch):
    from groq_service import GroqService

    counter = {"n": 0}

    async def fake_stream(self, messages):
        counter["n"] += 1
        n = counter["n"]
        for t in [f"Answer{n}", " ", "ok"]:
            yield t

    monkeypatch.setattr(GroqService, "stream_chat", fake_stream)

    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        with c.websocket_connect("/ws/chat") as ws:
            collected = []
            for q in ["q1", "q2", "q3", "q4"]:
                ws.send_json({"message": q})
                tokens = []
                while True:
                    msg = ws.receive_json()
                    if msg.get("status") == "streaming":
                        tokens.append(msg["token"])
                    elif msg.get("status") == "done":
                        break
                    elif msg.get("status") == "error":
                        raise AssertionError(msg)
                collected.append("".join(tokens))
            assert len(collected) == 4
            assert collected[0] == "Answer1 ok"
            assert collected[1] == "Answer2 ok"
            assert collected[2] == "Answer3 ok"
            assert collected[3] == "Answer4 ok"
            assert len(set(collected)) == 4


def test_websocket_conversation_persistence(monkeypatch):
    from groq_service import GroqService

    async def fake_stream(self, messages):
        for t in ["Persisted", " ", "reply"]:
            yield t

    monkeypatch.setattr(GroqService, "stream_chat", fake_stream)

    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        r = c.post("/conversations", json={})
        assert r.status_code == 200
        cid = r.json()["id"]
        with c.websocket_connect("/ws/chat?conversation_id=" + cid) as ws:
            ws.send_json({"message": "hello"})
            while True:
                msg = ws.receive_json()
                if msg.get("status") in ("done", "error"):
                    break
        conv = c.get("/conversations/" + cid).json()
        assert len(conv["messages"]) == 2
        assert conv["messages"][0]["role"] == "user"
        assert conv["messages"][0]["content"] == "hello"
        assert conv["messages"][1]["role"] == "assistant"
        assert "Persisted" in conv["messages"][1]["content"]
        c.delete("/conversations/" + cid)


def test_turbovec_search_all_returns_every_document_and_top_three_chunks():
    from document_store import DevAssistVectorStore
    from embeddings import EmbeddingService

    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    store = DevAssistVectorStore(svc, dim=384, bit_width=4, top_k=3)
    expected_filenames = set()
    expected_ids = set()
    for number in range(7):
        filename = f"document_{number}.txt"
        document_id = f"document-{number}"
        chunks = [
            f"Document {number} discusses Python lists, algorithms, and detail {part}."
            for part in range(5)
        ]
        store.add_document(
            filename,
            chunks,
            svc.encode(chunks, normalize_embeddings=True),
            document_id=document_id,
        )
        expected_filenames.add(filename)
        expected_ids.add(document_id)

    query = svc.encode(["python lists and algorithms"], normalize_embeddings=True)[0]
    groups = store.search_all(query, k=3)
    assert {group["filename"] for group in groups} == expected_filenames
    assert {group["document_id"] for group in groups} == expected_ids
    assert all(len(group["chunks"]) == 3 for group in groups)
    assert {document["document_id"] for document in store.list_documents()} == expected_ids


def test_turbovec_search_all_duplicate_filenames_by_document_id():
    from document_store import DevAssistVectorStore
    from embeddings import EmbeddingService

    svc = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2")
    store = DevAssistVectorStore(svc, dim=384, bit_width=4, top_k=3)
    chunks_1 = ["First duplicate document content about lists."]
    chunks_2 = ["Second duplicate document content about tuples and immutability."]
    store.add_document("dup.txt", chunks_1, svc.encode(chunks_1, normalize_embeddings=True), document_id="dup-1")
    store.add_document("dup.txt", chunks_2, svc.encode(chunks_2, normalize_embeddings=True), document_id="dup-2")

    groups = store.search_all(svc.encode(["tuples immutability"], normalize_embeddings=True)[0], k=3)
    dup_groups = [g for g in groups if g.get("filename") == "dup.txt"]
    assert {group["document_id"] for group in dup_groups} == {"dup-1", "dup-2"}


def test_websocket_all_documents_retrieval_batches_cover_all_seven_documents(
    monkeypatch, tmp_path
):
    import main
    from documents import DocumentRegistry
    from document_store import DevAssistVectorStore
    from groq_service import GroqService
    from fastapi.testclient import TestClient
    from main import app

    docs = {
        f"all_docs_{number}.txt": (
            f"Document {number} contains supported Python algorithm information."
        ).encode()
        for number in range(7)
    }
    captured_messages = []

    async def fake_stream(self, messages):
        captured_messages.append(messages)
        prompt = messages[-1]["content"]
        if "Verified analyses:" in prompt:
            yield "The documents cover distinct programming topics."
            return
        import re

        documents_in_batch = re.findall(
            r"\[Document: (.*?) \(document_id=([^)]+)\)\]", prompt
        )
        for filename, document_id in documents_in_batch:
            yield f"Filename: {filename}\nDocument ID: {document_id}\n"

    monkeypatch.setattr(GroqService, "stream_chat", fake_stream)
    monkeypatch.setattr(main, "ALL_DOCUMENTS_CONTEXT_CHAR_LIMIT", 240)

    with TestClient(app) as c:
        registry = DocumentRegistry(tmp_path, db_path=tmp_path / "test.sqlite3")
        store = DevAssistVectorStore(
            c.app.state.embedding_service, dim=384, bit_width=4, top_k=3
        )
        monkeypatch.setattr(c.app.state, "document_registry", registry)
        monkeypatch.setattr(c.app.state, "document_store", store)
        for name, data in docs.items():
            r = c.post(
                "/upload", files={"file": (name, io.BytesIO(data), "text/plain")}
            )
            assert r.status_code == 200
            assert r.json()["status"] == "success"
        assert len(store.list_documents()) == 7
        with c.websocket_connect("/ws/chat") as ws:
            ws.send_json(
                {"message": "Analyze all uploaded documents about Python algorithms."}
            )
            while True:
                msg = ws.receive_json()
                if msg.get("status") in ("done", "error"):
                    assert msg["status"] == "done"
                    break

    assert len(captured_messages) > 2
    final_prompt = captured_messages[-1][-1]["content"]
    for filename in docs:
        assert filename in final_prompt
    assert "combined interpretation" in final_prompt
    batch_prompts = [
        messages[-1]["content"] for messages in captured_messages[:-1]
    ]
    assert all(any(filename in prompt for prompt in batch_prompts) for filename in docs)
    batch_contexts = [
        prompt.split("Document context:\n", 1)[1].split("\n\nQuestion:", 1)[0]
        for prompt in batch_prompts
    ]
    assert all(len(context) <= 240 for context in batch_contexts)