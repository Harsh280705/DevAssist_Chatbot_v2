import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


logger = logging.getLogger(__name__)


class DocumentRegistry:
    def __init__(self, base_dir, db_path=None):
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)
        self.uploads = self.base / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.base / "documents.json"
        self.db_path = Path(db_path) if db_path else self.base / "devassist.sqlite3"
        self.lock = threading.Lock()
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self):
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    uploaded_at REAL NOT NULL,
                    path TEXT NOT NULL,
                    chunks INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'processing',
                    error TEXT
                )"""
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS persistence_migrations (name TEXT PRIMARY KEY, completed_at REAL NOT NULL)"
            )
            migrated = connection.execute(
                "SELECT 1 FROM persistence_migrations WHERE name = ?",
                ("documents_json_v1",),
            ).fetchone()
            if not migrated:
                legacy = []
                if self.meta_path.exists():
                    try:
                        legacy = json.loads(self.meta_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError) as exc:
                        raise RuntimeError(f"Could not safely migrate {self.meta_path}") from exc
                    if not isinstance(legacy, list):
                        raise RuntimeError(f"Document data in {self.meta_path} is not a list")
                for document in legacy:
                    if not isinstance(document, dict) or not document.get("name"):
                        raise RuntimeError(f"Invalid document record in {self.meta_path}")
                    document_id = str(document.get("id") or uuid.uuid4().hex)
                    name = Path(str(document["name"])).name
                    path = Path(document.get("path") or self.uploads / name)
                    if not path.exists():
                        fallback = self.uploads / name
                        if fallback.exists():
                            path = fallback
                    status = document.get("status")
                    if not status:
                        status = "ready" if path.exists() else "missing"
                    connection.execute(
                        """INSERT OR IGNORE INTO documents
                           (id, name, size, uploaded_at, path, chunks, status, error)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            document_id,
                            name,
                            int(document.get("size", 0)),
                            float(document.get("uploaded_at", time.time())),
                            str(path),
                            int(document.get("chunks", 0)),
                            str(status),
                            document.get("error"),
                        ),
                    )
                connection.execute(
                    "INSERT INTO persistence_migrations (name, completed_at) VALUES (?, ?)",
                    ("documents_json_v1", time.time()),
                )

    @staticmethod
    def _public_document(row):
        return {
            "id": row["id"],
            "name": row["name"],
            "chunks": row["chunks"],
            "size": row["size"],
            "uploaded_at": row["uploaded_at"],
            "status": row["status"],
            "error": row["error"],
            "path": row["path"],
        }

    def create(self, filename, data):
        safe_name = Path(filename).name
        with self.lock:
            with self._connect() as connection:
                existing = connection.execute(
                    "SELECT * FROM documents WHERE name = ? AND size = ? ORDER BY uploaded_at DESC",
                    (safe_name, len(data)),
                ).fetchall()
                for row in existing:
                    stored_path = Path(row["path"])
                    if stored_path.is_file() and stored_path.read_bytes() == data:
                        document = self._public_document(row)
                        document["_existing"] = True
                        return document

                document_id = uuid.uuid4().hex
                path = self.uploads / f"{document_id}_{safe_name}"
                uploaded_at = time.time()
                connection.execute(
                    """INSERT INTO documents (id, name, size, uploaded_at, path, chunks, status)
                       VALUES (?, ?, ?, ?, ?, 0, 'processing')""",
                    (document_id, safe_name, len(data), uploaded_at, str(path)),
                )
            temporary_path = path.with_name(path.name + ".uploading")
            try:
                with temporary_path.open("wb") as file:
                    file.write(data)
                    file.flush()
                    os.fsync(file.fileno())
                temporary_path.replace(path)
            except OSError:
                with self._connect() as connection:
                    connection.execute(
                        "UPDATE documents SET status = 'failed', error = ? WHERE id = ?",
                        ("Failed to persist uploaded file", document_id),
                    )
                raise
            return self.get(document_id)

    def update_status(self, document_id, status, chunks=None, error=None):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            if not row:
                return None
            connection.execute(
                """UPDATE documents SET status = ?, chunks = ?, error = ? WHERE id = ?""",
                (
                    status,
                    row["chunks"] if chunks is None else chunks,
                    error,
                    document_id,
                ),
            )
            updated = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            return self._public_document(updated)

    def update_path(self, document_id, path):
        with self._connect() as connection:
            connection.execute(
                "UPDATE documents SET path = ? WHERE id = ?",
                (str(path), document_id),
            )

    def list(self, include_path=False):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY uploaded_at DESC, id"
            ).fetchall()
            documents = [self._public_document(row) for row in rows]
            if not include_path:
                for document in documents:
                    document.pop("path")
            return documents

    def get(self, document_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            if not row:
                row = connection.execute(
                    "SELECT * FROM documents WHERE name = ? ORDER BY uploaded_at DESC LIMIT 1",
                    (Path(document_id).name,),
                ).fetchone()
            return self._public_document(row) if row else None
