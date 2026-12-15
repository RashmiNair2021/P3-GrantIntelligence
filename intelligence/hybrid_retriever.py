"""Hybrid retrieval: BM25 + embeddings + metadata filters + optional cross-encoder.

Two indices:
* scheme-level (one document per opportunity) for recommendation candidates;
* chunk-level (page-referenced passages from official documents) for RAG answers.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from database.database_manager import list_opportunities, session_scope
from database.models import FundingDocument
from database.schemas import FundingSchema
from database.vector_store import InMemoryVectorStore
from intelligence import domain_classifier as dc
from intelligence.embedding_engine import EmbeddingEngine, Reranker

log = logging.getLogger(__name__)
_TOKEN = re.compile(r"[a-z0-9]+")
_lock = threading.Lock()
_retriever: "HybridRetriever | None" = None


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def scheme_text(s: FundingSchema) -> str:
    return " ".join([s.scheme_name, s.funding_agency, s.scheme_description, " ".join(s.objectives),
                     " ".join(s.research_domains), " ".join(s.industry_sectors), " ".join(s.technology_keywords),
                     " ".join(s.eligibility_criteria[:8]), " ".join(s.startup_stage), " ".join(s.applicant_types)])


@dataclass
class Chunk:
    opportunity_id: int
    text: str
    url: str
    title: str
    page: int | None


class HybridRetriever:
    def __init__(self) -> None:
        self.engine = EmbeddingEngine()
        self.reranker = Reranker()
        self.ids: list[int] = []
        self.schemes: dict[int, FundingSchema] = {}
        self.texts: list[str] = []
        self.bm25: BM25Okapi | None = None
        self.vs = InMemoryVectorStore()
        self.chunks: list[Chunk] = []
        self.chunk_bm25: BM25Okapi | None = None
        self.chunk_vs = InMemoryVectorStore()

    def build(self) -> "HybridRetriever":
        opps = list_opportunities(approved_only=True)
        self.ids = [o.id for o in opps]
        self.schemes = {o.id: FundingSchema(**o.data) for o in opps}
        self.texts = [scheme_text(self.schemes[i]) for i in self.ids]
        self._build_chunks()
        corpus = self.texts + [c.text for c in self.chunks]
        if not corpus:
            log.info("Funding database is empty – retrieval index left empty.")
            return self
        self.engine.fit(corpus)
        if self.texts:
            self.bm25 = BM25Okapi([tokenize(t) for t in self.texts])
            self.vs.build(self.ids, self.engine.encode(self.texts))
        if self.chunks:
            self.chunk_bm25 = BM25Okapi([tokenize(c.text) for c in self.chunks])
            self.chunk_vs.build(list(range(len(self.chunks))), self.engine.encode([c.text for c in self.chunks]))
        log.info("Index built: %d schemes, %d chunks (%s)", len(self.ids), len(self.chunks), self.engine.name)
        return self

    def _build_chunks(self) -> None:
        self.chunks = []
        for oid, s in self.schemes.items():
            # scheme metadata as citable chunks
            for crit in s.eligibility_criteria + s.exclusion_criteria:
                ref = next((r for r in s.source_references if r.excerpt and r.excerpt[:40] in crit), None)
                self.chunks.append(Chunk(oid, crit, (ref.url if ref else s.official_pdf_url or s.source_url),
                                         s.scheme_name, ref.page if ref else None))
            if s.scheme_description:
                self.chunks.append(Chunk(oid, s.scheme_description, s.source_url, s.scheme_name, None))
        with session_scope() as db:
            for d in db.query(FundingDocument).all():
                if d.opportunity_id not in self.schemes:
                    continue
                for p in d.pages or []:
                    for para in re.split(r"\n\s*\n", p.get("text", "")):
                        para = " ".join(para.split())
                        if 60 <= len(para):
                            for k in range(0, len(para), 700):
                                self.chunks.append(Chunk(d.opportunity_id, para[k:k + 800], d.url,
                                                         d.title or "Official document", p.get("page")))

    # --------------------------------------------------------------- search
    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        if not len(x) or x.max() == x.min():
            return np.zeros_like(x, dtype=float) if len(x) else x
        return (x - x.min()) / (x.max() - x.min())

    def search(self, query: str, k: int = 50, filters: dict | None = None) -> dict[int, float]:
        """Return {opportunity_id: hybrid similarity in [0,1]}."""
        if not self.ids:
            return {}
        q_exp = query + " " + " ".join(dc.keywords_for(dc.expand(dc.classify(query))))
        bm = np.array(self.bm25.get_scores(tokenize(q_exp)), dtype=float)
        sem_map = {i: s for i, s, _ in self.vs.search(self.engine.encode([query])[0], k=len(self.ids))}
        sem = np.array([max(0.0, sem_map.get(i, 0.0)) for i in self.ids])
        # Reciprocal-rank fusion + calibrated score blend
        rr_bm = {self.ids[i]: r for r, i in enumerate(np.argsort(-bm))}
        rr_se = {self.ids[i]: r for r, i in enumerate(np.argsort(-sem))}
        rrf = np.array([1 / (60 + rr_bm[i]) + 1 / (60 + rr_se[i]) for i in self.ids])
        score = 0.45 * self._norm(sem) + 0.35 * self._norm(bm) + 0.20 * self._norm(rrf)
        score = 0.6 * score + 0.4 * np.clip(sem, 0, 1)  # keep absolute semantic signal
        out = {i: float(s) for i, s in zip(self.ids, score)}
        if filters:
            out = {i: s for i, s in out.items() if self._passes(self.schemes[i], filters)}
        top = dict(sorted(out.items(), key=lambda x: -x[1])[:k])
        rr = self.reranker.score(query, [self.texts[self.ids.index(i)] for i in top])
        if rr:
            rrn = self._norm(np.array(rr))
            top = {i: 0.5 * s + 0.5 * float(r) for (i, s), r in zip(top.items(), rrn)}
        return top

    @staticmethod
    def _passes(s: FundingSchema, f: dict) -> bool:
        if f.get("agencies") and s.funding_agency not in f["agencies"]:
            return False
        if f.get("min_amount") and (s.maximum_funding_inr or 0) and s.maximum_funding_inr < f["min_amount"]:
            return False
        if f.get("funding_types") and s.funding_type not in f["funding_types"]:
            return False
        return True

    def retrieve_chunks(self, query: str, opportunity_ids: list[int] | None = None, k: int = 6) -> list[Chunk]:
        if not self.chunks or self.chunk_bm25 is None:
            return []
        idx = [i for i, c in enumerate(self.chunks) if not opportunity_ids or c.opportunity_id in opportunity_ids]
        if not idx:
            return []
        bm = np.array(self.chunk_bm25.get_scores(tokenize(query)), dtype=float)[idx]
        sem_all = {i: s for i, s, _ in self.chunk_vs.search(self.engine.encode([query])[0], k=len(self.chunks))}
        sem = np.array([sem_all.get(i, 0.0) for i in idx])
        sc = 0.5 * self._norm(bm) + 0.5 * self._norm(sem)
        return [self.chunks[idx[j]] for j in np.argsort(-sc)[:k] if sc[j] > 0]


def get_retriever(rebuild: bool = False) -> HybridRetriever:
    global _retriever
    with _lock:
        if _retriever is not None and not rebuild:
            # rebuild automatically if opportunities were added/removed since the last build
            current = {o.id: o.data for o in list_opportunities(approved_only=True)}
            rebuild = current != {oid: s.model_dump(mode="json") for oid, s in _retriever.schemes.items()}
        if _retriever is None or rebuild:
            _retriever = HybridRetriever().build()
        return _retriever
