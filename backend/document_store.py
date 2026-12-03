import logging
import threading

import numpy as np
from turbovec import IdMapIndex


logger = logging.getLogger(__name__)


class DevAssistVectorStore:
    """In-memory TurboVec vector store for RAG chunks."""

    def __init__(self, embedding_service, dim=384, bit_width=4, top_k=3):
        self.embedding_service = embedding_service
        self.dimension = dim
        self.bit_width = bit_width
        self.top_k = top_k
        self.index = IdMapIndex(dim, bit_width=bit_width)
        self.metadata = {}
        self.lock = threading.RLock()
        self._next_chunk_id = 1

    @property
    def total_chunks(self):
        with self.lock:
            return len(self.metadata)

    def has_document(self, document_id):
        with self.lock:
            return any(
                item.get("document_id") == document_id
                for item in self.metadata.values()
            )

    def add_document(self, filename, chunks, embeddings, document_id=None):
        if not chunks:
            return 0
        vectors = np.asarray(embeddings, dtype=np.float32)
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)
        if vectors.ndim != 2:
            raise ValueError("Embeddings must be a 2-D array of shape (n, dim)")
        if vectors.shape[0] != len(chunks):
            raise ValueError(
                f"Chunk/embedding count mismatch: {len(chunks)} chunks, {vectors.shape[0]} embeddings"
            )
        if vectors.shape[1] != self.dimension:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.dimension}, got {vectors.shape[1]}"
            )
        count = len(chunks)
        ids = np.arange(self._next_chunk_id, self._next_chunk_id + count, dtype=np.uint64)
        with self.lock:
            self.index.add_with_ids(vectors, ids)
            entries = []
            for offset in range(count):
                chunk_id = int(ids[offset])
                entries.append(
                    (
                        chunk_id,
                        document_id or "standalone-" + filename,
                        filename,
                        offset,
                        chunks[offset],
                    )
                )
            self._next_chunk_id += count
        for chunk_id, stable_document_id, chunk_filename, chunk_index, text in entries:
            self.metadata[chunk_id] = {
                "chunk_id": chunk_id,
                "document_id": stable_document_id,
                "filename": chunk_filename,
                "chunk_index": chunk_index,
                "text": text,
            }
        return count

    def rebuild(self, documents):
        entries = []
        for document_id, filename, chunks in documents or []:
            for chunk_index, chunk in enumerate(chunks or []):
                entries.append((document_id, filename, chunk_index, chunk))
        vectors = np.zeros((0, self.dimension), dtype=np.float32)
        if entries:
            vectors = np.asarray(
                self.embedding_service.encode(
                    [entry[3] for entry in entries], normalize_embeddings=True
                ),
                dtype=np.float32,
            )
        with self.lock:
            self.index = IdMapIndex(self.dimension, bit_width=self.bit_width)
            self.metadata = {}
            self._next_chunk_id = 1
            if len(entries):
                ids = np.arange(1, len(entries) + 1, dtype=np.uint64)
                self.index.add_with_ids(vectors, ids)
                for position, (document_id, filename, chunk_index, text) in enumerate(entries, start=1):
                    self.metadata[position] = {
                        "chunk_id": position,
                        "document_id": document_id,
                        "filename": filename,
                        "chunk_index": chunk_index,
                        "text": text,
                    }
        return len(entries)

    def search(self, query_embedding, k=3, filename_filter=None):
        with self.lock:
            if not self.metadata:
                return []
            query = np.asarray(query_embedding, dtype=np.float32)
            if query.ndim == 1:
                query = query.reshape(1, -1)
            if query.ndim != 2 or query.shape[1] != self.dimension:
                raise ValueError(
                    f"Query embedding dimension mismatch: expected {self.dimension}, got {query.shape[-1] if query.ndim else 0}"
                )
            if filename_filter:
                allowlist = np.asarray(
                    [
                        chunk_id
                        for chunk_id, item in self.metadata.items()
                        if item.get("filename") == filename_filter
                    ],
                    dtype=np.uint64,
                )
                if allowlist.size == 0:
                    return []
                scores, result_ids = self.index.search(query, k, allowlist=allowlist)
            else:
                scores, result_ids = self.index.search(query, k)
            results = []
            for score, chunk_id in zip(scores[0], result_ids[0]):
                item = self.metadata.get(int(chunk_id))
                if item is None:
                    continue
                results.append(
                    {
                        "chunk_id": item["chunk_id"],
                        "document_id": item.get("document_id"),
                        "filename": item["filename"],
                        "chunk_index": item["chunk_index"],
                        "text": item["text"],
                        "score": float(score),
                    }
                )
            return results

    def list_documents(self):
        with self.lock:
            documents = {}
            for chunk_id, item in self.metadata.items():
                document_id = item.get("document_id")
                entry = documents.setdefault(
                    document_id,
                    {"document_id": document_id, "filename": item.get("filename"), "chunk_count": 0},
                )
                entry["chunk_count"] = int(entry.get("chunk_count") or 0) + 1
            return [
                documents[key]
                for key in sorted(documents, key=lambda k: (str(k), str(documents[k].get("filename") or "")))
            ]

    def search_all(self, query_embedding, k=3):
        with self.lock:
            if not self.metadata:
                return []
            query = np.asarray(query_embedding, dtype=np.float32)
            if query.ndim == 1:
                query = query.reshape(1, -1)
            if query.ndim != 2 or query.shape[1] != self.dimension:
                raise ValueError(
                    f"Query embedding dimension mismatch: expected {self.dimension}, got {query.shape[-1] if query.ndim else 0}"
                )
            by_document = {}
            for chunk_id, item in self.metadata.items():
                document_id = item.get("document_id")
                entry = by_document.setdefault(
                    document_id,
                    {"document_id": document_id, "filename": item.get("filename"), "chunk_ids": []},
                )
                entry["chunk_ids"].append(int(chunk_id))
            grouped = []
            for document_id, entry in sorted(by_document.items(), key=lambda kv: (str(kv[0]), str(kv[1].get("filename") or ""))):
                chunk_ids = np.asarray(entry["chunk_ids"], dtype=np.uint64)
                scores, result_ids = self.index.search(query, k, allowlist=chunk_ids)
                chunks = []
                for score, chunk_id in zip(scores[0], result_ids[0]):
                    item = self.metadata.get(int(chunk_id))
                    if item is None:
                        continue
                    chunks.append(
                        {
                            "chunk_id": item["chunk_id"],
                            "document_id": item.get("document_id"),
                            "filename": item["filename"],
                            "chunk_index": item["chunk_index"],
                            "text": item["text"],
                            "score": float(score),
                        }
                    )
                if chunks:
                    grouped.append(
                        {
                            "document_id": entry["document_id"],
                            "filename": entry["filename"],
                            "chunks": chunks,
                        }
                    )
            return grouped

    def clear(self):
        with self.lock:
            self.index = IdMapIndex(self.dimension, bit_width=self.bit_width)
            self.metadata = {}
            self._next_chunk_id = 1

    def get_file_list(self):
        with self.lock:
            return sorted(
                {
                    item["filename"]
                    for item in self.metadata.values()
                    if item.get("filename")
                }
            )
