"""Vector store abstraction.

* Development / free hosting: in-memory NumPy cosine index, persisted in the
  ``embeddings`` table as JSON vectors.
* Production on PostgreSQL: if the ``pgvector`` extension is available the
  same API runs a ``<=>`` cosine query (see ``PgVectorStore``).
"""
from __future__ import annotations

import logging

import numpy as np
from sqlalchemy import select, text

from database.database_manager import session_scope
from database.models import Embedding

log = logging.getLogger(__name__)


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.ids: list[int] = []
        self.meta: list[dict] = []
        self.matrix: np.ndarray | None = None

    def build(self, ids: list[int], vectors: np.ndarray, meta: list[dict] | None = None) -> None:
        self.ids = list(ids)
        self.meta = meta or [{} for _ in ids]
        if len(vectors):
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            self.matrix = vectors / norms
        else:
            self.matrix = None

    def search(self, query: np.ndarray, k: int = 50) -> list[tuple[int, float, dict]]:
        if self.matrix is None or not len(self.ids):
            return []
        q = query / (np.linalg.norm(query) or 1.0)
        sims = self.matrix @ q
        order = np.argsort(-sims)[:k]
        return [(self.ids[i], float(sims[i]), self.meta[i]) for i in order]


def persist_embeddings(opportunity_id: int, model: str, chunks: list[tuple[str, dict, list[float]]]) -> None:
    with session_scope() as db:
        db.query(Embedding).filter(Embedding.opportunity_id == opportunity_id,
                                   Embedding.model == model).delete()
        for chunk_text, ref, vec in chunks:
            db.add(Embedding(opportunity_id=opportunity_id, model=model, chunk_text=chunk_text,
                             source_reference=ref, vector=[float(x) for x in vec]))


def load_embeddings(model: str) -> list[tuple[int, str, dict, np.ndarray]]:
    with session_scope() as db:
        rows = db.scalars(select(Embedding).where(Embedding.model == model)).all()
        return [(r.opportunity_id, r.chunk_text, r.source_reference or {}, np.array(r.vector)) for r in rows]


class PgVectorStore:
    """Uses pgvector when running on PostgreSQL with `CREATE EXTENSION vector`."""

    def __init__(self, dim: int, table: str = "embedding_vectors") -> None:
        self.dim, self.table = dim, table
        with session_scope() as db:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.execute(text(f"CREATE TABLE IF NOT EXISTS {self.table} (id serial primary key, "
                            f"opportunity_id int, ref jsonb, v vector({dim}))"))

    def upsert(self, opportunity_id: int, vectors: list[list[float]], refs: list[dict]) -> None:
        import json
        with session_scope() as db:
            db.execute(text(f"DELETE FROM {self.table} WHERE opportunity_id=:o"), {"o": opportunity_id})
            for v, r in zip(vectors, refs):
                db.execute(text(f"INSERT INTO {self.table}(opportunity_id, ref, v) VALUES (:o, :r, :v)"),
                           {"o": opportunity_id, "r": json.dumps(r), "v": str(list(v))})

    def search(self, query: list[float], k: int = 50) -> list[tuple[int, float, dict]]:
        with session_scope() as db:
            rows = db.execute(text(f"SELECT opportunity_id, 1 - (v <=> :q) AS sim, ref FROM {self.table} "
                                   f"ORDER BY v <=> :q LIMIT :k"), {"q": str(list(query)), "k": k}).all()
            return [(r[0], float(r[1]), r[2]) for r in rows]
