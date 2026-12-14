"""Text embeddings.

Primary: multilingual Sentence-Transformers (BGE-M3 or a MiniLM fallback).
Fallback (free CPU hosting, no model download): TF-IDF word+char n-grams
enriched with domain-taxonomy expansion, so conceptual matching still works.
"""
from __future__ import annotations

import logging

import numpy as np

from config.settings import get_settings
from intelligence import domain_classifier as dc

log = logging.getLogger(__name__)


def _expand_text(text: str) -> str:
    """Append related-domain names so 'poultry' also lands near 'Agritech'."""
    doms = dc.expand(dc.classify(text))
    return f"{text} " + " ".join(doms)


class EmbeddingEngine:
    def __init__(self) -> None:
        self.model = None
        self.name = "tfidf-taxonomy"
        s = get_settings()
        if s.use_neural_embeddings:
            for name in (s.embedding_model, s.embedding_fallback_model):
                try:
                    from sentence_transformers import SentenceTransformer
                    self.model = SentenceTransformer(name, device="cpu")
                    self.name = name
                    break
                except Exception as e:
                    log.warning("Embedding model %s unavailable: %s", name, e)
        self._vec = None

    @property
    def neural(self) -> bool:
        return self.model is not None

    def fit(self, corpus: list[str]) -> None:
        if self.neural:
            return
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import FeatureUnion
        corpus = [t for t in corpus if t and t.strip()]
        if not corpus:
            self._vec = None  # empty database: nothing to index yet
            return
        self._vec = FeatureUnion([
            ("w", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, stop_words="english")),
            ("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)),
        ])
        self._vec.fit([_expand_text(t) for t in corpus] or ["empty"])

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.neural:
            return np.asarray(self.model.encode(texts, normalize_embeddings=True, batch_size=16))
        if self._vec is None:
            self.fit(texts)
        if self._vec is None:
            return np.zeros((len(texts), 1), dtype=np.float32)
        m = self._vec.transform([_expand_text(t) for t in texts])
        return m.toarray().astype(np.float32)


class Reranker:
    """Optional cross-encoder reranker (BGE reranker)."""

    def __init__(self) -> None:
        self.model = None
        s = get_settings()
        if s.use_reranker:
            try:
                from sentence_transformers import CrossEncoder
                self.model = CrossEncoder(s.reranker_model, device="cpu")
            except Exception as e:
                log.warning("Reranker unavailable: %s", e)

    def score(self, query: str, docs: list[str]) -> list[float] | None:
        if not self.model or not docs:
            return None
        return [float(x) for x in self.model.predict([(query, d) for d in docs])]
