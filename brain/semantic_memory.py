from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

try:
    import chromadb
    from chromadb.api.models.Collection import Collection
except Exception:
    chromadb = None
    Collection = Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class _DeterministicEmbeddingFunction:
    def __init__(self, dimension: int = 64) -> None:
        self.dimension = dimension

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in input]

    def _embed(self, text: str) -> list[float]:
        tokens = _tokens(text)
        terms = list(tokens)
        terms.extend(f"{tokens[i]} {tokens[i + 1]}" for i in range(max(0, len(tokens) - 1)))
        vector = [0.0] * self.dimension
        for term in terms:
            digest = hashlib.sha256(term.encode("utf-8")).hexdigest()
            vector[int(digest, 16) % self.dimension] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def name(self) -> str:
        return "deterministic"


@dataclass
class SemanticMemoryResult:
    key: str
    value: str
    score: float
    metadata: dict[str, Any]


class SemanticMemory:
    def __init__(self, path: Path, collection_name: str = "memory") -> None:
        self.path = path
        self.collection_name = collection_name
        self.lock = threading.RLock()
        self._client: Any = None
        self._collection: Any = None
        self._use_chroma = False
        if chromadb is not None:
            try:
                path.mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=str(path))
                self._collection = self._client.get_or_create_collection(
                    name=collection_name,
                    embedding_function=_DeterministicEmbeddingFunction(),
                )
                self._use_chroma = True
            except Exception:
                self._client = None
                self._collection = None
                self._use_chroma = False
        self._init_sqlite()

    def _init_sqlite(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS semantic_memory (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _embed(self, text: str) -> list[float]:
        return _DeterministicEmbeddingFunction()._embed(text)

    def _cosine(self, a: list[float], b: list[float]) -> float:
        if len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(y * y for y in b)) or 1.0
        return dot / (na * nb)

    def add(self, key: str, value: str, metadata: dict[str, Any] | None = None) -> None:
        clean_key = key.strip()
        clean_value = value.strip()
        if not clean_key or not clean_value:
            return
        embedding = self._embed(clean_value)
        metadata = metadata or {}
        with self.lock:
            if self._use_chroma and self._collection is not None:
                try:
                    self._collection.upsert(
                        ids=[clean_key],
                        documents=[clean_value],
                        metadatas=[{str(k): str(v) for k, v in metadata.items()}],
                    )
                except Exception:
                    self._use_chroma = False
            self._upsert_sqlite(clean_key, clean_value, metadata, embedding)

    def _upsert_sqlite(
        self,
        key: str,
        value: str,
        metadata: dict[str, Any],
        embedding: list[float],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO semantic_memory (key, value, metadata, embedding, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    metadata = excluded.metadata,
                    embedding = excluded.embedding,
                    updated_at = excluded.updated_at
                """,
                (
                    key,
                    value,
                    json.dumps(metadata, ensure_ascii=False),
                    json.dumps(embedding),
                    _now(),
                ),
            )

    def search(self, query: str, top_k: int = 5) -> list[SemanticMemoryResult]:
        clean_query = query.strip()
        if not clean_query:
            return []
        top_k = max(1, min(top_k, 50))
        query_embedding = self._embed(clean_query)
        with self.lock:
            if self._use_chroma and self._collection is not None:
                try:
                    results = self._collection.query(
                        query_texts=[clean_query],
                        n_results=top_k,
                    )
                    ids = results.get("ids", [[]])[0] or []
                    documents = results.get("documents", [[]])[0] or []
                    metadatas = results.get("metadatas", [[]])[0] or []
                    distances = results.get("distances", [[]])[0] or []
                    out: list[SemanticMemoryResult] = []
                    for index, key in enumerate(ids):
                        distance = distances[index] if index < len(distances) else None
                        score = 1.0 / (1.0 + distance) if distance is not None else 0.5
                        meta = metadatas[index] if index < len(metadatas) else {}
                        out.append(
                            SemanticMemoryResult(
                                key=str(key),
                                value=str(documents[index]) if index < len(documents) else "",
                                score=float(score),
                                metadata=dict(meta) if isinstance(meta, dict) else {},
                            )
                        )
                    return out
                except Exception:
                    self._use_chroma = False
            return self._search_sqlite(query_embedding, top_k)

    def _search_sqlite(self, query_embedding: list[float], top_k: int) -> list[SemanticMemoryResult]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT key, value, metadata, embedding FROM semantic_memory"
            ).fetchall()
        scored: list[tuple[float, SemanticMemoryResult]] = []
        for row in rows:
            try:
                embedding = json.loads(row["embedding"])
                score = self._cosine(query_embedding, embedding)
            except Exception:
                continue
            if score <= 0.0:
                continue
            try:
                metadata = json.loads(row["metadata"]) or {}
            except Exception:
                metadata = {}
            scored.append(
                (
                    score,
                    SemanticMemoryResult(
                        key=row["key"],
                        value=row["value"],
                        score=float(score),
                        metadata=dict(metadata) if isinstance(metadata, dict) else {},
                    ),
                )
            )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def list_facts(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self.lock:
            if self._use_chroma and self._collection is not None:
                try:
                    get_result = self._collection.get(limit=limit)
                    ids = get_result.get("ids", []) or []
                    documents = get_result.get("documents", []) or []
                    metadatas = get_result.get("metadatas", []) or []
                    out: list[dict[str, Any]] = []
                    for index, key in enumerate(ids):
                        meta = metadatas[index] if index < len(metadatas) else {}
                        out.append(
                            {
                                "key": str(key),
                                "value": str(documents[index]) if index < len(documents) else "",
                                "metadata": dict(meta) if isinstance(meta, dict) else {},
                            }
                        )
                    return out
                except Exception:
                    self._use_chroma = False
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT key, value, metadata, updated_at
                FROM semantic_memory
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata"]) or {}
            except Exception:
                metadata = {}
            out.append(
                {
                    "key": row["key"],
                    "value": row["value"],
                    "metadata": metadata if isinstance(metadata, dict) else {},
                    "updated_at": row["updated_at"],
                }
            )
        return out

    def delete(self, key: str) -> bool:
        clean_key = key.strip()
        if not clean_key:
            return False
        with self.lock:
            deleted_sqlite = False
            with self._connect() as connection:
                cursor = connection.execute(
                    "DELETE FROM semantic_memory WHERE key = ?", (clean_key,)
                )
                deleted_sqlite = cursor.rowcount > 0
            if self._use_chroma and self._collection is not None:
                try:
                    self._collection.delete(ids=[clean_key])
                except Exception:
                    self._use_chroma = False
            return deleted_sqlite

    def clear(self) -> None:
        with self.lock:
            with self._connect() as connection:
                connection.execute("DELETE FROM semantic_memory")
            if self._use_chroma and self._collection is not None:
                try:
                    get_result = self._collection.get()
                    ids = get_result.get("ids", []) or []
                    if ids:
                        self._collection.delete(ids=ids)
                except Exception:
                    self._use_chroma = False

    def count(self) -> int:
        with self.lock:
            if self._use_chroma and self._collection is not None:
                try:
                    return int(self._collection.count())
                except Exception:
                    self._use_chroma = False
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM semantic_memory"
            ).fetchone()
            return int(row["count"]) if row else 0
